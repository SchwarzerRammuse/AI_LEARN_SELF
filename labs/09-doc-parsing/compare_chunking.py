"""对比两种切分方式：固定 token 窗口切分 vs 标题/段落结构化切分。

和主项目 Spring AI `TokenTextSplitter` 保持同一口径：使用 CL100K_BASE tokenizer
（这里用 Python 的 tiktoken 实现）来数 token，不再用字符长度近似。

  - 固定 token 窗口：把全文拼成字符串后按 80 token 硬切，overlap 15 token，
    不识别标题，metadata 只有 source/type；
  - 结构化切分：按解析出的 heading/page 段落块分组，尽量保持段落完整；
    超长时按句子边界合并，同时受 120 token 上限约束，并保留 heading/page metadata。

运行：python labs/09-doc-parsing/compare_chunking.py
依赖：tiktoken
"""

from __future__ import annotations

import re

import tiktoken

from parse_documents import parse_all

# 与主项目 TokenTextSplitter 默认借用的 CL100K tokenizer 一致
ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """统计一段文本有多少 token（近似 Java 里 tokenizer.encode(text).size()）。"""
    return len(ENC.encode(text))


def fixed_chunks(doc: dict, max_tokens: int = 80, overlap_tokens: int = 15) -> list[dict]:
    """固定 token 窗口切分：看不到标题结构，metadata 只有 source/type。"""
    full_text = "\n\n".join(b["text"] for b in doc["blocks"])
    token_ids = ENC.encode(full_text)
    chunks = []
    start = 0
    idx = 0
    step = max_tokens - overlap_tokens
    while start < len(token_ids):
        end = min(start + max_tokens, len(token_ids))
        text = ENC.decode(token_ids[start:end])
        chunks.append({
            "chunk_id": idx,
            "text": text,
            "tokens": end - start,
            "metadata": {"source": doc["source"], "type": doc["type"]},
        })
        idx += 1
        if end == len(token_ids):
            break
        start += step
    return chunks


def _split_sentences(text: str) -> list[str]:
    """按中英文句末标点切句，尽量不切断句子。"""
    return [s.strip() for s in re.split(r"(?<=[。！？.!?])", text) if s.strip()]


def _pack_by_tokens(text: str, max_tokens: int) -> list[str]:
    """按句子边界合并，保证每段不超过 max_tokens；单句超长时退化为 token 硬切。"""
    pieces: list[str] = []
    current = ""
    for sent in _split_sentences(text):
        candidate = (current + sent) if not current else (current + " " + sent)
        if count_tokens(candidate) <= max_tokens:
            current = candidate
        else:
            if current:
                pieces.append(current.strip())
            if count_tokens(sent) <= max_tokens:
                current = sent
            else:
                # 极端情况：一个句子本身超 token 上限，只能按 token 硬切兜底
                ids = ENC.encode(sent)
                for i in range(0, len(ids), max_tokens):
                    pieces.append(ENC.decode(ids[i:i + max_tokens]).strip())
                current = ""
    if current.strip():
        pieces.append(current.strip())
    return pieces


def structured_chunks(doc: dict, max_tokens: int = 120) -> list[dict]:
    """结构化切分：按 heading/page 分组，短段落合并，超长按句子边界 + token 上限切。"""
    chunks: list[dict] = []

    # 先按 (heading, page) 分组，保留 PDF 页码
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
        for piece in _pack_by_tokens(merged, max_tokens):
            metadata = {
                "source": doc["source"],
                "type": doc["type"],
                "heading": group["heading"],
                "page": group["page"],
            }
            chunks.append({
                "chunk_id": idx,
                "text": piece.strip(),
                "tokens": count_tokens(piece.strip()),
                "metadata": metadata,
            })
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
        print(
            f"固定 token 窗口（80/15）：{len(fixed)} 块；"
            f"结构化切分（<=120 token）：{len(structured)} 块 "
            f"(带 heading {with_heading}，带 page {with_page})"
        )

        print("\n-- 固定 token 窗口前 2 块 --")
        for c in fixed[:2]:
            print(f"[{c['chunk_id']}] tokens={c['tokens']} metadata={c['metadata']}")
            print(f"  {c['text'].replace(chr(10), ' / ')[:130]}")

        print("\n-- 结构化前 2 块 --")
        for c in structured[:2]:
            print(f"[{c['chunk_id']}] tokens={c['tokens']} metadata={c['metadata']}")
            print(f"  {c['text'].replace(chr(10), ' / ')[:130]}")


if __name__ == "__main__":
    main()