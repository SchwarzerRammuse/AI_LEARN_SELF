package com.ailearn.aidemo.controller;

import com.ailearn.aidemo.tools.CalculatorTools;
import com.ailearn.aidemo.tools.WeatherTools;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Flux;

/**
 * 工具调用接口（对应 labs/04 的手写 function calling，但执行循环由框架包了）。
 *
 * 手写版流程：发 tools schema → 模型返回 tool_calls → 我们自己按函数名找函数执行 →
 *             把结果以 role=tool 塞回 messages → 再请求模型 → …… 直到模型给最终回答。
 * Spring AI：  .tools(...) 把带 @Tool 注解的对象交给框架，上面整个「模型要调工具 → 执行 → 回填 →
 *             再问模型」的循环由框架的 ToolCallingManager 自动完成，业务代码只写一次 .call()。
 */
@RestController
public class ToolController {

    private final ChatClient chatClient;

    public ToolController(ChatClient.Builder builder, WeatherTools weatherTools, CalculatorTools calculatorTools) {
        this.chatClient = builder
                // 这版系统提示词强调「该用工具就用工具，别自己编」，比 labs/05 的 ReAct 提示词简单得多，
                // 因为工具调用已经由协议层（tools 字段 + tool_calls）承载，不再靠自然语言约定格式
                .defaultSystem("你是一个简洁的助手，用中文回答。遇到实时天气或数学计算问题时，必须调用提供的工具获取结果，不要自己猜测。")
                // 方式一：直接把工具对象注册成默认工具，后面每个请求都会带上它们的 schema
                .defaultTools(weatherTools, calculatorTools)
                .build();
    }

    /** 同步工具调用：GET /chat/tool?message=成都天气如何？顺便算下 12*(7+3) */
    @GetMapping("/chat/tool")
    public String chatWithTools(@RequestParam String message) {
        return chatClient.prompt()
                .user(message)
                .call()
                .content();
    }

    /** 流式工具调用：GET /chat/tool/stream?message=... */
    @GetMapping(value = "/chat/tool/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public Flux<String> chatWithToolsStream(@RequestParam String message) {
        return chatClient.prompt()
                .user(message)
                .stream()
                .content();
    }
}