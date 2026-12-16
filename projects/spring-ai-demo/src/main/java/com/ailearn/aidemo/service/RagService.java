package com.ailearn.aidemo.service;

import com.ailearn.aidemo.dto.RagAnswer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.document.Document;
import org.springframework.ai.transformer.splitter.TokenTextSplitter;
import org.springframework.ai.vectorstore.SearchRequest;
import org.springframework.ai.vectorstore.VectorStore;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * RAG 服务（用 Spring AI 的 VectorStore 标准接口实现）。
 *
 * 和上一版（手写 List + cosine）对比，核心区别只有一处：
 *   上一版：自己用 List<Chunk> 当向量库，自己写 cosine() 逐个算相似度；
 *   这一版：把"存向量 + 检索"交给 VectorStore，业务只关心"加载资料"和"组装 prompt"。
 *
 * 链路不变：加载 -> 切分 -> 向量化 -> 存向量库 -> 检索 top-k -> 拼 prompt -> 生成回答。
 * 向量化仍然由 EmbeddingModel 做（bge-m3），余弦相似度也仍然在算（SimpleVectorStore 内部有
 * EmbeddingMath.cosineSimilarity），只是这些细节被封装进了 VectorStore 接口后面。
 *
 * 当前实现：VectorStore 由 Spring AI 的 pgvector starter 自动配置为 PgVectorStore（Neon 云端 PostgreSQL），
 * 向量真正落库、重启不丢。本类代码没有改——这正是依赖 VectorStore 接口而不是具体实现的好处。
 */
@Service
public class RagService {

    private static final Logger log = LoggerFactory.getLogger(RagService.class);

    private final VectorStore vectorStore;
    private final ChatClient chatClient;
    private final TokenTextSplitter splitter;

    /** 是否已经完成索引加载（懒加载：第一次提问才加载并向量化） */
    private final AtomicBoolean loaded = new AtomicBoolean(false);
    private volatile String loadError;
    private volatile int chunkCount = 0;

    public RagService(VectorStore vectorStore, ChatClient.Builder builder) {
        this.vectorStore = vectorStore;
        this.chatClient = builder
                .defaultSystem("你是一个只依据给定资料回答的助手。只能使用【资料】里的内容回答；资料没有的信息要明确说不知道，不要编造。回答要简洁，并在末尾用【来源：文件名】标注依据。")
                .build();
        this.splitter = TokenTextSplitter.builder()
                .withChunkSize(200)
                .withChunkOverlap(30)
                .build();
    }

    public RagAnswer ask(String question) {
        ensureLoaded();
        if (loadError != null) {
            return new RagAnswer("知识库加载失败：" + loadError, List.of());
        }
        if (chunkCount == 0) {
            return new RagAnswer("知识库为空，没有可检索的资料。", List.of());
        }

        List<Document> hits;
        try {
            // 检索：把问题向量化 + 算余弦相似度 + 按分数排序取 top-3，全由 VectorStore 完成。
            // SearchRequest 可以控制 topK、相似度阈值、元数据过滤等。
            hits = vectorStore.similaritySearch(SearchRequest.builder()
                    .query(question)
                    .topK(3)
                    .build());
        } catch (Exception e) {
            log.error("RAG 检索失败", e);
            return new RagAnswer("检索失败（请检查 EMBEDDING_API_KEY 与 embedding 模型配置）：" + e.getMessage(), List.of());
        }

        // 把命中的资料拼进 prompt，并收集来源（文件名 + 相似度分数）
        StringBuilder context = new StringBuilder();
        List<String> sources = new ArrayList<>();
        for (int i = 0; i < hits.size(); i++) {
            Document doc = hits.get(i);
            String source = String.valueOf(doc.getMetadata().getOrDefault("source", "未知"));
            context.append("【资料").append(i + 1).append(" · 来源 ").append(source).append("】\n")
                    .append(doc.getText()).append("\n\n");

            double score = doc.getScore() == null ? 0.0 : doc.getScore();
            sources.add(source + "（相似度 " + String.format("%.3f", score) + "）");
        }

        String answer = chatClient.prompt()
                .user("参考资料：\n" + context + "\n问题：" + question)
                .call()
                .content();

        log.info("RAG 完成：问题[{}]，命中 {} 条，来源 {}", question, hits.size(), sources);
        return new RagAnswer(answer, sources);
    }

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

    private void load() {
        try {
            PathMatchingResourcePatternResolver resolver = new PathMatchingResourcePatternResolver();
            Resource[] resources = resolver.getResources("classpath:knowledge/*.md");

            List<Document> documents = new ArrayList<>();
            int idCounter = 0;
            for (Resource resource : resources) {
                String source = resource.getFilename();
                String content = resource.getContentAsString(StandardCharsets.UTF_8);

                Document doc = new Document(content, Map.of("source", source));
                for (Document chunk : splitter.split(doc)) {
                    // VectorStore 用文档 id 作为 key，所以每片必须给一个唯一 id；
                    // metadata 里的 source 会跟着切片走，检索结果里能拿到"来源文件"
                    String id = source + "-" + (idCounter++);
                    documents.add(new Document(id, chunk.getText(), Map.of("source", source)));
                }
            }

            // 一次性写入：框架会对每片调用 EmbeddingModel 向量化，再存入向量库（PGVector）。
            // 切片 id 是稳定的（文件名-序号）且表 id 类型为 TEXT，重复启动时按 id 覆盖，不会堆重复行。
            vectorStore.add(documents);
            chunkCount = documents.size();

            log.info("RAG 索引加载完成：{} 篇文档，共 {} 个切片", resources.length, chunkCount);
        } catch (Exception e) {
            loadError = e.getMessage();
            log.error("RAG 索引加载失败", e);
        }
    }
}