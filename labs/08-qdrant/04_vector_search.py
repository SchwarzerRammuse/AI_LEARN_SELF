"""6.4 向量检索：query_points（真实 bge-m3 向量）。

运行：python labs/08-qdrant/04_vector_search.py
会重建教学集合 rag_lesson_demo（用外部 bge-m3 向量化 7 个真实切片），不动 rag_documents。
"""

from common import COLLECTION, QUESTION_RETRIEVE, base, connect, reset_demo_collection, title


def main() -> None:
    title("6.4 向量检索：query_points（真实 bge-m3 向量）")
    client = connect()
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


if __name__ == "__main__":
    main()