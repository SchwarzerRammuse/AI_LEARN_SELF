# 07 rag-eval：RAG 检索评测

阶段二·深化（RAG-2）第 ④ 步（1–1.5 天），进行中。

## 目标

用数据而不是「感觉」判断检索效果，并对比调参前后的变化：

- 评测集：14 条 `问题 → 期望命中的切片 id`，当前 7 个切片 × 每片 2 题（助手拟稿，学习者核对后定稿）
- 指标：
  - **hit@k**：Top-K 里有没有命中至少一个期望切片（有 = 1，无 = 0）
  - **recall@k**：期望切片里命中了多少比例（多期望切片时比 hit 更严格）
  - **MRR@k（Mean Reciprocal Rank）**：第一个命中的期望切片排第几，排第 1 位记 1，第 2 位记 1/2，…，没命中记 0；所有问题取平均
- 对比实验：`topK = 3 vs 5`（已跑）；切分参数 `200/30 vs 100/20`（待做，写到临时表，不污染 `rag_documents`）

## 产物

- `eval-set.json`：14 条评测集（每片 2 题，待学习者核对）
- `eval.py`：调 bge-m3 向量化问题 → 查 Neon `rag_documents` → 计算 hit@k / recall@k / MRR@k（已实测）
- `README.md`：本文件，记录指标定义、实测结果与结论

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
python labs/07-rag-eval/eval.py --topk 3,5
# 如果 python 不是系统 3.13：
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/07-rag-eval/eval.py --topk 3,5
```

脚本直接查 `rag_documents`，用的是和 `RagService` 相同的 `BAAI/bge-m3` 1024 维 embedding；不是调 `/rag` 接口（避免 14 次 DeepSeek 调用，只测检索层）。

## 实测基线（2026-12-21，14 条评测集，当前 7 个切片 × 每片 2 题）

| k | Hit@k | Recall@k | MRR@k |
|---:|---:|---:|---:|
| 3 | 92.9% | 92.9% | 0.821 |
| 5 | 100.0% | 100.0% | 0.839 |

> 当前每条问题只标一个期望切片，所以这版 Recall@k 与 Hit@k 数值相同；如果以后有多期望切片题（或多个相关片都算命中），两者会拉开。

### 值得关注的样本

- **Q12「@Tool 和 @ToolParam 注解有什么用？」**：`spring-ai.md-5` 排在第 4 位，Top3 没命中，所以 Hit@3=0；Top5 命中但 RR=0.25。说明 `@Tool` 这种带符号的编程词汇在 embedding 检索里不占优势，也正好说明关键词/混合检索有价值。
- **Q03「招聘高频关键词」/ Q04「学习优先级」**：期望切片 `chengdu-ai-job.md-1` 排第 2，排第 1 的是 `chengdu-ai-job.md-0`（RR=0.5）。因为切分时 30 字 overlap 让两片都带了「招聘高频关键词 Spring…」「学习优先级/重点补…」等上下文，属于重叠导致的近邻命中。
- **Q07「RAG 里的检索步骤具体做什么？」**：期望 `rag.md-3` 排第 2，排第 1 的是 `rag.md-2`（RR=0.5）。因为 `rag.md-2` 包含标准流程第 1–5 步，第 5 步的检索描述跨在相邻两片。
- 其余 10 题 Top1 命中，RR=1。

## 下一步

1. 学习者核对 `eval-set.json` 的 14 条问题与 expected_ids（尤其 Q03、Q04、Q07、Q12 这类重叠/难例）。
2. 做切分参数对比：`200/30` vs `100/20`，写入临时表（如 `rag_eval_chunks`），跑同一评测集对比 recall@3 / MRR，跑完清理临时表。
3. 可选：把向量 vs 混合检索也纳入评测对比（当前 `eval.py` 只测纯向量）。