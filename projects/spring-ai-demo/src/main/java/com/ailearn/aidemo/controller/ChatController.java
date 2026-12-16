package com.ailearn.aidemo.controller;

import org.springframework.ai.chat.client.ChatClient;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Flux;

/**
 * 第 1 个接口：用 Spring AI 的 ChatClient 调 DeepSeek（OpenAI 兼容协议）。
 *
 * 对照 labs 里手写的东西：
 *   - 手写 python 版是自己拼 messages、发 HTTP、解析 JSON；
 *   - Spring AI 把这些封装成 ChatClient：prompt().user(...).call().content()
 *   - system 提示词：defaultSystem(...)； 流式输出：.stream().content() 返回 Flux<String>
 */
@RestController
public class ChatController {

    private final ChatClient chatClient;

    /**
     * ChatClient.Builder 是 Spring AI 自动配置好的（根据 application.yml 里的 api-key/base-url/model）。
     * 构造器注入（Spring 的依赖注入，不用自己 new）。
     */
    public ChatController(ChatClient.Builder builder) {
        this.chatClient = builder
                // 相当于手写版 messages 里那条 role=system 的设定
                .defaultSystem("你是一个简洁的助手，用中文回答。")
                .build();
    }

    /** 非流式：一次返回完整回答。GET /chat?message=你好 */
    @GetMapping("/chat")
    public String chat(@RequestParam String message) {
        return chatClient.prompt()
                .user(message)      // 相当于 messages 里追加一条 role=user
                .call()             // 发请求（阻塞，等完整响应）
                .content();         // 取 choices[0].message.content
    }

    /** 流式：SSE 逐字返回，每一条数据是一个增量片段。GET /chat/stream?message=用300字介绍RAG */
    @GetMapping(value = "/chat/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public Flux<String> chatStream(@RequestParam String message) {
        return chatClient.prompt()
                .user(message)
                .stream()           // 流式：返回 Flux<String>（可以把 Flux 理解为「一串异步到达的数据」）
                .content();         // 每个元素是 delta 里的一小段文本
    }
}