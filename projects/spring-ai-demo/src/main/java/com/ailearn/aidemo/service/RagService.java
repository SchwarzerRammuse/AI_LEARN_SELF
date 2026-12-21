package com.ailearn.aidemo.service;

import com.ailearn.aidemo.dto.HybridHit;
import com.ailearn.aidemo.dto.HybridRagAnswer;
import com.ailearn.aidemo.dto.RagAnswer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.document.Document;
import org.springframework.ai.transformer.splitter.TokenTextSplitter;
import org.springframework.ai.vectorstore.SearchRequest;
import org.springframework.ai.vectorstore.VectorStore;
import org.springframework.ai.vectorstore.filter.FilterExpressionBuilder;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * RAG 服务（用 Spring AI 的 VectorStore 标准接口实现）。
 *
 * 链路：加载 -> 切分 -> 向量化 -> 存向量库 -> 检索 top-k -> 拼 prompt -> 生成回答。
 *
 * 本类支持三种检索方式：
 *   1. 纯向量检索：vectorStore.similaritySearch(...)（/rag）
 *   2. 带元数据过滤的向量检索：SearchRequest.filterExpression("source == 'rag.md'" 的 Builder 写法)（/rag?source=rag.md）
 *   3. 混合检索：向量召回 + 关键词召回，再用 RRF 融合（/rag/hybrid）
 *
 * 当前实现：VectorStore 由 Spring AI 的 pgvector starter 自动配置为 PgVectorStore（Neon 云端 PostgreSQL），
 * 向量真正落库、重启不丢。
 */
@Service
public class RagService {

    private static final Logger log = LoggerFactory.getLogger(RagService.class);

    /** 最终送给大模型的资料条数（也是 /rag 返回的 sources 条数） */
    private static final int TOP_K = 3;

    /** 混合检索时，每个通道先各召回多少条候选，再融合取 TOP_K */
    private static final int HYBRID_CANDIDATES = 8;

    /** RRF 公式里平滑排名差异的常数，业界常用 60 */
    private static final int RRF_K = 60;

    private static final Pattern ASCII_WORD = Pattern.compile("[A-Za-z][A-Za-z0-9+#._-]*");
    private static final Pattern CJK_RUN = Pattern.compile("[\\u4e00-\\u9fa5]+");

    /** 中文问句里常见的虚词/疑问二元组，不参与关键词召回（避免“什么”“怎么”命中一片） */
    private static final Set<String> STOP_BIGRAMS = Set.of(
            "什么", "怎么", "如何", "哪个", "哪些", "可以", "是否", "为什么",
            "有没有", "一下", "介绍", "讲讲", "说说", "请问", "帮我",
            "我们", "你们", "这个", "那个", "的话", "一个", "还是",
            "就是", "不是", "但是", "然后", "如果", "因为", "所以"
    );

    private final VectorStore vectorStore;
    private final ChatClient chatClient;
    /** 切分器 Bean（参数在 application.yml 的 app.rag.chunk-size / chunk-overlap，由 RagConfig 创建） */
    private final TokenTextSplitter splitter;
    private final JdbcTemplate jdbcTemplate;

    /** 是否已经完成索引加载（懒加载：第一次提问才加载并向量化） */
    private final AtomicBoolean loaded = new AtomicBoolean(false);
    private volatile String loadError;
    private volatile int chunkCount = 0;

    public RagService(VectorStore vectorStore,
                      ChatClient.Builder builder,
                      JdbcTemplate jdbcTemplate,
                      TokenTextSplitter splitter) {
        this.vectorStore = vectorStore;
        this.jdbcTemplate = jdbcTemplate;
        this.splitter = splitter;
        this.chatClient = builder
                .defaultSystem("你是一个只依据给定资料回答的助手。只能使用【资料】里的内容回答；资料没有的信息要明确说不知道，不要编造。回答要简洁，并在末尾用【来源：文件名】标注依据。")
                .build();
    }

    // ── 对外方法：/rag ─────────────────────────────────────────────

    public RagAnswer ask(String question) {
        return ask(question, null);
    }

    /**
     * 向量检索问答；source 非空时只在 metadata.source 等于它的片段里检索。
     */
    public RagAnswer ask(String question, String source) {
        String error = ensureLoadedAndReady();
        if (error != null) {
            return new RagAnswer(error, List.of());
        }

        List<Document> hits;
        try {
            hits = vectorSearch(question, source, TOP_K);
        } catch (Exception e) {
            log.error("RAG 检索失败", e);
            return new RagAnswer("检索失败（请检查 EMBEDDING_API_KEY 与 embedding 模型配置）：" + e.getMessage(), List.of());
        }

        // 把命中的资料拼进 prompt，并收集来源（文件名 + 相似度分数）
        StringBuilder context = new StringBuilder();
        List<String> sources = new ArrayList<>();
        for (int i = 0; i < hits.size(); i++) {
            Document doc = hits.get(i);
            String docSource = String.valueOf(doc.getMetadata().getOrDefault("source", "未知"));
            context.append("【资料").append(i + 1).append(" · 来源 ").append(docSource).append("】\n")
                    .append(doc.getText()).append("\n\n");

            double score = doc.getScore() == null ? 0.0 : doc.getScore();
            sources.add(docSource + "（相似度 " + String.format("%.3f", score) + "）");
        }

        String answer = chatClient.prompt()
                .user("参考资料：\n" + context + "\n问题：" + question)
                .call()
                .content();

        log.info("RAG 完成：问题[{}]，source[{}]，命中 {} 条，来源 {}", question, source, hits.size(), sources);
        return new RagAnswer(answer, sources);
    }

