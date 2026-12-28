# 13 eval-upgrade：评测升级与回归

阶段二·收官（RAG 优化）第 ⑪ 步：把评测集从 14 题扩到 30 题，除了检索指标，也评答案质量、引用、无答案拒答；并在同一批题上对比「朴素生成」和「9.4 受控生成」两套链路。

## 文件

```
13-eval-upgrade/
├── eval-set-v2.json   # 固定 30 题：21 单切片 + 4 跨切片 + 5 无答案
├── judge.py           # LLM judge（relevance / faithfulness / citation_correct）+ 拒答识别
├── run_eval.py        # 固定回归脚本：检索指标 + 两条生成链路对比 + 写 report-v2.json
└── README.md
```

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$env:PYTHONIOENCODING = "utf-8"
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

# 先确保 Qdrant 服务端已启动（会复用 rag_query_opt_demo 集合）
& $py labs\13-eval-upgrade\run_eval.py
```

一次完整跑 30 题：每题 2 次生成（naive + guarded），25 道有答案题各再 2 次 LLM judge，共约 110 次 DeepSeek 调用，实测约 109 秒。结果写入 `report-v2.json`。

## 评测集设计

| 类型 | 数量 | 说明 |
|---|---:|---|
| single 单切片 | 21 | 答案在一个切片里；含原有 14 题 + 7 道新增覆盖题 |
| multi 跨切片 | 4 | 答案需要综合两个切片；`expected_ids` 有 2 个，Recall@k 才有区分度 |
| unanswerable 无答案 | 5 | 域外问题 2 个 + 域内但资料没写 3 个；`expected_ids=[]`，不参与检索指标，只看是否拒答 |

## 两条对比链路

- **naive（朴素生成）**：Top3 原文直接拼进上下文，普通 prompt，不设阈值、不要求引用、不要求拒答。
- **guarded（9.4 受控生成）**：相似度阈值 0.55 过滤 → 去重 → token 预算 450 → 带 `【资料N】来源｜切片` 编号 → 严格 system prompt（只根据资料、必须 `[资料N]` 引用、资料不足拒答）。

两者用同一个 Qdrant 集合、同一个 `bge-m3`、同一个 `deepseek-chat`、同一批题。

## 指标说明

**检索指标（25 道有答案题）**

- Hit@k：Top-k 是否至少命中一个期望切片；
- Recall@k：期望切片集合在 Top-k 中命中的比例（多期望切片时才有别于 Hit）；
- MRR@k：第一个命中切片名次的倒数（1/rank）在全部题上的平均。

**答案指标**

- `relevance` 1–5：是否直接、准确、完整回答问题（LLM judge）；
- `faithfulness` 1–5：事实陈述是否都有参考资料支持、是否编造（LLM judge）；
- `citation_correct` 0/1：回答里的 `[资料N]` 是否存在、编号是否对应且真的支持该陈述（LLM judge）；
- `规则引用合法率`：正则检查 `[资料N]` 编号是否都在实际进入上下文的范围内；
- `有答案题误拒答率`：明明有答案却拒答的比例；
- `无答案题拒答率`：无答案题正确表达“资料不足”的比例。

## 实测结果（2026-12-28，report-v2.json）

评测集 30 题，耗时约 109 秒，judge 解析失败 0 次。

### 检索指标（25 道有答案题）

| k | Hit@k | Recall@k | MRR@k |
|---:|---:|---:|---:|
| 1 | 72.0% | 64.0% | 0.720 |
| 3 | 92.0% | 90.0% | 0.820 |
| 5 | 100.0% | 100.0% | 0.840 |

### 答案指标：naive vs guarded

| 指标 | naive | guarded |
|---|---:|---:|
| relevance（1–5） | 4.80 | 4.52 |
| faithfulness（1–5） | 4.96 | 5.00 |
| citation_correct（0–1，judge） | 0.00 | 0.92 |
| 规则引用合法率 | 0.0% | 92.0% |
| 有答案题误拒答率 | 4.0% | 8.0% |
| 无答案题拒答率 | 100.0% | 100.0% |

## 观察与指标局限

1. **引用提升最明显**：naive 被要求“根据资料回答”但没要求标注来源，引用正确率 0；guarded 要求 `[资料N]` 后 citation_correct 92%，规则检查同样 92%。剩下 8% 主要是误拒答（拒答时没有引用）。
2. **guarded relevance 反而略低（4.80 → 4.52）**：来自 2 道误拒答题：
   - V05「平台/工程化岗位一般负责哪些方向？」Top1 分数 0.514 < 阈值 0.55，被阈值直接拦掉；但相关切片 `chengdu-ai-job.md-0` 其实在 Top2（0.511）。说明固定相似度阈值会误杀正常问题，必须用评测集标定，或改用更稳的 rerank 分数/多路召回。
   - V17「@Tool和@ToolParam注解有什么用？」Top1 只有 0.457，期望切片 `spring-ai.md-5` 没进 Top3；naive 也因资料没找到而拒答，属于上游检索失败，不是 prompt 的问题。
3. **无答案题拒答率两边都是 100%**：DeepSeek 本身比较克制，naive 看到资料无关时也会说“资料中没有提到”。这一项在这批题上区分度不够，后续可增加“资料相关但答案是错/容易诱发外部知识”的难例。
4. **指标的局限**：
   - 语料只有 7 个切片、30 道题，规模很小，Hit@5 很容易到 100%；数字只能做相对比较，不能当生产结论；
   - LLM judge 会有偏差（比如偏爱长回答、对格式敏感），同一答案多次打分也可能有波动；这里 temperature=0、评分标准固定，但仍建议关键结论人工抽检；
   - 规则拒答识别只能看开头/短回答模式，不能精准判断“部分回答 + 部分拒答”；所以评测要同时看规则指标和 LLM judge，不要只看一个数；
   - 评测集一旦更换，指标就不能直接和旧版对比；固定 `eval-set-v2.json` + 固定 `judge.py` 版本，才能做回归。
5. **回归用法**：以后改切分、embedding、rerank、prompt、阈值，都重跑 `run_eval.py`，对比 `report-v2.json` 的指标变化；一次只改一个变量。

## 下一步

- 进入收官项目：Java 25 + Spring Boot 4.x + Spring AI 2.x + Qdrant + bge-m3 + rerank + Docker Compose 的技术文档 RAG 知识库助手。