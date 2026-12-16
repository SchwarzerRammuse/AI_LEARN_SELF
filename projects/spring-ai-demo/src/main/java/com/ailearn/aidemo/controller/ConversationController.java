package com.ailearn.aidemo.controller;

import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.MessageChatMemoryAdvisor;
import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Flux;

/**
 * 多轮对话接口：靠 ChatMemory + MessageChatMemoryAdvisor 记住历史。
 *
 * 对照 labs/02-multi-turn：
 *   - 手写版：自己维护 messages 列表，每轮把历史重新发一遍；
 *   - Spring AI：不用改业务代码，加一个 Advisor 就行。它在每次请求前把该会话的历史
 *     从 ChatMemory 取出来拼进 messages，请求结束后把本轮对话写回 ChatMemory。
 *
 * 会话靠 conversationId 区分：同一个 id 共享记忆，不同 id 互不影响。
 */
@RestController
public class ConversationController {

    private final ChatClient chatClient;
    private final ChatMemory chatMemory;

    public ConversationController(ChatClient.Builder builder, ChatMemory chatMemory) {
        this.chatMemory = chatMemory;
        this.chatClient = builder
                .defaultSystem("你是一个简洁的助手，用中文回答。")
                // 关键：挂上记忆 Advisor，它负责「读历史 → 拼进请求 → 写回新消息」
                .defaultAdvisors(MessageChatMemoryAdvisor.builder(chatMemory).build())
                .build();
    }

    /** 多轮对话（非流式）：GET /chat/multi?conversationId=u1&message=我叫小明 */
    @GetMapping("/chat/multi")
    public String chat(@RequestParam String conversationId, @RequestParam String message) {
        return chatClient.prompt()
                .user(message)
                // 告诉记忆 Advisor：这次用哪个会话的记忆（相当于手写版里不同的 messages 列表）
                .advisors(a -> a.param(ChatMemory.CONVERSATION_ID, conversationId))
                .call()
                .content();
    }

    /** 多轮对话（流式）：GET /chat/multi/stream?conversationId=u1&message=我叫什么？ */
    @GetMapping(value = "/chat/multi/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public Flux<String> chatStream(@RequestParam String conversationId, @RequestParam String message) {
        return chatClient.prompt()
                .user(message)
                .advisors(a -> a.param(ChatMemory.CONVERSATION_ID, conversationId))
                .stream()
                .content();
    }

    /** 清空某个会话的记忆（相当于手写版的 /clear）：DELETE /chat/multi/u1 */
    @DeleteMapping("/chat/multi/{conversationId}")
    public String clear(@PathVariable String conversationId) {
        // 从记忆组件里删掉这个会话的全部历史（相当于手写版的 /clear）
        chatMemory.clear(conversationId);
        return "cleared " + conversationId;
    }
}