"""第 5 天练习：脱离框架，手写一个 ReAct Agent。

ReAct = Reasoning（思考）+ Acting（行动）。
和昨天的 function calling 是同一个循环，区别在于：昨天模型的「思考」藏在
tool_calls 里看不见；今天我们不给 tools 参数，而是**用提示词约定一种文本格式**，
让模型把「思考」写出来，我们再用代码解析它要做什么。

约定的文本格式（模型必须按这个格式输出）：

    Thought: 我需要先查一下成都的天气
    Action: get_weather({"city": "成都"})

    然后我们程序把工具执行结果以这种形式发回去：
    Observation: 多云，18~25℃，微风

    模型看到 Observation 后继续：
    Thought: 我已经知道天气了，可以回答
    Final Answer: 成都今天多云，18~25℃。

循环直到出现 Final Answer，或者达到最大步数。

为什么先学「文本格式版」再学「原生 tools 版」？
  - 文本版让你看清 ReAct 的本质：提示词约定 + 解析 + 循环 + 观察回填
  - 原生 function-calling（昨天那种）是把这个格式交给模型和 API 规范化了
  - 很多框架（LangGraph 等）底层就是这类循环，原理相通

运行：
    python chat.py "成都今天天气怎么样？顺便算一下 12*(7+3)"
    python chat.py      # 交互模式
"""

import ast
import json
import os
import re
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
# 一、工具函数（和昨天一样，真正执行的地方）
# ══════════════════════════════════════════════════════════

def get_weather(city: str) -> str:
    fake = {"成都": "多云，18~25℃，微风", "北京": "晴，10~20℃", "上海": "小雨，16~22℃"}
    return fake.get(city, f"{city}：暂无数据")


def get_current_time() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def calculate(expression: str) -> str:
    try:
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


TOOLS = {"get_weather": get_weather, "get_current_time": get_current_time, "calculate": calculate}

# ══════════════════════════════════════════════════════════
# 二、系统提示词：教模型按 ReAct 格式输出
#    （没有 tools 参数了，工具说明全部写在提示词里）
# ══════════════════════════════════════════════════════════

SYSTEM_PROMPT = """你是一个可以使用工具的助手。请严格按照下面的格式回答，每次只输出一步：

Thought: 你的思考过程
Action: 工具名({"参数名": "参数值"})

或者，当你已经可以回答用户时，输出：

Thought: 你的思考过程
Final Answer: 最终回答

可用工具（Action 后面必须是一个合法 JSON，参数用双引号）：
- get_weather({"city": "城市名"})  查询城市天气
- get_current_time({})            获取当前时间
- calculate({"expression": "数学表达式"})  计算数学表达式，如 12*(7+3)

规则：
1. 每次只输出一个 Thought 和一个 Action，或者一个 Thought 和一个 Final Answer，不要同时输出两者。
2. 不要在 Action 后面写解释文字。
3. 收到 Observation 后继续按格式输出。"""


# ══════════════════════════════════════════════════════════
# 三、解析模型输出
# ══════════════════════════════════════════════════════════

def parse_action(text: str):
    """从模型输出中解析 Action: 工具名({...})。解析失败返回 None。"""
    # re.search 按正则表达式找匹配：r"" 是原始字符串，\s 表示空白字符。
    # 注意这里的 (.*) 是「贪婪」匹配（一直匹配到这一行的最后一个 )）：
    # 如果写成 (.*?) 非贪婪，遇到参数里本身带括号（如 "12*(7+3)"）会被截断！
    m = re.search(r"^Action\s*:\s*(\w+)\s*\((.*)\)\s*$", text, re.MULTILINE)
    if not m:
        return None
    name, args_str = m.group(1), m.group(2).strip()
    if not args_str:
        return name, {}
    try:
        args = json.loads(args_str)
        return name, args
    except json.JSONDecodeError:
        return name, None   # 参数不是合法 JSON


def ask_llm(messages: list) -> str:
    """不带 tools 参数，纯聊天接口。返回模型的文本回复。"""
    resp = requests.post(
        URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={"model": MODEL, "messages": messages, "temperature": 0.2},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


# ══════════════════════════════════════════════════════════
# 四、ReAct 主循环
# ══════════════════════════════════════════════════════════

def run(question: str, max_steps: int = 8) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    for step in range(1, max_steps + 1):
        reply = ask_llm(messages)
        print(f"--- 第 {step} 步 | 模型输出 ---\n{reply}\n")

        # 情况 1：模型给出了 Final Answer，结束
        # re.search 找 "Final Answer:" 后面的所有内容
        fm = re.search(r"Final Answer\s*:\s*(.*)", reply, re.DOTALL)
        if fm:
            return fm.group(1).strip()

        # 情况 2：模型给出 Action，解析并执行
        parsed = parse_action(reply)
        if parsed is None:
            # 模型没按格式输出：提醒它一下，继续下一轮
            observation = "格式错误：请严格按 Thought / Action 或 Thought / Final Answer 的格式输出。"
        else:
            name, args = parsed
            fn = TOOLS.get(name)
            if fn is None:
                observation = f"错误：没有名为 {name} 的工具，可用工具：{list(TOOLS)}"
            elif args is None:
                observation = "错误：Action 括号里的参数不是合法 JSON。"
            else:
                try:
                    observation = str(fn(**args))
                except Exception as e:
                    observation = f"错误：工具执行失败 {e}"
            print(f"[执行] {name}({args}) → {observation}\n")

        # 把模型的这步输出和观察结果都放回历史，进入下一轮
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": f"Observation: {observation}"})

    return "（已达到最大步数，未得出最终答案）"


def main() -> None:
    if not API_KEY:
        print("请先在 .env 或环境变量里设置 LLM_API_KEY")
        raise SystemExit(1)

    if len(sys.argv) > 1:
        print("最终回答：", run(" ".join(sys.argv[1:])))
    else:
        print("输入问题（ReAct Agent），/exit 退出\n")
        while True:
            try:
                q = input("你> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                continue
            if q == "/exit":
                break
            print("最终回答：", run(q))
            print()


if __name__ == "__main__":
    main()