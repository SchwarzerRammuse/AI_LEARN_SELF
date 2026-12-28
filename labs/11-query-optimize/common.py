"""9.3 查询优化公共模块：真实 Qdrant + 真实 bge-m3 embedding + 真实 DeepSeek chat。

三个实验脚本（query_rewrite.py / multi_query.py / hyde.py）共用这里的：
  - Qdrant 集合 rag_query_opt_demo 的初始化与向量检索；
  - bge-m3 embedding（复用 labs/07-rag-eval/eval.py）；
  - DeepSeek chat 调用（查询改写、多查询生成、HyDE 假设答案生成）；
  - Hit@k / Recall@k / MRR@k 指标计算、结果收集与打印；
  - RRF 多路结果融合。

给 Java 开发者的 Python 速读对照：
  list[dict]                 ≈ List<Map<String, Object>>
  dict.get("k", default)     ≈ map.getOrDefault("k", default)
  [f(x) for x in xs]         ≈ xs.stream().map(x -> f(x)).collect(toList())
  "a" if cond else "b"       ≈ cond ? "a" : "b"
  with open(...)             ≈ try-with-resources（自动关闭文件）
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

import requests
from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent / "07-rag-eval"
sys.path.insert(0, str(EVAL_DIR))
import eval as base  # noqa: E402  （复用 load_dotenv / embed / bge-m3 配置）

QDRANT_URL = "http://127.0.0.1:6333"
COLLECTION = "rag_query_opt_demo"
CHUNKS_FILE = EVAL_DIR / "chunks_200_30.json"
EVAL_SET_FILE = EVAL_DIR / "eval-set.json"
KS = [1, 3, 5]

# 复用仓库根 .env 的 LLM_API_KEY；base 导入时已经 load_dotenv()
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")

# 向量维度必须和 bge-m3 输出一致
VECTOR_SIZE = 1024


def chat(system: str, user: str, temperature: float = 0.0) -> tuple[str, dict]:
    """调用 DeepSeek chat，返回 (回答文本, usage)。temperature=0 让改写尽量稳定。"""
    if not LLM_API_KEY:
        raise RuntimeError("缺少 LLM_API_KEY：请先在仓库根 .env 配置")
    session = requests.Session()
    session.trust_env = False  # 绕开 Windows 系统代理坑，和 eval.embed 一致
    resp = session.post(
        f"{LLM_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {LLM_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": LLM_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip(), data.get("usage") or {}


def ensure_collection() -> tuple[QdrantClient, list[dict]]:
    """确保 Qdrant 里有 rag_query_opt_demo（7 个真实切片 + bge-m3 向量），返回 (client, chunks)。"""
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    client = QdrantClient(url=QDRANT_URL, timeout=30)

    if client.collection_exists(COLLECTION):
        count = client.count(collection_name=COLLECTION, exact=True).count
        if count == len(chunks):
            return client, chunks
        client.delete_collection(COLLECTION)

    print(f"正在用 bge-m3 向量化 {len(chunks)} 个切片并写入 Qdrant 集合 {COLLECTION} ...")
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
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(size=VECTOR_SIZE, distance=models.Distance.COSINE),
    )
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    return client, chunks


def search_ids(client: QdrantClient, query_vector: list[float], limit: int = 20) -> list[str]:
    """向量检索，返回按相似度从高到低排好的 slice_id 列表。"""
    result = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=limit,
        with_payload=True,
    )
    return [p.payload["slice_id"] for p in result.points]


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> list[str]:
    """RRF（Reciprocal Rank Fusion）：把多路排序结果融合成一个排序。

    每个文档的分数 = sum(1 / (k + rank))，rank 从 1 开始。
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, 1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    # sorted 默认稳定排序；分数相同时保持先出现的文档在前
    return [doc_id for doc_id, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)]


def calc_metrics(ranked_ids: list[str], expected: set[str], ks: list[int] = KS) -> dict[int, tuple[float, float, float]]:
    """计算一道题在 k=1/3/5 下的 Hit@k、Recall@k、RR@k。"""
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


def init_summary() -> dict[int, dict[str, list[float]]]:
    return {k: {"hit": [], "recall": [], "mrr": []} for k in KS}


def collect(summary: dict[int, dict[str, list[float]]], metrics: dict[int, tuple[float, float, float]]) -> None:
    """把一道题的指标追加到汇总里，和 10-rerank 的 before_summary / after_summary 同样结构。"""
    for k in KS:
        for name, value in zip(("hit", "recall", "mrr"), metrics[k]):
            summary[k][name].append(value)


def print_summary(title: str, summary: dict[int, dict[str, list[float]]]) -> None:
    print(f"\n================ {title} ================")
    print("  k | Hit@k  | Recall@k | MRR@k")
    print("  --+--------+----------+------")
    for k in KS:
        s = summary[k]
        print(
            f"  {k:>2} | {statistics.mean(s['hit']):>6.1%} | "
            f"{statistics.mean(s['recall']):>7.1%} | {statistics.mean(s['mrr']):>5.3f}"
        )


def load_questions() -> list[dict]:
    return json.loads(EVAL_SET_FILE.read_text(encoding="utf-8"))