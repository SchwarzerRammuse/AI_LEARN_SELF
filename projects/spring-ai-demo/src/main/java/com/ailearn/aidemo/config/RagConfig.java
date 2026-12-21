package com.ailearn.aidemo.config;

import org.springframework.ai.transformer.splitter.TokenTextSplitter;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * RAG 相关组件配置。
 *
 * 切分器做成独立 Bean，参数从 application.yml 的 app.rag.chunk-size / chunk-overlap 读取，
 * 而不是写死在 RagService.load() 里：
 *   - 改切分参数只改配置，不用改业务代码；
 *   - TokenTextSplitter 无状态，单例复用即可；
 *   - 以后要做切分对比 / 测试时可以直接替换 Bean。
 *
 * 注意：修改切分参数后，rag_documents 里旧的切片不会自动删除（同 id 会覆盖，但编号超出新切片数的旧行会残留），
 * 需要手动清理或重建索引。
 */
@Configuration
public class RagConfig {

    @Bean
    public TokenTextSplitter tokenTextSplitter(
            @Value("${app.rag.chunk-size:200}") int chunkSize,
            @Value("${app.rag.chunk-overlap:30}") int chunkOverlap) {
        return TokenTextSplitter.builder()
                .withChunkSize(chunkSize)
                .withChunkOverlap(chunkOverlap)
                .build();
    }
}