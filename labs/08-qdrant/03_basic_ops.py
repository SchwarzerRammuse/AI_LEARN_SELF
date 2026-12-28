"""6.3 基本操作：create_collection / upsert / scroll / count / delete。

运行：python labs/08-qdrant/03_basic_ops.py
会重建教学集合 rag_lesson_demo（用外部 bge-m3 向量化 7 个真实切片），不动 rag_documents。
"""

from qdrant_client import models

from common import COLLECTION, connect, reset_demo_collection, title


def main() -> None:
    title("6.3 基本操作：create_collection / upsert / scroll / count / delete")
    client = connect()
    reset_demo_collection(client)

    print("reset 后 count =", client.count(collection_name=COLLECTION).count)

    # 演示 upsert 的“有则更新，无则插入”：临时写入 id=99，再删除。
    # 复用 id=0 的向量，避免多调一次 embedding API。
    id0 = client.retrieve(
        collection_name=COLLECTION,
        ids=[0],
        with_payload=True,
        with_vectors=True,
    )[0]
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


if __name__ == "__main__":
    main()