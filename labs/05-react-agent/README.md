# 05 react-agent：脱离框架手写 ReAct Agent

第 5 天练习：把「多轮对话 + 工具调用 + 循环」合起来，手写一个 ReAct Agent。

## ReAct 是什么

**Rea**soning + **Act**ing：让模型「先想，再做，看结果，再想」。
不依赖 `tools` 参数，而是用**提示词约定一种文本格式**，模型输出 Thought / Action，我们的程序解析 Action、执行工具、把 Observation 拼回历史，循环直到 Final Answer。

```
Thought: 我需要查成都天气
Action: get_weather({"city": "成都"})
Observation: 多云，18~25℃，微风          ← 程序执行后回填
Thought: 知道了，可以回答
Final Answer: 成都今天多云，18~25℃。
```

## 和昨天 function calling 的关系

同一个循环，两种实现方式：

| | function calling（第 4 天） | ReAct 文本协议（第 5 天） |
|---|---|---|
| 工具说明书 | `tools` 参数（JSON Schema） | 写在 system 提示词里 |
| 模型输出 | 结构化 `tool_calls` | 文本：`Action: 工具名({...})` |
| 思考过程 | 不可见（除非推理模型） | 显式写出 `Thought` |
| 解析 | JSON 字段 | 正则解析文本 |

框架（LangGraph 等）底层就是这类「模型输出 → 解析 → 执行 → 回填 → 循环」的结构。

## 运行

```powershell
python chat.py "成都今天天气怎么样？顺便算一下 12*(7+3)"
python chat.py
```

## 任务

1. 跑上面那句，数一数模型用了多少步、每步的 Thought 是什么。
2. 问一个不需要工具的问题（如「用一句话解释什么是 Agent」），看它是不是直接 Final Answer。
3. 看 `parse_action` 里的正则，试着在脑子里验证它怎么匹配 `Action: get_weather({"city": "成都"})`。
4. （挑战）故意把系统提示词的格式规则删掉一条，看模型会怎样——体会提示词对输出格式的约束有多重要。

## 思考题

- 如果模型一直不输出 Final Answer，一直在循环调工具，程序会怎样？（代码里哪个地方拦住了？）
- 模型输出的 Action 参数不是合法 JSON 时，你的程序为什么不能直接崩掉？