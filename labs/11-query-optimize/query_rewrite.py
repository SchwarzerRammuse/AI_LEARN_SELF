"""9.3-1 Query Rewrite：用 LLM 把口语化问题改写成语义更完整的检索查询。

对比：
  - 基线：原问题 -> bge-m3 -> Qdrant 向量召回
  - 改写：原问题 -> DeepSeek 改写 -> bge-m3 -> Qdrant 向量召回

运行：python labs/11-query-optimize/query_rewrite.py
前提：Qdrant 服务端已启动；仓库根 .env 配好 EMBEDDING_API_KEY、LLM_API_KEY。
"""

from __future__ import annotations

import statistics
import time

from common import (
    KS,
    base,
    calc_metrics,
    chat,
    collect,
    ensure_collection,
    init_summary,
    load_questions,
    print_summary,
    search_ids,
)

REWRITE_SYSTEM = """你是 RAG 检索查询改写助手。
把用户问题改写成一个语义完整、适合向量检索的中文查询。
要求：
1. 保留专有名词、英文缩写、符号（如 @Tool、@ToolParam、Spring AI、RAG、DeepSeek、embedding）不变；
2. 补全口语里省略的主语或上下文，但不要添加原问题没有的限定条件；
3. 只输出改写后的查询本身，不要解释，不要编号，不要引号。"""


def rewrite_query(question: str) -> tuple[str, dict]:
    text, usage = chat(REWRITE_SYSTEM, f"原问题：{question}\n改写后的查询：")
    # 只取第一行，防止模型偶尔多输出解释
    rewritten = text.splitlines()[0].strip().strip('"“”')
    return rewritten, usage


def main() -> None:
    client, chunks = ensure_collection()
    questions = load_questions()

    before_summary = init_summary()
    after_summary = init_summary()
    before_ms: list[float] = []
    after_ms: list[float] = []
    llm_ms: list[float] = []
    total_tokens = 0
    samples: list[tuple[str, str, str]] = []
    changed_cases: list[tuple[str, str, str, list[str], list[str]]] = []

    for item in questions:
        qid = item["id"]
        question = item["question"]
        expected = set(item["expected_ids"])

        # 基线：原问题 embedding + Qdrant 检索
        t0 = time.perf_counter()
        before_ids = search_ids(client, base.embed(question), limit=len(chunks))
        before_ms.append((time.perf_counter() - t0) * 1000)
        collect(before_summary, calc_metrics(before_ids, expected, KS))

        # 改写：LLM 改写 + 改写后 embedding + Qdrant 检索
        t0 = time.perf_counter()
        rewritten, usage = rewrite_query(question)
        t_llm = time.perf_counter()
        after_ids = search_ids(client, base.embed(rewritten), limit=len(chunks))
        t_end = time.perf_counter()
        llm_ms.append((t_llm - t0) * 1000)
        after_ms.append((t_end - t0) * 1000)
        total_tokens += int(usage.get("total_tokens", 0))

        collect(after_summary, calc_metrics(after_ids, expected, KS))
        if len(samples) < 3:
            samples.append((qid, question, rewritten))
        if before_ids[:3] != after_ids[:3]:
            changed_cases.append((qid, question, rewritten, before_ids[:3], after_ids[:3]))

    print("================ Query Rewrite 示例 ================")
    for qid, question, rewritten in samples:
        print(f"[{qid}] 原问题：{question}")
        print(f"      改写后：{rewritten}")

    print_summary("无改写（原问题 Qdrant 召回）", before_summary)
    print_summary("有改写（LLM 改写后 Qdrant 召回）", after_summary)

    print("\n================ 前 3 名发生变化的题目 ================")
    for qid, question, rewritten, before_top3, after_top3 in changed_cases[:6]:
        print(f"\n[{qid}] {question}")
        print(f"  改写后：{rewritten}")
        print(f"  改写前 Top3: {before_top3}")
        print(f"  改写后 Top3: {after_top3}")
    if len(changed_cases) > 6:
        print(f"\n... 其余 {len(changed_cases) - 6} 道变化题略")

    print("\n================ 耗时与成本（单题平均） ================")
    print(f"  基线（embedding + Qdrant）：{statistics.mean(before_ms):.2f} ms")
    print(f"  改写（LLM + embedding + Qdrant）：{statistics.mean(after_ms):.2f} ms（其中 LLM 约 {statistics.mean(llm_ms):.2f} ms）")
    print(f"  14 题改写 LLM 总 token：{total_tokens}")
    print("  注意：改写会让每次查询多一次 LLM 调用，延迟和成本都会上升；改写也可能引入原问题没有的限定，导致跑偏。")


if __name__ == "__main__":
    main()