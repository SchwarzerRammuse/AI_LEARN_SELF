"""第 1 天练习：调用一次大模型对话 API。

目标：不借助任何框架，用最原始的方式发送一次 HTTP 请求，看清楚
「请求里到底发了什么」「响应里到底回了什么」。

运行前先设置环境变量（PowerShell）：
    $env:LLM_API_KEY = "你的 key"
    $env:LLM_BASE_URL = "https://api.deepseek.com"   # 可选，默认 DeepSeek
    $env:LLM_MODEL    = "deepseek-chat"              # 可选

运行：
    python chat.py "你好，介绍一下你自己"
"""

import json
import os
import sys
from pathlib import Path

import requests


def load_dotenv() -> None:
    """从仓库根目录的 .env 读取配置（若存在），不覆盖已设置的环境变量。"""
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

# 需要修改的地方集中在这里，方便换模型
API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")


def main() -> None:
    if not API_KEY:
        print("请先设置环境变量 LLM_API_KEY")
        sys.exit(1)

    question = " ".join(sys.argv[1:]) or "你好，介绍一下你自己"

    # 这是 OpenAI 兼容格式的请求体，几乎所有国内模型都支持这种格式
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "你是一个简洁的助手。"},
            {"role": "user", "content": question},
        ],
        "temperature": 0.7,
    }

    resp = requests.post(
        f"{BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()

    # 响应结构：choices[0].message.content 是回答，usage 是 token 用量
    print("=== 模型回答 ===")
    print(data["choices"][0]["message"]["content"])
    print("=== token 用量 ===")
    print(data.get("usage"))


if __name__ == "__main__":
    main()