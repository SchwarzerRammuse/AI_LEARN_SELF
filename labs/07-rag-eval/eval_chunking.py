"""阶段二深化 ④：切分参数对比实验（200/30 vs 100/20）。

做什么：
  1) 读取用项目同款 Spring AI TokenTextSplitter 生成的两种切分结果（生成代码见 SplitChunks.java）：
       - chunks_200_30.json：chunkSize=200, chunkOverlap=30（7 片，和 rag_documents 一致）
       - chunks_100_20.json：chunkSize=100, chunkOverlap=20（13 片）
  2) 把两套切片重新向量化（bge-m3），写入临时表 rag_eval_chunks（用完 DROP，不动 rag_documents）；
  3) 用同一份 14 条问题（eval-set.json），分别对两套切片计算 Hit@k / Recall@k / MRR@k；
  4) 100/20 的切片编号和 200/30 不同，脚本里维护了每道题在新切片下的 expected_ids 映射。

运行：
    python labs/07-rag-eval/eval_chunking.py
    python labs/07-rag-eval/eval_chunking.py --topk 3,5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import eval as base  # noqa: E402  复用 eval.py 的 .env 加载 / embed / 数据库连接

CONFIGS = {
    "200/30": {
        "chunks": SCRIPT_DIR / "chunks_200_30.json",
        "expected": None,  # 和 eval-set.json 的 expected_ids 完全一致
    },
    "100/20": {
        "chunks": SCRIPT_DIR / "chunks_100_20.json",
        "expected": {
            "Q01": ["chengdu-ai-job.md-0", "chengdu-ai-job.md-1"],  # 岗位分层被切到两片
            "Q02": ["chengdu-ai-job.md-1"],
            "Q03": ["chengdu-ai-job.md-2"],
            "Q04": ["chengdu-ai-job.md-3"],
            "Q05": ["rag.md-4"],
            "Q06": ["rag.md-5"],
            "Q07": ["rag.md-6"],
            "Q08": ["rag.md-7"],
            "Q09": ["rag.md-8"],
            "Q10": ["rag.md-9"],
            "Q11": ["spring-ai.md-10"],
            "Q12": ["spring-ai.md-11"],
            "Q13": ["spring-ai.md-12"],
            "Q14": ["spring-ai.md-12"],
        },
    },
}

TABLE = "rag_eval_chunks"


def evaluate_config(cur, cfg: str, questions, question_vecs: dict, expected_map: dict, ks) -> list:
    max_k = max(ks)
    per_q = []
    for q in questions:
        qid = q["id"]
        expected = set(expected_map[qid])
        cur.execute(
            "SELECT id, source, ROUND((1 - (embedding <=> %s::vector))::numeric, 4) "
            f"FROM {TABLE} WHERE config = %s "
            "ORDER BY embedding <=> %s::vector LIMIT %s",
            (question_vecs[qid], cfg, question_vecs[qid], max_k),
        )
        rows = cur.fetchall()
        top_ids = [r[0] for r in rows]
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
        per_q.append((qid, expected, rows, metrics))
    return per_q


def print_report(cfg: str, per_q: list, ks) -> None:
    print(f"\n===== 切分 {cfg} =====")
    for qid, expected, rows, metrics in per_q:
        top_str = ", ".join(f"{r[0]}({float(r[2]):.3f})" for r in rows)
        m3 = metrics[ks[0]]
        m5 = metrics[ks[-1]]
        print(f"{qid}: 期望={sorted(expected)}")
        print(f"  Top{max(ks)}: {top_str}")
        print(f"  @{ks[0]}: hit={m3[0]:.0f} recall={m3[1]:.0%} RR={m3[2]:.3f} | "
              f"@{ks[-1]}: hit={m5[0]:.0f} recall={m5[1]:.0%} RR={m5[2]:.3f}")
    print("  --- 汇总 ---")
    for k in ks:
        n = len(per_q)
        avg_hit = sum(r[3][k][0] for r in per_q) / n
        avg_rec = sum(r[3][k][1] for r in per_q) / n
        avg_mrr = sum(r[3][k][2] for r in per_q) / n
        print(f"  {cfg} @{k}: Hit={avg_hit:.1%} Recall={avg_rec:.1%} MRR={avg_mrr:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG 切分参数对比（200/30 vs 100/20）")
    parser.add_argument("--topk", default="3,5", help="要对比的 k，用逗号分隔，默认 3,5")
    args = parser.parse_args()
    ks = sorted({int(x.strip()) for x in args.topk.split(",") if x.strip()})
    if not ks or any(k <= 0 for k in ks):
        print("--topk 必须是正整数，例如 --topk 3,5")
        sys.exit(1)

    questions = json.loads((SCRIPT_DIR / "eval-set.json").read_text(encoding="utf-8"))
    base_expected = {q["id"]: q["expected_ids"] for q in questions}
    question_vecs = {q["id"]: base.to_pg_vector(base.embed(q["question"])) for q in questions}

    with base.connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {TABLE}")
            cur.execute(
                f"CREATE TABLE {TABLE} ("
                "config text NOT NULL, id text NOT NULL, source text, content text, "
                "embedding vector(1024) NOT NULL, PRIMARY KEY (config, id))"
            )
            try:
                for cfg, spec in CONFIGS.items():
                    chunks = json.loads(spec["chunks"].read_text(encoding="utf-8"))
                    print(f"向量化 {cfg}：{len(chunks)} 个切片")
                    for c in chunks:
                        vec = base.to_pg_vector(base.embed(c["content"]))
                        cur.execute(
                            f"INSERT INTO {TABLE}(config,id,source,content,embedding) "
                            "VALUES (%s,%s,%s,%s,%s::vector)",
                            (cfg, c["id"], c["source"], c["content"], vec),
                        )
                conn.commit()

                for cfg, spec in CONFIGS.items():
                    expected_map = spec["expected"] or base_expected
                    per_q = evaluate_config(cur, cfg, questions, question_vecs, expected_map, ks)
                    print_report(cfg, per_q, ks)
            finally:
                cur.execute(f"DROP TABLE IF EXISTS {TABLE}")
                conn.commit()
                print(f"\n临时表 {TABLE} 已清理")


if __name__ == "__main__":
    main()