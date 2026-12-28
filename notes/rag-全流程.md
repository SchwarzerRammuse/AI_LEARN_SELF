# RAG 全流程、切分与 LLM 概念整理

> 配套：`notes/embedding-向量化.md`（向量化原理）、`projects/spring-ai-demo` 的 `RagService`。

## 一、LLM 是什么

- **LLM = Large Language Model，大语言模型**，就是口语里的"大模型"。
- 本质：一个会**预测下一个词**的神经网络，一个词一个词接下去，就成了完整回答。
- "大"指参数规模大（几十亿～几千亿参数）。
- 例子：DeepSeek（`deepseek-chat`）、GPT、通义千问、豆包、Kimi。
- 区分：LLM 通常特指"能对话、会生成文字"的模型；`bge-m3` 这种只输出向量的，一般叫 embedding 模型，不归进 LLM。

## 二、RAG 完整流程（两个阶段）

### 阶段一：建索引（离线 / 首次，只做一次）

```
load 资料库 → 每篇切成多个 chunk → 每个 chunk 向量化 → 存进向量库
```

### 阶段二：查询（每次提问都走）

```
问题向量化 → 与索引里的向量算相似度 → 取 top-k（如 3 条）
→ 把命中的原文拼进 prompt → 交给 chat 模型生成回答
```

**关键点**：资料库的"切分 + 向量化"只做一次；每次提问只向量化**问题**本身，不重新切分资料。

## 三、切分（TokenTextSplitter）原理

- **按 token 切，不按字符切**；默认用 OpenAI 的 `CL100K_BASE` tokenizer。
- 流程：把整篇编码成一串 token → 每次取 `chunkSize`（本项目 200）个 token → 下一块回退 `chunkOverlap`（本项目 30）个 token。
- 几个细节：
  - **句末标点对齐**：块还有后续时，找块内最后一个句末标点（`. ? ! 换行`）处切开，避免拦腰截断句子（块长度超过 350 字符时才做）。
  - **重叠**：相邻两块共享 30 token，保证边界处语义不断裂。
  - **过滤短片段**：格式化后长度 ≤ 5 字符的片段丢弃。
  - **整篇不超 200 token**：整体作为一块，不切。
  - **结尾防重复**：临近结尾时不再回退，避免最后一块重复已输出的文字。

## 四、分词器的两层概念

- **切分器（TokenTextSplitter）**：纯代码组件，切分策略（窗口/重叠/标点）自己定，**不调用模型、不联网**。
- **tokenizer（jtokkit 实现 `CL100K_BASE`）**：**借用**模型的分词规则，但也是本地算法，不联网、不调模型。
- 为什么借用模型规则：LLM 的计费、上下文窗口都按它自己的 token 算，用同一套规则切，才能让"每块 200 token"和模型实际消耗对得上。
- 小瑕疵（不影响使用）：切分用 OpenAI tokenizer，向量化用 bge-m3，规则不完全一致；但切分里的 token 数只是"大概窗口"，不必精确到个位。

## 五、为什么现在不用向量数据库

现在"向量库" = `RagService` 里的内存 `List<Chunk>`：

- 重启即失，每次启动都要重新加载、切分、向量化；
- 检索是暴力遍历，`O(n)`。

真正的向量数据库（Milvus / PGVector / Elasticsearch）补三件事：

1. 持久化（重启不用重建索引，不重复花钱向量化）；
2. 增删改（文档更新只处理变化片段）；
3. 快速检索（ANN 索引如 HNSW，百万级向量毫秒级找最近邻）。

内存版是"教学版"，让你看清向量检索的数学本质；数据库是"生产版"，本质只是把那层 List 换掉。

## 六、一句话记忆

- LLM = 会生成文字的大模型；embedding 模型 = 只出向量的模型。
- 建索引做一次，提问只向量化问题。
- 切分器是代码组件，tokenizer 借的是模型规则（本地算法，不调模型）。
- 内存 List 是向量库的教学版，向量数据库是生产版。

## 七、多格式解析与切分优化（2026-12-28 实验：`labs/09-doc-parsing/`）

