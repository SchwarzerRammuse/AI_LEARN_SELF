"""9.3-2 Multi-Query：让 LLM 生成多个同义查询，分别召回，再用 RRF 融合。

对比：
  - 基线：原问题一次向量召回
  - Multi-Query：原问题 + 3 个 LLM 生成的改写查询，各自向量召回，RRF(k=60) 融合

运行：python labs/11-query-optimize/multi_query.py
前提：Qdrant 服务端已启动；仓库根 .env 配好 EMBEDDING_API_KEY、LLM_API_KEY。
"""

from __future__ import annotations

import re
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
    rrf_fuse,
    search_ids,
)

MULTI_QUERY_SYSTEM = """你是 RAG 多查询生成助手。
针对用户问题，生成 3 个语义等价、但措辞或切入角度不同的中文检索查询，用来提高向量召回覆盖面。
要求：
1. 保留专有名词、英文缩写、符号（如 @Tool、@RAG、Spring AI、DeepSeek、embedding）不变；
2. 不要改变原问题的核心意图，不要添加原问题没有的限定条件；
3. 每行只输出一个查询，不要编号，不要解释。"""


def generate_variants(question: str) -> tuple[list[str], dict]:
    text, usage = chat(MULTI_QUERY_SYSTEM, f"原问题：{question}\n3 个改写查询（每行一个）：")
    variants: list[str] = []
    for line in text.splitlines():
        # 去掉模型偶尔带上的 "- " / "1. " / "1、" 等前缀
        clean = re.sub(r"^(?:[-*•]|\d+[.、)）])\s*", "", line.strip()).strip()
        if not clean or clean == question or clean in variants:
            continue
        variants.append(clean)
    return variants[:3], usage


def main() -> None:
    client, chunks = ensure_collection()
    questions = load_questions()

    before_summary = init_summary()
    after_summary = init_summary()
    before_ms: list[float] = []
    after_ms: list[float] = []
    llm_ms: list[float] = []
    total_tokens = 0
    samples: list[tuple[str, str, list[str]]] = []
    changed_cases: list[tuple[str, str, list[str], list[str], list[str]]] = []

    for item in questions:
        qid = item["id"]
        question = item["question"]
        expected = set(item["expected_ids"])
        limit = len(chunks)

        # 基线：原问题一次召回
        t0 = time.perf_counter()
        before_ids = search_ids(client, base.embed(question), limit=limit)
        before_ms.append((time.perf_counter() - t0) * 1000)
        collect(before_summary, calc_metrics(before_ids, expected, KS))

        # Multi-Query：原问题 + 多个改写，各路召回后 RRF 融合
        t0 = time.perf_counter()
        variants, usage = generate_variants(question)
        t_llm = time.perf_counter()
        rankings = [before_ids]  # 原问题这一路直接复用上面的结果
        for variant in variants:
            rankings.append(search_ids(client, base.embed(variant), limit=limit))
        after_ids = rrf_fuse(rankings, k=60)
        t_end = time.perf_counter()
        llm_ms.append((t_llm - t0) * 1000)
        after_ms.append((t_end - t0) * 1000)
        total_tokens += int(usage.get("total_tokens", 0))

        collect(after_summary, calc_metrics(after_ids, expected, KS))
        if len(samples) < 3:
            samples.append((qid, question, variants))
        if before_ids[:3] != after_ids[:3]:
            changed_cases.append((qid, question, variants, before_ids[:3], after_ids[:3]))

    print("================ Multi-Query 生成示例 ================")
    for qid, question, variants in samples:
        print(f"[{qid}] 原问题：{question}")
        for i, variant in enumerate(variants, 1):
            print(f"      变体{i}：{variant}")

    print_summary("基线（原问题单路召回）", before_summary)
    print_summary("Multi-Query（原问题 + 变体，RRF 融合）", after_summary)

    print("\n================ 前 3 名发生变化的题目 ================")
    for qid, question, variants, before_top3, after_top3 in changed_cases[:6]:
        print(f"\n[{qid}] {question}")
        for i, variant in enumerate(variants, 1):
            print(f"  变体{i}：{variant}")
        print(f"  融合前 Top3: {before_top3}")
        print(f"  融合后 Top3: {after_top3}")
    if len(changed_cases) > 6:
        print(f"\n... 其余 {len(changed_cases) - 6} 道变化题略")

    print("\n================ 耗时与成本（单题平均） ================")
    print(f"  基线（1 次 embedding + 1 次 Qdrant）：{statistics.mean(before_ms):.2f} ms")
    print(f"  Multi-Query（LLM + 1+N 次 embedding/检索 + RRF）：{statistics.mean(after_ms):.2f} ms（其中 LLM 约 {statistics.mean(llm_ms):.2f} ms）")
    print(f"  14 题生成变体 LLM 总 token：{total_tokens}")
    print("  注意：Multi-Query 能覆盖不同措辞带来的召回差异，但 LLM 调用、embedding 次数和检索次数都会增加；变体跑偏也会引入噪声。")


if __name__ == "__main__":
    main()