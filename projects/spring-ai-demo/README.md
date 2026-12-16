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
    │   ├── SpringAiDemoApplication.java     # 启动类
    │   └── controller/ChatController.java   # /chat 与 /chat/stream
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

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN\projects\spring-ai-demo
mvn spring-boot:run
```

API key 来自仓库根目录 `.env` 的 `LLM_API_KEY`（`application.yml` 用 `optional:file:../../.env[.properties]` 引入；若不在项目目录启动，可先 `$env:LLM_API_KEY="..."`）。

## 接口（默认端口 8080）

```powershell
# 非流式：一次返回完整回答
curl.exe "http://localhost:8080/chat?message=你好"

# 流式：SSE，逐段返回（curl 加 -N 关掉缓冲才能看到逐字效果）
curl.exe -N "http://localhost:8080/chat/stream?message=用300字介绍RAG"
```

浏览器直接打开 `http://localhost:8080/chat?message=你好` 也可以。

## 下一步

- [ ] 多轮对话（ChatMemory / 会话 ID）
- [ ] 工具调用（`@Tool` 注解，把 labs/04 用 Spring AI 重写）
- [ ] RAG：文档解析 → 切分 → 向量库 → 检索 → 带引用回答