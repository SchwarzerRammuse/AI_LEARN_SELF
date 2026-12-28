"""阶段二深化 ⑤：Qdrant 分步教学 Demo（对照 notes 第六节 6.1–6.7）。

这个脚本和 qdrant_demo.py 的分工：
  - qdrant_demo.py      ：正式对比实验（7 个真实切片 + 14 题 Hit/Recall/MRR + payload 过滤）
  - qdrant_lesson.py    ：分步教学 demo，按 6.1–6.7 一小步一小步看 API 和返回结果

重要：本教学 demo 和主项目 / qdrant_demo.py 走同一条真实链路：
  - 复用 labs/07-rag-eval/eval.py 的 .env 读取和 embed()
  - 外部 embedding API：硅基流动 BAAI/bge-m3（1024 维，OpenAI 兼容）
  - 切片来源：labs/07-rag-eval/chunks_200_30.json（当前 7 个真实切片）
  - collection：rag_lesson_demo（独立集合，不动正式 rag_documents）

运行（先启动 Qdrant 服务端，仓库根 .env 配好 EMBEDDING_API_KEY）：
    python labs/08-qdrant/qdrant_lesson.py --step 1
    python labs/08-qdrant/qdrant_lesson.py --step 2
    ...
    python labs/08-qdrant/qdrant_lesson.py --step 7
    python labs/08-qdrant/qdrant_lesson.py --all

每一步对应笔记：
    1 → 6.1 定位与环境（healthz / collections / server 模式 / embedding 配置）
    2 → 6.2 数据模型（collection / point / vector / payload）
    3 → 6.3 基本操作（create_collection / upsert / scroll / count / delete）
    4 → 6.4 向量检索（query_points / score 排序）
    5 → 6.5 Payload 过滤与索引（Filter / create_payload_index）
    6 → 6.6 HNSW 与查询参数（hnsw_config / SearchParams）
    7 → 6.7 持久化检查（重启 qdrant.exe 后仍能查到这个 collection）

说明：
  - 固定使用 server 模式（http://127.0.0.1:6333），和我们的学习约定一致。
  - 每次重新建教学集合都会重新调 bge-m3 向量化 7 个切片；--all 只向量化一次。
  - 不打印任何 API key；只显示模型名、base-url 和是否已配置。
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
EVAL_DIR = REPO_ROOT / "labs" / "07-rag-eval"

# 复用 07 的 .env 读取 / embed / 常量（和主项目 / qdrant_demo.py 同一个 embedding 模型）
sys.path.insert(0, str(EVAL_DIR))
import eval as base  # noqa: E402

BASE_URL = "http://127.0.0.1:6333"
COLLECTION = "rag_lesson_demo"
CHUNKS_FILE = EVAL_DIR / "chunks_200_30.json"
QUESTION_RETRIEVE = "RAG和微调有什么区别？"
QUESTION_FILTER = "Java后端转AI应用开发，成都这边优先补什么"


def title(text: str) -> None:
    print("\n" + "=" * 72)
    print(text)
    print("=" * 72)


def connect() -> QdrantClient:
    """连接本机 Qdrant 服务端（相当于 Java 里拿到一个客户端 Bean）。"""
    return QdrantClient(url=BASE_URL, timeout=30)


def http_text(path: str) -> str:
    """用标准库访问 Qdrant 的 REST 接口，方便观察服务本身的状态。"""
    with urllib.request.urlopen(BASE_URL + path, timeout=5) as resp:
        return resp.read().decode("utf-8")


def load_chunks() -> list[dict]:
    """读取和 qdrant_demo.py 相同的 200/30 七个真实切片。"""
    return json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))


def embed_chunks(chunks: list[dict]) -> list[list[float]]:
    """调外部 embedding API（bge-m3）把每个切片向量化成 1024 维。"""
    vectors = []
    for i, chunk in enumerate(chunks):
        print(f"  向量化切片 {i + 1}/{len(chunks)}: {chunk['id']} ...")
        vectors.append(base.embed(chunk["content"]))
    return vectors


def build_points(chunks: list[dict], vectors: list[list[float]]) -> list[models.PointStruct]:
    """拼成 Qdrant 的 point：id 用 0..6，原始切片 id 放 payload.slice_id。"""
    return [
        models.PointStruct(
            id=idx,
            vector=vec,
            payload={
                "slice_id": chunk["id"],
                "source": chunk["source"],
                "content": chunk["content"],
            },
        )
        for idx, (chunk, vec) in enumerate(zip(chunks, vectors))
    ]


def reset_demo_collection(client: QdrantClient, hnsw_config=None) -> list[models.PointStruct]:
    """重建教学专用 collection（独立于 rag_documents），用真实 bge-m3 向量写入 7 条。"""
    if not base.EMBED_API_KEY:
        raise RuntimeError("缺少 EMBEDDING_API_KEY：请先在仓库根 .env 配置后重试")

    chunks = load_chunks()
    vectors = embed_chunks(chunks)
    points = build_points(chunks, vectors)

    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)

    kwargs = {
        "collection_name": COLLECTION,
        "vectors_config": models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE),
    }
    if hnsw_config is not None:
        kwargs["hnsw_config"] = hnsw_config

    client.create_collection(**kwargs)
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    return points


# ---------------------------------------------------------------------------
# 6.1 定位与环境
# ---------------------------------------------------------------------------
def step1() -> None:
    title("6.1 定位与环境：Qdrant 服务端 + embedding API 配置")
    print("healthz :", http_text("/healthz"))
    print("根路径  :", http_text("/"))
    client = connect()
    names = [c.name for c in client.get_collections().collections]
    print("collections:", names)
    print("\n外部 embedding 配置（来自仓库根 .env / eval.py）：")
    print("  base_url =", base.EMBED_BASE_URL)
    print("  model    =", base.EMBED_MODEL)
    print("  api_key  =", "已配置" if base.EMBED_API_KEY else "未配置")
    print("\n说明：这里用的是 server 模式，必须先启动 qdrant.exe；")
    print("      local 内存模式不需要服务端，但进程结束数据就会消失。")


# ---------------------------------------------------------------------------
# 6.2 数据模型
# ---------------------------------------------------------------------------
def step2(client: QdrantClient, vectors: list[list[float]] | None = None) -> None:
    title("6.2 数据模型：collection / point / vector / payload")
    if vectors is None:
        reset_demo_collection(client)

    info = client.get_collection(COLLECTION)
    vec = info.config.params.vectors
    print(f"collection={COLLECTION} points_count={info.points_count} status={info.status}")
    print(f"vector: size={vec.size} distance={vec.distance}")

    records = client.retrieve(collection_name=COLLECTION, ids=[0], with_payload=True, with_vectors=True)
    p = records[0]
    print("\n取一条 point 看结构：")
    print("  id      =", p.id)
    print("  vector  = [", ", ".join(f"{x:.6f}" for x in p.vector[:5]), "... ]  # 1024 维")
    print("  payload =", {k: (v[:40] + "..." if k == "content" and len(v) > 40 else v) for k, v in p.payload.items()})
    print("\n对照：collection≈表，point≈一行，vector≈向量列，payload≈JSON 元数据列。")
    print("注意：point id 只能是整数或 UUID；原始切片 id 放在 payload.slice_id。")
    print("      向量由外部 bge-m3 生成（1024 维），和主项目 /rag 用的是同一个模型。")


# ---------------------------------------------------------------------------
# 6.3 基本操作
# ---------------------------------------------------------------------------
def step3(client: QdrantClient, vectors: list[list[float]] | None = None) -> None:
    title("6.3 基本操作：create_collection / upsert / scroll / count / delete")
    if vectors is None:
        reset_demo_collection(client)

    print("reset 后 count =", client.count(collection_name=COLLECTION).count)

    # 演示 upsert 的“有则更新，无则插入”：临时写入 id=99，再删除（复用 id=0 的向量，不额外调 embedding）
    id0 = client.retrieve(collection_name=COLLECTION, ids=[0], with_payload=True, with_vectors=True)[0]
    client.upsert(
        collection_name=COLLECTION,
        wait=True,
        points=[models.PointStruct(id=99, vector=id0.vector, payload={"slice_id": "tmp-99"})],
    )
    print("临时 upsert id=99 后 count =", client.count(collection_name=COLLECTION).count)

    client.delete(
        collection_name=COLLECTION,
        points_selector=models.PointIdsList(points=[99]),
        wait=True,
    )
    print("delete id=99 后 count =", client.count(collection_name=COLLECTION).count)

    points, next_page = client.scroll(
        collection_name=COLLECTION,
        limit=2,
        with_payload=True,
        with_vectors=False,
    )
    print("\nscroll(limit=2) 返回：")
    for p in points:
        print("  id =", p.id, "slice_id =", p.payload["slice_id"], "source =", p.payload["source"])
    print("next_page =", next_page, "（还有下一页时把它传给 offset 继续翻）")


# ---------------------------------------------------------------------------
# 6.4 向量检索
# ---------------------------------------------------------------------------
def step4(client: QdrantClient, vectors: list[list[float]] | None = None) -> None:
    title("6.4 向量检索：query_points（真实 bge-m3 向量）")
    if vectors is None:
        reset_demo_collection(client)

    query_vector = base.embed(QUESTION_RETRIEVE)
    print(f"问题：{QUESTION_RETRIEVE}")
    print(f"query_vector: 维度={len(query_vector)}，前 5 个={[round(x, 4) for x in query_vector[:5]]}")
    result = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=3,
        with_payload=True,
        with_vectors=False,
    )
    print("\nTop-3（Distance.COSINE，score 越大越相似）：")
    for p in result.points:
        print(f"  id={p.id:<2} score={p.score:.4f} slice_id={p.payload['slice_id']} source={p.payload['source']}")


# ---------------------------------------------------------------------------
# 6.5 Payload 过滤与索引
# ---------------------------------------------------------------------------
def step5(client: QdrantClient, vectors: list[list[float]] | None = None) -> None:
    title("6.5 Payload 过滤与索引：Filter + create_payload_index")
    if vectors is None:
        reset_demo_collection(client)

    before = client.get_collection(COLLECTION).payload_schema
    print("建索引前 payload_schema =", before)

    query_vector = base.embed(QUESTION_FILTER)
    print(f"\n问题：{QUESTION_FILTER}")
    for source in ("chengdu-ai-job.md", "rag.md"):
        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="source",
                    match=models.MatchValue(value=source),
                )
            ]
        )
        result = client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            limit=3,
            query_filter=query_filter,
            with_payload=True,
        )
        print(f"\n只查 source={source}：")
        for p in result.points:
            print(f"  id={p.id:<2} score={p.score:.4f} slice_id={p.payload['slice_id']}")

    client.create_payload_index(
        collection_name=COLLECTION,
        field_name="source",
        field_schema=models.PayloadSchemaType.KEYWORD,
        wait=True,
    )
    after = client.get_collection(COLLECTION).payload_schema
    print("\n建索引后 payload_schema keys =", list(after.keys()))
    print("说明：小数据不建索引也能过滤；生产里常用过滤字段应建 payload index。")


# ---------------------------------------------------------------------------
# 6.6 HNSW 与查询参数
# ---------------------------------------------------------------------------
def step6(client: QdrantClient, vectors: list[list[float]] | None = None) -> None:
    title("6.6 HNSW 与查询参数：hnsw_config + SearchParams")
    if vectors is None:
        reset_demo_collection(
            client,
            hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10000),
        )
    else:
        # --all 模式：在已有集合上演示 search_params 即可
        pass

    h = client.get_collection(COLLECTION).config.hnsw_config
    print(f"hnsw_config: m={h.m} ef_construct={h.ef_construct} full_scan_threshold={h.full_scan_threshold}")

    query_vector = base.embed(QUESTION_RETRIEVE)
    result = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=3,
        search_params=models.SearchParams(hnsw_ef=64),
        with_payload=True,
    )
    print("带 search_params(hnsw_ef=64) 的检索结果：")
    for p in result.points:
        print(f"  id={p.id:<2} score={p.score:.4f} slice_id={p.payload['slice_id']}")
    print("注意：7 条 × 1024 维远小于 full_scan_threshold，本 demo 实际走全量扫描；")
    print("      HNSW 性能对比要用大数据集，见 labs/06-vector-search/bench_index.py。")


# ---------------------------------------------------------------------------
# 6.7 持久化检查
# ---------------------------------------------------------------------------
def step7(client: QdrantClient) -> None:
    title("6.7 持久化检查：重启服务端后数据还在不在")
    if not client.collection_exists(COLLECTION):
        print(f"collection {COLLECTION} 不存在：先运行 --step 3 创建，再重启 qdrant.exe，最后运行 --step 7。")
        return

    info = client.get_collection(COLLECTION)
    print(f"collection={COLLECTION} points_count={info.points_count} status={info.status}")
    print("如果刚才重启过 qdrant.exe，这里仍能看到数据，说明 server 模式已持久化到 storage/。")
    print(f"本机 storage 路径：{Path.home() / 'tools' / 'qdrant' / 'storage'}")
    print("提示：local 内存模式进程退出后这里就查不到了，不会持久化。")


def main() -> None:
    parser = argparse.ArgumentParser(description="Qdrant 分步教学 demo（server 模式 + 真实 bge-m3 embedding）")
    parser.add_argument(
        "--step",
        choices=[str(i) for i in range(1, 8)],
        help="只运行某一小节 1..7；不传则配合 --all 使用",
    )
    parser.add_argument("--all", action="store_true", help="按顺序运行 6.1–6.7")
    args = parser.parse_args()

    if not args.all and not args.step:
        parser.error("请传 --step 1..7 或 --all")

    if args.step == "1" or args.all:
        step1()

    if args.all:
        client = connect()
        # all 模式只向量化/重置一次，后续步骤共用同一集合
        chunks = load_chunks()
        vectors = embed_chunks(chunks)
        reset_demo_collection_with_vectors(
            client,
            vectors,
            hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10000),
        )
        step2(client, vectors)
        step3(client, vectors)
        step4(client, vectors)
        step5(client, vectors)
        step6(client, vectors)
        step7(client)
        return

    # 单步模式：1 只查环境；7 只查持久化；2–6 每次重建教学集合再演示
    client = connect()
    if args.step == "1":
        return
    if args.step == "2":
        step2(client)
    elif args.step == "3":
        step3(client)
    elif args.step == "4":
        step4(client)
    elif args.step == "5":
        step5(client)
    elif args.step == "6":
        step6(client)
    elif args.step == "7":
        step7(client)


def reset_demo_collection_with_vectors(client: QdrantClient, vectors: list[list[float]], hnsw_config=None) -> None:
    """--all 模式下复用已经算好的 embedding，避免重复调 7 次 API。"""
    chunks = load_chunks()
    points = build_points(chunks, vectors)
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    kwargs = {
        "collection_name": COLLECTION,
        "vectors_config": models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE),
    }
    if hnsw_config is not None:
        kwargs["hnsw_config"] = hnsw_config
    client.create_collection(**kwargs)
    client.upsert(collection_name=COLLECTION, points=points, wait=True)


if __name__ == "__main__":
    main()