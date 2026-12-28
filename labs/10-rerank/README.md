# 10 rerank：向量召回 + 重排对比评测

阶段二·收官（RAG 优化）第 ⑧ 步：理解“召回（recall）—精排（rerank）”分工，并用真实 Qdrant + 真实 rerank API 跑同一份 14 题评测集。

## 文件

```
10-rerank/
├── rerank_eval.py   # Qdrant 召回 + 调用 rerank API + 指标对比
└── README.md
```

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

# 先确保本机 Qdrant 服务端已启动
& $py labs\10-rerank\rerank_eval.py
```

依赖：`qdrant-client`、`requests`；复用 `labs/07-rag-eval/eval.py` 的 `.env` 和 `bge-m3` embedding 配置。Rerank 使用同一硅基流动 key 调用 `/rerank`，模型 `BAAI/bge-reranker-v2-m3`。

## 链路

```text
问题 -> bge-m3 -> query_points 取候选 TopN（本 demo 7 条全取）
                     ├── 直接按 Cosine 排序（无 rerank）
                     └── 候选文本交给 bge-reranker-v2-m3 重排（有 rerank）
```

- 向量召回（bi-encoder）：快，负责从大量文档里找候选；
- rerank（cross-encoder）：把 query 和候选文档放在一起看，精度更高，但慢、贵；
- 生产中通常召回 Top20–50，再 rerank 取 Top3–5 交给大模型。

## 实测结果（2026-12-28，14 题，Qdrant server + bge-m3）

| k | 无 rerank Hit / Recall / MRR | 有 rerank Hit / Recall / MRR |
|---:|---|---|
| 1 | 71.4% / 71.4% / 0.714 | 78.6% / 78.6% / 0.786 |
| 3 | 85.7% / 85.7% / 0.786 | 100.0% / 100.0% / 0.893 |
| 5 | 100.0% / 100.0% / 0.821 | 100.0% / 100.0% / 0.893 |

关键案例：

- Q12「@Tool 和 @ToolParam 注解有什么用？」原来 Top3 没命中 `spring-ai.md-5`；rerank 后 Top1 命中。
- Q07「RAG 里的检索步骤具体做什么？」原来期望切片 `rag.md-3` 没进 Top3；rerank 后排第 2。

耗时（单次平均，本机实测）：

- Qdrant `query_points`：约 15.95 ms；
- `bge-reranker-v2-m3`：约 628 ms（外部 API 往返）。

结论：rerank 在这个小评测集上把 Hit@3 从 85.7% 提到 100%，但查询延迟从约 16 ms 增加到约 628 ms 量级；生产要权衡召回质量、延迟和成本，并保证 rerank 的候选数量合理。

## 验收

已通过（2026-12-28）：能解释 bi-encoder 与 cross-encoder 的结构/快慢原因、`召回 TopN → rerank → TopK` 两阶段漏斗，以及 rerank 的收益、延迟和适用场景。注意 rerank 本身不能救回未被召回进候选池的文档，只能重排已有候选。

## 下一步

- 进入 9.3 查询优化（query rewrite / multi-query / HyDE）。