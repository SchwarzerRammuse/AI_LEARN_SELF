# RAG 优化与收官项目计划

> 前提：阶段二·深化「向量库与检索（RAG-2）」已完成（pgvector、HNSW、元数据过滤、混合检索 + RRF、评测、Qdrant、选型收口）。
> 目标：先补齐 RAG 应用层剩余关键能力，再用一个完整 Java + Spring AI 项目收官。
> 学习节奏：每节先讲原理 → 真实可运行 demo → 验收问答 → 更新 md 并 commit/push；不只看不练。
> 语言分工：`labs/` 用 Python 理解概念；收官项目用 Java + Spring AI 落地（延续主项目路线）。
> 贴近真实原则：即使教学 lab 也尽量使用真实外部 API、真实 tokenizer（CL100K）和真实向量库服务（Qdrant/pgvector）；简化只保留在样本规模上，不再用内存手算余弦、玩具向量代替真实链路。
> 当前进度（2026-12-28）：9.1–9.5 全部完成（多格式解析、rerank、查询优化、生成质量/引用/上下文管理、评测升级与回归）；下一步开始收官项目设计。

## 一、剩余知识模块

### 1. 多格式文档解析与切分优化（1–2 天）

- **要理解**
  - 不同格式如何统一成文本 + metadata：Markdown / TXT / HTML / PDF / DOCX；
  - 解析常见坑：PDF 页眉页脚、分页、表格、扫描件；HTML 导航/脚本噪声；DOCX 段落/表格；
  - 固定 token 切分 vs 按标题/段落/句子边界切分；parent-child chunk 的基本思路；
  - metadata 设计：`source`、`type`、`page`、`heading`，为后续过滤和引用服务。
- **动手**
  - `labs/09-doc-parsing/`：准备 md / txt / html / pdf / docx 小样本，解析成统一的 JSON 结构；
  - 对比固定 token 切分与结构化切分，观察切片边界和 metadata 保留情况。
- **验收**
  - 能说出不同格式解析的主要坑；
  - 能解释为什么结构化切分更适合 RAG；
  - 能输出统一 schema 的切片。

### 2. 重排 Rerank（1–2 天）

- **要理解**
  - 召回（recall）和精排（rerank）的分工：先快速找 TopN 候选，再精确排 TopK；
  - bi-encoder 向量召回 vs cross-encoder reranker 的区别；
  - rerank 的收益与代价：命中率通常提升，但增加延迟和调用成本。
- **动手**
  - `labs/10-rerank/`：用现有 14 题或扩充评测集，向量召回 Top20 → rerank → Top3/5；
  - 对比无 rerank / 有 rerank 的 Hit@k、Recall@k、MRR@k 与耗时。
- **验收**
  - 能解释召回与精排队列、rerank 输入输出、什么时候值得加。

### 3. 查询优化（1 天）

- **要理解**
  - query rewrite、multi-query、HyDE 的动机、流程和风险；
  - 查询扩展能提升召回，但会增加 LLM 调用、延迟和噪声；
  - 多路结果如何去重、融合（RRF）。
- **动手**
  - `labs/11-query-optimize/`：用同一批评测题对比原问题 vs 改写/多查询的检索指标与耗时。
- **验收**
  - 能说出三种方法的区别、适用场景和失败案例。

### 4. 生成质量、引用与上下文管理（1 天）

- **要理解**
  - 上下文拼接顺序、token 预算、截断策略；
  - 引用来源编号和可追溯输出；
  - 资料不足时拒答；流式输出；常见幻觉与越权风险。
- **动手**
  - 在 `spring-ai-demo` 或 lab 中验证 context builder、引用格式、无命中兜底；
  - 构造三类问题：有答案 / 无答案 / 跨切片综合。
- **验收**
  - 能设计合理的 prompt、上下文裁剪规则和引用格式。

### 5. 评测升级与回归（1 天）

- **要理解**
  - 检索指标：Hit@k / Recall@k / MRR@k；
  - 答案指标：相关性、忠实度（faithfulness）、引用正确率；
  - 人工 rubric 与 LLM judge 的优缺点；无答案题和难例的覆盖；
  - 固定评测集 + 版本化对比，避免“换一批题后指标失真”。