    // ── 对外方法：/rag/hybrid ──────────────────────────────────────

    /**
     * 混合检索问答：向量召回 + 关键词召回，RRF 融合后取 TOP_K。
     *
     * 为什么需要混合：
     *   - 向量检索适合语义相近（问“改模型参数”也能找到“微调”）；
     *   - 关键词检索适合精确词命中（型号、专有名词、RAG 这种缩写）；
     *   - RRF 只看两个通道里的排名，不看原始分数，避免余弦值（0~1）和关键词分数量纲不一致。
     */
    public HybridRagAnswer askHybrid(String question, String source) {
        String error = ensureLoadedAndReady();
        if (error != null) {
            return new HybridRagAnswer(error, List.of());
        }

        List<Document> vectorHits;
        try {
            vectorHits = vectorSearch(question, source, HYBRID_CANDIDATES);
        } catch (Exception e) {
            log.error("混合检索的向量召回失败", e);
            return new HybridRagAnswer("向量检索失败（请检查 EMBEDDING_API_KEY 与 embedding 模型配置）：" + e.getMessage(), List.of());
        }
        List<KeywordHit> keywordHits = keywordSearch(question, source, HYBRID_CANDIDATES);

        // 用 id 合并两个通道：同一个片段两边都出现时，RRF 分数相加，排名各记各的
        Map<String, HybridCandidate> merged = new LinkedHashMap<>();
        for (int i = 0; i < vectorHits.size(); i++) {
            Document doc = vectorHits.get(i);
            String id = doc.getId();
            String docSource = String.valueOf(doc.getMetadata().getOrDefault("source", "未知"));
            HybridCandidate candidate = merged.computeIfAbsent(id,
                    key -> new HybridCandidate(key, docSource, doc.getText()));
            candidate.vectorRank = i + 1;
            candidate.similarity = doc.getScore();
            candidate.rrfScore += 1.0 / (RRF_K + i + 1);
        }
        for (int i = 0; i < keywordHits.size(); i++) {
            KeywordHit hit = keywordHits.get(i);
            HybridCandidate candidate = merged.computeIfAbsent(hit.id(),
                    key -> new HybridCandidate(key, hit.source(), hit.content()));
            candidate.keywordRank = i + 1;
            candidate.rrfScore += 1.0 / (RRF_K + i + 1);
        }

        List<HybridCandidate> fused = new ArrayList<>(merged.values());
        fused.sort(Comparator
                .comparingDouble((HybridCandidate c) -> c.rrfScore).reversed()
                .thenComparingInt(c -> c.vectorRank == null ? Integer.MAX_VALUE : c.vectorRank)
                .thenComparingInt(c -> c.keywordRank == null ? Integer.MAX_VALUE : c.keywordRank));
        List<HybridCandidate> top = fused.subList(0, Math.min(TOP_K, fused.size()));

        if (top.isEmpty()) {
            return new HybridRagAnswer("没有检索到相关资料。", List.of());
        }

        StringBuilder context = new StringBuilder();
        List<HybridHit> hitResults = new ArrayList<>();
        for (int i = 0; i < top.size(); i++) {
            HybridCandidate c = top.get(i);
            context.append("【资料").append(i + 1).append(" · 来源 ").append(c.source)
                    .append("（RRF=").append(String.format("%.4f", c.rrfScore))
                    .append("，向量排名=").append(c.vectorRank == null ? "-" : c.vectorRank)
                    .append("，关键词排名=").append(c.keywordRank == null ? "-" : c.keywordRank)
                    .append("）】\n").append(c.content).append("\n\n");
            hitResults.add(new HybridHit(
                    c.id,
                    c.source,
                    preview(c.content),
                    round4(c.rrfScore),
                    c.vectorRank,
                    c.keywordRank,
                    c.similarity == null ? null : round4(c.similarity)
            ));
        }

        String answer = chatClient.prompt()
                .user("参考资料：\n" + context + "\n问题：" + question)
                .call()
                .content();

        log.info("混合检索完成：问题[{}]，source[{}]，向量候选 {} 条，关键词候选 {} 条，融合后命中 {} 条",
                question, source, vectorHits.size(), keywordHits.size(), hitResults.size());
        return new HybridRagAnswer(answer, hitResults);
    }

    // ── 检索实现 ──────────────────────────────────────────────────

