"""阶段二深化 ④：RAG 检索评测（recall@k / hit@k / MRR）。

做什么：
  1) 读取 eval-set.json 里的 20 条问题与期望命中的切片 id；
  2) 调 bge-m3 把每个问题向量化；
  3) 直接查 Neon 的 rag_documents（与 Spring AI /rag 走同一张表和同一个 embedding 模型）；
  4) 对每个 k（默认 3 和 5）计算：
       - hit@k     ：Top-K 里有没有命中至少一个期望切片（0 或 1）
       - recall@k  ：期望切片里命中了多少比例（多期望切片时比 hit 更严格）
       - MRR@k     ：第一个命中的期望切片排在多少位，倒数累加后取平均
  5) 打印每题明细 + 总体平均。

运行：
    python labs/07-rag-eval/eval.py
    python labs/07-rag-eval/eval.py --topk 3,5,7
    python labs/07-rag-eval/eval.py --set labs/07-rag-eval/eval-set.json --topk 3,5

依赖：requests、psycopg（和 06 实验一致），仓库根目录 .env 里的
EMBEDDING_API_KEY / PG_JDBC_URL / PG_USER / PG_PASSWORD。

──────────────────────────────────────────────
给 Java 开发者的 Python 速读对照：
  json.loads(...)                     ≈ Jackson ObjectMapper.readValue(..., List.class)
  list/dict 推导式                     ≈ Stream.map / filter / collect
  statistics.mean(...)                ≈ 求平均值
  f"{value:.1%}"                      ≈ String.format("%.1f%%", value * 100)
──────────────────────────────────────────────
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

import requests

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None


def load_dotenv() -> None:
    """读取仓库根目录 .env（不覆盖已有环境变量）。"""
    # 本文件在 labs/07-rag-eval/eval.py，往上数 3 层是仓库根 AI_LEARN
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_dotenv()

EMBED_API_KEY = os.environ.get("EMBEDDING_API_KEY", "")
EMBED_BASE_URL = os.environ.get("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
EMBED_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3")


def embed(text: str) -> list[float]:
    """调 bge-m3 把问题变成 1024 维向量（和 RagService 用的 embedding 模型一致）。"""
    # 用 trust_env=False 避免 Windows 系统代理导致 Python 3.8 报 ProxyError
    session = requests.Session()
    session.trust_env = False
    resp = session.post(
        f"{EMBED_BASE_URL}/embeddings",
        headers={
            "Authorization": f"Bearer {EMBED_API_KEY}",
            "Content-Type": "application/json",
        },
        json={"model": EMBED_MODEL, "input": text},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


def to_pg_vector(vec: list[float]) -> str:
    """把浮点列表变成 pgvector 字面量 [0.0123,...]。"""
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def connect_db():
    """连接 Neon PostgreSQL（.env 里存的是 jdbc:postgresql://，psycopg 要去掉 jdbc: 前缀）。"""
    conninfo = os.environ.get("PG_JDBC_URL", "")
    if conninfo.startswith("jdbc:"):
        conninfo = conninfo[len("jdbc:"):]
    if not conninfo:
        raise RuntimeError("缺少 PG_JDBC_URL（仓库根 .env）")
    return psycopg.connect(
        conninfo,
        user=os.environ.get("PG_USER"),
        password=os.environ.get("PG_PASSWORD"),
        connect_timeout=30,
    )


SEARCH_SQL = """
SELECT id,
       metadata->>'source' AS source,
       ROUND((1 - (embedding <=> %(q)s::vector))::numeric, 4) AS similarity
FROM rag_documents
ORDER BY embedding <=> %(q)s::vector
LIMIT %(limit)s
""".strip()


def search_topk(cur, vec_literal: str, limit: int):
    """直接查 rag_documents，返回 [(id, source, similarity), ...]，按相似度从高到低。"""
    cur.execute(SEARCH_SQL, {"q": vec_literal, "limit": limit})
    return cur.fetchall()