- **动手**
  - 扩充 `eval-set.json` 到 30–50 条；
  - 固定脚本跑回归，输出改动前后对比报告。
- **验收**
  - 能解释指标局限，能拿出一次改动前后的数字对比。

## 二、收官项目：技术文档 RAG 知识库助手

> **状态（2026-12-28）**：9.1–9.5 已全部完成，收官项目尚未开始写代码，当前停在 **P0 设计**之前。
> **待确认**：项目位置二选一——建议新建 `projects/rag-knowledge-assistant/`（干净独立、适合作为简历作品）；备选并入 `projects/spring-ai-demo/`（复用已有接口，但需把 pgvector 切 Qdrant 并改造 `/rag/hybrid`）。确认后再开工。

### 定位与技术栈

- **暂定名**：`rag-knowledge-assistant`（新项目，放在 `projects/rag-knowledge-assistant/`，或确认后决定是否并入 `spring-ai-demo`）
- **技术栈**：Java 25 + Spring Boot 4.x + Spring AI 2.x + Qdrant + `BAAI/bge-m3`（硅基流动）+ rerank API + Docker Compose
- **目标**：做一个能演示、能评测、能讲清取舍的完整 RAG 应用，而不是一次性 demo。

### MVP 功能范围

1. 文档导入：支持 Markdown / TXT / HTML / PDF / DOCX；
2. 处理链路：解析 → 结构化切分 → embedding → 写入 Qdrant，payload 带 `source` / `type` / `page` / `heading`；
3. 检索：向量召回 TopN + payload filter（按来源/类型）+ rerank TopK；
4. 问答：带引用回答、资料不足兜底、SSE 流式输出；
5. 评测：30–50 题评测集，Hit/Recall/MRR + rerank 前后对比 + 答案抽检；
6. 工程化：配置化、异常/重试/超时、日志、Docker Compose、README、架构图、API 示例。

### 可选进阶（时间允许再做）

- 混合检索：稀疏向量/关键词 + RRF（Qdrant 或应用层）；
- 多轮对话 query 改写；
- 文档增量更新、删除、重建索引；
- 简单 Web UI；
- Qdrant snapshot 备份演示。

### 实施阶段

- **P0 设计（0.5–1 天）**：需求、架构图、接口、数据模型、目录骨架、README；确定测试文档集（3–5 篇不同格式）。
- **P1 入库（1–2 天）**：解析器、切分器、embedding、Qdrant collection/upsert、文档列表/删除接口。
  - 验收：上传 3 种不同格式后能查到对应切片。
- **P2 检索与问答（1–2 天）**：payload filter + 向量召回 + rerank + prompt/引用 + SSE。
  - 验收：curl 或页面能回答问题并给出正确来源。
- **P3 评测与优化（1–2 天）**：30–50 题评测、脚本/报告、对比 rerank/切分/过滤策略。
  - 验收：有一组可复现的指标数字和对比结论。
- **P4 生产化与交付（1–2 天）**：Docker Compose、健康检查、日志、超时重试、README、架构图、演示脚本。
  - 验收：一条命令启动，按 demo 清单跑通完整链路。
  - 注意：当前电脑未安装 Docker（见 `docs/environment.md`）；P4 前需确认是否安装 Docker Desktop（属于系统级软件，先征得同意），或先提供 Dockerfile / compose 文件 + 本地 PowerShell 启动脚本作为无 Docker 时的演示退路。

### 最终交付物

- 可运行项目 + Docker Compose；
- README：架构、启动、接口、配置、设计取舍、已知限制；
- 评测报告：数据、指标、改动前后对比；
- 演示脚本 / curl 示例 / 截图；
- 能讲清 3 分钟项目介绍和常见追问（为什么选 Qdrant、为什么加 rerank、怎么评测、怎么防幻觉、怎么扩展）。

### 约定

- 每节/每阶段改完同步更新 md 并 commit/push；
- `.env` / API key 不提交、不回显；
- 用 AI 辅助写代码，但关键链路、参数和评测数字必须自己验证并讲得清。