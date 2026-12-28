"""6.6 HNSW 与查询参数：hnsw_config + SearchParams。

运行：python labs/08-qdrant/06_hnsw_config.py
会重建教学集合 rag_lesson_demo（用外部 bge-m3 向量化 7 个真实切片），不动 rag_documents。
"""

from qdrant_client import models

from common import COLLECTION, QUESTION_RETRIEVE, base, connect, reset_demo_collection, title


def main() -> None:
    title("6.6 HNSW 与查询参数：hnsw_config + SearchParams")
    client = connect()
    reset_demo_collection(
        client,
        hnsw_config=models.HnswConfigDiff(
            m=16,
            ef_construct=100,
            full_scan_threshold=10000,
        ),
    )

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


if __name__ == "__main__":
    main()