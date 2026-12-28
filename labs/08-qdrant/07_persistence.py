"""6.7 持久化检查：重启服务端后数据还在不在。

用法：
  1) 先运行 02_data_model.py / 03_basic_ops.py 等建好 rag_lesson_demo；
  2) 停掉再重新启动 qdrant.exe；
  3) 运行：python labs/08-qdrant/07_persistence.py
"""

from pathlib import Path

from common import COLLECTION, connect, title


def main() -> None:
    title("6.7 持久化检查：重启服务端后数据还在不在")
    client = connect()
    if not client.collection_exists(COLLECTION):
        print(f"collection {COLLECTION} 不存在：先运行 02_data_model.py，再重启 qdrant.exe，最后运行本脚本。")
        return

    info = client.get_collection(COLLECTION)
    print(f"collection={COLLECTION} points_count={info.points_count} status={info.status}")
    print("如果刚才重启过 qdrant.exe，这里仍能看到数据，说明 server 模式已持久化到 storage/。")
    print(f"本机 storage 路径：{Path.home() / 'tools' / 'qdrant' / 'storage'}")
    print("提示：local 内存模式进程退出后这里就查不到了，不会持久化。")


if __name__ == "__main__":
    main()