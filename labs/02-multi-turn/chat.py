"""第 2 天练习：手写多轮对话（自己维护 messages 历史）。

核心认知：大模型服务端是「无状态」的——它不记得你上一轮说过什么。
所谓「多轮对话」，本质就是：客户端维护一个 messages 列表，
每轮把「全部历史 + 新问题」整体发给模型，再把模型的回答追加回列表。

本练习不使用任何框架，会话历史只存在内存里（关掉程序就没了）。

运行：
    python chat.py

对话中可用的命令：
    /exit   退出
    /clear  清空对话历史
    /tokens 查看累计 token 用量
"""

import os
import sys
from pathlib import Path

import requests

# 复用第 1 天的 .env 读取逻辑（这里为了独立可运行，再写一份；以后可以抽成公共模块）
def load_dotenv() -> None:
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

API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")

# 请求地址和历史消息列表：这两个就是「会话状态」的全部
URL = f"{BASE_URL}/chat/completions"
messages = [
    {"role": "system", "content": "你是一个简洁的助手。"},
]
total_usage = {"prompt_tokens": 0, "completion_tokens": 0}


def ask(question: str) -> str:
    """把历史 + 新问题发给模型，返回回答并追加进历史。"""
    # 1. 把本轮用户输入追加进历史（注意：是直接改全局列表，Python 里列表是引用传递）
    messages.append({"role": "user", "content": question})

    # 2. 发送完整历史
    resp = requests.post(
        URL,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": messages,     # ← 关键：发的是整个历史，不是只发这一句
            "temperature": 0.7,
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()

    answer = data["choices"][0]["message"]["content"]

    # 3. 把模型的回答也追加进历史，这样下一轮它才「记得」自己说过什么
    messages.append({"role": "assistant", "content": answer})

    # 4. 累计 token 用量：每轮都在涨，因为历史越长，输入 token 越多
    usage = data.get("usage") or {}
    total_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
    total_usage["completion_tokens"] += usage.get("completion_tokens", 0)
    print(
        f"[本轮 token: 输入 {usage.get('prompt_tokens', 0)} / 输出 {usage.get('completion_tokens', 0)}"
        f" | 历史消息数: {len(messages)}]"
    )

    return answer


def main() -> None:
    if not API_KEY:
        print("请先在 .env 或环境变量里设置 LLM_API_KEY")
        sys.exit(1)

    print("输入内容开始对话，/exit 退出，/clear 清空历史，/tokens 查看累计用量\n")
    # 无限循环，直到用户输入 /exit：Python 里 while True + break 相当于 Java 的 while (true) { ... break; }
    while True:
        try:
            question = input("你> ").strip()   # input() 从终端读一行，相当于 Scanner.nextLine()
        except (EOFError, KeyboardInterrupt):
            # Ctrl+C 或输入流结束：礼貌退出
            print()
            break

        if not question:
            continue
        if question == "/exit":
            break
        if question == "/clear":
            # 清空历史，只保留 system 设定（相当于开始新对话）
            messages[:] = [{"role": "system", "content": "你是一个简洁的助手。"}]
            total_usage["prompt_tokens"] = 0
            total_usage["completion_tokens"] = 0
            print("（已清空对话历史）\n")
            continue
        if question == "/tokens":
            print(f"累计 token 用量：{total_usage}\n")
            continue

        try:
            answer = ask(question)
        except requests.RequestException as e:
            # 网络或接口异常：打印错误但不要让程序崩掉
            print(f"调用失败：{e}\n")
            continue

        print(f"AI> {answer}\n")


if __name__ == "__main__":
    main()