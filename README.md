# AI_LEARN_SELF

个人 AI 应用开发学习仓库。记录从 Java 后端转向 AI 应用开发的全部学习过程：笔记、手写练习、主项目。
本文件同时是**给协作者（其他 AI 助手）的交接文档**：先读完它，再读 `notes/` 最新记录，再动手。

---

## 一、学习者画像与目标

- 背景：**本科 + Java 后端开发**，人在**成都**。日常用 Java / Spring 体系。
- 目标：**2–3 个月内**（约 200–250 小时，每天 2–3 小时）具备 AI 应用开发岗位的求职能力。
- 目标岗位：**大模型应用开发 / AI 应用后端 / Agent 开发 / RAG 工程师**，主攻「**Java 技术栈 + AI 应用后端**」这一细分。
- 现状定位：不是「零基础转行新人」，而是「**有多年工程经验、补齐 AI 应用落地能力**」的候选人——按 3–5 年经验档投递。
- 学习方式：**多 AI 助手协作辅助学习**（在 README 里维护上下文，便于不同助手接手）。

## 二、市场认知（已调研，作为学习路线的依据）

### 1. AI 岗位分三层，招聘重心在应用层

| 层级 | 做什么 | 代表岗位 | 大致占比 |
|---|---|---|---|
| A. 技术底座（上游） | 训练模型、改进算法、推理优化、算力平台 | 算法工程师、大模型算法、AI Infra、MLOps | 约 21–33% |
| B. **应用开发（中游）** | 把模型接入业务：RAG、Agent、工具集成 | 大模型应用开发、Agent 开发、RAG 工程师、AI 应用后端 | **约 44–63%（最大）** |
| C. 使用与落地（下游） | 业务使用、方案交付 | AI 产品经理、解决方案、FDE、AI 训练师 | 约 15–23% |

结论：**入口在 B 层（应用开发），不在 A 层（算法）**。

### 2. 成都岗位的真实要求（来自本地招聘信息）

- **明确要 Java 栈的 AI 应用岗**（最匹配）：吉利科技（AI 工程师，Java 后端做 Agent/RAG 服务）、宇信科技（银行驻场，Java + LangChain4j/LangGraph + Dify）、艾策通讯（Java 方向 AI 应用研发，Spring AI/LangChain4j + SSE）、星阵地（Java 开发 IM&AI）等。
- **Python 路线的智能体岗**：华鲲振宇、华菁振兴、汇码科技、华泰智胜等，要求 Python + LangChain/LangGraph/LlamaIndex + RAG + Dify/Coze。
- **共同高频技能**（按出现频率）：
  1. Prompt 工程、上下文管理、Function Calling / 工具调用、多轮对话、流式输出（SSE）
  2. **RAG 全链路**：文档解析 → 切分 → Embedding → 向量库（Milvus / FAISS / Chroma / pgvector）→ 重排 → 带引用回答 → 评测
  3. Agent 框架：LangChain / LangGraph / LlamaIndex / AutoGen、Dify / Coze；Java 侧 Spring AI、LangChain4j
  4. 后端工程化：Spring Boot/Cloud、微服务、Redis、MQ、Docker/K8s、权限与可观测性
  5. 加分项：私有化部署（Ollama / vLLM）、LoRA/SFT 微调、量化、AI 编程工具（Cursor / Copilot / Claude Code）
- **学历与经验**：算法岗本科需求约 50.6%、硕士约 43%；**3–5 年经验岗位占 36%，1 年以内仅 0.4%** → 工作经验本身是资产。
- **成都薪资参考**：应届/实习 8–12K；1–3 年 10–18K；3–5 年 15–30K；5–10 年 20–40K；资深/专家 30–70K。高薪集中在硕博 + 算法训练背景，Java 应用方向本科岗普遍 15–25K。

### 3. 语言分工（已定，不要推翻）

- **主项目用 Java**：Spring AI 或 LangChain4j（二选一），这是简历差异化、也是成都 Java 栈岗位点名要的。
- **Python 只要求「能读、能改、能写脚本」**：跑评测、调 API、读社区源码。不要求用 Python 写生产后端。
- 原因：Python 生态（LangChain/LangGraph/评测工具）最全、跟进最快；Java 强在企业级业务集成；AI 应用瓶颈在模型延迟，不在语言性能。

### 4. 转型避坑（已达成共识）

