"""阶段二深化 ⑤：Qdrant 本地模式对比实验（同一批 7 个切片 + 14 题评测集）。

做什么：
  1) 建 Qdrant 客户端：支持两种模式
       --mode local  ：QdrantClient(location=":memory:")，不用服务端（进程结束数据消失）
       --mode server ：连接本地启动的 Qdrant 服务端（默认 http://127.0.0.1:6333，数据持久化到服务端 storage）
  2) 建 collection（同名 rag_documents），把与 pgvector 相同的 200/30 七个切片用 bge-m3 向量化，写成 7 个 point：
       point.id      = 0..6（Qdrant 的 point id 只能是整数或 UUID）
       point.vector  = 1024 维向量
       point.payload = {slice_id, source, content}
  3) 用同一份 eval-set.json 的 14 条问题做检索，计算 Hit@k / Recall@k / MRR@k，
     和 pgvector 同口径结果对照（200/30 同批次重新向量化：Hit@3 85.7%、MRR@3 0.786）；
  4) 演示 payload 过滤：只检索 metadata.source = 指定文件 的切片。

运行：
    python labs/08-qdrant/qdrant_demo.py
    python labs/08-qdrant/qdrant_demo.py --mode server --url http://127.0.0.1:6333
    python labs/08-qdrant/qdrant_demo.py --topk 3,5

说明：
  - local 模式延迟是进程内计算；server 模式是 localhost HTTP 往返；两者都不能和 Neon 跨公网 pgvector 查询延迟直接比较。
  - 本实验重点看两种向量库在相同向量、相同问题下的检索结果是否一致，以及 API 概念怎么对应。
  - server 模式需要先启动 Qdrant 服务端（Windows 可用官方 qdrant.exe 二进制，见 README）。
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from qdrant_client import QdrantClient, models

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
EVAL_DIR = REPO_ROOT / "labs" / "07-rag-eval"
sys.path.insert(0, str(EVAL_DIR))

import eval as base  # noqa: E402  复用 07 的 .env 读取 / embed / to_pg_vector / connect_db

COLLECTION = "rag_documents"


def build_client(chunks: list[dict], mode: str, url: str) -> tuple[QdrantClient, float]:
    """建 collection 并写入 7 个切片，返回 (client, 写入耗时秒)。"""
    if mode == "server":
        client = QdrantClient(url=url, timeout=30)
    else:
        client = QdrantClient(location=":memory:")

    # 重复运行时先删掉旧 collection，避免 create_collection 冲突
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)

    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
    )

    points = []
    for idx, c in enumerate(chunks):
        vec = base.embed(c["content"])
        points.append(
            models.PointStruct(
                id=idx,  # point id 用整数，原始切片 id 放 payload
                vector=vec,
                payload={
                    "slice_id": c["id"],
                    "source": c["source"],
                    "content": c["content"],
                },
            )
        )

    t0 = time.perf_counter()
    client.upsert(collection_name=COLLECTION, points=points, wait=True)
    write_seconds = time.perf_counter() - t0
    return client, write_seconds


def search(client: QdrantClient, query_vec: list[float], limit: int, source: str | None = None):
    """向量检索；source 非空时用 payload filter 只搜该来源文件。"""
    query_filter = None
    if source:
        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="source",
                    match=models.MatchValue(value=source),
                )
            ]
        )
    response = client.query_points(
        collection_name=COLLECTION,
        query=query_vec,
        limit=limit,
        query_filter=query_filter,
        with_payload=True,
    )
    return response.points


def evaluate(client: QdrantClient, questions: list[dict], ks: list[int]):
    max_k = max(ks)
    per_q = []
    latencies = []
    for q in questions:
        query_vec = base.embed(q["question"])
        expected = set(q["expected_ids"])
        t0 = time.perf_counter()
        points = search(client, query_vec, max_k)
        latencies.append(time.perf_counter() - t0)

        top_ids = [p.payload["slice_id"] for p in points]
        metrics = {}
        for k in ks:
            topk = top_ids[:k]
            matched = set(topk) & expected
            hit = 1.0 if matched else 0.0
            recall = len(matched) / len(expected)
            rr = 0.0
            for rank, rid in enumerate(topk, 1):
                if rid in expected:
                    rr = 1.0 / rank
                    break
            metrics[k] = (hit, recall, rr)
        per_q.append((q["id"], q["question"], expected, points, metrics))
    return per_q, latencies


def print_report(per_q, latencies, ks, mode: str) -> None:
    print(f"\n================ Qdrant 每题明细（Top{max(ks)}） ================")
    for qid, question, expected, points, metrics in per_q:
        top_str = ", ".join(
            f"{p.payload['slice_id']}({float(p.score):.3f})" for p in points
        )
        print(f"\n[{qid}] {question}")
        print(f"  期望: {', '.join(sorted(expected))}")
        print(f"  Top{max(ks)}: {top_str}")
        for k in ks:
            hit, recall, rr = metrics[k]
            print(f"  @{k}: hit={int(hit)} recall={recall:.0%} RR={rr:.3f}")

    print("\n================ Qdrant 总体指标 ================")
    print("  k | Hit@k  | Recall@k | MRR@k")
    print("  --+--------+----------+------")
    for k in ks:
        n = len(per_q)
        avg_hit = sum(m[4][k][0] for m in per_q) / n
        avg_rec = sum(m[4][k][1] for m in per_q) / n
        avg_mrr = sum(m[4][k][2] for m in per_q) / n
        print(f"  {k:>2} | {avg_hit:>6.1%} | {avg_rec:>7.1%} | {avg_mrr:>5.3f}")
    if mode == "server":
        hint = "localhost HTTP 往返（不含公网）"
    else:
        hint = "进程内计算，不含网络"
    print(f"\n  单次 query_points 平均耗时：{statistics.mean(latencies) * 1000:.2f} ms"
          f"（{mode} 模式，{hint}）")


def demo_filter(client: QdrantClient) -> None:
    """演示 payload 过滤：和 pgvector 的 metadata->>'source' 过滤做对照。"""
    question = "Java后端转AI应用开发，成都这边优先补什么"
    qvec = base.embed(question)
    print("\n================ payload 过滤演示 ================")
    print(f"问题：{question}")
    for source in ("chengdu-ai-job.md", "rag.md"):
        points = search(client, qvec, limit=3, source=source)
        print(f"  source={source}:")
        for p in points:
            print(f"    {p.payload['slice_id']} score={float(p.score):.3f} source={p.payload['source']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Qdrant RAG 检索实验")
    parser.add_argument("--topk", default="3,5", help="要对比的 k，用逗号分隔，默认 3,5")
    parser.add_argument("--mode", choices=("local", "server"), default="local",
                        help="local=内存模式（默认）；server=连接本地 Qdrant 服务端")
    parser.add_argument("--url", default="http://127.0.0.1:6333", help="--mode server 时的 Qdrant HTTP 地址")
    args = parser.parse_args()

    ks = sorted({int(x.strip()) for x in args.topk.split(",") if x.strip()})
    if not ks or any(k <= 0 for k in ks):
        print("--topk 必须是正整数，例如 --topk 3,5")
        sys.exit(1)

    chunks = json.loads((EVAL_DIR / "chunks_200_30.json").read_text(encoding="utf-8"))
    questions = json.loads((EVAL_DIR / "eval-set.json").read_text(encoding="utf-8"))

    print(f"读取切片：{len(chunks)} 个（200/30）；评测题：{len(questions)} 条；模式：{args.mode}")
    client, write_seconds = build_client(chunks, args.mode, args.url)
    print(f"Qdrant collection={COLLECTION} 写入完成：{len(chunks)} points，"
          f"upsert 耗时 {write_seconds * 1000:.2f} ms（{args.mode} 模式）")

    per_q, latencies = evaluate(client, questions, ks)
    print_report(per_q, latencies, ks, args.mode)
    demo_filter(client)
    count = client.count(collection_name=COLLECTION).count
    print(f"\ncollection 当前 point 数：{count}"
          + ("（已持久化在 Qdrant 服务端 storage）" if args.mode == "server" else "（内存模式，进程结束即消失）"))


if __name__ == "__main__":
    main()