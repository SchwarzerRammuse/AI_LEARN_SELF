# 03 streaming：流式输出（SSE）

第 3 天练习：在多轮对话的基础上，把「等完整回答」改成「流式逐字输出」。

## 运行

```powershell
python chat.py
```

## 核心知识点

- 请求体加 `"stream": true`，响应类型从普通 JSON 变成 **SSE（Server-Sent Events）**，一行一行推送。
- 每行格式：`data: {"choices":[{"delta":{"content":"…"}}]}`，最后一个分片带 `usage`，以 `data: [DONE]` 结束。
- 流式模式下返回的是 `delta`（增量碎片）而不是 `message`（完整消息），客户端自己拼接。
- 流式默认不返回 token 用量，需要 `stream_options: {"include_usage": true}`。

## 任务

1. 问一个长一点的问题（比如「用 300 字介绍一下 RAG」），观察字是一个个蹦出来的，还是整段出来的。
2. 在 `stream_chat` 里临时加一行 `print(raw_line)` 看看原始的 SSE 报文长什么样，看完删掉。
3. 对比：同一条问题，非流式要等几秒才出第一个字？流式第一个字多久出来？

## 思考题

- 流式输出的「首字延迟」为什么对产品体验很重要？
- 如果中途网络断了，已经收到的半截回答怎么办？（提示：try/except 里怎么处理）