    /**
     * 向量检索：source 非空时给 SearchRequest 加元数据过滤表达式。
     * Spring AI 会把它翻译成 PgVectorStore 的 SQL 条件 metadata->>'source' = 'xxx'，先过滤再按余弦距离排序。
     */
    private List<Document> vectorSearch(String question, String source, int topK) {
        SearchRequest.Builder builder = SearchRequest.builder()
                .query(question)
                .topK(topK);
        if (source != null && !source.isBlank()) {
            builder.filterExpression(new FilterExpressionBuilder()
                    .eq("source", source.trim())
                    .build());
        }
        return vectorStore.similaritySearch(builder.build());
    }

    /**
     * 关键词召回（演示用，面向中文小知识库）。
     *
     * 为什么不用 PG 的 to_tsvector('simple', content)？
     *   PostgreSQL 默认分词器不切中文：整段中文会被当成一个 token，且 plainto_tsquery 要求所有词同时出现，
     *   像「RAG和微调有什么区别」会变成一个整词组，匹配不到任何片段。
     * 这里对中文做最简二元组切分（“微调”这类 2 字词），英文/字母串保留原词，再用 ILIKE 匹配并按命中词数排序。
     * 生产环境中文检索建议：Elasticsearch / OpenSearch、PG zhparser/pg_jieba，或接入专门的 rerank。
     */
    private List<KeywordHit> keywordSearch(String question, String source, int limit) {
        List<String> terms = extractKeywords(question);
        if (terms.isEmpty()) {
            return List.of();
        }

        StringBuilder scoreExpr = new StringBuilder("0");
        List<Object> params = new ArrayList<>();
        for (String term : terms) {
            scoreExpr.append(" + CASE WHEN content ILIKE ? THEN 1 ELSE 0 END");
            params.add("%" + term + "%");
        }

        StringBuilder where = new StringBuilder();
        for (int i = 0; i < terms.size(); i++) {
            if (i > 0) {
                where.append(" OR ");
            }
            where.append("content ILIKE ?");
            params.add("%" + terms.get(i) + "%");
        }

        String sourceFilter = "";
        if (source != null && !source.isBlank()) {
            sourceFilter = " AND metadata->>'source' = ?";
            params.add(source.trim());
        }
        params.add(limit);

        String sql = "SELECT id, content, COALESCE(metadata->>'source', '未知') AS source, ("
                + scoreExpr + ") AS keyword_score FROM rag_documents WHERE (" + where + ")"
                + sourceFilter + " ORDER BY keyword_score DESC, id ASC LIMIT ?";

        try {
            return jdbcTemplate.query(sql, (rs, rowNum) -> new KeywordHit(
                    rs.getString("id"),
                    rs.getString("content"),
                    rs.getString("source"),
                    rs.getInt("keyword_score")
            ), params.toArray());
        } catch (Exception e) {
            log.warn("关键词召回失败，退化为仅使用向量召回：{}", e.getMessage());
            return List.of();
        }
    }

    /**
     * 极简关键词提取：
     *   - 英文/数字词：长度 >= 2 的原词，如 RAG、Java、Spring、bge-m3；
     *   - 中文：连续中文片段切成相邻 2 字二元组（如「微调」「区别」），过滤常见疑问/虚词二元组。
     */
    private List<String> extractKeywords(String question) {
        LinkedHashSet<String> terms = new LinkedHashSet<>();

        Matcher ascii = ASCII_WORD.matcher(question);
        while (ascii.find()) {
            String word = ascii.group().toLowerCase(Locale.ROOT);
            if (word.length() >= 2) {
                terms.add(word);
            }
        }

        Matcher cjk = CJK_RUN.matcher(question);
        while (cjk.find()) {
            String run = cjk.group();
            for (int i = 0; i + 1 < run.length(); i++) {
                String bigram = run.substring(i, i + 2);
                if (!STOP_BIGRAMS.contains(bigram)) {
                    terms.add(bigram);
                }
            }
        }

        List<String> result = new ArrayList<>(terms);
        return result.size() > 12 ? result.subList(0, 12) : result;
    }

    // ── 加载与工具方法 ─────────────────────────────────────────────

    private String ensureLoadedAndReady() {
        ensureLoaded();
        if (loadError != null) {
            return "知识库加载失败：" + loadError;
        }
        if (chunkCount == 0) {
            return "知识库为空，没有可检索的资料。";
        }
        return null;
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

    private static String preview(String content) {
        if (content == null) {
            return "";
        }
        String singleLine = content.replaceAll("\\s+", " ").trim();
        return singleLine.length() <= 80 ? singleLine : singleLine.substring(0, 80) + "…";
    }

    private static double round4(double value) {
        return Math.round(value * 10000.0) / 10000.0;
    }

    /** 关键词检索的内部行结构 */
    private record KeywordHit(String id, String content, String source, int score) {
    }

    /** 混合检索合并中的可变候选对象 */
    private static final class HybridCandidate {
        final String id;
        final String source;
        final String content;
        Integer vectorRank;
        Integer keywordRank;
        Double similarity;
        double rrfScore;

        HybridCandidate(String id, String source, String content) {
            this.id = id;
            this.source = source;
            this.content = content;
        }
    }
}