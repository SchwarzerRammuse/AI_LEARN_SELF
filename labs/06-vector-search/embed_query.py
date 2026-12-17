"""阶段二深化 ①：不用 Spring AI，手写一次向量检索。

目标：把「问题 → embedding 向量 → SQL 里算余弦距离 → 取 TopK」这条链路
亲手跑一遍，看清 VectorStore.similaritySearch 背后其实就是一句 SQL。

做两件事：
  1) 调硅基流动的 bge-m3，把一句问题变成 1024 维浮点数组；
  2) 生成可直接粘贴到 Neon SQL 控制台执行的 SQL；加 --run 还能直接用
     psycopg 连 Neon 执行并把结果打印出来（和 SQL 控制台等价）。

运行示例（在仓库根目录或本目录都行）：
    python labs/06-vector-search/embed_query.py "RAG和微调有什么区别"
    python labs/06-vector-search/embed_query.py "RAG和微调有什么区别" --run

依赖：pip install requests "psycopg[binary]"

──────────────────────────────────────────────
给 Java 开发者的 Python 速读对照：
  函数 def embed(text: str) -> list[float]    ≈ List<Double> embed(String text)
  f"{x:.6f}"                                  ≈ String.format("%.6f", x)
  ",".join(list)                              ≈ String.join(",", list)
  with psycopg.connect(...) as conn:          ≈ try-with-resources，退出自动关连接
  cur.execute(sql, {"q": vec})                ≈ PreparedStatement + 命名参数 :q
──────────────────────────────────────────────
"""

# 让 Python 3.8 也能用 list[float] 这种类型标注（3.9+ 才原生支持）
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

try:
    import psycopg          # PostgreSQL 的 JDBC 等价物（Python 驱动）；没装也不影响生成 SQL
except ImportError:         # pragma: no cover
    psycopg = None


def load_dotenv() -> None:
    """读取仓库根目录 .env 里的 key（不覆盖已经存在的环境变量）。"""
    # 本文件在 labs/06-vector-search/embed_query.py，往上数 3 层才是仓库根 AI_LEARN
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

# 和 application.yml 里 embedding 配置保持一致：硅基流动 + BAAI/bge-m3（1024 维）
EMBED_API_KEY = os.environ.get("EMBEDDING_API_KEY", "")
EMBED_BASE_URL = os.environ.get("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
EMBED_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3")


def embed(text: str) -> list[float]:
    """调 embedding 接口，把字符串变成 1024 个浮点数。"""
    # 硅基流动是国内服务，直连就行。requests 默认会自动读取 Windows 系统代理，
    # 而本机系统代理的 https 项会被识别成 https://127.0.0.1:7897（HTTPS 代理套 HTTPS），
    # Python 3.8 的 urllib3 处理这种代理会报 ProxyError(FileNotFoundError)。
    # 所以这里用 trust_env=False 的 Session，忽略系统代理/环境变量里的代理，直接请求。
    session = requests.Session()
    session.trust_env = False
    resp = session.post(
        f"{EMBED_BASE_URL}/embeddings",
        headers={
            "Authorization": f"Bearer {EMBED_API_KEY}",
            "Content-Type": "application/json",
        },
        # OpenAI 兼容的 embeddings 协议：{"model": "...", "input": "文本"}
        json={"model": EMBED_MODEL, "input": text},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    # 响应结构：{"data": [{"embedding": [...1024 个数...], "index": 0}], "usage": {...}}
    return data["data"][0]["embedding"]


def to_pg_vector(vec: list[float]) -> str:
    """把 float 列表变成 pgvector 认的字面量：[0.0123,-0.0456,...]。"""
    # 保留 6 位小数足够（bge-m3 的值本身精度有限），还能让 SQL 短一点
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


# 手写检索 SQL：<=> 是 pgvector 的「余弦距离」运算符（越小越相似）
# 相似度 = 1 - 余弦距离；Spring AI 的 similaritySearch 返回的 score 就是相似度
SQL_TEMPLATE = """
SELECT id,
       metadata->>'source'                                   AS source,
       ROUND((1 - (embedding <=> '{vec}'::vector))::numeric, 4) AS similarity,
       LEFT(content, 50)                                     AS content_preview
FROM rag_documents
ORDER BY embedding <=> '{vec}'::vector
LIMIT 3
""".strip()

# 用 psycopg 执行时改成命名参数 %(q)s，避免把超长向量拼进 SQL 文本
SQL_PARAM = """
SELECT id,
       metadata->>'source'                                      AS source,
       ROUND((1 - (embedding <=> %(q)s::vector))::numeric, 4)   AS similarity,
       LEFT(content, 50)                                        AS content_preview
FROM rag_documents
ORDER BY embedding <=> %(q)s::vector
LIMIT 3
""".strip()


def run_sql(vec_literal: str) -> None:
    """用 psycopg 直接连 Neon 执行 SQL（等价于在 Neon SQL 控制台粘贴执行）。"""
    if psycopg is None:
        print("未安装 psycopg，请先执行：pip install \"psycopg[binary]\"")
        return
    # .env 里存的是 JDBC 串 jdbc:postgresql://...，psycopg 需要去掉 jdbc: 前缀；
    # 用户名/密码是单独的 PG_USER / PG_PASSWORD，用关键字参数传入。
    conninfo = os.environ.get("PG_JDBC_URL", "")
    if conninfo.startswith("jdbc:"):          # Python 3.8 没有 str.removeprefix，手动切
        conninfo = conninfo[len("jdbc:"):]
    if not conninfo:
        print("缺少 PG_JDBC_URL（仓库根 .env）")
        return
    with psycopg.connect(
        conninfo,
        user=os.environ.get("PG_USER"),
        password=os.environ.get("PG_PASSWORD"),
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(SQL_PARAM, {"q": vec_literal})
            rows = cur.fetchall()
    print("\n=== 向量检索结果（Top 3） ===")
    for row in rows:
        print(f"  id={row[0]}  source={row[1]}  similarity={row[2]}  预览={row[3]!r}")


def main() -> None:
    # 第一个参数是问题，后面的 --run 是可选开关
    args = [a for a in sys.argv[1:] if a != "--run"]
    run_db = "--run" in sys.argv[1:]
    question = " ".join(args) or "RAG和微调有什么区别"

    if not EMBED_API_KEY:
        print("请先在仓库根 .env 里配置 EMBEDDING_API_KEY")
        sys.exit(1)

    vec = embed(question)
    vec_literal = to_pg_vector(vec)

    print(f"问题：{question}")
    print(f"向量维度：{len(vec)}（前 5 个数：{[round(x, 4) for x in vec[:5]]}）")
    print("\n=== 可直接粘贴到 Neon SQL 控制台执行的 SQL ===")
    print(SQL_TEMPLATE.format(vec=vec_literal))

    if run_db:
        run_sql(vec_literal)


if __name__ == "__main__":
    main()