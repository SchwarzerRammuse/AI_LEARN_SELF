"""9.3-3 HyDE（Hypothetical Document Embeddings）：先生成假设答案，再用假设答案去检索。

流程：
  - 基线：原问题 -> bge-m3 -> Qdrant 向量召回
  - HyDE：原问题 -> DeepSeek 生成一段“假设的知识库答案”
          -> 对假设答案做 bge-m3 向量化 -> Qdrant 向量召回

注意：假设答案可能有事实错误，它只用来生成查询向量，绝不作为最终回答内容。

运行：python labs/11-query-optimize/hyde.py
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

HYDE_SYSTEM = """你是 RAG HyDE 假设文档生成助手。
请针对用户问题，写一段 120–180 字的中文技术文档段落，风格像知识库里的答案。
要求：
1. 尽量覆盖该问题在技术文档中可能出现的专有名词、英文缩写和关键表述；
2. 直接输出段落本身，不要标题、不要分点、不要解释；
3. 这段内容只是“假设答案”，只用于向量检索，不要求完全准确。"""


def generate_hypothetical_doc(question: str) -> tuple[str, dict]:
    text, usage = chat(HYDE_SYSTEM, f"用户问题：{question}\n假设的知识库段落：")
    return text.replace("\n", " ").strip(), usage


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
        limit = len(chunks)

        # 基线：原问题 embedding + Qdrant 检索
        t0 = time.perf_counter()
        before_ids = search_ids(client, base.embed(question), limit=limit)
        before_ms.append((time.perf_counter() - t0) * 1000)
        collect(before_summary, calc_metrics(before_ids, expected, KS))

        # HyDE：LLM 生成假设答案 + 假设答案 embedding + Qdrant 检索
        t0 = time.perf_counter()
        hypothetical_doc, usage = generate_hypothetical_doc(question)
        t_llm = time.perf_counter()
        after_ids = search_ids(client, base.embed(hypothetical_doc), limit=limit)
        t_end = time.perf_counter()
        llm_ms.append((t_llm - t0) * 1000)
        after_ms.append((t_end - t0) * 1000)
        total_tokens += int(usage.get("total_tokens", 0))

        collect(after_summary, calc_metrics(after_ids, expected, KS))
        if len(samples) < 2:
            samples.append((qid, question, hypothetical_doc))
        if before_ids[:3] != after_ids[:3]:
            changed_cases.append((qid, question, hypothetical_doc, before_ids[:3], after_ids[:3]))

    print("================ HyDE 假设答案示例 ================")
    for qid, question, hypothetical_doc in samples:
        print(f"[{qid}] 原问题：{question}")
        print(f"      假设答案：{hypothetical_doc}")

    print_summary("基线（原问题 Qdrant 召回）", before_summary)
    print_summary("HyDE（假设答案向量 Qdrant 召回）", after_summary)

    print("\n================ 前 3 名发生变化的题目 ================")
    for qid, question, hypothetical_doc, before_top3, after_top3 in changed_cases[:6]:
        print(f"\n[{qid}] {question}")
        print(f"  假设答案：{hypothetical_doc[:160]}...")
        print(f"  HyDE 前 Top3: {before_top3}")
        print(f"  HyDE 后 Top3: {after_top3}")
    if len(changed_cases) > 6:
        print(f"\n... 其余 {len(changed_cases) - 6} 道变化题略")

    print("\n================ 耗时与成本（单题平均） ================")
    print(f"  基线（embedding + Qdrant）：{statistics.mean(before_ms):.2f} ms")
    print(f"  HyDE（LLM + embedding + Qdrant）：{statistics.mean(after_ms):.2f} ms（其中 LLM 约 {statistics.mean(llm_ms):.2f} ms）")
    print(f"  14 题生成假设文档 LLM 总 token：{total_tokens}")
    print("  注意：HyDE 用假设答案的语义去撞真实文档，对短问题/口语问题可能有效；但假设答案可能编造事实，只能用于检索，不能直接当答案。")


if __name__ == "__main__":
    main()