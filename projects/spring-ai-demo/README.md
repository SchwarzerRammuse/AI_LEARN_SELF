# spring-ai-demo（主项目 · 阶段二起步）

Spring AI 入门骨架：把 `labs/` 里手写的「调 API / 流式输出」用 Java + Spring AI 重写一遍。

- Spring Boot **4.2.0**
- Spring AI **2.1.0**（`spring-ai-starter-model-openai`，DeepSeek 走 OpenAI 兼容协议）
- JDK 21，Maven 3.9（阿里云镜像）

## 目录

```
spring-ai-demo/
├── pom.xml
└── src/main/
    ├── java/com/ailearn/aidemo/
    │   ├── SpringAiDemoApplication.java          # 启动类
    │   ├── config/ChatMemoryConfig.java          # 记忆组件 Bean（Builder 默认内存仓库 + 20 条窗口）
    │   ├── controller/ChatController.java        # /chat 与 /chat/stream
    │   └── controller/ConversationController.java # /chat/multi 多轮对话（ChatMemory）
    └── resources/application.yml            # 模型配置（读仓库根目录 .env 的 LLM_API_KEY）
```

## 与手写版的对应关系

| 手写版（labs） | Spring AI 版 |
|---|---|
| `messages` 里 `role=system` | `ChatClient.Builder.defaultSystem("...")` |
| `messages` 里 `role=user` | `chatClient.prompt().user(message)` |
| `requests.post(...).json()` 取 `content` | `.call().content()` |
| `stream=True` + 解析 SSE 分片 | `.stream().content()` 返回 `Flux<String>`，框架自动处理 SSE |
| `.env` 里 `LLM_API_KEY` | `application.yml` 里 `api-key: ${LLM_API_KEY:}` + `spring.config.import` |
| 手写版自己维护 `history` 列表并每轮重发 | `ChatMemory` + `MessageChatMemoryAdvisor`：框架自动「取历史 → 拼 messages → 写回本轮」，用 `.advisors(a -> a.param(ChatMemory.CONVERSATION_ID, id))` 指定会话 |

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN\projects\spring-ai-demo
mvn spring-boot:run
```

API key 来自仓库根目录 `.env` 的 `LLM_API_KEY`。`application.yml` 用 `spring.config.import` 同时兼容三种启动工作目录：仓库根（`.env`）、`projects`（`../.env`）、`projects/spring-ai-demo`（`../../.env`）。
> 若接口报 `401 Authentication Fails`，先确认服务进程的工作目录和 `.env` 位置是否匹配上面的任一种；也可临时 `$env:LLM_API_KEY="..."` 后重启。

## 接口（默认端口 8080）

```powershell
# 非流式：一次返回完整回答
curl.exe "http://localhost:8080/chat?message=你好"

# 流式：SSE，逐段返回（curl 加 -N 关掉缓冲才能看到逐字效果）
curl.exe -N "http://localhost:8080/chat/stream?message=用300字介绍RAG"

# 多轮对话（同一 conversationId 共享记忆，不同 id 互不影响）
curl.exe "http://localhost:8080/chat/multi?conversationId=u1&message=我叫小明"
curl.exe "http://localhost:8080/chat/multi?conversationId=u1&message=我叫什么名字？"
# 多轮 + 流式
curl.exe -N "http://localhost:8080/chat/multi/stream?conversationId=u1&message=再复述一下我的名字"
# 清空某个会话的记忆
curl.exe -X DELETE "http://localhost:8080/chat/multi/u1"
```

## 多轮对话要点（ChatMemory）

- `ChatMemory` 接口：按 `conversationId` 存取消息（`add` / `get` / `clear`），本质就是把 `labs/02` 手写的 `messages` 历史列表交给框架托管。
- `MessageWindowChatMemory`：滑动窗口实现，`maxMessages(20)` 表示每个会话最多留 20 条，超了丢最旧的，防止上下文无限膨胀。
- 默认仓库是内存实现（`InMemoryChatMemoryRepository`，Spring AI 2.1.0 起被标记 `@Deprecated(forRemoval = true)`，所以代码里不直接 new 它，交给 Builder 默认值），**重启服务记忆就清空**；后续生产化可换 Redis / 数据库实现 `ChatMemoryRepository` 并显式 `.chatMemoryRepository(...)`。
- `MessageChatMemoryAdvisor`：挂在 `ChatClient` 上的拦截器。请求前从 ChatMemory 读历史拼进本次 messages，响应后把用户消息和模型回复写回 ChatMemory——业务代码不用自己拼历史。
- 会话隔离靠 `.advisors(a -> a.param(ChatMemory.CONVERSATION_ID, conversationId))`，参数名常量值是 `chat_memory_conversation_id`。

## 下一步

- [x] 多轮对话（ChatMemory / 会话 ID）——`ConversationController` + `ChatMemoryConfig`，已实测：同会话记得名字、换会话不知道、清空后忘掉
- [ ] 工具调用（`@Tool` 注解，把 labs/04 用 Spring AI 重写）
- [ ] RAG：文档解析 → 切分 → 向量库 → 检索 → 带引用回答