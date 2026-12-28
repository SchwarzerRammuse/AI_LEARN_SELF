# 08 qdrant：换专用向量库 Qdrant 对比

阶段二·深化（RAG-2）第 ⑤ 步。目标：同一批 7 个切片、同一个 `bge-m3` embedding、同一份 14 题评测集，对比 Qdrant 和 pgvector 的检索结果与 API 用法。

## 学习流程（建议按顺序复盘）

> 完整讲解与自测题见 `notes/向量库与检索.md` 第六节 6.1–6.9；这里只列操作顺序。
> 分步教学脚本：`labs/08-qdrant/` 下 `01_env_check.py` ~ `07_persistence.py`，每个脚本只演示 6.1–6.7 中的一小节；公共的连接/重置/向量化逻辑放在 `common.py`。同样复用外部 `bge-m3` embedding API 和 7 个真实切片（1024 维），不会动 `rag_documents`。

1. **定位与环境**：启动 `qdrant.exe`，访问 `/healthz`、`/collections`，分清 local 内存模式和 server 服务端模式（见「环境说明」）。
2. **数据模型**：看 collection 配置和一条 point 的 payload，理解 collection / point / vector / payload（见「概念对照」）。
3. **基本操作**：对照 `qdrant_demo.py` 的 `build_client()` 看建 collection、upsert；用 `count` / `scroll` 查数据。
4. **向量检索**：运行 `qdrant_demo.py --mode server`，看 14 题 Hit/Recall/MRR 与 pgvector 对齐结果（见「运行」「实测结果」）。
5. **Payload 过滤与索引**：看 `demo_filter()` 与「payload 过滤实测」；理解 `Filter` / `FieldCondition`，练习给 `source` 建 payload index。
6. **HNSW 与调参**：看 collection 的 `hnsw_config`（`m` / `ef_construct` / `full_scan_threshold`），理解小数据为什么走全量扫描。
7. **持久化、Spring AI 接入与选型**：重启服务验证 `points_count` 仍为 7；看「Spring AI 接入 Qdrant」和选型说明。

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

- 本机没有 Docker / WSL，Qdrant 用官方 Windows 二进制直接启动（v1.20.4）：
  - 程序：`C:\Users\laiju\tools\qdrant\qdrant.exe`
  - 存储：`C:\Users\laiju\tools\qdrant\storage`（由工作目录下默认 `./storage` 生成）
  - 端口：HTTP `6333`、gRPC `6334`；健康检查 `http://127.0.0.1:6333/healthz`
- Python 侧装 `qdrant-client`（实测 1.20.1，在系统 Python 3.13）。
- 脚本支持两种模式：
  - `--mode local`（默认）：`QdrantClient(location=":memory:")`，进程内内存模式，适合不想起服务、快速验证 API；
  - `--mode server`：`QdrantClient(url="http://127.0.0.1:6333")`，连真实 Qdrant 服务端，数据持久化到服务端 storage。
- 两种模式都是进程内/localhost 计算，服务端模式延迟是 localhost HTTP 往返；都不能拿延迟和 Neon 跨公网 pgvector 查询直接比较。

### 启动 / 停止 Qdrant 服务端

```powershell
cd C:\Users\laiju\tools\qdrant
.\qdrant.exe
```

- 前台运行会打印日志；想后台启动可以用 `Start-Process`，并重定向 stdout/stderr 到日志文件。
- 停止：前台 `Ctrl+C`，后台用 `Get-Process qdrant | Stop-Process`。
- 注意要从 `C:\Users\laiju\tools\qdrant` 目录启动，默认的 `storage`、`snapshots` 目录相对工作目录生成；换目录启动会生成到别处。

## 运行

### 分步教学脚本（6.1–6.7，每个脚本只做一件事）

按 6.1–6.7 拆成 7 个独立脚本，公共逻辑在 `common.py`（连接、重置 `rag_lesson_demo`、调 bge-m3 向量化 7 个真实切片）：

| 小节 | 脚本 | 演示内容 |
|---|---|---|
| 6.1 | `01_env_check.py` | healthz / collections / 外部 embedding 配置检查 |
| 6.2 | `02_data_model.py` | collection / point / vector / payload 结构 |
| 6.3 | `03_basic_ops.py` | create_collection / upsert / scroll / count / delete |
| 6.4 | `04_vector_search.py` | `query_points` 用真实 bge-m3 向量做 Top-3 检索 |
| 6.5 | `05_payload_filter.py` | `Filter` 按 `source` 过滤 + `create_payload_index` |
| 6.6 | `06_hnsw_config.py` | `hnsw_config` + `SearchParams(hnsw_ef=64)` |
| 6.7 | `07_persistence.py` | 重启 Qdrant 后检查 `rag_lesson_demo` 是否仍在 |

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