- 不碰模型训练、微调、论文、算法岗方向（周期太长、学历门槛高）。
- 先手写原理（裸 API、手写 ReAct 循环、最小 RAG），再上框架。
- 不同时学多个框架；Dify 之类低代码平台最多花半天体验。
- 只看教程不动手无效，每学一节要有能跑的东西。

## 三、技术路线（四阶段，已定）

- **阶段一 · 裸 API 与原理（第 1–2 周）**：调通模型 API → 手写多轮对话 → 流式输出 → 工具调用 → 手写 ReAct 循环。
- **阶段二 · RAG 主项目（第 3–5 周）**：Spring Boot + Spring AI/LangChain4j；RAG 全链路；工具调用模块。
- **阶段三 · 生产化（第 6–8 周）**：上下文管理、权限、Token 成本、重试限流、链路追踪、评测集、Docker。
- **阶段四 · 求职（第 9–12 周）**：按 JD 改写简历、高频面试题、投递。

### 学习原则

1. 一切围绕岗位 JD 倒推：RAG、Agent / 工具调用、Prompt、上下文管理、流式输出、Spring AI / LangChain4j。
2. 先手写原理、再用框架：不跳过「裸 API + 手写循环」的练习。
3. 每学完一天提交一次：代码 + 笔记 + 踩坑记录。
4. 验收标准是「能用自己的话讲出来」，而不是「跑通了」。
5. 暂不碰：模型训练、微调、论文、算法岗方向。
6. **只要有修改就提交 git 并推送**：改完笔记、代码、配置，立刻提交，不攒着。

## 四、当前进度（截至 2026-12-28）

- [x] 仓库初始化：README、目录结构、`.gitignore`
- [x] 第 1 天：申请 DeepSeek API key，跑通第一次对话调用（`labs/01-hello-llm/chat.py`）
- [x] 第 2 天：手写多轮对话（`labs/02-multi-turn/chat.py`）
- [x] 第 3 天：流式输出 SSE（`labs/03-streaming/chat.py`）
- [x] 第 4 天：工具调用 function calling（`labs/04-tool-calling/chat.py`）
- [x] 第 5 天：脱离框架手写 ReAct 循环（`labs/05-react-agent/chat.py`）——**阶段一（裸 API 与原理）完成**
- [x] 阶段二启动：`projects/spring-ai-demo` 骨架跑通（Spring Boot 4.2.0 + Spring AI 2.1.0 + DeepSeek，`/chat` 非流式与 `/chat/stream` SSE 流式接口）
- [x] 多轮对话：`ChatMemory`（`MessageWindowChatMemory`，最多 20 条窗口）+ `MessageChatMemoryAdvisor`，按 `conversationId` 隔离、支持清空（`/chat/multi`、`/chat/multi/stream`、`DELETE /chat/multi/{conversationId}`）
- [x] 工具调用：`@Tool` / `@ToolParam` 注解 + `defaultTools(...)`，框架自动生成 schema 并执行「调工具→回填→再问模型」循环（`/chat/tool`、`/chat/tool/stream`，含 `getWeather`、`calculate` 两个工具）
- [x] RAG 最小闭环：`TokenTextSplitter` 切分 + `EmbeddingModel`（硅基流动 `BAAI/bge-m3`）+ 内存余弦检索 + 带引用回答（`/rag`，已实测：问题按语义命中对应知识库）
- [x] RAG 进阶：接入框架 `VectorStore` 标准接口（`SimpleVectorStore` 内存实现），`RagService` 只依赖 `VectorStore`，为换真实向量库铺路
- [x] RAG 接真实向量库：**Neon 云端 PostgreSQL + pgvector**（新加坡区免费档）。`spring-ai-starter-vector-store-pgvector` 自动配置 `PgVectorStore`，`RagService` 零改动；框架自动建表 `rag_documents`（`vector(1024)` + HNSW 索引）。已实测：写入 7 个切片、重启后数据仍在、相似度由 PG `<=>` 计算
- [x] 阶段二·深化：**向量库与检索（RAG-2）** 已完成（①–⑥ 全部完成）
  - [x] ① 手写向量检索：`labs/06-vector-search/embed_query.py` 已跑通并理解原理（余弦距离 `<=>` 越小越相似、相似度 = 1 − 距离、ORDER BY 默认 ASC；参考结果 Top3 相似度 0.7484 / 0.5768 / 0.4026）
  - [x] ② 索引原理与调参：`labs/06-vector-search/bench_index.py`（HNSW 建索引 / `EXPLAIN ANALYZE` / `ef_search` 与 recall@10 实测）；参数结论与调参权衡见笔记 3.2
  - [x] ③ 元数据过滤 + 混合检索：`/rag?source=...`（`SearchRequest.filterExpression`）+ `/rag/hybrid`（关键词召回 + 向量召回 + RRF 融合），已实测
  - [x] ④ 检索评测：`labs/07-rag-eval/`（14 条评测集、Hit/Recall/MRR、200/30 vs 100/20 切分对比）
  - [x] ⑤ Qdrant 对比与学习流程：`labs/08-qdrant/`（本地内存 + Windows 真实服务端 v1.20.4、同 14 题评测与 payload 过滤，结果与 pgvector 一致）；详细流程见 `notes/向量库与检索.md` 第六节 6.1–6.9
  - [x] ⑥ 收口（已完成，详见「八、阶段二·深化」）
