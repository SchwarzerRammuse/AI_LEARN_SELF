"""9.2 重排 Rerank：对比“仅向量召回”和“向量召回 + rerank”的检索效果。

链路（尽量贴近真实）：
  1. 用真实外部 bge-m3 把 7 个切片向量化，写入 Qdrant server 独立集合 rag_rerank_demo；
  2. 对 14 条评测问题：
     - 问题 -> bge-m3 -> query_points 召回候选（本 demo 数据只有 7 条，所以相当于取全量候选）；
     - 记录无 rerank 的 TopK 指标；
     - 把候选文本交给真实 rerank API（BAAI/bge-reranker-v2-m3）重新打分排序；
     - 记录有 rerank 的 TopK 指标；
  3. 对比 k=1/3/5 的 Hit@k、Recall@k、MRR@k，并记录 Qdrant 查询与 rerank 耗时。

运行：python labs/10-rerank/rerank_eval.py
前提：Qdrant 服务端已启动；仓库根 .env 配好 EMBEDDING_API_KEY。
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import requests
from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent / "07-rag-eval"
sys.path.insert(0, str(EVAL_DIR))
import eval as base  # noqa: E402

QDRANT_URL = "http://127.0.0.1:6333"
COLLECTION = "rag_rerank_demo"
CHUNKS_FILE = EVAL_DIR / "chunks_200_30.json"
EVAL_SET_FILE = EVAL_DIR / "eval-set.json"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


def rerank(query: str, documents: list[str], top_n: int) -> list[tuple[int, float]]:
    """调用 rerank API，返回 [(原候选下标, relevance_score), ...]，按分数从高到低。"""
    session = requests.Session()
    session.trust_env = False  # 和 eval.embed 一样绕开 Windows 系统代理坑
    resp = session.post(
        f"{base.EMBED_BASE_URL.rstrip('/')}/rerank",
        headers={
            "Authorization": f"Bearer {base.EMBED_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": RERANK_MODEL,
            "query": query,
            "documents": documents,
            "top_n": top_n,
        },
        timeout=60,
    )
    resp.raise_for_status()
    results = resp.json()["results"]
    ranked = [(int(item["index"]), float(item.get("relevance_score", 0.0))) for item in results]
    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked


def build_collection(client: QdrantClient) -> list[dict]:
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    print(f"正在用 bge-m3 向量化 {len(chunks)} 个切片 ...")
    points = []
    for idx, chunk in enumerate(chunks):
        points.append(models.PointStruct(
            id=idx,
            vector=base.embed(chunk["content"]),
            payload={
                "slice_id": chunk["id"],
                "source": chunk["source"],
                "content": chunk["content"],
            },
        ))
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
    )
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    print(f"Qdrant collection={COLLECTION} 写入完成：{len(points)} points")
    return chunks


def calc_metrics(ranked_ids: list[str], expected: set[str], ks: list[int]) -> dict[int, tuple[float, float, float]]:
    result = {}
    for k in ks:
        top_ids = ranked_ids[:k]
        matched = [rid for rid in top_ids if rid in expected]
        hit = 1.0 if matched else 0.0
        recall = len(set(top_ids) & expected) / len(expected)
        rr = 0.0
        for rank, rid in enumerate(top_ids, 1):
            if rid in expected:
                rr = 1.0 / rank
                break
        result[k] = (hit, recall, rr)
    return result


def print_overall(title: str, summary: dict[int, dict[str, list[float]]], ks: list[int]) -> None:
    print(f"\n================ {title} ================")
    print("  k | Hit@k  | Recall@k | MRR@k")
    print("  --+--------+----------+------")
    for k in ks:
        s = summary[k]
        print(
            f"  {k:>2} | {statistics.mean(s['hit']):>6.1%} | "
            f"{statistics.mean(s['recall']):>7.1%} | {statistics.mean(s['mrr']):>5.3f}"
        )


def main() -> None:
    if not base.EMBED_API_KEY:
        raise SystemExit("缺少 EMBEDDING_API_KEY：请先在仓库根 .env 配置后重试")

    ks = [1, 3, 5]
    questions = json.loads(EVAL_SET_FILE.read_text(encoding="utf-8"))
    client = QdrantClient(url=QDRANT_URL, timeout=30)
    build_collection(client)

    before_summary = {k: {"hit": [], "recall": [], "mrr": []} for k in ks}
    after_summary = {k: {"hit": [], "recall": [], "mrr": []} for k in ks}
    qdrant_ms_list = []
    rerank_ms_list = []
    changed_cases = []

    for item in questions:
        qid = item["id"]
        question = item["question"]
        expected = set(item["expected_ids"])
        query_vector = base.embed(question)

        t0 = time.perf_counter()
        result = client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            limit=20,
            with_payload=True,
        )
        qdrant_ms_list.append((time.perf_counter() - t0) * 1000)
        before_ids = [p.payload["slice_id"] for p in result.points]
        before_metrics = calc_metrics(before_ids, expected, ks)

        documents = [p.payload["content"] for p in result.points]
        t0 = time.perf_counter()
        ranked = rerank(question, documents, top_n=len(documents))
        rerank_ms_list.append((time.perf_counter() - t0) * 1000)
        after_ids = [result.points[idx].payload["slice_id"] for idx, _ in ranked]
        after_metrics = calc_metrics(after_ids, expected, ks)

        for k in ks:
            for name, value in zip(("hit", "recall", "mrr"), before_metrics[k]):
                before_summary[k][name].append(value)
            for name, value in zip(("hit", "recall", "mrr"), after_metrics[k]):
                after_summary[k][name].append(value)

        if before_ids[:3] != after_ids[:3]:
            changed_cases.append((qid, question, expected, before_ids[:3], after_ids[:3]))

    print_overall("无 rerank（Qdrant query_points）", before_summary, ks)
    print_overall("有 rerank（bge-reranker-v2-m3）", after_summary, ks)

    print("\n================ 前 3 名发生变化的题目 ================")
    for qid, question, expected, before_top3, after_top3 in changed_cases:
        print(f"\n[{qid}] {question}")
        print(f"  期望: {', '.join(sorted(expected))}")
        print(f"  rerank 前 Top3: {before_top3}")
        print(f"  rerank 后 Top3: {after_top3}")

    print("\n================ 耗时（单次平均） ================")
    print(f"  Qdrant query_points：{statistics.mean(qdrant_ms_list):.2f} ms")
    print(f"  bge-reranker-v2-m3：{statistics.mean(rerank_ms_list):.2f} ms")
    print("  注意：rerank 只对少量候选做精排，但每次查询多一次外部 API 调用，延迟和成本都会上升。")


if __name__ == "__main__":
    main()