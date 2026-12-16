package com.ailearn.aidemo.service;

import com.ailearn.aidemo.dto.RagAnswer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.document.Document;
import org.springframework.ai.embedding.EmbeddingModel;
import org.springframework.ai.transformer.splitter.TokenTextSplitter;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * RAG 最小闭环（刻意不引入向量数据库，先把原理讲透）。
 *
 * 完整链路（对应 knowledge/rag.md 里的六步）：
 *   加载 classpath:knowledge/*.md  ->  TokenTextSplitter 切分  ->  EmbeddingModel 向量化
 *   ->  存进内存 List（这里用内存数组当"向量库"）  ->  用户问题向量化后算余弦相似度取 top-k
 *   ->  把检索片段拼进 prompt 交给 LLM 回答。
 *
 * 关键点：这一步和前面几章的本质区别是——第一次出现了"检索"这个环节。
 * 模型不是直接回答，而是先从一个外部知识库里捞出相关内容，再基于资料回答。
 *
 * 为什么第一版自己写余弦相似度，不直接用框架的 VectorStore？
 *   向量检索的核心就一句话：把"语义相近"转成"向量距离近"，然后用余弦相似度找最近的。
 *   自己写一遍 20 行，能彻底看清这层数学含义；后面再换框架 VectorStore / Milvus 就是"换存储"而已。
 */
@Service
public class RagService {

    private static final Logger log = LoggerFactory.getLogger(RagService.class);

    /** 一段被切分并向量化的资料：文本 + 来源文件名 + 向量 */
    private record Chunk(String source, String text, float[] embedding) {
    }

    /** 一次命中的检索结果：命中的 chunk + 与问题的相似度分数 */
    private record Hit(Chunk chunk, double score) {
    }

    private final EmbeddingModel embeddingModel;
    private final ChatClient chatClient;
    private final TokenTextSplitter splitter;

    /** 内存"向量库"，索引加载完成前为空 */
    private final List<Chunk> index = new ArrayList<>();
    private final AtomicBoolean loaded = new AtomicBoolean(false);
    private volatile String loadError;

    public RagService(EmbeddingModel embeddingModel, ChatClient.Builder builder) {
        this.embeddingModel = embeddingModel;
        this.chatClient = builder
                // 这版系统提示词是 RAG 的关键约束：只准用资料，没有就直说不知道，防止模型"自由发挥"编答案
                .defaultSystem("你是一个只依据给定资料回答的助手。只能使用【资料】里的内容回答；资料没有的信息要明确说不知道，不要编造。回答要简洁，并在末尾用【来源：文件名】标注依据。")
                .build();
        // 切分器：每片约 200 token，相邻两片重叠 30 token。重叠的作用是避免一句话被从中间切断而丢失语义。
        this.splitter = TokenTextSplitter.builder()
                .withChunkSize(200)
                .withChunkOverlap(30)
                .build();
    }

    /**
     * 对外入口：问一个问题，返回"回答 + 命中来源"。
     * 索引采用懒加载：第一次提问时才加载并向量化，避免服务启动阶段就依赖 embedding key。
     */
    public RagAnswer ask(String question) {
        ensureLoaded();
        if (loadError != null) {
            return new RagAnswer("知识库加载失败：" + loadError, List.of());
        }
        if (index.isEmpty()) {
            return new RagAnswer("知识库为空，没有可检索的资料。", List.of());
        }

        List<Hit> hits;
        try {
            // 1) 把问题也转成向量（和资料用的是同一个 embedding 模型，否则向量不在同一空间、无法比较）
            float[] questionVec = embeddingModel.embed(question);

            // 2) 逐个算余弦相似度，取分数最高的 3 条
            hits = index.stream()
                    .map(c -> new Hit(c, cosine(questionVec, c.embedding())))
                    .sorted(Comparator.comparingDouble(Hit::score).reversed())
                    .limit(3)
                    .toList();
        } catch (Exception e) {
            log.error("RAG 检索/向量化失败", e);
            return new RagAnswer("向量化失败（请检查 EMBEDDING_API_KEY 与 embedding 模型配置）：" + e.getMessage(), List.of());
        }

        // 3) 把命中的资料拼进 user 提示词，交给 LLM 基于资料回答
        StringBuilder context = new StringBuilder();
        for (int i = 0; i < hits.size(); i++) {
            context.append("【资料").append(i + 1).append(" · 来源 ").append(hits.get(i).chunk().source()).append("】\n")
                    .append(hits.get(i).chunk().text()).append("\n\n");
        }

        String answer = chatClient.prompt()
                .user("参考资料：\n" + context + "\n问题：" + question)
                .call()
                .content();

        List<String> sources = hits.stream()
                .map(h -> h.chunk().source() + "（相似度 " + String.format("%.3f", h.score()) + "）")
                .toList();

        log.info("RAG 完成：问题[{}]，命中 {} 条，来源 {}", question, hits.size(), sources);
        return new RagAnswer(answer, sources);
    }

    /** 懒加载知识库（双重检查锁，只加载一次） */
    private void ensureLoaded() {
        if (loaded.get()) {
            return;
        }
        synchronized (this) {
            if (loaded.get()) {
                return;
            }
            load();
            loaded.set(true);
        }
    }

    /** 从 classpath 读知识库、切分、向量化，全部装进内存索引 */
    private void load() {
        try {
            PathMatchingResourcePatternResolver resolver = new PathMatchingResourcePatternResolver();
            Resource[] resources = resolver.getResources("classpath:knowledge/*.md");

            int docCount = 0;
            for (Resource r : resources) {
                String source = r.getFilename();
                String content = r.getContentAsString(StandardCharsets.UTF_8);

                // Document 是框架统一的"文档"抽象，metadata 里记来源，切分后会被带到每个切片上
                Document doc = new Document(content, Map.of("source", source));

                // split() 把一个 Document 切成多个子 Document，再对每个切片做向量化
                for (Document chunk : splitter.split(doc)) {
                    float[] vec = embeddingModel.embed(chunk.getText());
                    index.add(new Chunk(source, chunk.getText(), vec));
                }
                docCount++;
            }

            log.info("RAG 索引加载完成：{} 篇文档，共 {} 个切片", docCount, index.size());
        } catch (Exception e) {
            loadError = e.getMessage();
            log.error("RAG 索引加载失败", e);
        }
    }

    /**
     * 余弦相似度：两个向量的夹角余弦，取值范围 [-1, 1]，越接近 1 表示语义越相近。
     * 数学上就是 点积 / (模长A * 模长B)。这是向量检索最基础也最常用的相似度度量。
     */
    private static double cosine(float[] a, float[] b) {
        double dot = 0.0, normA = 0.0, normB = 0.0;
        for (int i = 0; i < a.length; i++) {
            dot += (double) a[i] * b[i];
            normA += (double) a[i] * a[i];
            normB += (double) b[i] * b[i];
        }
        if (normA == 0.0 || normB == 0.0) {
            return 0.0; // 零向量无方向，视为不相似
        }
        return dot / (Math.sqrt(normA) * Math.sqrt(normB));
    }
}