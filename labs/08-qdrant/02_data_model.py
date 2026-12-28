"""6.2 数据模型：collection / point / vector / payload。

运行：python labs/08-qdrant/02_data_model.py
会重建教学集合 rag_lesson_demo（用外部 bge-m3 向量化 7 个真实切片），不动 rag_documents。
"""

from common import COLLECTION, connect, reset_demo_collection, title


def main() -> None:
    title("6.2 数据模型：collection / point / vector / payload")
    client = connect()
    reset_demo_collection(client)

    info = client.get_collection(COLLECTION)
    vec = info.config.params.vectors
    print(f"collection={COLLECTION} points_count={info.points_count} status={info.status}")
    print(f"vector: size={vec.size} distance={vec.distance}")

    records = client.retrieve(
        collection_name=COLLECTION,
        ids=[0],
        with_payload=True,
        with_vectors=True,
    )
    p = records[0]
    print("\n取一条 point 看结构：")
    print("  id      =", p.id)
    print("  vector  = [", ", ".join(f"{x:.6f}" for x in p.vector[:5]), "... ]  # 1024 维")
    payload_preview = {
        k: (v[:40] + "..." if k == "content" and len(v) > 40 else v)
        for k, v in p.payload.items()
    }
    print("  payload =", payload_preview)

    print("\n对照：collection≈表，point≈一行，vector≈向量列，payload≈JSON 元数据列。")
    print("注意：point id 只能是整数或 UUID；原始切片 id 放在 payload.slice_id。")
    print("      向量由外部 bge-m3 生成（1024 维），和主项目 /rag 用的是同一个模型。")


if __name__ == "__main__":
    main()