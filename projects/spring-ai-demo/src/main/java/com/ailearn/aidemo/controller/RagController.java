package com.ailearn.aidemo.controller;

import com.ailearn.aidemo.dto.HybridRagAnswer;
import com.ailearn.aidemo.dto.RagAnswer;
import com.ailearn.aidemo.service.RagService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * RAG 问答接口。
 *
 * GET /rag?question=...&source=rag.md
 *   - question 必填，source 可选：按 metadata.source 先过滤再向量检索
 * GET /rag/hybrid?question=...&source=rag.md
 *   - 向量召回 + 关键词召回，再用 RRF 融合；返回融合明细
 *
 * 返回 JSON，包含 answer（回答）和命中来源/明细，后者是 RAG 相比普通问答多出来的价值点——答案可溯源。
 */
@RestController
public class RagController {

    private final RagService ragService;

    public RagController(RagService ragService) {
        this.ragService = ragService;
    }

    @GetMapping("/rag")
    public RagAnswer rag(@RequestParam String question,
                         @RequestParam(required = false) String source) {
        return ragService.ask(question, source);
    }

    @GetMapping("/rag/hybrid")
    public HybridRagAnswer ragHybrid(@RequestParam String question,
                                     @RequestParam(required = false) String source) {
        return ragService.askHybrid(question, source);
    }
}