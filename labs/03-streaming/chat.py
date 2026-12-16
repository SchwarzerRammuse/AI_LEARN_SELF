"""第 3 天练习：流式输出（SSE），让回答一个字一个字地蹦出来。

为什么需要流式：模型生成一整段回答可能要好几秒。如果等全部生成完再返回，
用户会盯着空白屏幕干等。流式就是「生成一点、返回一点」，首字延迟从几秒降到零点几秒。

怎么实现的（关键就两处）：
  1. 请求体里加 "stream": True
  2. 响应不再是一次性返回的 JSON，而是 text/event-stream 格式（SSE）：
     一行一行地推送，每行形如：
         data: {"choices":[{"delta":{"content":"你"}}]}
         data: {"choices":[{"delta":{"content":"好"}}]}
         data: [DONE]
     每个分片只带「新增的那一小段文字」（delta），客户端把分片拼起来就是完整回答。

用 Java 的视角看：
  - 普通请求   ≈ RestTemplate 拿到完整响应体再解析
  - 流式请求   ≈ 拿到一个 InputStream / 读响应流，边读边处理（类似 OkHttp 的 ResponseBody.source() 按行读）

运行：
    python chat.py

对话中可用命令：/exit 退出，/clear 清空历史（多轮对话 + 流式输出一起用）
"""

import json
import os
import sys
from pathlib import Path

import requests


def load_dotenv() -> None:
    """从仓库根目录的 .env 读取配置（与第 2 天相同）。"""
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
URL = f"{BASE_URL}/chat/completions"


def stream_chat(messages: list) -> tuple:
    """发一次流式请求，边收边打印，返回 (完整回答, token 用量)。

    messages 是完整的会话历史（和昨天一样，由调用方维护）。
    """
    
    resp = requests.post(
        URL,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": messages,
            "temperature": 0.7,
            # 关键 1：告诉服务端「请用 SSE 流式返回」，而不是憋到最后一次性返回
            "stream": True,
            # 流式模式下默认不返回 token 用量，显式打开 include_usage，
            # 服务端会在最后多发一个带 usage 的分片
            "stream_options": {"include_usage": True},
        },
        # 关键 2：stream=True 表示「响应体不要一次读完」，拿到的是一个可逐行读取的流
        # （类比 Java：拿到 InputStream，而不是等 body 全部缓冲完的 String）
        stream=True,
        timeout=120,   # 流式可能持续较久，超时给宽松一点
    )
    resp.raise_for_status()

    parts = []      # 收集所有分片里的文字
    usage = None    # 最后那个分片里的 token 用量

    # iter_lines() 按行读取响应流（类似 BufferedReader.readLine()）。
    # decode_unicode=True 让 requests 自动按响应编码解码成字符串。
    # 注意：SSE 的每一行最长可能很长，iter_lines 默认有块
    # 大小限制，这里内容够用。
    for raw_line in resp.iter_lines(decode_unicode=True):
        print(raw_line)
        if not raw_line:
            continue

        # SSE 的每一行都以 "data:" 开头；忽略 event:、id:、注释(: 开头) 等其他行
        if not raw_line.startswith("data:"):
            continue

        # 去掉前缀 "data:" 并去掉首尾空白，剩下的就是一截 JSON（或者结束标记）
        data_str = raw_line[len("data:"):].strip()

        # 流结束标记：服务端发一行 [DONE]，看到就可以停了
        if data_str == "[DONE]":
            break

        chunk = json.loads(data_str)

        # 最后一个分片可能只带 usage（没有 choices），先检查
        if chunk.get("usage"):
            usage = chunk["usage"]

        choices = chunk.get("choices") or []
        if not choices:
            continue

        # 流式分片的结构和昨天不同：是 delta（增量）而不是 message（完整消息）
        #   delta.content 可能是 None（比如第一个分片只带 role，或者最后带 finish_reason 的分片）
        delta = choices[0].get("delta") or {}
        piece = delta.get("content")
        if piece:
            parts.append(piece)
            # end="" 不换行；flush=True 立刻刷到终端，否则可能被缓冲看不出「流」的效果
            print(piece, end="", flush=True)

    print()  # 回答结束，补一个换行

    # 把分片拼成完整回答（相当于把 List<String> join 起来）
    return "".join(parts), usage


def main() -> None:
    if not API_KEY:
        print("请先在 .env 或环境变量里设置 LLM_API_KEY")
        sys.exit(1)

    messages = [{"role": "system", "content": "你是一个简洁的助手。"}]
    print("输入内容开始对话（流式输出），/exit 退出，/clear 清空历史\n")

    while True:
        try:
            question = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not question:
            continue
        if question == "/exit":
            break
        if question == "/clear":
            messages = [{"role": "system", "content": "你是一个简洁的助手。"}]
            print("（已清空对话历史）\n")
            continue

        messages.append({"role": "user", "content": question})
        print("AI> ", end="", flush=True)   # 先打印前缀，回答会接在后面逐个字出来

        try:
            answer, usage = stream_chat(messages)
        except requests.RequestException as e:
            # 请求失败：把刚才追加的用户消息弹出去，保持历史一致
            messages.pop()
            print(f"调用失败：{e}\n")
            continue

        messages.append({"role": "assistant", "content": answer})
        print(f"[token: {usage}]\n")


if __name__ == "__main__":
    main()