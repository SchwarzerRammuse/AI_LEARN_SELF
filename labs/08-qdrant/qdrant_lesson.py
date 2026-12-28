"""阶段二深化 ⑤：Qdrant 分步教学 Demo（对照 notes 第六节 6.1–6.7）。

这个脚本和 qdrant_demo.py 的分工：
  - qdrant_demo.py      ：正式对比实验（真实 1024 维 bge-m3 向量 + 14 题 Hit/Recall/MRR）
  - qdrant_lesson.py    ：分步教学小 demo（4 维玩具向量，不依赖外部 embedding API，方便看清每个 API）

它使用独立 collection：rag_lesson_demo，不会动正式实验的 rag_documents。

运行（先启动 Qdrant 服务端）：
    python labs/08-qdrant/qdrant_lesson.py --step 1
    python labs/08-qdrant/qdrant_lesson.py --step 2
    ...
    python labs/08-qdrant/qdrant_lesson.py --step 7
    python labs/08-qdrant/qdrant_lesson.py --all

每一步对应笔记：
    1 → 6.1 定位与环境（healthz / collections / 服务端模式）
    2 → 6.2 数据模型（collection / point / vector / payload）
    3 → 6.3 基本操作（create_collection / upsert / scroll / count / delete）
    4 → 6.4 向量检索（query_points / score 排序）
    5 → 6.5 Payload 过滤与索引（Filter / create_payload_index）
    6 → 6.6 HNSW 与查询参数（hnsw_config / SearchParams）
    7 → 6.7 持久化检查（重启 qdrant.exe 后仍能查到这个 collection）

说明：
  - 本 demo 固定使用 server 模式（http://127.0.0.1:6333），和我们的学习约定一致。
  - 玩具向量用 4 维，目的是手算余弦相似度、观察排序；真实 RAG 用 1024 维 bge-m3。
"""

from __future__ import annotations

import argparse
import urllib.request

from qdrant_client import QdrantClient, models

BASE_URL = "http://127.0.0.1:6333"
COLLECTION = "rag_lesson_demo"

# 5 条玩具数据：向量都是 4 维，方便直观看出谁和 [1, 0, 0, 0] 更像
# id=1 与 query 完全同向 → score=1.0
# id=2 与 query 几乎同向 → score≈0.994
# id=5 与 query 45° 夹角 → score≈0.707
# id=3 / id=4 与 query 正交 → score=0.0
DEMO_POINTS = [
    models.PointStruct(
        id=1,
        vector=[1.0, 0.0, 0.0, 0.0],
        payload={"slice_id": "demo-a-0", "source": "demo-a.md", "content": "A0: 向量 [1,0,0,0]"},
    ),
    models.PointStruct(
        id=2,
        vector=[0.9, 0.1, 0.0, 0.0],
        payload={"slice_id": "demo-a-1", "source": "demo-a.md", "content": "A1: 向量 [0.9,0.1,0,0]"},
    ),
    models.PointStruct(
        id=3,
        vector=[0.0, 1.0, 0.0, 0.0],
        payload={"slice_id": "demo-b-0", "source": "demo-b.md", "content": "B0: 向量 [0,1,0,0]"},
    ),
    models.PointStruct(
        id=4,
        vector=[0.0, 0.0, 1.0, 0.0],
        payload={"slice_id": "demo-c-0", "source": "demo-c.md", "content": "C0: 向量 [0,0,1,0]"},
    ),
    models.PointStruct(
        id=5,
        vector=[0.7, 0.7, 0.0, 0.0],
        payload={"slice_id": "demo-a-2", "source": "demo-a.md", "content": "A2: 向量 [0.7,0.7,0,0]"},
    ),
]


def title(text: str) -> None:
    print("\n" + "=" * 72)
    print(text)
    print("=" * 72)


def connect() -> QdrantClient:
    """连接本机 Qdrant 服务端（相当于 Java 里拿到一个客户端 Bean）。"""
    return QdrantClient(url=BASE_URL, timeout=15)


def http_text(path: str) -> str:
    """用标准库访问 Qdrant 的 REST 接口，方便观察服务本身的状态。"""
    with urllib.request.urlopen(BASE_URL + path, timeout=5) as resp:
        return resp.read().decode("utf-8")


def reset_demo_collection(client: QdrantClient, hnsw_config=None) -> None:
    """重建教学专用 collection，保证每次运行状态干净。"""
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)

    kwargs = {
        "collection_name": COLLECTION,
        "vectors_config": models.VectorParams(size=4, distance=models.Distance.COSINE),
    }
    if hnsw_config is not None:
        kwargs["hnsw_config"] = hnsw_config

    client.create_collection(**kwargs)
    client.upsert(collection_name=COLLECTION, points=DEMO_POINTS, wait=True)


# ---------------------------------------------------------------------------
# 6.1 定位与环境
# ---------------------------------------------------------------------------
def step1() -> None:
    title("6.1 定位与环境：确认 Qdrant 服务端在线")
    print("healthz :", http_text("/healthz"))
    print("根路径  :", http_text("/"))
    client = connect()
    names = [c.name for c in client.get_collections().collections]
    print("collections:", names)
    print("说明：这里用的是 server 模式，必须先启动 qdrant.exe；")
    print("      local 内存模式不需要服务端，但进程结束数据就会消失。")


