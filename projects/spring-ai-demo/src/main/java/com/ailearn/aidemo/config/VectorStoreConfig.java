package com.ailearn.aidemo.config;

import org.springframework.ai.embedding.EmbeddingModel;
import org.springframework.ai.vectorstore.SimpleVectorStore;
import org.springframework.ai.vectorstore.VectorStore;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 向量库 Bean。
 *
 * 上一版（手写版）里，"向量库"就是 RagService 里的 List<Chunk>，检索时自己写 cosine()。
 * 现在换成 Spring AI 的 VectorStore 标准接口：把"怎么存、怎么检索"抽象出来。
 *
 * 这里用 SimpleVectorStore（内存实现，内部是 ConcurrentHashMap + 余弦相似度），
 * 后面要换成 Milvus / PGVector / Elasticsearch，只需要把 Bean 换成对应实现，
 * RagService 里注入的 VectorStore 类型和调用代码一行都不用改——这就是"面向接口编程"的好处。
 */
@Configuration
public class VectorStoreConfig {

    @Bean
    public VectorStore vectorStore(EmbeddingModel embeddingModel) {
        // builder 传入 embeddingModel：add() 时框架自动把文档向量化，search 时自动把问题向量化
        return SimpleVectorStore.builder(embeddingModel).build();
    }
}