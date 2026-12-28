# 12 context-answer：生成质量、引用与上下文管理

阶段二·收官（RAG 优化）第 ⑩ 步：检索到片段之后，怎么把资料拼成上下文、控制 token 预算、要求模型带引用回答，并在资料不足时拒答。

## 文件

```
12-context-answer/
├── context_builder.py  # 去重、带编号格式化、tiktoken token 预算截断（可单独运行自测）
├── answer_demo.py      # 四类问题：有答案 / 跨切片综合 / 域外无答案 / 域内无答案
└── README.md
```

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$env:PYTHONIOENCODING = "utf-8"
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

# 先确保 Qdrant 服务端已启动，且 9.3 的集合 rag_query_opt_demo 已存在（answer_demo 会自动确保）
& $py labs\12-context-answer\context_builder.py
& $py labs\12-context-answer\answer_demo.py
& $py labs\12-context-answer\answer_demo.py --show-context   # 可选：打印完整上下文
```

依赖：`tiktoken`、`qdrant-client`、`requests`；复用 `labs/11-query-optimize/common.py` 的 Qdrant 集合、bge-m3 embedding 和 DeepSeek chat，以及仓库根 `.env` 的 `EMBEDDING_API_KEY`、`LLM_API_KEY`。

## 关键设计

1. **检索结果先按阈值过滤**：`SIMILARITY_THRESHOLD = 0.55`（演示值，必须用评测集标定）；低于阈值的候选不进入上下文。
2. **上下文去重与编号**：同一个 `slice_id` 只保留第一次；格式化成 `【资料N】来源：xxx｜切片：yyy`，回答里用 `[资料N]` 引用。
3. **token 预算**：用 tiktoken `cl100k_base` 计算 token；本实验 `MAX_CONTEXT_TOKENS = 450`，超出时截断最后一个片段，保证不超过预算。
4. **严格 system prompt**：只能根据资料回答；每个结论标 `[资料N]`；资料不足直接说“资料不足，无法回答”，不猜测。
5. **两层无答案兜底**：
   - 第一层：Top1 相似度低于阈值，直接拒答，不调用 LLM；
   - 第二层：相似度够高但资料正文没写答案，由 system prompt 要求模型拒答。
6. **引用后检**：用正则检查 `[资料N]` 编号是否都落在实际进入上下文的范围内。

## 实测结果（2026-12-28，7 切片 Qdrant 集合 + bge-m3 + DeepSeek）

| 题 | 类型 | 检索 Top1 分数 | 处理过程 | 实测表现 |
|---|---|---|---:|---|
| D1 | 有答案：RAG和微调有什么区别？ | 0.7866 | 2 条资料进上下文，336/450 token | 回答分点说明 RAG 与微调区别，引用 `[资料1]`（可选补充 `[资料2]`），无非法引用 |
| D2 | 跨切片综合：RAG 标准流程是什么，和微调有什么区别？ | 0.6986 | `rag.md-4` + `rag.md-2` 两条资料进上下文，336/450 token | 流程引自 `[资料2]`，区别引自 `[资料1]`，引用编号都在有效范围 |
| D3 | 域外无答案：公司年假有几天？ | 0.3618 | 低于阈值 0.55，不调用 LLM | 直接返回“资料不足，无法回答” |
| D4 | 域内无答案：Spring AI 的默认模型是什么？ | 0.6630 | 通过阈值，调用 LLM；上下文 450/450 token，第二条低相关片段被截断 | 模型回答“资料不足，无法回答”，只引用有效 `[资料1]`，没有编造默认模型 |

上下文构造器自测（`context_builder.py`）：相同 `slice_id` 被去重；`max_tokens=120` 时第一条完整保留，第二条被截断，最终 `context_tokens=120`，`truncated=True`。

## 观察与注意

- **阈值兜底不是万能**：D4 的 Top1 分数 0.663 高于阈值，但资料其实没写答案，所以仍需要 prompt 层拒答；阈值只能拦明显不相关的域外问题。
- **上下文不是塞得越多越好**：D4 第二条候选（0.5548，刚过阈值）其实是招聘内容，被截断塞进上下文属于噪声；生产应结合 rerank 分数或更高阈值过滤，避免干扰模型。
- **截断有风险**：最后一个片段被截断可能恰好切掉答案后半句；生产可优先保留完整高相关片段、跳过放不下的、或对片段做摘要压缩。
- **引用可追溯不等于正确**：引用后检只能检查编号是否合法，不能证明模型引用得对；完整的答案正确性评测留到 9.5。
- **提示词注入/越权**：如果知识库内容不可信，需要防“资料里要求模型忽略规则”之类的注入；生产还要做权限过滤（按用户/文档权限限制可检索范围）。

## 验收

已完成（2026-12-28）：理解并验证了检索后的资料加工链路——按阈值过滤低分、按 `slice_id` 去重、按 token 预算拼上下文、带编号和来源引用；用 system prompt 约束“只根据资料回答、带 `[资料N]`、资料不足拒答”；无答案兜底采用“相似度阈值 + prompt 拒答”两层。重在工程理解，不要求背诵。

## 下一步

- 进入 9.5 评测升级与回归。