# ---------------------------------------------------------------------------
# 6.2 数据模型
# ---------------------------------------------------------------------------
def step2(client: QdrantClient, reset: bool = True) -> None:
    title("6.2 数据模型：collection / point / vector / payload")
    if reset:
        reset_demo_collection(client)

    info = client.get_collection(COLLECTION)
    vec = info.config.params.vectors
    print(f"collection={COLLECTION} points_count={info.points_count} status={info.status}")
    print(f"vector: size={vec.size} distance={vec.distance}")

    records = client.retrieve(collection_name=COLLECTION, ids=[1], with_payload=True, with_vectors=True)
    p = records[0]
    print("\n取一条 point 看结构：")
    print("  id      =", p.id)
    print("  vector  =", p.vector)
    print("  payload =", p.payload)
    print("\n对照：collection≈表，point≈一行，vector≈向量列，payload≈JSON 元数据列。")
    print("注意：point id 只能是整数或 UUID；原始切片 id 放在 payload.slice_id。")


# ---------------------------------------------------------------------------
# 6.3 基本操作
# ---------------------------------------------------------------------------
def step3(client: QdrantClient, reset: bool = True) -> None:
    title("6.3 基本操作：create_collection / upsert / scroll / count / delete")
    if reset:
        reset_demo_collection(client)

    print("reset 后 count =", client.count(collection_name=COLLECTION).count)

    # 演示 upsert 的“有则更新，无则插入”：临时写入 id=99，再删除
    client.upsert(
        collection_name=COLLECTION,
        wait=True,
        points=[models.PointStruct(id=99, vector=[0.0, 0.0, 0.0, 1.0], payload={"slice_id": "tmp-99"})],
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
        print("  id =", p.id, "slice_id =", p.payload["slice_id"])
    print("next_page =", next_page, "（还有下一页时把它传给 offset 继续翻）")


# ---------------------------------------------------------------------------
# 6.4 向量检索
# ---------------------------------------------------------------------------
def step4(client: QdrantClient, reset: bool = True) -> None:
    title("6.4 向量检索：query_points")
    if reset:
        reset_demo_collection(client)

    query_vector = [1.0, 0.0, 0.0, 0.0]
    print("query_vector =", query_vector, "（真实 RAG 里它由 bge-m3 对问题向量化得到）")
    result = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=3,
        with_payload=True,
        with_vectors=False,
    )
    print("\nTop-3（Distance.COSINE，score 越大越相似）：")
    for p in result.points:
        print(f"  id={p.id:<2} score={p.score:.4f} slice_id={p.payload['slice_id']}")


# ---------------------------------------------------------------------------
# 6.5 Payload 过滤与索引
# ---------------------------------------------------------------------------
def step5(client: QdrantClient, reset: bool = True) -> None:
    title("6.5 Payload 过滤与索引：Filter + create_payload_index")
    if reset:
        reset_demo_collection(client)

    before = client.get_collection(COLLECTION).payload_schema
    print("建索引前 payload_schema =", before)

    query_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="source",
                match=models.MatchValue(value="demo-a.md"),
            )
        ]
    )
    result = client.query_points(
        collection_name=COLLECTION,
        query=[1.0, 0.0, 0.0, 0.0],
        limit=5,
        query_filter=query_filter,
        with_payload=True,
    )
    print("\n只查 source=demo-a.md：")
    for p in result.points:
        print(f"  id={p.id:<2} score={p.score:.4f} source={p.payload['source']}")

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
def step6(client: QdrantClient, reset: bool = True) -> None:
    title("6.6 HNSW 与查询参数：hnsw_config + SearchParams")
    if reset:
        reset_demo_collection(
            client,
            hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10000),
        )

    h = client.get_collection(COLLECTION).config.hnsw_config
    print(f"hnsw_config: m={h.m} ef_construct={h.ef_construct} full_scan_threshold={h.full_scan_threshold}")

    result = client.query_points(
        collection_name=COLLECTION,
        query=[1.0, 0.0, 0.0, 0.0],
        limit=3,
        search_params=models.SearchParams(hnsw_ef=64),
        with_payload=True,
    )
    print("带 search_params(hnsw_ef=64) 的检索结果 id =", [p.id for p in result.points])
    print("注意：4 维、5 条数据远小于 full_scan_threshold，本 demo 实际走全量扫描；")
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
    print(r"本机 storage 路径：C:\Users\laiju\tools\qdrant\storage")
    print("提示：local 内存模式进程退出后这里就查不到了，不会持久化。")


def main() -> None:
    parser = argparse.ArgumentParser(description="Qdrant 分步教学 demo（server 模式）")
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
        reset_demo_collection(
            client,
            hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10000),
        )  # all 模式只重置一次，后续步骤共用同一集合
        step2(client, reset=False)
        step3(client, reset=False)
        step4(client, reset=False)
        step5(client, reset=False)
        step6(client, reset=False)
        step7(client)
        return

    # 单步模式：1 只查环境；7 只查持久化；2–6 每次先重置教学集合再演示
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


if __name__ == "__main__":
    main()