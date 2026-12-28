"""Parent-Child Chunk 演示：用小块检索，命中后返回大块父上下文。

思路（对照 Java）：
  - 每个标题章节 = ParentChunk（大块，交给大模型看完整上下文）；
  - 章节内每句话 = ChildChunk（小块，拿去调用 bge-m3 向量化、做检索）；
  - ChildChunk 里保存 parent_id，检索命中后通过 parent_id 找回 ParentChunk。

这里复用 labs/07-rag-eval/eval.py 的外部 bge-m3 embedding API（1024 维），
只做少量切片的内存余弦检索，方便把注意力放在 parent-child 结构上。

运行：python labs/09-doc-parsing/parent_child_demo.py
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent / "07-rag-eval"
sys.path.insert(0, str(EVAL_DIR))
import eval as base  # noqa: E402

from parse_documents import parse_file  # noqa: E402


def build_parent_child(doc: dict) -> tuple[list[dict], list[dict]]:
    """把解析后的 blocks 组装成 parent（章节）和 child（句子）。"""
    parents: list[dict] = []
    children: list[dict] = []

    parent_id = 0
    for block in doc["blocks"]:
        parent_text = block["text"].strip()
        if not parent_text:
            continue
        heading = block["heading"] or doc["title"]
        pid = parent_id
        parent_id += 1
        parents.append({
            "parent_id": pid,
            "heading": heading,
            "text": parent_text,
        })

        # 父块按中文/英文句末标点拆成子块；每个子块记住它属于哪个父块
        sentences = [s.strip() for s in re.split(r"(?<=[。！？.!?])", parent_text) if s.strip()]
        for child_id, sentence in enumerate(sentences):
            children.append({
                "child_id": f"{pid}-{child_id}",
                "parent_id": pid,
                "heading": heading,
                "text": sentence,
            })
    return parents, children


def cosine(a: list[float], b: list[float]) -> float:
    """余弦相似度：点积 / (模长乘积)。"""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def main() -> None:
    if not base.EMBED_API_KEY:
        raise SystemExit("缺少 EMBEDDING_API_KEY：请先在仓库根 .env 配置后重试")

    doc = parse_file(SCRIPT_DIR / "samples" / "rag-guide.md")
    parents, children = build_parent_child(doc)

    print("=" * 72)
    print("Parent-Child Chunk 演示（bge-m3，1024 维）")
    print("=" * 72)
    print(f"parent 数：{len(parents)}；child 数：{len(children)}")
    for c in children:
        print(f"  child {c['child_id']} (parent={c['parent_id']}): {c['text']}")

    print("\n正在调用 bge-m3 向量化 child chunks ...")
    child_vectors = []
    for c in children:
        child_vectors.append(base.embed(c["text"]))

    question = "切分时要注意什么？"
    query_vector = base.embed(question)
    scored = []
    for c, vec in zip(children, child_vectors):
        scored.append((cosine(query_vector, vec), c))
    scored.sort(key=lambda x: x[0], reverse=True)

    print(f"\n问题：{question}")
    print("Child 检索 Top3：")
    for score, c in scored[:3]:
        print(f"  score={score:.4f} child={c['child_id']} parent={c['parent_id']} text={c['text']}")

    top_score, top_child = scored[0]
    parent = parents[top_child["parent_id"]]
    print(f"\n命中 child {top_child['child_id']}（score={top_score:.4f}），回填它的父块：")
    print(f"  parent_id={parent['parent_id']} heading={parent['heading']}")
    print(f"  父块正文（交给大模型）：{parent['text']}")
    print("\n说明：向量只索引小块，提升匹配精度；最终送给大模型的是父块，避免上下文不完整。")


if __name__ == "__main__":
    main()