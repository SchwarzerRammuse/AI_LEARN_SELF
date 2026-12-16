"""第 4 天练习：工具调用（function calling）——手写完整调用闭环。

核心认知（最重要的一句）：
    模型自己不会执行任何代码/函数。它只会做一件事——在回复里「输出一段结构化的调用请求」：
    想调哪个函数、传什么参数（JSON）。真正执行函数的是我们的程序。
    整个流程是一个「循环」，直到模型不再请求调工具、直接给出最终回答：

        用户提问 → 发给模型
        → 模型说「我要调 get_weather(city="成都")」
        → 我们的程序执行 get_weather，把结果塞回 messages
        → 再发给模型
        → 模型看到结果，给出最终回答

带 tools 参数时，模型的回复里多了一个可能性：message 里出现 tool_calls 字段（之前只有 content）。

运行：
    python chat.py                    # 交互模式
    python chat.py "成都今天天气怎么样，现在几点？"

看看代码里的三个角色：
    role="user"       用户的提问
    role="assistant"  模型的回复（可能带 tool_calls，表示「我要调工具」）
    role="tool"       工具执行的结果（必须带 tool_call_id 对应哪次调用）
"""

import ast
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import requests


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
URL = f"{BASE_URL}/chat/completions"


# ══════════════════════════════════════════════════════════
# 一、本地工具（真正干活的函数）——模型只是「请求调用」，执行在这里
# ══════════════════════════════════════════════════════════

def get_weather(city: str) -> str:
    """查询城市天气（假数据，模拟调用外部 API）。"""
    fake = {"成都": "多云，18~25℃，微风", "北京": "晴，10~20℃", "上海": "小雨，16~22℃"}
    return fake.get(city, f"{city}：暂无数据")


def get_current_time() -> str:
    """获取当前时间。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def calculate(expression: str) -> str:
    """计算数学表达式，例如 '3 * (2 + 5)'。用 ast 安全求值，不用 eval。"""
    try:
        # 只允许算术 AST 节点，防止执行任意代码（eval 的安全做法）
        node = ast.parse(expression, mode="eval")

        def _eval(n):
            if isinstance(n, ast.Expression):
                return _eval(n.body)
            if isinstance(n, ast.Constant):
                return n.value
            if isinstance(n, ast.BinOp):
                left, right = _eval(n.left), _eval(n.right)
                ops = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
                       ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
                       ast.Pow: lambda a, b: a ** b}
                return ops[type(n.op)](left, right)
            raise ValueError("不支持的表达式")

        return str(_eval(node))
    except Exception as e:
        return f"计算失败：{e}"


# 工具名 → 函数的映射：模型返回工具名后，咱们靠这个表找到对应函数
TOOL_FUNCTIONS = {
    "get_weather": get_weather,
    "get_current_time": get_current_time,
    "calculate": calculate,
}


# ══════════════════════════════════════════════════════════
# 二、给模型看的工具说明书（JSON Schema）
# 模型靠这段描述才知道「有哪些工具、各要什么参数」，描述写得越清楚它调得越准
# ══════════════════════════════════════════════════════════

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询指定城市的天气",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，例如 成都"},
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前的日期和时间",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "计算数学表达式",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式，如 3*(2+5)"},
                },
                "required": ["expression"],
            },
        },
    },
]


# ══════════════════════════════════════════════════════════
# 三、调用模型（带 tools）
# ══════════════════════════════════════════════════════════

def call_llm(messages: list) -> dict:
    """发一次请求，返回 choices[0].message 这个字典。"""
    resp = requests.post(
        URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={"model": MODEL, "messages": messages, "temperature": 0.3, "tools": TOOLS},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]


def run(question: str) -> str:
    """完整的 Agent 循环：想 → 调工具 → 观察 → 再想……直到给出最终回答。"""
    messages = [
        {"role": "system", "content": "你是一个简洁的助手。需要时请调用工具获取信息或计算。"},
        {"role": "user", "content": question},
    ]

    # 最多循环 5 轮，防止模型抽风无限调工具（工程上的「护栏」）
    for step in range(1, 6):
        message = call_llm(messages)
        tool_calls = message.get("tool_calls")

        # 情况 A：没有 tool_calls → 模型给出了最终回答，结束循环
        if not tool_calls:
            print(f"[最终回答] {message.get('content')}")
            return message.get("content") or ""

        # 情况 B：模型要调工具。先把「模型要调工具」这条 assistant 消息原样放进历史
        # （必须放：后面 role=tool 的结果要靠 tool_call_id 跟它配对）
        messages.append(message)

        for tc in tool_calls:
            fn_name = tc["function"]["name"]

            # arguments 是 JSON 字符串（不是 dict），要自己 json.loads
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}

            print(f"[第{step}步] 模型请求调用工具: {fn_name}({args})")

            # 在工具表里找到并执行；找不到或抛异常都要返回一个结果，否则循环卡死
            fn = TOOL_FUNCTIONS.get(fn_name)
            try:
                result = fn(**args) if fn else f"错误：未知工具 {fn_name}"
            except Exception as e:
                result = f"错误：工具执行失败 {e}"

            print(f"         执行结果: {result}")

            # 把工具结果塞回历史：role 必须是 "tool"，并带上 tool_call_id
            # content 必须是字符串（不能直接塞 dict），模型从这里看到「观察结果」
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": str(result),
            })

    print("[警告] 达到最大步数，停止")
    return ""


def main() -> None:
    """程序入口：命令行传问题就直接回答，否则进入交互模式。"""
    if not API_KEY:
        print("请先在 .env 或环境变量里设置 LLM_API_KEY")
        raise SystemExit(1)

    # sys.argv 是命令行参数列表：sys.argv[0] 是脚本名，其余是用户传入的问题
    if len(sys.argv) > 1:
        run(" ".join(sys.argv[1:]))
    else:
        print("输入问题（工具调用演示），/exit 退出\n")
        while True:
            try:
                q = input("你> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                continue
            if q == "/exit":
                break
            run(q)
            print()


# 标准入口约定：只有直接运行本文件时才调用 main()
# （main 这个名字是习惯，不是语法规定；真正关键的是 __name__ == "__main__" 这个判断）
if __name__ == "__main__":
    main()