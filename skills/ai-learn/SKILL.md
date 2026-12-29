---
name: ai-learn
description: AI_LEARN_SELF 学习仓库的协作与复现速查：项目结构、当前进度、新电脑部署/启动命令、.env 变量、Spring AI 关键配置与踩坑。换电脑部署、继续阶段二/三开发、排查 /chat 或 /rag 问题时使用；动手前先读本文件。
---

# AI_LEARN_SELF 项目 Skill（学习 + 协作速查）

## 1. 这是什么
个人从 Java 后端转 AI 应用开发的学习仓库（成都，目标 2–3 个月求职：大模型应用 / Agent / RAG 工程师，主攻 Java 技术栈）。
- 主线：**先 Python 手写原理（阶段一，已完结）→ 再 Java + Spring AI 主项目（阶段二，进行中）**。
- 详细背景/市场调研/路线图见仓库根 `README.md`；概念笔记在 `notes/`（重点：`embedding-向量化.md`、`rag-全流程.md`、`向量库与检索.md`）。
- 学习者 Python 基础薄弱、Java 扎实：Python 代码要注释充分并对照 Java；讲解优先给原理 + 骨架 + 引导，不要直接甩整套答案。
- **不要推翻已拍板决策**：主项目用 Java（先 Spring AI，LangChain4j 只了解）；Python 仅能读能改；不碰训练/微调/算法岗；不同时学多个框架。

## 2. 仓库结构与现状
```
README.md                 # 画像 / 市场认知 / 四阶段路线 / 约定 / 进度（总纲）
docs/environment.md       # 环境部署手册（新电脑从零部署 checklist、.env、Neon）
skills/ai-learn/SKILL.md  # 本文件
notes/                    # YYYY-MM-DD.md 日志 + 概念专题（向量库与检索.md 为阶段二深化 RAG-2 专题）
labs/01-hello-llm ~ 05-react-agent  # Python 手写：裸 API / 多轮 / SSE / function calling / ReAct（全部完成）
labs/06-vector-search/    # 阶段二深化①：手写 pgvector 检索（embed_query.py 调 bge-m3 + psycopg 直查 Neon；sql/ 对照）
labs/07-rag-eval/         # 阶段二深化④：检索评测（14 条评测集、eval.py、eval_chunking.py、SplitChunks.java）
labs/08-qdrant/           # 阶段二深化⑤：Qdrant 对比与学习（qdrant_demo.py 正式实验；01_env_check.py ~ 07_persistence.py 分步教学，公共 common.py；流程见 notes 6.1–6.9）
labs/09-doc-parsing/      # 收官⑦：五格式解析、CL100K 切分对比、真实 Qdrant parent-child（集合 rag_parent_child_demo）
labs/10-rerank/           # 收官⑧：bge-m3 召回 + bge-reranker-v2-m3 重排（集合 rag_rerank_demo，14 题对比）
labs/11-query-optimize/   # 收官⑨：Query Rewrite / Multi-Query+RRF / HyDE（集合 rag_query_opt_demo，common.py 公共模块）
labs/12-context-answer/   # 收官⑩：去重/阈值/token 预算上下文构造、编号引用、两层无答案兜底
labs/13-eval-upgrade/     # 收官⑪：30 题评测集、LLM judge、naive vs guarded 回归报告（report-v2.json）
projects/spring-ai-demo/  # Java 主项目：Spring Boot 4.2.0 + Spring AI 2.1.0 + DeepSeek(OpenAI 兼容)
  ├── controller/  ChatController, ConversationController, ToolController, RagController
  ├── config/      ChatMemoryConfig
  ├── service/     RagService（只依赖 VectorStore 接口）
  ├── tools/       WeatherTools(@Tool 假天气), CalculatorTools(@Tool 手写四则解析)
  ├── dto/         RagAnswer(answer, sources)
  └── resources/   application.yml, knowledge/{rag,spring-ai,chengdu-ai-job}.md
```
**已实现接口**（默认 8080）：
- `/chat?message=`、`/chat/stream?message=`（SSE）
- `/chat/multi?conversationId=&message=`、`/chat/multi/stream`、`DELETE /chat/multi/{conversationId}`（ChatMemory，20 条窗口，内存仓库，重启即清）
- `/chat/tool?message=`、`/chat/tool/stream`（@Tool，框架自动执行工具循环）
- `/rag?question=&source=`（切分 → bge-m3 向量化 → **PgVectorStore** 检索 top-3，可选 `metadata.source` 过滤 → 带【来源】回答）
- `/rag/hybrid?question=&source=`（向量召回 + 关键词召回 + RRF 融合，返回 `hits` 明细）