- [x] 阶段二继续：RAG 优化（⑦–⑪ 已全部完成；实验在 `labs/09-doc-parsing/` ~ `labs/13-eval-upgrade/`）
- [ ] 收官项目：群聊 RAG 知识库与群友模拟器 `projects/group-chat-rag/`（微信/QQ 群聊、QQ 私聊 Markdown 导入 → 会话切分 → Qdrant → rerank → 带引用问答 / 群友模拟聊天 → 本地 Web GUI → 评测；**3 份样本已验证，P0 设计初稿 `notes/群聊RAG收官项目设计.md`，待确认后开始写代码**）

> **交接状态（2026-12-29）**：阶段二·深化 RAG-2 与收官 RAG 优化 9.1–9.5 均已收口并推送；收官项目方向定为**群聊 RAG 知识库与群友模拟器**（`projects/group-chat-rag/`，本地 Markdown 群聊/私聊数据，个人/群友消遣用），已验证微信群 + QQ 群 + QQ 私聊 3 份真实导出样本，P0 设计初稿见 `notes/群聊RAG收官项目设计.md`，下一步确认后开始 P1 目录骨架与解析器。换电脑继续前先 `git pull`，按 `docs/environment.md` 确认 Python / JDK / `.env`，并启动本机 Qdrant 服务端（`http://127.0.0.1:6333/healthz`）。

更细的每日进度见下方「学习路线与进度」勾选项。

## 五、目录结构

```
AI_LEARN_SELF/
├── README.md            # 本文件：画像、市场认知、路线、约定、进度
├── docs/
│   └── environment.md   # 本地环境部署手册（VS Code 扩展、Python、Git/SSH、.env、Neon 向量库）
├── skills/
│   └── ai-learn/SKILL.md  # 项目协作/复现 Skill：给后续 AI 助手一键了解现状、命令与踩坑
├── notes/               # 学习笔记（YYYY-MM-DD.md）；概念专题：embedding-向量化.md、rag-全流程.md、向量库与检索.md、群聊RAG收官项目设计.md
├── labs/                # 手写练习（脱离框架的小实验，Python 为主）
│   ├── 01-hello-llm/    # 第 1 天：调通模型 API
│   ├── 02-multi-turn/   # 第 2 天：手写多轮对话（维护 messages 历史）
│   ├── 03-streaming/    # 第 3 天：流式输出（SSE）
│   ├── 04-tool-calling/ # 第 4 天：工具调用（function calling）
│   ├── 05-react-agent/  # 第 5 天：手写 ReAct Agent 循环
│   ├── 06-vector-search/# 阶段二深化①：手写 pgvector 向量检索 SQL（embed_query.py + sql/）
│   ├── 07-rag-eval/     # 阶段二深化④：检索评测（评测集 + recall@k / MRR 脚本）
│   ├── 08-qdrant/       # 阶段二深化⑤：Qdrant 对比 + 6.1–6.7 分步教学脚本
│   ├── 09-doc-parsing/  # 阶段二收官⑦：多格式文档解析与切分对比
│   ├── 10-rerank/       # 阶段二收官⑧：Qdrant 召回 + bge-reranker 重排评测
│   ├── 11-query-optimize/ # 阶段二收官⑨：Query Rewrite / Multi-Query / HyDE 查询优化对比
│   ├── 12-context-answer/ # 阶段二收官⑩：上下文构造、带引用回答与无答案兜底
│   └── 13-eval-upgrade/ # 阶段二收官⑪：30 题评测集、LLM judge 答案指标与回归对比
└── projects/            # 主项目（Java + Spring AI）
    ├── spring-ai-demo/  # Spring Boot 4.2.0 + Spring AI 2.1.0 主项目（/chat、流式、/chat/multi 多轮、/chat/tool 工具调用、/rag RAG）
    └── group-chat-rag/  # 收官项目：群聊 RAG 与群友模拟器（待创建）
```

