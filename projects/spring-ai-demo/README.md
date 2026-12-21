# spring-ai-demo（主项目 · 阶段二起步）

Spring AI 入门骨架：把 `labs/` 里手写的「调 API / 流式输出」用 Java + Spring AI 重写一遍。

- Spring Boot **4.2.0**
- Spring AI **2.1.0**（`spring-ai-starter-model-openai`，DeepSeek 走 OpenAI 兼容协议）
- JDK 25 LTS，Maven 3.9（阿里云镜像）

## 目录

```
spring-ai-demo/
├── pom.xml
└── src/main/
    ├── java/com/ailearn/aidemo/
    │   ├── SpringAiDemoApplication.java          # 启动类
    │   ├── config/ChatMemoryConfig.java          # 记忆组件 Bean（Builder 默认内存仓库 + 20 条窗口）
    │   ├── config/RagConfig.java                 # RAG 切分器 Bean（TokenTextSplitter，参数读 app.rag.*）
    │   ├── controller/ChatController.java        # /chat 与 /chat/stream
    │   ├── controller/ConversationController.java # /chat/multi 多轮对话（ChatMemory）
    │   ├── controller/ToolController.java        # /chat/tool 工具调用（@Tool，框架自动执行循环）
    │   ├── controller/RagController.java         # /rag RAG 问答（检索增强）
    │   ├── service/RagService.java               # RAG 核心：切分→VectorStore 检索→带引用回答
    │   ├── dto/RagAnswer.java                    # /rag 返回结构（answer + sources）
    │   ├── dto/HybridRagAnswer.java              # /rag/hybrid 返回结构（answer + hits）
    │   ├── dto/HybridHit.java                    # 混合检索命中明细（vectorRank/keywordRank/rrfScore）
    │   └── tools/
    │       ├── WeatherTools.java                 # @Tool getWeather（演示假数据）
    │       └── CalculatorTools.java              # @Tool calculate（自带四则运算解析器）
    └── resources/
        ├── application.yml                       # 模型配置（LLM_API_KEY + EMBEDDING_API_KEY）
        └── knowledge/*.md                        # RAG 知识库（rag/spring-ai/成都岗位）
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
| 手写 JSON Schema + 解析 `tool_calls` + `role=tool` 回填 + 循环 | `@Tool` / `@ToolParam` 注解 + `.tools(...)` / `.defaultTools(...)`，工具执行循环由框架 `ToolCallingManager` 自动完成 |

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

# 工具调用（模型自己决定调 getWeather / calculate）
curl.exe "http://localhost:8080/chat/tool?message=成都天气如何？顺便算一下 12*(7+3)"
curl.exe -N "http://localhost:8080/chat/tool/stream?message=自贡天气怎么样"

# RAG：基于本地知识库回答，并返回命中来源
curl.exe "http://localhost:8080/rag?question=RAG和微调有什么区别"
curl.exe "http://localhost:8080/rag?question=Java后端转AI应用开发，成都这边优先补什么"

# RAG + 元数据过滤：只在指定来源文件里检索
curl.exe "http://localhost:8080/rag?question=Java后端转AI应用开发，成都这边优先补什么&source=chengdu-ai-job.md"

# 混合检索：向量召回 + 关键词召回 + RRF 融合，返回 rank 明细
curl.exe "http://localhost:8080/rag/hybrid?question=RAG和微调有什么区别"
curl.exe "http://localhost:8080/rag/hybrid?question=Java后端转AI应用开发，成都这边优先补什么&source=chengdu-ai-job.md"
```

## 多轮对话要点（ChatMemory）

- `ChatMemory` 接口：按 `conversationId` 存取消息（`add` / `get` / `clear`），本质就是把 `labs/02` 手写的 `messages` 历史列表交给框架托管。
- `MessageWindowChatMemory`：滑动窗口实现，`maxMessages(20)` 表示每个会话最多留 20 条，超了丢最旧的，防止上下文无限膨胀。
- 默认仓库是内存实现（`InMemoryChatMemoryRepository`，Spring AI 2.1.0 起被标记 `@Deprecated(forRemoval = true)`，所以代码里不直接 new 它，交给 Builder 默认值），**重启服务记忆就清空**；后续生产化可换 Redis / 数据库实现 `ChatMemoryRepository` 并显式 `.chatMemoryRepository(...)`。
- `MessageChatMemoryAdvisor`：挂在 `ChatClient` 上的拦截器。请求前从 ChatMemory 读历史拼进本次 messages，响应后把用户消息和模型回复写回 ChatMemory——业务代码不用自己拼历史。
- 会话隔离靠 `.advisors(a -> a.param(ChatMemory.CONVERSATION_ID, conversationId))`，参数名常量值是 `chat_memory_conversation_id`。

## 工具调用要点（@Tool）

- `@Tool(description = "...")` 加在 Spring Bean 的 public 方法上；`@ToolParam(description = "...")` 加在参数上。description 是给模型看的，决定模型选不选、怎么填参数。
- 注册方式：`ChatClient.Builder.defaultTools(bean...)`（全局默认）或请求级 `.tools(bean...)`；框架扫描方法自动生成 JSON Schema，模型返回 `tool_calls` 后通过反射执行方法，再把结果以 tool 消息回填继续对话。
- 整个「模型要调工具 → 执行 → 回填 → 再问模型」循环由框架自动完成，业务只写一次 `.call()` / `.stream()`，不用像 labs/04 那样手写 `while` 和 `tool_call_id` 拼接。
- 工具方法里打了 `[tool]` 日志，跑完看控制台能确认模型真实调用了哪个工具、传了什么参数。
- 工具失败时建议 catch 后返回错误文本，让模型决定怎么答复用户，而不是把异常抛出去中断流程。
- 安全：工具参数是模型生成的外部输入，不要直接丢给 SpEL / 脚本引擎执行（`CalculatorTools` 用手写四则解析器替代）。

