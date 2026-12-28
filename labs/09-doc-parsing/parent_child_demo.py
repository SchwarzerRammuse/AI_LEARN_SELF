"""Parent-Child Chunk 演示：小块检索、大块回填（真实 Qdrant server + bge-m3）。

和上一版相比，这个版本贴近真实链路：
  - 外部 embedding API：复用 labs/07-rag-eval/eval.py（bge-m3，1024 维）；
  - token 计数：tiktoken CL100K_BASE，和主项目 TokenTextSplitter 同一 tokenizer 口径；
  - 向量存储与相似度检索：真实 Qdrant 服务端（http://127.0.0.1:6333），
    collection 为独立集合 rag_parent_child_demo，不动 rag_lesson_demo / rag_documents；
  - 逻辑：父块 = 标题章节；子块 = 父块内按句子边界合并、不超过 50 token；
    只把子块向量写入 Qdrant，payload 带 parent_id；query_points 命中子块后，
    按 parent_id 找回父块内容。

生产里父块通常还会单独存在关系库/文档存储中，这里为了聚焦结构，父块保留在本地字典。

运行：python labs/09-doc-parsing/parent_child_demo.py
前提：Qdrant 服务端已启动；仓库根 .env 配好 EMBEDDING_API_KEY。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import tiktoken
from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent / "07-rag-eval"
sys.path.insert(0, str(EVAL_DIR))
import eval as base  # noqa: E402

from parse_documents import parse_file  # noqa: E402

QDRANT_URL = "http://127.0.0.1:6333"
COLLECTION = "rag_parent_child_demo"
ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text))


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[。！？.!?])", text) if s.strip()]


def pack_children(parent_text: str, max_tokens: int = 50) -> list[str]:
    """按句子边界合并，控制每个子块不超过 max_tokens；单句超长时按 token 硬切兜底。"""
    children: list[str] = []
    current = ""
    for sent in split_sentences(parent_text):
        candidate = sent if not current else current + " " + sent
        if count_tokens(candidate) <= max_tokens:
            current = candidate
        else:
            if current:
                children.append(current.strip())
            if count_tokens(sent) <= max_tokens:
                current = sent
            else:
                ids = ENC.encode(sent)
                for i in range(0, len(ids), max_tokens):
                    children.append(ENC.decode(ids[i:i + max_tokens]).strip())
                current = ""
    if current.strip():
        children.append(current.strip())
    return children


def build_parent_child(doc: dict) -> tuple[dict[int, dict], list[dict]]:
    """返回 父块字典(parent_id -> parent) 和 子块列表。"""
    parents: dict[int, dict] = {}
    children: list[dict] = []
    parent_id = 0
    for block in doc["blocks"]:
        text = block["text"].strip()
        if not text:
            continue
        heading = block["heading"] or doc["title"]
        parents[parent_id] = {
            "parent_id": parent_id,
            "heading": heading,
            "text": text,
        }
        for child_id, child_text in enumerate(pack_children(text)):
            children.append({
                "child_id": f"{parent_id}-{child_id}",
                "parent_id": parent_id,
                "heading": heading,
                "text": child_text,
                "tokens": count_tokens(child_text),
            })
        parent_id += 1
    return parents, children


def main() -> None:
    if not base.EMBED_API_KEY:
        raise SystemExit("缺少 EMBEDDING_API_KEY：请先在仓库根 .env 配置后重试")

    doc = parse_file(SCRIPT_DIR / "samples" / "rag-guide.md")
    parents, children = build_parent_child(doc)

    print("=" * 72)
    print("Parent-Child Chunk 演示（Qdrant server + bge-m3 + CL100K token）")
    print("=" * 72)
    print(f"parent 数：{len(parents)}；child 数：{len(children)}（child <= 50 token）")
    for c in children:
        print(f"  child {c['child_id']} (parent={c['parent_id']}, tokens={c['tokens']}): {c['text']}")

    print("\n正在调用 bge-m3 向量化 child chunks ...")
    points = []
    for idx, c in enumerate(children):
        points.append(models.PointStruct(
            id=idx,
            vector=base.embed(c["text"]),
            payload={
                "child_id": c["child_id"],
                "parent_id": c["parent_id"],
                "heading": c["heading"],
                "text": c["text"],
                "source": doc["source"],
            },
        ))

    client = QdrantClient(url=QDRANT_URL, timeout=30)
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
    )
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    print(f"已写入 Qdrant collection={COLLECTION}，points={len(points)}")

    question = "切分时要注意什么？"
    query_vector = base.embed(question)
    result = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=3,
        with_payload=True,
    )

    print(f"\n问题：{question}")
    print("Qdrant query_points Top3（只搜 child 向量）：")
    for p in result.points:
        payload = p.payload
        print(
            f"  score={p.score:.4f} child={payload['child_id']} "
            f"parent={payload['parent_id']} text={payload['text']}"
        )

    top = result.points[0]
    parent = parents[top.payload["parent_id"]]
    print(f"\n命中 child {top.payload['child_id']}，按 parent_id 回填父块：")
    print(f"  parent_id={parent['parent_id']} heading={parent['heading']}")
    print(f"  父块正文（交给大模型）：{parent['text']}")
    print("\n说明：向量只索引小块，提升匹配精度；最终送给大模型的是父块，避免上下文不完整。")
    print("生产里父块通常放关系库/文档表，这里为聚焦结构暂存在本地字典。")


if __name__ == "__main__":
    main()