& $py labs\08-qdrant\01_env_check.py
& $py labs\08-qdrant\04_vector_search.py
& $py labs\08-qdrant\05_payload_filter.py
```

- `02`–`06` 每次运行会重建教学集合 `rag_lesson_demo`（重新调用外部 bge-m3 向量化 7 个真实切片），只动教学集合，不动正式 `rag_documents`。
- `07_persistence.py` 只做检查：先跑 `02`/`03` 建好集合 → 重启 `qdrant.exe` → 再跑 `07`。

### 正式 14 题对比实验（`qdrant_demo.py`）

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
# 内存模式
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs\08-qdrant\qdrant_demo.py --topk 3,5

# 真实服务端模式（先按上面启动 qdrant.exe）
& "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe" labs\08-qdrant\qdrant_demo.py --mode server --url http://127.0.0.1:6333 --topk 3,5
```

脚本流程：

1. 读取 `labs/07-rag-eval/chunks_200_30.json` 的 7 个切片；
2. `create_collection("rag_documents", vectors_config=VectorParams(size=1024, distance=Distance.COSINE))`；
3. 每个切片调 `bge-m3` 向量化后 `upsert` 成 point：`id=0..6`，`payload={slice_id, source, content}`；
4. 用 `labs/07-rag-eval/eval-set.json` 的 14 条问题检索，计算 Hit@k / Recall@k / MRR@k；
5. 演示 payload filter：同一个成都转型问题，分别限制 `source=chengdu-ai-job.md` 和 `source=rag.md`。

## 实测结果（2026-12-21）

| 指标 | Qdrant（7 个 point，local / server 模式） | pgvector（200/30，同批次重新向量化） |
|---|---:|---:|
| Hit@3 | 85.7% | 85.7% |
| Recall@3 | 85.7% | 85.7% |
| MRR@3 | 0.786 | 0.786 |
| Hit@5 | 100.0% | 100.0% |
| Recall@5 | 100.0% | 100.0% |
| MRR@5 | 0.821 | 0.821 |

- local 内存模式和 server 服务端模式跑同一份 14 题，Hit/Recall/MRR 完全一致；逐题 Top-K 结果也与 pgvector 临时表同口径实验一致（Q03/Q04/Q07 排第 2，Q12 排第 4）。
- 服务端模式的过滤分数与内存模式有 0.001 左右的浮点差异（如 0.776 vs 0.775），排序和指标不变。
- 说明：同样余弦距离 + 同样向量 + 同样少量数据，换库不会改变排序；差异主要在 API、部署运维、过滤/混合能力上，不在「余弦相似度数学本身」。
- 延迟记录：local 模式单次 `query_points` 平均约 2.7 ms（进程内）；server 模式约 16.8–32.8 ms（两次实测，含 localhost HTTP 往返，有波动）。两者都不含公网因素，不能和 Neon 查询延迟直接对比。
- 持久化验证：server 模式写入 7 个 point 后，强制停止再重启 `qdrant.exe`，`collection=rag_documents` 的 `points_count` 仍为 7；说明数据已落盘到 `storage`，不是内存态。
- 注意：`qdrant_demo.py --mode server` 每次会先删掉同名 collection 再重建并写入 7 个 point，方便重复实验；真实业务不要这样重建已有 collection。

### payload 过滤实测

问题：`Java后端转AI应用开发，成都这边优先补什么`

- `source=chengdu-ai-job.md`：
  - `chengdu-ai-job.md-0` score=0.776（server 模式）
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
- 本次做了 Python 内存模式 + Windows 真实服务端模式对比实验，没有改主项目依赖和配置（主项目仍走 pgvector）。

## 注意

- 内存模式适合验证 API 和结果一致性，不适合生产；生产用 Qdrant 服务端/Docker/Qdrant Cloud。本机已装真实 Qdrant 服务端，可直接用 `--mode server` 实验。
- Qdrant 也支持稀疏向量/混合检索（Query API 里可以 RRFRanker），我们 ③ 里手写的「关键词召回 + RRF」仍属于应用层；实际选型时要区分「数据库内置混合能力」和「应用层自己融合」。