"""9.5 评测升级与回归：固定 30 题评测集，对比「朴素生成」和「9.4 受控生成」。

评测内容：
  1. 检索指标：25 道有答案题（21 单切片 + 4 跨切片）上的 Hit@k / Recall@k / MRR@k；
  2. 答案指标：
     - LLM judge：relevance（1-5）、faithfulness（1-5）、citation_correct（0/1）；
     - 规则后检：回答里的 [资料N] 编号是否合法；
     - 有答案题的误拒答率；
     - 5 道无答案题的拒答率。
  3. 两种链路对比（同一批评测数据、同一模型）：
     - naive：Top3 原文直接拼上下文，普通 prompt，无阈值/无引用/无拒答要求；
     - guarded：9.4 的阈值过滤 + 去重 + token 预算 + 编号引用 + 严格 prompt + 两层拒答。

运行：python labs/13-eval-upgrade/run_eval.py
前提：Qdrant 服务端已启动；仓库根 .env 配好 EMBEDDING_API_KEY、LLM_API_KEY。
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
QUERY_LAB_DIR = SCRIPT_DIR.parent / "11-query-optimize"
ANSWER_LAB_DIR = SCRIPT_DIR.parent / "12-context-answer"
sys.path.insert(0, str(QUERY_LAB_DIR))
sys.path.insert(0, str(ANSWER_LAB_DIR))

import common as qopt  # noqa: E402
import answer_demo as guarded_demo  # noqa: E402
from context_builder import build_context  # noqa: E402
from judge import is_refusal, judge_answer  # noqa: E402

EVAL_SET_FILE = SCRIPT_DIR / "eval-set-v2.json"
REPORT_FILE = SCRIPT_DIR / "report-v2.json"
KS = [1, 3, 5]
RETRIEVE_LIMIT = 5
ANSWER_K = 3

NAIVE_SYSTEM = "你是一个乐于助人的助手，请根据提供的资料回答问题。"
NO_HIT_ANSWER = guarded_demo.NO_HIT_ANSWER
SIMILARITY_THRESHOLD = guarded_demo.SIMILARITY_THRESHOLD
MAX_CONTEXT_TOKENS = guarded_demo.MAX_CONTEXT_TOKENS


def search_hits(client, question: str, limit: int = RETRIEVE_LIMIT) -> list[dict]:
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


def generate_naive(question: str, hits: list[dict]) -> tuple[str, str]:
    """朴素链路：Top3 原文直接拼接，没有阈值、引用和拒答约束。"""
    context_text = "\n\n".join(h["content"] for h in hits[:ANSWER_K])
    user_prompt = f"【资料】\n{context_text}\n\n【问题】\n{question}\n请回答问题。"
    answer, _usage = qopt.chat(NAIVE_SYSTEM, user_prompt, temperature=0.0)
    return answer, context_text


def generate_guarded(question: str, hits: list[dict]) -> dict:
    """受控链路：相似度阈值 + 过滤低分 + 去重 + token 预算 + 编号引用 + 严格 prompt。"""
    if not hits or hits[0]["score"] < SIMILARITY_THRESHOLD:
        return {
            "answer": NO_HIT_ANSWER,
            "context_text": "",
            "context_slice_ids": [],
            "context_tokens": 0,
            "truncated": False,
            "llm_called": False,
        }

    relevant_hits = [h for h in hits[:ANSWER_K] if h["score"] >= SIMILARITY_THRESHOLD]
    context = build_context(relevant_hits, max_tokens=MAX_CONTEXT_TOKENS)
    if not context["items"]:
        return {
            "answer": NO_HIT_ANSWER,
            "context_text": "",
            "context_slice_ids": [],
            "context_tokens": 0,
            "truncated": context["truncated"],
            "llm_called": False,
        }

    user_prompt = (
        f"【参考资料】\n{context['text']}\n\n"
        f"【用户问题】\n{question}\n\n"
        "请严格根据参考资料回答，并用 [资料N] 标注引用；资料不足时直接说明。"
    )
    answer, _usage = qopt.chat(guarded_demo.SYSTEM_PROMPT, user_prompt, temperature=0.0)
    return {
        "answer": answer,
        "context_text": context["text"],
        "context_slice_ids": [item["slice_id"] for item in context["items"]],
        "context_tokens": context["context_tokens"],
        "truncated": context["truncated"],
        "llm_called": True,
    }


def rule_citation_valid(answer: str, context_item_count: int) -> int:
    """规则后检：回答里是否用了 [资料N]，且所有编号都在实际进入上下文的范围内。"""
    nums = [int(n) for n in guarded_demo.CITATION_RE.findall(answer or "")]
    if not nums:
        return 0
    return 1 if all(1 <= n <= context_item_count for n in nums) else 0


def mean_or_none(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def main() -> None:
    items = json.loads(EVAL_SET_FILE.read_text(encoding="utf-8"))
    client, _chunks = qopt.ensure_collection()

    retrieval_summary = qopt.init_summary()
    report_items: list[dict] = []
    started = time.perf_counter()

    for index, item in enumerate(items, 1):
        qid = item["id"]
        kind = item["kind"]
        question = item["question"]
        expected = set(item["expected_ids"])

        hits = search_hits(client, question, limit=RETRIEVE_LIMIT)
        if expected:
            qopt.collect(retrieval_summary, qopt.calc_metrics([h["slice_id"] for h in hits], expected, KS))

        answer_naive, context_naive = generate_naive(question, hits)
        guarded_result = generate_guarded(question, hits)
        guarded_context = guarded_result.pop("context_text")

        judge_naive = None
        judge_guarded = None
        if expected:  # 只有有答案题才评答案质量；无答案题看是否拒答
            judge_naive = judge_answer(question, context_naive, answer_naive)
            judge_guarded = judge_answer(question, guarded_context, guarded_result["answer"])

        # 规则引用检查：naive 没有资料编号，按 0 计；guarded 按实际进入上下文的资料数检查
        naive_citation_valid = rule_citation_valid(answer_naive, 0)
        guarded_citation_valid = rule_citation_valid(
            guarded_result["answer"], len(guarded_result["context_slice_ids"])
        )

        row = {
            "id": qid,
            "kind": kind,
            "question": question,
            "expected_ids": item["expected_ids"],
            "hits": [{"slice_id": h["slice_id"], "score": round(h["score"], 4)} for h in hits],
            "naive": {
                "answer": answer_naive,
                "refused": is_refusal(answer_naive),
                "rule_citation_valid": naive_citation_valid,
                "judge": judge_naive,
            },
            "guarded": {
                **guarded_result,
                "refused": is_refusal(guarded_result["answer"]),
                "rule_citation_valid": guarded_citation_valid,
                "judge": judge_guarded,
            },
        }
        report_items.append(row)
        print(f"[{index:02d}/{len(items)}] {qid} {kind} done", flush=True)

    answerable = [r for r in report_items if r["kind"] != "unanswerable"]
    unanswerable = [r for r in report_items if r["kind"] == "unanswerable"]

    retrieval_metrics = {}
    for k in KS:
        s = retrieval_summary[k]
        retrieval_metrics[f"k={k}"] = {
            "hit": statistics.mean(s["hit"]),
            "recall": statistics.mean(s["recall"]),
            "mrr": statistics.mean(s["mrr"]),
        }

    answer_metrics: dict[str, dict] = {}
    for mode in ("naive", "guarded"):
        judged = [r[mode]["judge"] for r in answerable if r[mode]["judge"]]
        answer_metrics[mode] = {
            "relevance": mean_or_none([j["relevance"] for j in judged]),
            "faithfulness": mean_or_none([j["faithfulness"] for j in judged]),
            "citation_correct": mean_or_none([j["citation_correct"] for j in judged]),
            "rule_citation_valid_rate": statistics.mean(r[mode]["rule_citation_valid"] for r in answerable),
            "false_refusal_rate": statistics.mean(1.0 if r[mode]["refused"] else 0.0 for r in answerable),
            "unanswerable_refusal_rate": statistics.mean(1.0 if r[mode]["refused"] else 0.0 for r in unanswerable),
            "judge_missing": sum(1 for j in judged if j["relevance"] is None),
        }

    report = {
        "meta": {
            "eval_set": EVAL_SET_FILE.name,
            "total": len(items),
            "single": sum(1 for r in report_items if r["kind"] == "single"),
            "multi": sum(1 for r in report_items if r["kind"] == "multi"),
            "unanswerable": len(unanswerable),
            "elapsed_sec": round(time.perf_counter() - started, 2),
        },
        "retrieval_metrics_on_answerable": retrieval_metrics,
        "answer_metrics": answer_metrics,
        "items": report_items,
    }
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n================ 评测集 ================")
    print(f"总题数 {report['meta']['total']}：单切片 {report['meta']['single']}，跨切片 {report['meta']['multi']}，无答案 {report['meta']['unanswerable']}")
    print("\n================ 检索指标（25 道有答案题） ================")
    print("  k | Hit@k  | Recall@k | MRR@k")
    for k in KS:
        m = retrieval_metrics[f"k={k}"]
        print(f"  {k:>2} | {m['hit']:>6.1%} | {m['recall']:>7.1%} | {m['mrr']:>5.3f}")

    print("\n================ 答案指标：naive vs guarded ================")
    print("  指标                         naive      guarded")
    n, g = answer_metrics["naive"], answer_metrics["guarded"]
    print(f"  relevance (1-5)              {n['relevance']:.3f}      {g['relevance']:.3f}")
    print(f"  faithfulness (1-5)           {n['faithfulness']:.3f}      {g['faithfulness']:.3f}")
    print(f"  citation_correct (0-1, judge) {n['citation_correct']:.3f}      {g['citation_correct']:.3f}")
    print(f"  规则引用合法率                {n['rule_citation_valid_rate']:.1%}      {g['rule_citation_valid_rate']:.1%}")
    print(f"  有答案题误拒答率              {n['false_refusal_rate']:.1%}      {g['false_refusal_rate']:.1%}")
    print(f"  无答案题拒答率                {n['unanswerable_refusal_rate']:.1%}      {g['unanswerable_refusal_rate']:.1%}")
    print(f"  judge 解析失败数              {n['judge_missing']}          {g['judge_missing']}")
    print(f"\n报告已写入：{REPORT_FILE}（耗时 {report['meta']['elapsed_sec']} s）")


if __name__ == "__main__":
    main()