"""Qdrant 分步教学脚本的公共工具。

和 labs/07-rag-eval/eval.py、labs/08-qdrant/qdrant_demo.py 复用同一条真实链路：
  - 仓库根 .env 里的外部 embedding API（硅基流动 BAAI/bge-m3，1024 维）
  - chunks_200_30.json 里的 7 个真实切片
  - Qdrant server 模式（http://127.0.0.1:6333）与独立集合 rag_lesson_demo

每个 0x_*.py 脚本只聚焦一个知识点；公共的“连接 / 重置教学集合 / 向量化切片”放在这里。
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
EVAL_DIR = REPO_ROOT / "labs" / "07-rag-eval"

# 复用 eval.py 的 .env 读取 / embed() / 模型常量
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


def require_embedding_key() -> None:
    if not base.EMBED_API_KEY:
        raise SystemExit("缺少 EMBEDDING_API_KEY：请先在仓库根 .env 配置后重试")


def load_chunks() -> list[dict]:
    """读取和 qdrant_demo.py 相同的 200/30 七个真实切片。"""
    return json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))


def embed_chunks(chunks: list[dict]) -> list[list[float]]:
    """调外部 embedding API（bge-m3）把每个切片向量化成 1024 维。"""
    require_embedding_key()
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
    """重建教学专用集合并写入 7 条真实 bge-m3 向量（不动 rag_documents）。"""
    chunks = load_chunks()
    vectors = embed_chunks(chunks)
    points = build_points(chunks, vectors)

    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)

    kwargs = {
        "collection_name": COLLECTION,
        "vectors_config": models.VectorParams(
            size=len(vectors[0]),
            distance=models.Distance.COSINE,
        ),
    }
    if hnsw_config is not None:
        kwargs["hnsw_config"] = hnsw_config

    client.create_collection(**kwargs)
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    return points