## 六、约定

### Git 约定

- 只有 `master` 一个分支，不建其他分支。
- 每次修改都提交并推送：

```powershell
git add -A
git commit -m "简短说明改了什么"
git push
```

- commit 信息写清楚「做了什么」，例如：`第1天：跑通模型 API 调用`、`笔记：补充 RAG 原理`。
- `.env`、`.vscode/` 已在 `.gitignore` 中忽略；**任何密钥、token 不得写进会被提交的文件**（API key 只放本地 `.env`）。
- 推送偶尔会碰到网络抖动（`kex_exchange_identification` / `Connection closed by remote host`），重试一次即可。

### 给协作者（AI 助手）的说明

- 先读本文件 + `skills/ai-learn/SKILL.md`（项目速查：结构/命令/配置/踩坑）+ `notes/` 最新笔记再动手；不要推翻「二、3」「二、4」「三」里已经拍板的决策。
- 换电脑/配环境先读 `docs/environment.md`（VS Code 安装与扩展清单、Python 路径、SSH 配置、`.env` 约定），里面有新电脑的复现命令。
- 以学习为目的：**优先解释原理、给骨架和注释、引导思考**，不要把整套答案直接写完；`labs/` 里的代码要保证学习者能讲清每一行。
- 学习者 **Python 基础薄弱**：Python 代码须带充分注释，并尽量对照 Java 语法解释（参照 `labs/01-hello-llm/chat.py` 的注释风格）。
- 主项目用 Java（Spring AI 或 LangChain4j 二选一），不要把主项目改成 Python。
- 每次改动后**立刻 git commit 并 push**，commit 信息写清楚做了什么。
- 笔记统一放 `notes/`，命名 `YYYY-MM-DD.md`，结构见 `notes/TEMPLATE.md`。
- 不主动建议：付费课程/付费工具、买 GPU、微调训练、论文方向。练习优先用便宜或免费的国产模型 API。
- 不要在回复、文件、commit 里回显 API key 明文。

## 七、本地运行环境（这台电脑的实际情况）

- Windows，PowerShell；VS Code 1.149.1（用户级安装；已装扩展：Python、Debugpy、Python Envs、Pylance、Markdown Preview Enhanced。完整清单与新电脑部署步骤见 `docs/environment.md`）。
- **Python**：`C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe`（3.13.17，已装 `requests`）；VS Code 解释器已在 `.vscode/settings.json` 指到它。
- **JDK 25 LTS**（本机安装于 `C:\Users\laiju\tools\jdk25\jdk-25.0.2`）；Maven 3.9.16（`C:\Users\laiju\tools\maven\apache-maven-3.9.16`，`~/.m2/settings.xml` 配了阿里云镜像）；IntelliJ IDEA 2023.2.1。
- 主项目 `projects/spring-ai-demo`：Spring Boot 4.2.0 + Spring AI 2.1.0，`mvn spring-boot:run` 启动，8080 端口，`/chat`（非流式）、`/chat/stream`（SSE）、`/chat/multi`（多轮对话，带 `conversationId`）、`/chat/multi/stream`、`DELETE /chat/multi/{conversationId}`（清空会话记忆）、`/chat/tool` 与 `/chat/tool/stream`（`@Tool` 工具调用：天气、计算器）、`/rag`（RAG 问答，返回 answer + sources）。
- **两套模型**：chat 走 DeepSeek（`.env` 的 `LLM_API_KEY`），embedding 走硅基流动免费 `BAAI/bge-m3`（`.env` 的 `EMBEDDING_API_KEY`，OpenAI 兼容，base-url `https://api.siliconflow.cn/v1`，1024 维）。DeepSeek 没有 embedding 接口。
- **向量库**：Neon 云端 PostgreSQL + pgvector（新加坡区免费档，免信用卡、5 分钟无请求自动休眠不计费）。连接信息在 `.env` 的 `PG_JDBC_URL` / `PG_USER` / `PG_PASSWORD`（JDBC 格式 `jdbc:postgresql://...?sslmode=require`，**不能**直接用 Neon 控制台的 `postgresql://` 串，且要删掉 `channel_binding=require`）。第一次 `/rag` 会触发懒加载：切分 3 篇知识库 → bge-m3 向量化 → 写入表 `rag_documents`；数据持久化在云端，重启服务不丢。本机不需要装 Docker / PostgreSQL / WSL。
- **Git 2.28**：远程 `origin` 为 `git@github.com:SchwarzerRammuse/AI_LEARN_SELF.git`（SSH）。
  - `~/.ssh/config` 已配置 `github.com` 走 `ssh.github.com:443` + 本机代理 `127.0.0.1:7897`（ProxyCommand 用 Git 自带 connect.exe）。
  - git 全局也配了 `http.https://github.com.proxy=http://127.0.0.1:7897`（HTTPS 方式备用）。
