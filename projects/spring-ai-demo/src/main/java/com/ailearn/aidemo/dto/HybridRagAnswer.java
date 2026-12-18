package com.ailearn.aidemo.dto;

import java.util.List;

/**
 * 混合检索接口（/rag/hybrid）的返回结构。
 *
 * @param answer 基于融合后 Top-3 资料生成的回答
 * @param hits   融合后的命中明细，能看到每条片段来自哪个召回通道、排第几
 */
public record HybridRagAnswer(String answer, List<HybridHit> hits) {
}