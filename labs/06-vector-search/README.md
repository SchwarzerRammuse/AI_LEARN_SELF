# 06 vector-search：脱离 Spring AI，手写一次向量检索 + 索引基准

阶段二·深化（RAG-2）第 ① 步（手写检索）和第 ② 步（索引原理与调参）。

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

## 第 ② 步：索引原理与调参（bench_index.py）

用独立的临时表 `rag_bench`（5000 条 1024 维随机向量，约 40MB，`cleanup` 可释放）亲手观察：
没有索引时数据库怎么查、HNSW 索引长什么样、`ef_search` 怎么在「速度」和「召回率」之间做取舍。

```powershell
# 系统 Python 3.13（已装 psycopg）；在 VS Code 终端里直接 python 也可以
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/06-vector-search/bench_index.py setup
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/06-vector-search/bench_index.py baseline
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/06-vector-search/bench_index.py build
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/06-vector-search/bench_index.py tune
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs/06-vector-search/bench_index.py cleanup
```

每一步在看什么：

| 步骤 | 执行计划关键行 | 要观察的点 |
|---|---|---|
| baseline | `Seq Scan` + `Sort` | 没有索引时必须把 5000 条全部算一遍距离再排序（O(N)） |
| build | `CREATE INDEX ... USING hnsw` | 建索引用时 3.9s，索引 39 MB（比表还大是正常的） |
| tune | `Index Scan using rag_bench_hnsw` | 只访问图里少数节点；`ef_search` 越大越慢但召回越高 |

实测（2026-12-18，Neon 新加坡，5000 条随机向量，5 个查询平均）：

- 无索引顺序扫描：服务端执行约 38 ms。
- HNSW 索引（`m=16, ef_construction=64`）：

| `hnsw.ef_search` | 服务端耗时 | recall@10 |
|---|---|---|
| 10 | 0.70 ms | 56% |
| 20 | 0.88 ms | 60% |
| 40（默认） | 1.35 ms | 70% |
| 100 | 2.64 ms | 90% |
| 200 | 3.36 ms | 98% |

- `hnsw.ef_search` 是会话级参数（`SET hnsw.ef_search = 100`），只影响当前连接，不影响全局。
- pgvector 的 HNSW 搜索返回条数不会超过 `ef_search`：若 `ef_search=1, LIMIT 10`，只返回 1 条；所以 `ef_search` 至少要不小于 `LIMIT`。
- 随机 1024 维向量是 ANN 最难的情形（距离都挤在一起）；真实文本向量分布更有结构，相同 `ef_search` 下召回通常更高。
- Neon 在远端，客户端 `time.perf_counter()` 测出的耗时包含网络 RTT（会到 ~90ms），所以脚本用 `EXPLAIN (ANALYZE, FORMAT JSON)` 的 `Execution Time` 做对比。

## 下一步

- ③ 元数据过滤 + 混合检索：在 `projects/spring-ai-demo` 中加新接口（如 `/rag` 支持 `source` 过滤、`/rag/hybrid` 关键词 + 向量混合）。
- ④ 检索评测：`labs/07-rag-eval/`（20 条评测集 + recall@k / MRR 脚本）。
- ⑤ 专用向量库 Qdrant 对比。
- ⑥ 收口 / 面试口径。