"""6.1 定位与环境：Qdrant 服务端 + 外部 embedding 配置。

运行：python labs/08-qdrant/01_env_check.py
前提：已启动 C:\\Users\\<用户名>\\tools\\qdrant\\qdrant.exe；仓库根 .env 配好 EMBEDDING_API_KEY。
"""

from common import BASE_URL, base, connect, http_text, title


def main() -> None:
    title("6.1 定位与环境：Qdrant 服务端 + embedding API 配置")
    print("healthz :", http_text("/healthz"))
    print("根路径  :", http_text("/"))
    client = connect()
    names = [c.name for c in client.get_collections().collections]
    print("collections:", names)

    print("\n外部 embedding 配置（来自仓库根 .env / eval.py）：")
    print("  base_url =", base.EMBED_BASE_URL)
    print("  model    =", base.EMBED_MODEL)
    print("  api_key  =", "已配置" if base.EMBED_API_KEY else "未配置")

    print("\n说明：这里用的是 server 模式，必须先启动 qdrant.exe；")
    print("      local 内存模式不需要服务端，但进程结束数据就会消失。")
    print("服务地址：", BASE_URL)


if __name__ == "__main__":
    main()