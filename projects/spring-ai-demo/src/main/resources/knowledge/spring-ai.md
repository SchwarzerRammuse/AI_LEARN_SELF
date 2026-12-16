# Spring AI 常用组件

## ChatClient
统一调用大模型的入口：`prompt().system()/user()` → `call()/stream()` → `content()`。

## Advisor（拦截器）
在请求前、响应后处理消息。典型例子是 `MessageChatMemoryAdvisor`（多轮记忆），后续 RAG 也可以做成一个检索 Advisor。

## @Tool 工具调用
在方法上加 `@Tool` / `@ToolParam`，框架自动生成 JSON Schema；模型决定调用时，框架通过反射执行方法并回填结果，循环直到模型给出最终回答。

## EmbeddingModel
把文本转成向量。它与 chat 模型是两套模型：chat 负责生成，embedding 负责「理解语义做检索」。DeepSeek 只提供 chat，embedding 需要另接（例如 BAAI/bge-m3）。
