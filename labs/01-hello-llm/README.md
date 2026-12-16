# 01 hello-llm：调通模型 API

第 1 天练习：脱离框架，直接发一次 HTTP 请求调用大模型。

## 准备

1. 到 DeepSeek 开放平台（或通义 / 豆包等任一 OpenAI 兼容平台）申请 API key。
2. 安装依赖：`pip install requests`
3. 设置环境变量（PowerShell）：

```powershell
$env:LLM_API_KEY = "你的 key"
```

## 运行

```powershell
python chat.py "你好，介绍一下你自己"
```

## 看点

- 请求体里 `messages` 是数组，每条有 `role`（system / user / assistant）和 `content`。
- 模型本身没有记忆，每次请求都是独立的——「多轮对话」是靠把历史消息重新发一遍实现的。
- 响应里的 `usage` 告诉你这次消耗了多少输入和输出 token。
- `temperature` 控制随机性：越低越稳定，越高越发散。