**当前进度**：阶段一完成；阶段二完成 骨架/多轮/@Tool/RAG 最小闭环/VectorStore 抽象/**Neon pgvector 真实向量库**。**阶段二·深化「向量库与检索（RAG-2）」已完成**（路线见 README 八）：① 手写向量检索、② HNSW 索引与调参、③ 元数据过滤 + 混合检索、④ 检索评测 `labs/07-rag-eval/`、⑤ Qdrant 对比 `labs/08-qdrant/`（内存 + 真实 Windows 服务端；学习流程见 `notes/向量库与检索.md` 6.1–6.9）、⑥ 收口（面试口径见 notes 第七节）均已完成。**收官 RAG 优化 9.1–9.5 也已完成**（`labs/09-doc-parsing/` ~ `labs/13-eval-upgrade/`，详见 `notes/rag-优化与收官项目计划.md` 与 `notes/rag-全流程.md` 第七至十一节）。**下一步：收官项目 P1（群聊 RAG 知识库与群友模拟器，项目 `projects/group-chat-rag/`）**：已验证 3 份真实导出 Markdown（微信+QQ 群聊+QQ 私聊，统一 YAML frontmatter + 严格日期行 `## YYYY-MM-DD` + `**HH:MM · 发送人**` + `> **引用 昵称（HH:MM）**` + 斜体系统事件 + 占位符；QQ 本人显示为真实昵称、可用私聊推断），P0 设计初稿见 `notes/群聊RAG收官项目设计.md`；下一步建目录骨架、合成测试固件与解析器/切分器单测。

## 3. 技术要点（速记）
- 模型两套：chat = DeepSeek `https://api.deepseek.com` / `deepseek-chat`；embedding = 硅基流动 `https://api.siliconflow.cn/v1` / `BAAI/bge-m3`（**1024 维**，免费）。DeepSeek 无 embedding 接口。
- 向量库：**Neon 云端 PostgreSQL + pgvector**（AWS 新加坡，免费档，5 分钟空闲休眠不计费）。由 `spring-ai-starter-vector-store-pgvector` 自动配置 `PgVectorStore`，**没有**手写的 VectorStoreConfig Bean。
- 向量表 `rag_documents`：`initialize-schema: true` 自动 `CREATE EXTENSION vector` + 建表 + HNSW 索引；`RagService` 懒加载 3 篇 md → 7 个切片，id 为 `文件名-序号`（TEXT 类型，重复启动覆盖不重复）；检索由 PG 的 `<=>`（余弦距离）完成。
- 对应关系：手写 messages ↔ ChatMemory；手写 tool_calls 循环 ↔ @Tool；手写 cosine ↔ VectorStore.similaritySearch；内存 SimpleVectorStore ↔ PgVectorStore（业务代码零改动）。

## 4. 环境与启动（详见 docs/environment.md）
- Windows + PowerShell；JDK 25 LTS（`C:\Users\laiju\tools\jdk25\jdk-25.0.2`）；Maven 3.9.16（`C:\Users\laiju\tools\maven\apache-maven-3.9.16`，阿里云镜像）；Python 3.13（`labs` 用，已装 requests、`psycopg[binary]`、qdrant-client；文档解析实验用 `python-docx`、`pypdf`、`beautifulsoup4`、`reportlab`、`tiktoken`）。
- 启动：`cd projects/spring-ai-demo` → `$env:JAVA_HOME="C:\Users\laiju\tools\jdk25\jdk-25.0.2"` → `mvn spring-boot:run`（默认 8080；临时换端口 `-Dspring-boot.run.arguments=--server.port=8081`）。
- 验证：`curl.exe "http://localhost:8080/rag?question=RAG和微调有什么区别"`（返回 answer + sources）；`python labs/01-hello-llm/chat.py "你好"`。
- 仓库根 `.env`（**gitignored，绝不提交/不回显明文**）：`LLM_API_KEY`、`EMBEDDING_API_KEY`、`PG_JDBC_URL`、`PG_USER`、`PG_PASSWORD`。
  - `PG_JDBC_URL` 必须是 `jdbc:postgresql://host:5432/neondb?sslmode=require`，**不能**直接用 Neon 的 `postgresql://` 串，要删 `channel_binding=require`（pgjdbc 不认）。
- 本机不需要 Docker / PostgreSQL / WSL（曾尝试装 WSL 失败：`wsl --install` 403，已放弃走云端库）。
- Qdrant 服务端（Qdrant 对比与学习用）：`C:\Users\laiju\tools\qdrant\qdrant.exe`（v1.20.4，无 Docker 直接用 Windows 二进制）；要从 `C:\Users\laiju\tools\qdrant` 目录启动，数据落同目录 `storage`；HTTP 6333 / gRPC 6334，健康检查 `http://127.0.0.1:6333/healthz`；停止用 `Get-Process qdrant | Stop-Process`。`qdrant_demo.py --mode server` 走正式 14 题对比；`01_env_check.py` ~ `07_persistence.py` 是分步教学脚本（每节一个脚本，公共 `common.py`），复用 `eval.py` 的外部 `bge-m3` embedding API 和 7 个真实切片（固定 server 模式）。
- 网络：git 走 SSH `git@github.com:SchwarzerRammuse/AI_LEARN_SELF.git`（`~/.ssh/config` 走 ssh.github.com:443 + 代理 127.0.0.1:7897）；推送报 `kex_exchange_identification` 重试即可。

## 5. 约定（必须遵守）
1. 只有 `master` 分支；**每次改动立刻 `git add -A && git commit -m "简短说明" && git push`**。
2. 不在任何会被提交的文件里写 key / 密码 / 连接串明文；`.env`、`.vscode/`、`.idea/`、`target/` 都在 `.gitignore`。
3. IDEA 只给 `projects` 这一个项目指定 Maven 3.9.16，**不动全局配置**；IDEA 2023.2 对 Java 25/Boot 4 的支持有限，以 `mvn compile` 为准。
4. 笔记放 `notes/YYYY-MM-DD.md`（模板 `notes/TEMPLATE.md`）；概念沉淀同步更新笔记。
5. 改完代码要实测：`mvn -q compile` + 起临时服务（8081）curl 验证 + 停止服务，再提交。

## 6. 踩坑清单
- `.env` 之前只写 `../../.env` → IDEA 以 `projects` 启动读不到 key 报 401；现 import 兼容 `.env` / `../.env` / `../../.env`。
- Spring AI 2.1.0 `InMemoryChatMemoryRepository` 已 `@Deprecated(forRemoval=true)` → 用 `MessageWindowChatMemory.Builder` 默认仓库。
- 切分器 Bean：`RagConfig.tokenTextSplitter()` 从 `application.yml` 的 `app.rag.chunk-size`（默认 200）/ `app.rag.chunk-overlap`（默认 30）读取参数；`TokenTextSplitter.builder().withChunkSize(...).withChunkOverlap(...)`；`Document(id, text, metadata)`；切片 metadata 带 `source` 文件名。
- pgvector 维度必须 `1024`（默认 1536 是 OpenAI 的，不改建表失败）；`id-type: TEXT` 才能用稳定 id 覆盖。
- `CalculatorTools` 不用 SpEL 执行模型输入，手写四则解析器（安全）。
- 2026-12-16 实测调用链：启动 → 首次 `/rag` 懒加载 7 片 → 相似度 0.75/0.59/0.46，回答带来源。