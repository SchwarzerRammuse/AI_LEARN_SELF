# 07 rag-eval：RAG 检索评测

阶段二·深化（RAG-2）第 ④ 步（1–1.5 天），**待填充**。

## 目标

用数据而不是「感觉」判断检索效果，并对比调参前后的变化：

- 评测集：20 条 `问题 → 期望命中的来源文件/切片 id`
- 指标：
  - **hit@k / recall@k**：Top-K 结果里有没有命中期望来源
  - **MRR（Mean Reciprocal Rank）**：期望来源排在第几位，越靠前分越高（第 1 位记 1，第 2 位记 1/2，…）
- 对比实验：`topK = 3 vs 5`；切分参数 `200/30 vs 100/20`（写到临时表对比，不污染 `rag_documents`）

## 计划产物

- `eval-set.json`：评测集（由助手先拟 20 条，学习者核对修改）
- `eval.py`：调 bge-m3 向量化问题 → 查 Neon → 计算 recall@k / MRR（带充分注释，风格参照 `labs/01-hello-llm/chat.py`）
- `README.md`：实测结果对比表与结论

## 前置

- 复用 `labs/06-vector-search/embed_query.py` 的 `.env` 读取、embedding 调用、psycopg 连接方式（可抽公共模块）。