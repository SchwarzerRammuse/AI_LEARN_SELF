"""阶段二深化 ②：向量索引与调参基准实验（HNSW）。

目的：亲手看到「没有索引 vs 有 HNSW 索引」「ef_search 调大调小」对
执行计划、耗时、召回率（recall@10）的影响。

实验表 rag_bench 是独立的临时表（id + embedding vector(1024)），
不会动你真正的 rag_documents 表。默认生成 5000 条随机向量。

用法（一条一条执行，观察每一步输出）：
    python labs/06-vector-search/bench_index.py setup      # 建表 + 写入 5000 条随机向量
    python labs/06-vector-search/bench_index.py baseline   # 无索引时：EXPLAIN ANALYZE + 耗时（顺序扫描）
    python labs/06-vector-search/bench_index.py build      # 建 HNSW 索引（m=16, ef_construction=64）
    python labs/06-vector-search/bench_index.py tune       # 调 hnsw.ef_search，测耗时 + recall@10
    python labs/06-vector-search/bench_index.py cleanup    # 删掉 rag_bench 表，释放空间

依赖：pip install "psycopg[binary]"（.env 里的 PG_* 配置）

──────────────────────────────────────────────
给 Java 开发者的 Python 速读对照：
  subprocess 没有用，这里纯 psycopg 执行 SQL
  cur.execute(sql, params)        ≈ PreparedStatement.execute
  cur.fetchall()                  ≈ ResultSet 转 List
  time.perf_counter()             ≈ System.nanoTime()（测耗时）
  with psycopg.connect(...) as c  ≈ try-with-resources
──────────────────────────────────────────────
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import psycopg


def load_dotenv() -> None:
    """读取仓库根 .env（不覆盖已有环境变量）。"""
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

# .env 里是 JDBC 串 jdbc:postgresql://...，psycopg 要去掉 jdbc: 前缀
CONNINFO = os.environ.get("PG_JDBC_URL", "")
if CONNINFO.startswith("jdbc:"):
    CONNINFO = CONNINFO[len("jdbc:"):]
PG_USER = os.environ.get("PG_USER")
PG_PASSWORD = os.environ.get("PG_PASSWORD")

DIM = 1024          # 和 bge-m3 一致
TOP_K = 10          # 评测召回用 top-10
DEFAULT_N = 5000    # 默认向量条数（Neon 免费档别太大，5000 约 20MB 数据 + 索引）


def connect():
    return psycopg.connect(CONNINFO, user=PG_USER, password=PG_PASSWORD, connect_timeout=30)


def explain(cur, title: str, sql: str, params=None) -> None:
    """跑 EXPLAIN (ANALYZE, BUFFERS) 并打印执行计划。"""
    print(f"\n--- {title} ---")
    cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params)
    for line in cur.fetchall():
        text = line[0]
        # Sort Key 里会带出 1024 维向量原文，太长，截断显示
        if len(text) > 160:
            text = text[:160] + " …(截断)"
        print("  " + text)


def timed_query(cur, sql: str, params, repeats: int = 5) -> tuple[list, float]:
    """执行查询 repeats 次，返回最后一次结果 + 平均毫秒数（先跑一次预热缓存）。"""
    cur.execute(sql, params)          # 预热
    cur.fetchall()
    start = time.perf_counter()
    rows = []
    for _ in range(repeats):
        cur.execute(sql, params)
        rows = cur.fetchall()
    elapsed_ms = (time.perf_counter() - start) * 1000 / repeats
    return rows, elapsed_ms


def server_exec_ms(cur, sql: str, params) -> float:
    """只取数据库服务端执行时间（EXPLAIN ANALYZE 的 Execution Time），不含网络往返。

    Neon 在远端，客户端计时主要受网络 RTT 影响；比索引快慢要看服务端执行时间。
    """
    cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params)
    plan = cur.fetchone()[0]
    if isinstance(plan, str):          # 某些驱动版本会把 json 当字符串返回
        plan = json.loads(plan)
    return float(plan[0]["Execution Time"])


# ── 各阶段 ──────────────────────────────────────────────

def cmd_setup(n: int) -> None:
    """建 rag_bench 表并写入 n 条 1024 维随机向量。"""
    print(f"[setup] 重建 rag_bench，写入 {n} 条 {DIM} 维随机向量……")
    # 注意 random() + 0 * g：引用外层 g，避免子查询只算一次被缓存；保证每行向量不同
    # ARRAY(SELECT ...) 把 1024 个 random 值拼成数组，再 ::vector 转成 pgvector 类型
    insert_sql = """
        INSERT INTO rag_bench (id, embedding)
        SELECT g,
               ARRAY(SELECT (random() + 0 * g)::real
                     FROM generate_series(1, %s))::vector
        FROM generate_series(1, %s) AS g
    """
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS rag_bench")
            cur.execute(
                f"CREATE TABLE rag_bench (id integer PRIMARY KEY, embedding vector({DIM}))"
            )
            t0 = time.perf_counter()
            cur.execute(insert_sql, (DIM, n))
            cur.execute("ANALYZE rag_bench")
        conn.commit()
    print(f"[setup] 完成，用时 {time.perf_counter() - t0:.1f}s")
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*), pg_size_pretty(pg_total_relation_size('rag_bench')) FROM rag_bench")
            cnt, size = cur.fetchone()
            cur.execute(
                "SELECT (SELECT embedding::text FROM rag_bench WHERE id = 1) = "
                "(SELECT embedding::text FROM rag_bench WHERE id = 2) AS same"
            )
            same = cur.fetchone()[0]
    print(f"[setup] 行数={cnt}，表大小={size}，id=1 与 id=2 向量相同? {same}（应为 False）")


def _get_query_vector(cur) -> str:
    """拿 id=1 的向量当查询向量：它的最近邻第一一定是自己（距离 0），便于对照。"""
    cur.execute("SELECT embedding::text FROM rag_bench WHERE id = 1")
    return cur.fetchone()[0]


def cmd_baseline() -> None:
    """无索引基线：强制关掉索引扫描，看到 Seq Scan 和耗时。"""
    sql = f"""
        SELECT id, ROUND((1 - (embedding <=> %s::vector))::numeric, 4) AS similarity
        FROM rag_bench
        ORDER BY embedding <=> %s::vector
        LIMIT {TOP_K}
    """
    with connect() as conn:
        with conn.cursor() as cur:
            q = _get_query_vector(cur)
            # 关掉索引扫描，强制顺序扫描（模拟没有 ANN 索引时数据库的做法）
            cur.execute("SET enable_indexscan = off")
            cur.execute("SET enable_bitmapscan = off")
            explain(cur, "无索引：顺序扫描", sql, (q, q))
            rows, wall_ms = timed_query(cur, sql, (q, q), repeats=3)
            server_ms = sum(server_exec_ms(cur, sql, (q, q)) for _ in range(3)) / 3
            print(f"\n[baseline] 顺序扫描服务端平均执行时间：{server_ms:.2f} ms"
                  f"（客户端含网络往返约 {wall_ms:.2f} ms）")
            print("  Top5:", [(r[0], float(r[1])) for r in rows[:5]])
            cur.execute("RESET enable_indexscan")
            cur.execute("RESET enable_bitmapscan")


def cmd_build(m: int = 16, ef_construction: int = 64) -> None:
    """建 HNSW 索引并计时。"""
    sql = f"""
        CREATE INDEX rag_bench_hnsw ON rag_bench
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = {m}, ef_construction = {ef_construction})
    """
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DROP INDEX IF EXISTS rag_bench_hnsw")
            cur.execute("SET maintenance_work_mem = '128MB'")
            t0 = time.perf_counter()
            cur.execute(sql)
            cur.execute("ANALYZE rag_bench")
        conn.commit()
        elapsed = time.perf_counter() - t0
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_size_pretty(pg_total_relation_size('rag_bench')), "
                "pg_size_pretty(pg_relation_size('rag_bench_hnsw'))"
            )
            tbl, idx = cur.fetchone()
    print(f"[build] HNSW 索引完成（m={m}, ef_construction={ef_construction}），"
          f"建索引用时 {elapsed:.1f}s；表大小={tbl}，索引大小={idx}")


def _exact_ids(cur, q: str) -> set:
    """用顺序扫描算精确 Top10（关闭索引），作为 recall 的标准答案。"""
    sql = f"""
        SELECT id FROM rag_bench
        ORDER BY embedding <=> %s::vector
        LIMIT {TOP_K}
    """
    cur.execute("SET enable_indexscan = off")
    cur.execute("SET enable_bitmapscan = off")
    cur.execute(sql, (q,))
    ids = {r[0] for r in cur.fetchall()}
    cur.execute("RESET enable_indexscan")
    cur.execute("RESET enable_bitmapscan")
    return ids


def cmd_tune() -> None:
    """建索引之后：调 hnsw.ef_search，测服务端耗时和多查询平均 recall@10。"""
    sql = f"""
        SELECT id, ROUND((1 - (embedding <=> %s::vector))::numeric, 4) AS similarity
        FROM rag_bench
        ORDER BY embedding <=> %s::vector
        LIMIT {TOP_K}
    """
    with connect() as conn:
        with conn.cursor() as cur:
            # 取 5 个不同的查询向量（避开 id=1：它自己就是查询向量，召回会虚高）
            cur.execute("SELECT id FROM rag_bench ORDER BY id OFFSET 1 LIMIT 5")
            qids = [r[0] for r in cur.fetchall()]
            qvecs = {}
            for qid in qids:
                cur.execute("SELECT embedding::text FROM rag_bench WHERE id = %s", (qid,))
                qvecs[qid] = cur.fetchone()[0]

            exact = {qid: _exact_ids(cur, q) for qid, q in qvecs.items()}
            print(f"[tune] 查询向量 id={qids}；每个查询先用顺序扫描算精确 Top{TOP_K} 作为标准答案")

            first_q = qvecs[qids[0]]
            # 先用默认 ef_search 看一次执行计划，确认走的是 Index Scan
            cur.execute("SET hnsw.ef_search = 40")
            explain(cur, "有索引：HNSW Index Scan（ef_search=40）", sql, (first_q, first_q))

            print(f"\n[tune] ef_search 对服务端耗时与召回率的影响（{len(qids)} 个查询平均）：")
            print("  ef_search | 服务端耗时(ms) | recall@10")
            print("  ----------+----------------+----------")
            for ef in (10, 20, 40, 100, 200):
                cur.execute(f"SET hnsw.ef_search = {ef}")   # 只影响当前会话的 HNSW 搜索宽度
                recalls = []
                times = []
                returned = []
                for qid, q in qvecs.items():
                    cur.execute(sql, (q, q))
                    rows = cur.fetchall()
                    returned.append(len(rows))
                    got = {r[0] for r in rows}
                    recalls.append(len(got & exact[qid]) / TOP_K)
                    times.append(server_exec_ms(cur, sql, (q, q)))
                    times.append(server_exec_ms(cur, sql, (q, q)))
                avg_ms = sum(times) / len(times)
                avg_recall = sum(recalls) / len(recalls)
                print(f"  {ef:>9} | {avg_ms:>14.2f} | {avg_recall:>8.1%}"
                      f"   (返回条数 {min(returned)}~{max(returned)})")

            cur.execute("RESET hnsw.ef_search")


def cmd_cleanup() -> None:
    """删掉实验表（释放 Neon 空间）。"""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS rag_bench")
        conn.commit()
    print("[cleanup] 已删除 rag_bench（连同它的索引）")


def main() -> None:
    if not CONNINFO:
        print("缺少 .env 里的 PG_JDBC_URL / PG_USER / PG_PASSWORD")
        sys.exit(1)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_N
    if cmd == "setup":
        cmd_setup(n)
    elif cmd == "baseline":
        cmd_baseline()
    elif cmd == "build":
        cmd_build()
    elif cmd == "tune":
        cmd_tune()
    elif cmd == "cleanup":
        cmd_cleanup()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()