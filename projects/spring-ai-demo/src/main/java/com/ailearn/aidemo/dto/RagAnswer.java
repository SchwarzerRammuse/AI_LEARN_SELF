package com.ailearn.aidemo.dto;

import java.util.List;

/**
 * RAG 接口的返回结构。Spring Boot 会把 record 自动序列化成 JSON。
 *
 * @param answer  模型基于检索资料生成的回答
 * @param sources 命中的资料来源（文件名 + 相似度），用于展示"答案是从哪来的"
 */
public record RagAnswer(String answer, List<String> sources) {
}