- **模型**：DeepSeek（OpenAI 兼容接口 `https://api.deepseek.com`，默认模型 `deepseek-chat`）；key 放在仓库根目录 `.env` 的 `LLM_API_KEY`（已被 gitignore，仓库里没有明文）。

## 八、学习路线与进度明细

### 阶段一：裸 API 与原理（第 1–2 周）

- [x] 申请模型 API key，跑通第一次调用
- [x] 手写多轮对话：自己维护 messages 历史、统计 token
- [x] 流式输出（SSE）
- [x] 工具调用（function calling）
- [x] 脱离框架手写 ReAct 循环

### 阶段二：RAG 主项目（第 3–5 周）

- [x] Spring Boot + Spring AI 项目骨架（`projects/spring-ai-demo`，含 `/chat`、`/chat/stream`）
- [x] 多轮对话记忆（`ChatMemory` + `MessageChatMemoryAdvisor`，按 `conversationId` 隔离）
- [x] RAG 最小闭环：文档切分 → embedding（bge-m3）→ 内存余弦检索 → 带引用回答（`/rag`）
- [x] 接入框架 `VectorStore` 标准接口（`SimpleVectorStore`）
- [x] 接入真实向量库：Neon PostgreSQL + pgvector（`PgVectorStore` 自动配置，持久化向量与检索）
- [x] 工具调用模块（`@Tool` 天气查询 / 计算器，`ToolController` 已实测；后续可扩展查数据库 / 调业务 API）

### 阶段二·深化：向量库与检索（RAG-2，当前重点，5–7 天）

> 目标：从「会用 VectorStore」到「能讲清、能调优、能评测、能换库」。专题笔记：`notes/向量库与检索.md`。

