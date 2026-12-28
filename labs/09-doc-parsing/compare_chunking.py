"""对比两种切分方式：固定窗口切分 vs 标题/段落结构化切分。

为了不依赖 tokenizer，这里用字符窗口简化模拟“固定 token 切分”：
  - 固定窗口：把全文拼成字符串后按固定长度硬切（这里 max_chars=120，overlap=20）；
  - 结构化切分：按解析出的 heading 段落块切，尽量保持段落完整，并带上 metadata。

运行：python labs/09-doc-parsing/compare_chunking.py
"""

from __future__ import annotations

import re

from parse_documents import parse_all


def fixed_chunks(doc: dict, max_chars: int = 120, overlap: int = 20) -> list[dict]:
    """固定窗口切分：看不到标题结构，metadata 只有 source/type。"""
    full_text = "\n\n".join(b["text"] for b in doc["blocks"])
    chunks = []
    start = 0
    idx = 0
    while start < len(full_text):
        end = min(start + max_chars, len(full_text))
        chunks.append({
            "chunk_id": idx,
            "text": full_text[start:end],
            "metadata": {"source": doc["source"], "type": doc["type"]},
        })
        idx += 1
        if end == len(full_text):
            break
        start = end - overlap
    return chunks


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """超长段落按句子边界切，避免在句子中间截断。"""
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[。！？.!?])", text)
    parts: list[str] = []
    current = ""
    for sent in sentences:
        if not sent.strip():
            continue
        if current and len(current) + len(sent) > max_chars:
            parts.append(current.strip())
            current = sent
        else:
            current += sent
    if current.strip():
        parts.append(current.strip())
    return parts


def structured_chunks(doc: dict, max_chars: int = 180) -> list[dict]:
    """结构化切分：同一 heading 下合并短段落，超长段落按句子边界切，保留 metadata。"""
    chunks: list[dict] = []

    # 先按 heading 分组，保留 page（PDF）
    groups: list[dict] = []
    for block in doc["blocks"]:
        key = (block["heading"], block["page"])
        if groups and (groups[-1]["heading"], groups[-1]["page"]) == key:
            groups[-1]["texts"].append(block["text"])
        else:
            groups.append({
                "heading": block["heading"],
                "page": block["page"],
                "texts": [block["text"]],
            })

    idx = 0
    for group in groups:
        merged = "\n".join(group["texts"])
        # 如果一节太长，再按句子边界切；短节保持完整
        for piece in _split_long_text(merged, max_chars):
            metadata = {
                "source": doc["source"],
                "type": doc["type"],
                "heading": group["heading"],
                "page": group["page"],
            }
            chunks.append({"chunk_id": idx, "text": piece.strip(), "metadata": metadata})
            idx += 1
    return chunks


def main() -> None:
    docs = parse_all()
    for doc in docs:
        fixed = fixed_chunks(doc)
        structured = structured_chunks(doc)
        with_heading = sum(1 for c in structured if c["metadata"].get("heading"))
        with_page = sum(1 for c in structured if c["metadata"].get("page") is not None)
        print("\n" + "=" * 72)
        print(f"{doc['source']} ({doc['type']})")
        print(f"固定窗口：{len(fixed)} 块；结构化：{len(structured)} 块 "
              f"(带 heading {with_heading}，带 page {with_page})")

        print("\n-- 固定窗口前 2 块 --")
        for c in fixed[:2]:
            print(f"[{c['chunk_id']}] metadata={c['metadata']}")
            print(f"  {c['text'].replace(chr(10), ' / ')[:130]}")

        print("\n-- 结构化前 2 块 --")
        for c in structured[:2]:
            print(f"[{c['chunk_id']}] metadata={c['metadata']}")
            print(f"  {c['text'].replace(chr(10), ' / ')[:130]}")


if __name__ == "__main__":
    main()