"""9.4 生成质量、引用与上下文管理演示（真实 Qdrant + bge-m3 + DeepSeek）。

覆盖四类问题：
  1. 有答案：正常检索 -> 构造带编号上下文 -> LLM 回答并标注引用；
  2. 跨切片综合：多个片段进入上下文，回答需要引用多个来源；
  3. 无答案（域外）：Top1 相似度低于阈值，直接拒答，不调用 LLM；
  4. 无答案（域内但资料没写）：相似度够高会送进 LLM，靠 system prompt 要求“资料不足就拒答”。

运行：
  python labs/12-context-answer/answer_demo.py
  python labs/12-context-answer/answer_demo.py --show-context   # 同时打印拼好的上下文
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
QUERY_LAB_DIR = SCRIPT_DIR.parent / "11-query-optimize"
EVAL_DIR = SCRIPT_DIR.parent / "07-rag-eval"
sys.path.insert(0, str(QUERY_LAB_DIR))
sys.path.insert(0, str(EVAL_DIR))

import common as qopt  # noqa: E402  （复用 Qdrant 集合、bge-m3 embedding、DeepSeek chat）
from context_builder import build_context, format_citations  # noqa: E402

RETRIEVE_K = 3
MAX_CONTEXT_TOKENS = 450
# 相似度阈值只是演示值：真实项目必须用自己的评测集标定（不同 embedding/语料分布不同）
SIMILARITY_THRESHOLD = 0.55

SYSTEM_PROMPT = """你是一个严格基于资料回答问题的 RAG 助手。
必须遵守：
1. 只能根据【参考资料】中的内容回答，不能使用资料以外的知识，不能编造。
2. 每个结论后面用 [资料N] 标注引用，N 是资料编号，例如 [资料1]；用了多份资料就都标上。
3. 如果参考资料不足以回答问题，直接回答“资料不足，无法回答”，并说明缺少什么信息；不要猜测。
4. 回答简洁、准确，使用中文。"""

NO_HIT_ANSWER = "资料不足，无法回答：知识库中没有找到与问题相关的资料。"
CITATION_RE = re.compile(r"\[资料(\d+)\]")

QUESTIONS = [
    {"id": "D1", "type": "有答案", "question": "RAG和微调有什么区别？"},
    {"id": "D2", "type": "跨切片综合", "question": "RAG 标准流程是什么，和微调有什么区别？"},
    {"id": "D3", "type": "无答案（低相似度，阈值兜底）", "question": "公司年假有几天？"},
    {"id": "D4", "type": "无答案（域内但资料没写，靠 prompt 拒答）", "question": "Spring AI 的默认模型是什么？"},
]


def search_hits(client, question: str, limit: int = RETRIEVE_K) -> list[dict]:
    """问题 embedding -> Qdrant 检索 -> 带 score/source/content 的 hits。"""
    result = client.query_points(
        collection_name=qopt.COLLECTION,
        query=qopt.base.embed(question),
        limit=limit,
        with_payload=True,
    )
    return [
        {
            "slice_id": p.payload["slice_id"],
            "source": p.payload["source"],
            "content": p.payload["content"],
            "score": float(p.score),
        }
        for p in result.points
    ]


def check_citations(answer: str, item_count: int) -> dict:
    """检查回答里 [资料N] 的编号是否都落在实际进入上下文的范围内。"""
    cited = [int(n) for n in CITATION_RE.findall(answer)]
    invalid = sorted({n for n in cited if n < 1 or n > item_count})
    return {
        "cited": sorted(set(cited)),
        "invalid": invalid,
        "has_citation": bool(cited),
    }


def answer_question(client, question: str, show_context: bool = False) -> dict:
    hits = search_hits(client, question)
    if not hits or hits[0]["score"] < SIMILARITY_THRESHOLD:
        return {
            "hits": hits,
            "llm_called": False,
            "context": None,
            "answer": NO_HIT_ANSWER,
            "citation_check": None,
            "reason": f"Top1 相似度 {hits[0]['score']:.3f} < 阈值 {SIMILARITY_THRESHOLD}" if hits else "无召回结果",
        }

    relevant_hits = [hit for hit in hits if hit["score"] >= SIMILARITY_THRESHOLD]
    if not relevant_hits:
        return {
            "hits": hits,
            "llm_called": False,
            "context": None,
            "answer": NO_HIT_ANSWER,
            "citation_check": None,
            "reason": f"所有候选都低于阈值 {SIMILARITY_THRESHOLD}",
        }

    context = build_context(relevant_hits, max_tokens=MAX_CONTEXT_TOKENS)
    if not context["items"]:
        return {
            "hits": hits,
            "llm_called": False,
            "context": context,
            "answer": NO_HIT_ANSWER,
            "citation_check": None,
            "reason": "上下文预算为空，无法构造资料",
        }

    user_prompt = (
        f"【参考资料】\n{context['text']}\n\n"
        f"【用户问题】\n{question}\n\n"
        "请严格根据参考资料回答，并用 [资料N] 标注引用；资料不足时直接说明。"
    )
    if show_context:
        print("---- 拼好的上下文 ----")
        print(context["text"])
        print("---- 上下文结束 ----")
    answer, usage = qopt.chat(SYSTEM_PROMPT, user_prompt, temperature=0.0)
    return {
        "hits": hits,
        "llm_called": True,
        "context": context,
        "answer": answer,
        "citation_check": check_citations(answer, len(context["items"])),
        "usage": usage,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--show-context", action="store_true", help="打印每个问题拼好的上下文")
    args = parser.parse_args()

    client, _chunks = qopt.ensure_collection()

    for item in QUESTIONS:
        print("\n" + "=" * 72)
        print(f"[{item['id']}] {item['type']}：{item['question']}")
        result = answer_question(client, item["question"], show_context=args.show_context)

        print("检索 Top3：")
        for hit in result["hits"]:
            print(f"  {hit['slice_id']}  score={hit['score']:.4f}  source={hit['source']}")

        context = result["context"]
        if context:
            print(f"上下文：{context['context_tokens']}/{MAX_CONTEXT_TOKENS} token，"
                  f"使用 {len(context['items'])} 条资料，truncated={context['truncated']}")
            print(format_citations(context["items"]))

        print(f"是否调用 LLM：{result['llm_called']}")
        if not result["llm_called"]:
            print(f"拦截原因：{result['reason']}")
        print(f"回答：{result['answer']}")
        if result["citation_check"]:
            print(f"引用检查：{result['citation_check']}")


if __name__ == "__main__":
    main()