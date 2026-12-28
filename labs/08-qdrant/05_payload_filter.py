"""6.5 Payload 过滤与索引：Filter + create_payload_index。

运行：python labs/08-qdrant/05_payload_filter.py
会重建教学集合 rag_lesson_demo（用外部 bge-m3 向量化 7 个真实切片），不动 rag_documents。
"""

from qdrant_client import models

from common import COLLECTION, QUESTION_FILTER, base, connect, reset_demo_collection, title


def main() -> None:
    title("6.5 Payload 过滤与索引：Filter + create_payload_index")
    client = connect()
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


if __name__ == "__main__":
    main()