- [x] ① 手写一次向量检索（0.5–1 天）：不用 Spring AI，SQL 里 `1 - (embedding <=> ...::vector)` 算相似度取 TopK；对比关键词 `ILIKE`。**已跑通并答对三个思考题**（产物：`labs/06-vector-search/`）
- [x] ② 索引原理与调参（1 天）：HNSW（`m` / `ef_construction` / `ef_search`）、IVFFlat（`lists` / `probes` 概念）；`labs/06-vector-search/bench_index.py`（`rag_bench` 5000 条随机向量）；`EXPLAIN ANALYZE`；recall@10 与延迟权衡（**已实测**：无索引 ~38ms → HNSW `ef_search=40` 1.35ms / recall 70%，`ef_search=200` 3.36ms / recall 98%）
- [x] ③ 元数据过滤 + 混合检索（1–1.5 天）：`metadata` 过滤（`/rag?source=...`）、PG 中文全文检索限制、关键词召回、RRF 融合；**已落到 `spring-ai-demo` 的 `/rag/hybrid` 并实测**
- [x] ④ 检索评测（1–1.5 天）：14 条评测集（7 切片 × 每片 2 题），脚本算 Hit@k / Recall@k / MRR@k；对比 topK=3/5、切分参数 200/30 vs 100/20。产物：`labs/07-rag-eval/`
- [x] ⑤ 换专用向量库 Qdrant 对比（实验已完成；按下面 Qdrant 学习流程复盘）
  - 实验：`labs/08-qdrant/qdrant_demo.py` 支持内存模式与真实 Qdrant 服务端模式（本机 `C:\Users\laiju\tools\qdrant\qdrant.exe` v1.20.4，6333 端口，数据持久化到 `storage`）；同一批 7 切片 + 14 题评测指标与 pgvector 一致
  - 分步教学脚本：`labs/08-qdrant/01_env_check.py` ~ `07_persistence.py`（每个脚本聚焦 6.1–6.7 的一小节，公共逻辑在 `common.py`；复用外部 `bge-m3` embedding API + `chunks_200_30.json` 7 个真实切片，1024 维；独立 collection `rag_lesson_demo`，不动 `rag_documents`）
  - Qdrant 学习流程（详细说明见 `notes/向量库与检索.md` 6.1–6.9）：
    1. **定位与环境**：独立向量库服务 vs pgvector；HTTP 6333 / gRPC 6334；healthz；local 内存模式 vs server 服务端模式；storage 目录与启停
    2. **数据模型**：collection / point / vector / payload；point id 整数或 UUID；`Distance.COSINE` 分数越大越近
    3. **基本操作**：`create_collection`、`upsert(wait=True)`、`scroll` / `count` / `delete`；用 REST 查看 collection
    4. **向量检索**：`query_points`、limit、with_payload；同 14 题跑 Hit@k / Recall@k / MRR@k，对比 pgvector 并解释为何一致
    5. **Payload 过滤与索引**：`Filter` / `FieldCondition`；按 `source` 过滤；`create_payload_index(KEYWORD)` 及为什么生产要建
    6. **索引与调参**：HNSW `m` / `ef_construct` / `hnsw_ef`；`full_scan_threshold` 小数据全量扫描；`on_disk` / 量化概念
    7. **持久化、接入与选型**：重启后 `storage` 仍有 7 条；snapshots；Spring AI `QdrantVectorStore` 与主项目切换点；什么时候选 Qdrant
  - 验收：能答出 `notes/向量库与检索.md` 6.9 的 8 道自测题，再进入 ⑥ 收口
- [x] ⑥ 收口（已完成）：能用自己的话讲清 pgvector 定位与边界、HNSW 索引调参、payload 过滤与索引、混合检索、评测方法、何时换 Qdrant，以及主项目切换步骤与 `/rag/hybrid` 额外改造点

### 阶段二·收官：RAG 优化与综合项目（详细计划见 `notes/rag-优化与收官项目计划.md`）

- [x] ⑦ 多格式文档解析与切分优化（md / txt / html / pdf / docx → 统一切片 + metadata；含 PDF 页码页脚清洗、token 级切分对比、真实 Qdrant parent-child 检索）
- [x] ⑧ 重排 Rerank（召回 TopN → 精排 TopK，对比 Hit/Recall/MRR 与耗时；14 题实测 Hit@3 85.7% → 100%，Qdrant 约 16 ms、rerank API 约 628 ms）
- [x] ⑨ 查询优化（query rewrite / multi-query / HyDE，对比效果与成本；14 题实测 Rewrite Hit@3 85.7%→92.9%，HyDE 100%，Multi-Query 无提升但耗时增加）
- [x] ⑩ 生成质量、引用与上下文管理（引用追溯、无答案兜底、流式输出；`labs/12-context-answer/` 已验证阈值过滤/去重/token 预算/编号引用/两层拒答）
- [x] ⑪ 评测升级与回归（30 题固定评测集 + 检索指标 + LLM judge 答案指标；naive vs guarded 实测 citation_correct 0 → 92%，`labs/13-eval-upgrade/`）
- [ ] 收官项目：群聊 RAG 知识库与群友模拟器 `projects/group-chat-rag/`（P0 设计已完成初稿：解析 → 切片 → Qdrant → 检索问答 / 群友模拟 → 本地 Web GUI → 评测）

### 阶段三：生产化（第 6–8 周）

- [x] 多轮记忆（阶段二已做：InMemory + 20 条滑动窗口；持久化/Redis 留到生产化阶段）
- [ ] 权限、Token 成本控制、超时重试、限流
- [ ] 调用链日志追踪
- [ ] 评测集（30–50 条）与回归对比
- [ ] Docker 部署

### 阶段四：求职（第 9–12 周）

- [ ] 简历（按 JD 关键词改写）
- [ ] 高频面试题准备
- [ ] 投递