# 04 tool-calling：工具调用（function calling）

第 4 天练习：手写完整的工具调用闭环——这就是 Agent 的雏形。

## 核心认知

**模型不会执行任何代码，它只会说「我想调哪个函数、传什么参数」。** 真正执行函数的是你的程序，执行完把结果塞回 messages 再发给模型，模型据此给出最终回答。整个过程是一个循环：

```
用户提问 → 模型 → tool_calls → 程序执行工具 → role=tool 结果回填 → 模型 → 最终回答
```

请求里新增 `tools` 字段（JSON Schema 描述每个工具的名字、用途、参数）。开启后，模型回复的 message 里除了 `content`，还可能带 `tool_calls` 字段，形如：

```json
{"id":"call_xxx","type":"function","function":{"name":"get_weather","arguments":"{\"city\":\"成都\"}"}}
```

注意 `arguments` 是 **JSON 字符串**，要自己 `json.loads`。

## 运行

```powershell
python chat.py "成都今天天气怎么样，现在几点？"
python chat.py "帮我算一下 12*(7+3)"
python chat.py
```

## 任务

1. 问一个需要两个工具的问题（如上），观察模型连续调了哪几个工具、返回了什么。
2. 问一个**不需要工具**的问题（如「1+1等于几」），看它是直接回答还是调工具。
3. 把 `TOOLS` 里 `get_weather` 的 description 改模糊一点（比如只写「查询」），看模型还能不能正确调用——体会「工具描述写得好不好」有多重要。

## 思考题

- 如果模型要调的工具不存在，或者参数 JSON 解析失败，你的程序应该怎么办？
- 为什么要设置最大循环次数？