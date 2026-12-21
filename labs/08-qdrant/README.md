# 08 qdrant：换专用向量库 Qdrant 对比

阶段二·深化（RAG-2）第 ⑤ 步。目标：同一批 7 个切片、同一个 `bge-m3` embedding、同一份 14 题评测集，对比 Qdrant 和 pgvector 的检索结果与 API 用法。

## 概念对照（pgvector ↔ Qdrant）

| PostgreSQL + pgvector | Qdrant |
|---|---|
| 表 `rag_documents` | collection（这里同名 `rag_documents`） |
| 一行记录 | point |
| 主键 `id`（TEXT） | point id（只能是整数或 UUID；原始切片 id 放到 payload） |
| `metadata` JSON | payload |
| `embedding vector(1024)` | point 的 vector（`VectorParams(size=1024, distance=Distance.COSINE)`） |
| `WHERE metadata->>'source' = ...` | `Filter(must=[FieldCondition(key="source", match=MatchValue(...))])` |
| `<=>` + `ORDER BY ... LIMIT` | `query_points(query=..., limit=..., query_filter=...)` |

## 环境说明

- 本机没有 Docker / WSL，所以实验用 `qdrant-client` 的**本地内存模式**（`QdrantClient(location=":memory:")`），不需要起服务端。
- 本地模式是进程内 Rust 实现，API 和真实 Qdrant 一致；但不能拿它的延迟和 Neon 跨公网 pgvector 查询延迟直接比较。
- 安装：`python -m pip install qdrant-client`（本次实测版本 1.20.1，已装到系统 Python 3.13）。

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs\08-qdrant\qdrant_demo.py --topk 3,5
```

脚本流程：

1. 读取 `labs/07-rag-eval/chunks_200_30.json` 的 7 个切片；
2. `create_collection("rag_documents", vectors_config=VectorParams(size=1024, distance=Distance.COSINE))`；
3. 每个切片调 `bge-m3` 向量化后 `upsert` 成 point：`id=0..6`，`payload={slice_id, source, content}`；
4. 用 `labs/07-rag-eval/eval-set.json` 的 14 条问题检索，计算 Hit@k / Recall@k / MRR@k；
5. 演示 payload filter：同一个成都转型问题，分别限制 `source=chengdu-ai-job.md` 和 `source=rag.md`。

## 实测结果（2026-12-21）

| 指标 | Qdrant（7 个 point，local 模式） | pgvector（200/30，同批次重新向量化） |
|---|---:|---:|
| Hit@3 | 85.7% | 85.7% |
| Recall@3 | 85.7% | 85.7% |
| MRR@3 | 0.786 | 0.786 |
| Hit@5 | 100.0% | 100.0% |
| Recall@5 | 100.0% | 100.0% |
| MRR@5 | 0.821 | 0.821 |

- 逐题 Top-K 结果与 pgvector 临时表同口径实验一致（Q03/Q04/Q07 排第 2，Q12 排第 4）。
- 说明：同样余弦距离 + 同样向量 + 同样少量数据，换库不会改变排序；差异主要在 API、部署运维、过滤/混合能力上，不在「余弦相似度数学本身」。
- 本地模式单次 `query_points` 平均约 2.7 ms（进程内计算，不含网络），只作记录，不能和 Neon 查询延迟直接对比。

### payload 过滤实测

问题：`Java后端转AI应用开发，成都这边优先补什么`

- `source=chengdu-ai-job.md`：
  - `chengdu-ai-job.md-0` score=0.775
  - `chengdu-ai-job.md-1` score=0.567
- `source=rag.md`：
  - `rag.md-2` score=0.441
  - `rag.md-4` score=0.393
  - `rag.md-3` score=0.381

结果和 `/rag?source=...` 的元数据过滤语义一致，只是 Qdrant 用的是 payload filter。

## Spring AI 接入 Qdrant（了解）

- Spring AI 2.1.0 BOM 里有对应模块：`spring-ai-starter-vector-store-qdrant`（底层 `spring-ai-qdrant-store`）。
- 主项目 `RagService` 依赖的是 `VectorStore` 接口，理论上换 Qdrant 时 `RagService` 的检索代码可以不改；改的是：
  - `pom.xml` 依赖（pgvector starter ↔ qdrant starter）
  - `application.yml`：向量库连接地址/端口/collection 配置
  - 启动一个 Qdrant 服务端（Docker 或 Qdrant Cloud）
- 词法过滤表达式仍然通过 `SearchRequest.filterExpression` / `FilterExpressionBuilder` 传入，由 `QdrantVectorStore` 翻译成 payload filter。
- 本次只做了本地 Python 对比实验，没有改主项目依赖和配置。

## 注意

- 本地模式适合验证 API 和结果一致性，不适合生产；生产用 Qdrant 服务端/Docker/Qdrant Cloud。
- Qdrant 也支持稀疏向量/混合检索（Query API 里可以 RRFRanker），我们 ③ 里手写的「关键词召回 + RRF」仍属于应用层；实际选型时要区分「数据库内置混合能力」和「应用层自己融合」。