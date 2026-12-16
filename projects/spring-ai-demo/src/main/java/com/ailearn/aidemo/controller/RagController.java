package com.ailearn.aidemo.controller;

import com.ailearn.aidemo.dto.RagAnswer;
import com.ailearn.aidemo.service.RagService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * RAG 问答接口：GET /rag?question=...
 *
 * 返回 JSON，包含两段：answer（回答）和 sources（命中的资料来源 + 相似度），
 * 后者是 RAG 相比普通问答多出来的价值点——答案可溯源。
 */
@RestController
public class RagController {

    private final RagService ragService;

    public RagController(RagService ragService) {
        this.ragService = ragService;
    }

    @GetMapping("/rag")
    public RagAnswer rag(@RequestParam String question) {
        return ragService.ask(question);
    }
}