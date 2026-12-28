"""9.4 上下文构造器（Context Builder）：去重、格式化引用编号、按 token 预算裁剪。

设计目标：
  1. 只把检索命中的片段拼进上下文，不拼接无关文档；
  2. 给每个片段编号（【资料1】、【资料2】...），带上 source/slice_id，方便引用可追溯；
  3. 用 tiktoken cl100k_base 精确计算 token，超过 max_tokens 时截断最后一个片段或停止加入；
  4. 生产里通常按分数从高到低放入；若上下文很长，还要注意“中间信息容易被模型忽略”，关键资料尽量放前/后。

运行自测：python labs/12-context-answer/context_builder.py
"""

from __future__ import annotations

import tiktoken

ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text))


def _header(index: int, hit: dict) -> str:
    return f"【资料{index}】来源：{hit['source']}｜切片：{hit['slice_id']}\n"


def build_context(hits: list[dict], max_tokens: int = 450) -> dict:
    """把检索 hits 拼成带引用编号的上下文，并保证总 token 不超过 max_tokens。

    参数 hits 每项需要包含：
      slice_id, source, content, score（按 score 从高到低排好）。
    返回：
      {"text": 上下文字符串, "items": 实际进入上下文的资料列表,
       "context_tokens": 实际 token 数, "truncated": 是否发生截断}
    """
    # 按 slice_id 去重：同一片段被多路召回时只保留第一次（分数最高）的
    unique: list[dict] = []
    seen: set[str] = set()
    for hit in hits:
        slice_id = hit["slice_id"]
        if slice_id in seen:
            continue
        seen.add(slice_id)
        unique.append(hit)

    blocks: list[str] = []
    items: list[dict] = []
    truncated = False

    for hit in unique:
        index = len(items) + 1
        header = _header(index, hit)
        full_block = header + hit["content"]

        candidate_text = "\n\n".join(blocks + [full_block])
        if count_tokens(candidate_text) <= max_tokens:
            blocks.append(full_block)
            items.append({
                "citation": index,
                "slice_id": hit["slice_id"],
                "source": hit["source"],
                "score": hit.get("score"),
                "truncated": False,
                "tokens": count_tokens(full_block),
            })
            continue

        # 完整放不下：用剩余预算截断这个片段；如果剩余预算连标题都放不下就停止
        base_text = "\n\n".join(blocks)
        sep = "\n\n" if blocks else ""
        remaining = max_tokens - count_tokens(base_text + sep + header)
        if remaining <= 5:
            truncated = True
            break

        body_tokens = ENC.encode(hit["content"])[:remaining]
        body = ENC.decode(body_tokens).rstrip()
        candidate_text = base_text + sep + header + body
        # tokenizer 在 decode 边界上偶尔差 1 个 token，逐字符收一点保证不超预算
        while count_tokens(candidate_text) > max_tokens and body:
            body = body[:-1]
            candidate_text = base_text + sep + header + body

        if body:
            blocks.append(header + body)
            items.append({
                "citation": index,
                "slice_id": hit["slice_id"],
                "source": hit["source"],
                "score": hit.get("score"),
                "truncated": True,
                "tokens": count_tokens(header + body),
            })
        truncated = True
        break

    text = "\n\n".join(blocks)
    return {
        "text": text,
        "items": items,
        "context_tokens": count_tokens(text),
        "truncated": truncated,
    }


def format_citations(items: list[dict]) -> str:
    """把实际使用的资料列成清单，便于人工核对引用来源。"""
    lines = []
    for item in items:
        flag = "（已截断）" if item["truncated"] else ""
        lines.append(f"[资料{item['citation']}] {item['source']} / {item['slice_id']}{flag}")
    return "\n".join(lines)


if __name__ == "__main__":
    sample_hits = [
        {"slice_id": "rag.md-4", "source": "rag.md", "score": 0.79, "content": "RAG 不改模型，知识在外部，可随时增删，答案可溯源。微调改模型权重，成本高，知识写死进参数，难更新。"},
        {"slice_id": "rag.md-4", "source": "rag.md", "score": 0.77, "content": "重复命中的同一切片应该被去重。"},
        {"slice_id": "rag.md-2", "source": "rag.md", "score": 0.62, "content": "RAG 标准流程包括：加载文档、切分、向量化、存向量库、检索、生成。这一段故意写长一些，用来自测 token 预算耗尽时截断最后一个片段的效果。" * 6},
    ]
    result = build_context(sample_hits, max_tokens=120)
    print(result["text"])
    print("items:", result["items"])
    print("context_tokens:", result["context_tokens"], "truncated:", result["truncated"])