package com.ailearn.aidemo.dto;

/**
 * 混合检索中单个命中片段的融合明细。
 *
 * @param id          向量库中的切片 id（如 rag.md-4）
 * @param source      来源文件名
 * @param preview     内容预览（截断）
 * @param rrfScore    RRF 融合分数：Σ 1 / (k + rank)，k=60
 * @param vectorRank  在向量召回里的名次（从 1 开始）；没被向量召回则为 null
 * @param keywordRank 在关键词召回里的名次（从 1 开始）；没被关键词召回则为 null
 * @param similarity  向量相似度（1 - 余弦距离）；没被向量召回则为 null
 */
public record HybridHit(
        String id,
        String source,
        String preview,
        double rrfScore,
        Integer vectorRank,
        Integer keywordRank,
        Double similarity
) {
}