- **统一解析结构**：`{source, type, title, blocks:[{heading, page, text}]}`；元数据只保留对过滤、引用追踪有用的字段（`source/type/page/heading/chunk_id`），`title/author` 可选。
- **格式坑**：HTML 要去掉 nav/script/footer 等噪声；DOCX 要识别标题样式并处理表格；PDF 按页提取并保留页码，页眉页脚/分页噪声需额外清洗（实验用 `clean_pdf_lines()` 按页码行清理，生产建议跨页重复行识别 + 可配置正则）；Markdown 保留标题层级，TXT 只能按空行分段。
- **固定 token 切分 vs 结构化切分**：用 CL100K tokenizer（tiktoken）实测，固定 80/15 token 窗口会把句子和中文 token 从中间切断，且丢失 heading；结构化切分按标题/段落分组、超长按句子边界合并并限制在 120 token 内，metadata 完整。
- **Parent-Child Chunk**：父块 = 章节/大段，子块 = 按句子边界合并且受 50 token 上限约束；只对子块做向量索引，写入 Qdrant 集合 `rag_parent_child_demo`，payload 带 `parent_id`；`query_points` 命中子块后通过 `parent_id` 回填父块交给大模型，兼顾检索精度与上下文完整性。父块生产一般放关系库/文档表。
- **生产实现**：骨架与实验一致（格式路由 → 解析 → 清洗 → 结构化切分 → metadata），但实际用成熟库（Java 侧常见 Apache Tika / PDFBox / POI / jsoup；扫描 PDF 需 OCR），并补异步、重试、幂等、文件限制等工程化处理。
- **验收结论（9.1 已通过）**：统一 `blocks + metadata` 是为了后续切分/向量化/过滤/引用共用一套处理链路并保留结构信息；固定 token 窗口会在任意 token 边界切断句子甚至中文字符（产生替换字符 U+FFFD ``），适合作为基线或严格控长场景，正式文档优先结构化切分；Parent-Child 只索引子块，payload 存 `child_id` / `parent_id` / `heading` / `text` / `source`，命中后按 `parent_id` 回填父块（父块正文放关系库/文档表，不存向量库）。

## 八、重排 Rerank（2026-12-28 实验：`labs/10-rerank/`）

- **召回 vs 精排**：bi-encoder 向量召回快，负责找候选；cross-encoder rerank 把问题和候选文档一起打分，精度更高但慢、贵。常见流程：召回 Top20–50 → rerank → Top3–5 给大模型。
- **实验链路**：7 个真实切片写入 Qdrant 集合 `rag_rerank_demo` → 14 题 `query_points` 召回 → 候选文本调用 `BAAI/bge-reranker-v2-m3` `/rerank` 重排。
- **实测**：无 rerank Hit@3 85.7% / MRR@3 0.786，有 rerank Hit@3 100% / MRR@3 0.893；Q12 `@Tool` 从 Top3 外变 Top1，Q07 检索步骤从 Top3 外变第 2。耗时：Qdrant 约 16 ms，rerank API 约 628 ms。
- **取舍**：rerank 能修向量召回难例，但增加外部调用延迟和成本；延迟敏感场景要控制候选数量，并做评测确认收益。
- **验收结论（9.2 已通过）**：bi-encoder 分开编码问题与文档，文档向量可预计算，查询只做一次向量编码 + ANN 检索，快但只有粗粒度向量相似度；cross-encoder 把问题与候选原文拼在一起逐 token 交互打分，不能预计算文档表示，每个候选都要推理，慢但更准。生产用「召回 TopN（20–50）→ rerank → TopK（3–5）」漏斗；rerank 只能重排召回池内的候选，救不回未召回的文档；是否值得加看精度收益是否覆盖额外延迟与成本。

## 九、查询优化（2026-12-28 实验：`labs/11-query-optimize/`）

- **Query Rewrite**：用 LLM 把口语化/省略的问题改写成完整检索查询；只多一次 LLM 调用，但可能改写跑偏或原样返回白花成本。实测 14 题 Hit@3 85.7% → 92.9%，MRR@3 0.786 → 0.857；Q12 改写后补出“Spring AI 中”，Top1 命中 `spring-ai.md-5`。单题平均约 510 ms → 814 ms（LLM 约 507 ms），14 题 1966 token。
- **Multi-Query + RRF**：LLM 生成 3 个同义查询，原问题 + 变体各自召回，再用 RRF(k=60) 融合；适合表达多样、召回漏召回的场景。实测该 7 切片小评测集指标无变化（Hit@3 85.7%），耗时约 301 ms → 2062 ms（LLM 约 888 ms，14 题 2454 token），说明多路融合不是稳赚，变体太相似时收益为 0。
- **HyDE**：先让 LLM 写一段假设的知识库答案，用假设答案向量检索；对短/口语问题可能更准，但假设答案可能编造，只能用于检索不能当答案。实测 Hit@3 85.7% → 100%，MRR@3 0.786 → 0.857；Q07 期望切片 `rag.md-3` 进入第 2。单题耗时约 364 ms → 2466 ms（LLM 约 2091 ms，14 题 3903 token），成本最高。
- **共同约束**：三种方法都增加 LLM/embedding 调用，必须在同一评测集上对比效果、延迟和 token；查询本身已精确时改写可能无收益甚至改坏专有符号。
