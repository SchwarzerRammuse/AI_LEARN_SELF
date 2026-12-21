# 07 rag-eval：RAG 检索评测

阶段二·深化（RAG-2）第 ④ 步（1–1.5 天），进行中。

## 目标

用数据而不是「感觉」判断检索效果，并对比调参前后的变化：

- 评测集：14 条 `问题 → 期望命中的切片 id`，当前 7 个切片 × 每片 2 题（助手拟稿，学习者核对后定稿）
- 指标：
  - **hit@k**：Top-K 里有没有命中至少一个期望切片（有 = 1，无 = 0）
  - **recall@k**：期望切片里命中了多少比例（多期望切片时比 hit 更严格）
  - **MRR@k（Mean Reciprocal Rank）**：第一个命中的期望切片排第几，排第 1 位记 1，第 2 位记 1/2，…，没命中记 0；所有问题取平均
- 对比实验：`topK = 3 vs 5`（已跑）；切分参数 `200/30 vs 100/20`（已做，写到临时表 `rag_eval_chunks`，跑完已清理）

## 产物

- `eval-set.json`：14 条评测集（每片 2 题，待学习者核对）
- `eval.py`：调 bge-m3 向量化问题 → 查 Neon `rag_documents` → 计算 hit@k / recall@k / MRR@k（已实测）
- `eval_chunking.py`：200/30 vs 100/20 切分对比实验（真实 `TokenTextSplitter` 切分结果在 `chunks_200_30.json` / `chunks_100_20.json`，临时表用完自动 DROP）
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

## 切分参数对比实验（200/30 vs 100/20）

运行：

```powershell
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/07-rag-eval/eval_chunking.py --topk 3,5
```

- 两套切片均用项目同款 Spring AI `TokenTextSplitter`（CL100K tokenizer）生成：200/30 得到 7 片（与 `rag_documents` 一致），100/20 得到 13 片。
- 为了同口径比较，两套切片都在临时表 `rag_eval_chunks` 里重新向量化、跑同一份 14 题评测集，跑完 `DROP TABLE`。
- 100/20 切片编号变化，`eval_chunking.py` 里为每道题维护了对应的 `expected_ids`（Q01 岗位分层被切到两片，所以期望两片）。

| 切分 | k | Hit@k | Recall@k | MRR@k |
|---|---:|---:|---:|---:|
| 200/30（7 片） | 3 | 85.7% | 85.7% | 0.786 |
| 200/30（7 片） | 5 | 100.0% | 100.0% | 0.821 |
| 100/20（13 片） | 3 | 92.9% | 89.3% | 0.857 |
| 100/20（13 片） | 5 | 92.9% | 92.9% | 0.857 |

> 注意：同一批重新向量化的 200/30 指标（Hit@3 85.7%）低于直接查 `rag_documents` 的基线（92.9%）。原因是库里已有向量和现在重新 embed 同一段文本并不完全一致（实测余弦 0.93–0.99），且边缘样本分数很接近；所以切分配置必须在同一批次、同一流程下对比。

### 结论

- **100/20 把 Q12 修好了**：`@Tool` 单独落在一个小切片 `spring-ai.md-11` 里，不再和 ChatClient/Advisor/EmbeddingModel 挤在一起，Top1 命中（0.595）；200/30 里它排第 4。
- **但变小不等于全面变好**：
  - Q07「RAG 检索步骤」的期望片 `rag.md-6` 在 100/20 下连 Top5 都没进；流程被切得更碎，检索容易先命中开头的 `rag.md-4`。
  - Q01 岗位分层被拆到 `chengdu-ai-job.md-0` 和 `-1` 两片，Top3 只命中一片，Recall@3=50%。
  - 13 片也比 7 片多出一倍向量和索引条目。
- 当前只有 14 条题、3 篇小文档，差异更多是案例级的；要定切分参数，需要更大评测集和人工核对期望。更稳的切分思路是优先按 Markdown 标题/中文句子边界切，而不是纯 token 硬切（100/20 里能看到句子被从中间切开）。

## 下一步

1. 学习者核对 `eval-set.json` 的 14 条问题与 expected_ids（尤其 Q03、Q04、Q07、Q12 这类重叠/难例）。
2. （可选）把向量 vs 混合检索也纳入评测对比（当前 `eval.py` 只测纯向量）。
3. 后续再进入 ⑤ 换库 Qdrant 对比。