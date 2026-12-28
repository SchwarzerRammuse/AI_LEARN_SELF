# 11 query-optimize：查询优化（Query Rewrite / Multi-Query / HyDE）

阶段二·收官（RAG 优化）第 ⑨ 步：在检索之前先优化“用户问题”，看能否提高召回质量，并对比额外延迟与 token 成本。

## 文件

```
11-query-optimize/
├── common.py          # 公共模块：Qdrant 集合、bge-m3 embedding、DeepSeek chat、指标、RRF
├── query_rewrite.py   # 9.3-1：原问题 vs LLM 改写后的单查询
├── multi_query.py     # 9.3-2：原问题 vs 原问题 + 3 个变体（RRF 融合）
├── hyde.py            # 9.3-3：原问题 vs LLM 生成的假设答案向量
└── README.md
```

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$env:PYTHONIOENCODING = "utf-8"
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

# 先确保本机 Qdrant 服务端已启动（http://127.0.0.1:6333/healthz）
& $py labs\11-query-optimize\query_rewrite.py
& $py labs\11-query-optimize\multi_query.py
& $py labs\11-query-optimize\hyde.py
```

依赖：`qdrant-client`、`requests`；复用 `labs/07-rag-eval/eval.py` 的 `EMBEDDING_API_KEY` / `bge-m3`/Qdrant 逻辑，以及仓库根 `.env` 的 `LLM_API_KEY`（DeepSeek `deepseek-chat`）。实验使用独立 Qdrant 集合 `rag_query_opt_demo`（7 个真实切片 + bge-m3 向量，不动 `rag_documents` / `rag_rerank_demo`）。

## 三种方法

| 方法 | 做法 | 优点 | 代价 / 风险 |
|---|---|---|---|
| Query Rewrite | 让 LLM 把口语化/省略的问题改写成完整检索查询，再用改写后的查询召回 | 补全语义、统一表达；只多一次 LLM 调用 | 改写跑偏会引入原问题没有的限定；改写没变化时白花一次调用 |
| Multi-Query | 让 LLM 生成多个同义查询，各自召回，再用 RRF(k=60) 融合 | 覆盖不同措辞，提高召回覆盖面 | 1 次 LLM + N 次 embedding/检索；变体相似时几乎无增益，变体跑偏会带噪声 |
| HyDE | 先让 LLM 写一段“假设的知识库答案”，用假设答案的向量去检索 | 用答案风格去撞知识库，短问题/口语问题可能更准 | LLM 可能编造事实；假设答案只用于检索，绝不能当最终回答；延迟和 token 成本最高 |

## 实测结果（2026-12-28，14 题，Qdrant server + bge-m3 + DeepSeek）

评测集合：`labs/07-rag-eval/eval-set.json` 14 题；语料：`chunks_200_30.json` 7 个切片；每次召回取全部 7 条（语料很小，只对比排序差异）。

| 方法 | Hit@1 | Hit@3 | Hit@5 | MRR@1 / @3 / @5 |
|---|---:|---:|---:|---|
| 基线（原问题） | 71.4% | 85.7% | 100.0% | 0.714 / 0.786 / 0.821 |
| Query Rewrite | 78.6% | 92.9% | 100.0% | 0.786 / 0.857 / 0.875 |
| Multi-Query + RRF | 71.4% | 85.7% | 100.0% | 0.714 / 0.786 / 0.821 |
| HyDE | 71.4% | 100.0% | 100.0% | 0.714 / 0.857 / 0.857 |

单题平均耗时与 LLM token（同一次脚本运行内的基线 vs 方法对比；embedding 走外部 API，耗时有网络波动）：

| 方法 | 基线耗时 | 方法耗时 | 其中 LLM 耗时 | 14 题 LLM token |
|---|---:|---:|---:|---:|
| Query Rewrite | 约 510 ms | 约 814 ms | 约 507 ms | 1966 |
| Multi-Query | 约 301 ms | 约 2062 ms | 约 888 ms | 2454 |
| HyDE | 约 364 ms | 约 2466 ms | 约 2091 ms | 3903 |

观察：

- **Query Rewrite**：Q12「@Tool和@ToolParam注解有什么用？」被改写为「@Tool 和 @ToolParam 注解在 Spring AI 中有什么作用？」，Top1 从 `rag.md-4` 变成期望的 `spring-ai.md-5`；也有改写后没变化的问题（属于白花一次 LLM 调用）。改写让 Hit@3 85.7% → 92.9%。
- **Multi-Query**：变体之间太相似，且原问题一路保留，RRF 融合后 Top3 没有任何变化；耗时从约 301 ms 涨到约 2062 ms，这组小语料上收益为 0，说明“多路”不是稳赚。
- **HyDE**：Hit@3 85.7% → 100%，例如 Q07「RAG里的检索步骤具体做什么？」期望切片 `rag.md-3` 从 Top3 外进入第 2；但 Q01 生成的假设答案把岗位写成“四层”，和知识库原文（三层）不一致，说明假设答案可能编造，只能用来生成查询向量。HyDE 单题耗时约 2.5 s。

## 结论与适用场景

- 查询**短、口语化、省略多**，或用户词和文档用词差异大：可以试 Query Rewrite / HyDE；Query Rewrite 成本相对低，通常优先。
- 召回漏召回明显、问题表达多样：可以试 Multi-Query + RRF；但先确认变体足够多样、且评测集能体现收益。
- 查询本身已经精确（如包含 `@ToolParam` 这种专有符号）：改写可能没什么收益，甚至改坏原符号；需要评测验证，不能默认开启。
- 三种方法都会增加 LLM/embedding 调用，延迟和成本上升；上线前必须在同一评测集上做前后对比。

## 验收

已通过（2026-12-28）：能解释三种方法都在问题 embedding 前用 LLM 做改造；Query Rewrite 改写单查询、Multi-Query 多路召回后用 RRF 融合排名（不是挑单路最好）、HyDE 用假设答案向量检索（不能当最终回答）；三种方法都增加 LLM 调用，需评测后再决定是否开启。

## 下一步

- 进入 9.4 生成质量、引用与上下文管理。