# 06 vector-search：脱离 Spring AI，手写一次向量检索

阶段二·深化（RAG-2）第 ① 步（0.5–1 天）。

## 目标

把 `VectorStore.similaritySearch(...)` 这行 Java 代码拆开，亲手跑一遍它背后的东西：

```
问题文本 → embedding 模型 → 1024 维向量 → PG 里算余弦距离 ORDER BY ... LIMIT 3
```

## 准备

```powershell
python -m pip install "psycopg[binary]" -i https://mirrors.aliyun.com/pypi/simple/
```

- `requests` 之前已装（调 embedding 接口用）。
- `psycopg` 是 Python 的 PostgreSQL 驱动（相当于 Java 的 JDBC 驱动）；不装也能生成 SQL，只是不能 `--run`。
- 需要的 key/连接串都在仓库根目录 `.env`（`EMBEDDING_API_KEY`、`PG_JDBC_URL`、`PG_USER`、`PG_PASSWORD`），不会提交。

## 运行

```powershell
# 方式一：只生成 SQL，自己复制到 Neon 控制台的 SQL Editor 执行
python labs/06-vector-search/embed_query.py "RAG和微调有什么区别"

# 方式二：脚本自己连 Neon 执行并打印 Top3（推荐，省得粘贴一长串向量）
python labs/06-vector-search/embed_query.py "RAG和微调有什么区别" --run
```

## 实测结果（2026-12-17）

| id | source | similarity | 内容预览 |
|---|---|---|---|
| rag.md-4 | rag.md | 0.7484 | 量，让「意思相近」在数学上表现为「向量距离近」…## 与微调的区别 |
| rag.md-2 | rag.md | 0.5768 | # RAG（检索增强生成）…## 一句话 |
| rag.md-3 | rag.md | 0.4026 | 存向量库… 5. 检索：把用户问题也转成向量… |

和 Spring AI `/rag` 日志里的相似度（0.748 / 0.577 / 0.403）完全对得上——说明框架内部做的就是这件事。

## 看点（笔记 `notes/向量库与检索.md` 有展开）

- `<=>` 是 pgvector 的**余弦距离**运算符：0 = 方向完全相同，2 = 方向相反，**越小越相似**。
- `1 - 余弦距离` 才是「相似度」，也就是 Spring AI 返回的 `score`（0.7484）。
- bge-m3 输出的向量已经归一化（模长≈1），所以余弦距离和点积/欧氏距离是单调对应的；用 `<=>` 最直观。
- 响应/日志里为什么只看到 `ORDER BY embedding <=> ... LIMIT 3`，看不到 `WHERE`：**向量检索没有"相等"过滤，全是排序取前 K**。
- 对比实验（`sql/02-keyword-search.sql`）：同一个问题换成关键词 `ILIKE '%微调%'`，只能命中字面包含"微调"的片段；如果用户问的是"**改模型参数**和查资料哪种好"（字面没有"微调"二字），关键词检索就会漏，而向量检索照样能按语义命中 `rag.md-4`。

## 下一步

- ② 索引与调参：`rag_bench` 5 万条随机向量、HNSW 参数、`EXPLAIN ANALYZE`、recall@10。