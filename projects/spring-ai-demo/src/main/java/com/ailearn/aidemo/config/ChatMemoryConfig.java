package com.ailearn.aidemo.config;

import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.ai.chat.memory.MessageWindowChatMemory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 多轮对话需要的「记忆」组件（对应你在 labs/02 手写的 messages 历史列表）。
 *
 * 为什么要做成独立 Bean：ChatClient 要通过 Advisor 使用它，多个 Controller / 请求共享同一份记忆，
 * 所以交给 Spring 容器管理（单例），而不是在方法里 new。
 */
@Configuration
public class ChatMemoryConfig {

    @Bean
    public ChatMemory chatMemory() {
        // 说明：Spring AI 2.1.0 起 InMemoryChatMemoryRepository 被标记为 @Deprecated(forRemoval = true)，
        // 所以不再手写 new InMemoryChatMemoryRepository()，直接用 Builder 的默认值：
        //   - 默认仓库就是内存实现（重启服务记忆清空）
        //   - 默认 maxMessages 就是 20
        // 等以后要持久化（Redis / 数据库）时，再显式调用 .chatMemoryRepository(自己的实现)。
        return MessageWindowChatMemory.builder()
                // 滑动窗口：每个会话最多保留 20 条消息（system/user/assistant 都算），
                // 超了就丢最旧的——对应手写版的「历史越来越长」问题，这里是框架给的兜底策略
                .maxMessages(20)
                .build();
    }
}