def load_eval_set(path: Path) -> list[dict]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(items, dict) and "items" in items:
        items = items["items"]
    if not isinstance(items, list) or not items:
        raise ValueError("eval-set.json 应该是非空数组，或 {\"items\": [...]}")

    seen = set()
    for i, item in enumerate(items, 1):
        if "id" not in item or "question" not in item or "expected_ids" not in item:
            raise ValueError(f"第 {i} 条评测项缺少 id / question / expected_ids")
        if not item["expected_ids"]:
            raise ValueError(f"评测项 {item['id']} 的 expected_ids 不能为空")
        if item["id"] in seen:
            raise ValueError(f"评测项 id 重复：{item['id']}")
        seen.add(item["id"])
    return items


def evaluate(items, ks):
    """对每个问题查一次 Top(max(ks))，再按不同 k 算指标。"""
    max_k = max(ks)
    per_question = []
    summary = {k: {"hit": [], "recall": [], "mrr": []} for k in ks}

    with connect_db() as conn:
        with conn.cursor() as cur:
            for item in items:
                qid = item["id"]
                question = item["question"]
                expected = set(item["expected_ids"])

                vec = embed(question)
                rows = search_topk(cur, to_pg_vector(vec), max_k)

                row_metrics = {}
                for k in ks:
                    top = rows[:k]
                    top_ids = [r[0] for r in top]
                    matched = [rid for rid in top_ids if rid in expected]

                    hit = 1.0 if matched else 0.0
                    recall = len(set(top_ids) & expected) / len(expected)
                    rr = 0.0
                    for rank, rid in enumerate(top_ids, 1):
                        if rid in expected:
                            rr = 1.0 / rank
                            break

                    row_metrics[k] = {"hit": hit, "recall": recall, "rr": rr}
                    summary[k]["hit"].append(hit)
                    summary[k]["recall"].append(recall)
                    summary[k]["mrr"].append(rr)

                per_question.append({
                    "id": qid,
                    "question": question,
                    "expected": item["expected_ids"],
                    "top": rows[:max_k],
                    "metrics": row_metrics,
                })

    return per_question, summary


def print_report(per_question, summary, ks):
    print("\n================ 每题明细 ================")
    for item in per_question:
        print(f"\n[{item['id']}] {item['question']}")
        print(f"  期望: {', '.join(item['expected'])}")
        top_str = ", ".join(f"{rid}({float(sim):.3f})" for rid, _src, sim in item["top"][:max(ks)])
        print(f"  Top{max(ks)}: {top_str}")
        for k in ks:
            m = item["metrics"][k]
            print(f"  @{k}: hit={int(m['hit'])} recall={m['recall']:.0%} RR={m['rr']:.3f}")

    print("\n================ 总体指标（{} 条） ================".format(len(per_question)))
    print("  k | Hit@k  | Recall@k | MRR@k")
    print("  --+--------+----------+------")
    for k in ks:
        s = summary[k]
        print(f"  {k:>2} | {statistics.mean(s['hit']):>6.1%} | "
              f"{statistics.mean(s['recall']):>7.1%} | {statistics.mean(s['mrr']):>5.3f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG 检索评测：recall@k / hit@k / MRR")
    parser.add_argument(
        "--set",
        default=str(Path(__file__).resolve().with_name("eval-set.json")),
        help="评测集 JSON 路径（默认同目录 eval-set.json）",
    )
    parser.add_argument(
        "--topk",
        default="3,5",
        help="要对比的 k，用逗号分隔，默认 3,5",
    )
    args = parser.parse_args()

    if not EMBED_API_KEY:
        print("请先在仓库根 .env 里配置 EMBEDDING_API_KEY")
        sys.exit(1)
    if psycopg is None:
        print('未安装 psycopg，请先执行：pip install "psycopg[binary]"')
        sys.exit(1)

    ks = sorted({int(x.strip()) for x in args.topk.split(",") if x.strip()})
    if not ks or any(k <= 0 for k in ks):
        print("--topk 必须是正整数，例如 --topk 3,5")
        sys.exit(1)

    set_path = Path(args.set)
    items = load_eval_set(set_path)
    print(f"评测集：{len(items)} 条（{set_path}）")
    print(f"对比 k：{ks}")

    per_question, summary = evaluate(items, ks)
    print_report(per_question, summary, ks)


if __name__ == "__main__":
    main()