## RAG 要点（检索增强生成）

- **六个环节**：加载文档 → 切分（`TokenTextSplitter`，默认 200 token / 30 overlap，参数在 `application.yml` 的 `app.rag.chunk-size` / `app.rag.chunk-overlap`，由 `RagConfig` 注册成 Bean 注入 `RagService`）→ 向量化（`EmbeddingModel`，由 VectorStore 内部自动做）→ 存向量库（`PgVectorStore`，Neon 云端 PostgreSQL + pgvector）→ 检索（`VectorStore.similaritySearch` 取 top-3）→ 带引用回答（`ChatClient`）。
- **VectorStore 是标准接口**：`RagService` 只依赖 `VectorStore`，不关心底层是内存还是远端的 PostgreSQL。从 `SimpleVectorStore` 换成 `PgVectorStore` 时，`RagService` 一行没改——只是把 pom 里的依赖换成 `spring-ai-starter-vector-store-pgvector`、在 `application.yml` 配好数据源和 `spring.ai.vectorstore.pgvector.*`，`PgVectorStore` 由 starter 自动配置（原来的 `VectorStoreConfig` 手工 Bean 已删除）。
- **pgvector 关键配置**：`dimensions: 1024`（必须和 `bge-m3` 输出维度一致，默认的 1536 是 OpenAI 的）、`index-type: HNSW`、`distance-type: COSINE_DISTANCE`、`id-type: TEXT`（沿用切片稳定 id，重启重新写入时按 id 覆盖，不堆重复行）、`initialize-schema: true`（框架自动建表 `rag_documents`、建索引、开启 `vector` 扩展）。
- **chat 和 embedding 是两套模型**：DeepSeek 只提供 chat，没有 embedding 接口；本项目的向量模型走硅基流动免费 `BAAI/bge-m3`（OpenAI 兼容）。两套 key/base-url 在 `application.yml` 里分开配，互不影响。
- **为什么用向量而不是关键词**：关键词只能匹配字面相同，向量能把"语义相近"变成"向量距离近"。最终业务代码里看到的是 `VectorStore.similaritySearch`；底层现在由 PostgreSQL 的 pgvector 用 `<=>`（余弦距离）做计算——数学没变，只是从手写 `cosine()` → `SimpleVectorStore` 封装 → 数据库执行。
- **懒加载索引**：第一次调 `/rag` 才加载并向量化 `classpath:knowledge/*.md`；因为向量已持久化在 Neon 库里，重启服务后数据还在（重复启动会用相同 id 覆盖写入）。
- **运行前配置**：仓库根 `.env` 需有 `EMBEDDING_API_KEY`（硅基流动）以及向量库三项 `PG_JDBC_URL`（`jdbc:postgresql://...` 格式，去掉 Neon 串里的 `channel_binding=require`）、`PG_USER`、`PG_PASSWORD`。当前本机已配置并实测；换机器部署时需重新填。

## 下一步

- [x] 多轮对话（ChatMemory / 会话 ID）——`ConversationController` + `ChatMemoryConfig`，已实测：同会话记得名字、换会话不知道、清空后忘掉
- [x] 工具调用（`@Tool` 注解，把 labs/04 用 Spring AI 重写）——`ToolController` + `WeatherTools` + `CalculatorTools`，已实测：天气与计算两个工具均被调用，流式接口正常
- [x] RAG 最小闭环（内存余弦检索）——`RagService` + `RagController` + 3 篇知识库，已实测：语义命中对应知识库并带来源
- [x] RAG 进阶：换框架 `VectorStore` 标准接口（`SimpleVectorStore` 内存实现），业务代码只依赖 `VectorStore`
- [x] RAG 进阶：接真实向量数据库——Neon 云端 PostgreSQL + pgvector，`PgVectorStore` 自动配置，已实测：建表/建索引/写入 7 个切片，重启后数据仍在

## 阶段二·深化（向量库与检索 RAG-2，规划）

> 路线见仓库根 `README.md` 八；专题笔记 `notes/向量库与检索.md`。

- [x] ① 手写一次向量检索（独立实验，见 `labs/06-vector-search/`）：`1 - (embedding <=> ...::vector)` 算相似度，验证结果与 `/rag` 一致
- [x] ② 索引与调参（独立实验：`rag_bench` 基准表 + `EXPLAIN ANALYZE` + HNSW 参数，见 `labs/06-vector-search/bench_index.py`）
- [x] ③ **本项目改造**：`/rag` 支持按 `metadata.source` 过滤（`SearchRequest.filterExpression` + `FilterExpressionBuilder`）；新增 `/rag/hybrid`（PG 关键词召回 + 向量召回 + RRF 融合），已实测
- [x] ④ 检索评测（独立实验 `labs/07-rag-eval/`：14 条评测集、Hit@k / Recall@k / MRR@k、切分对比）
- [x] ⑤ Qdrant 对比（独立实验 `labs/08-qdrant/`：内存模式 + 本机 Qdrant Windows 服务端、同 14 题评测与 payload 过滤；学习流程见 `notes/向量库与检索.md` 6.1–6.9；主项目未切换依赖）