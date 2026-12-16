"""第 1 天练习：调用一次大模型对话 API。

目标：不借助任何框架，用最原始的方式发送一次 HTTP 请求，看清楚
「请求里到底发了什么」「响应里到底回了什么」。

运行前先准备 API key（二选一）：
  方式 A：在仓库根目录的 .env 文件里写一行（推荐，一次配置长期可用）
      LLM_API_KEY=你的key
  方式 B：在当前 PowerShell 窗口里临时设置环境变量
      $env:LLM_API_KEY = "你的 key"
      $env:LLM_BASE_URL = "https://api.deepseek.com"   # 可选，默认 DeepSeek
      $env:LLM_MODEL    = "deepseek-chat"              # 可选

运行：
    python chat.py "你好，介绍一下你自己"

──────────────────────────────────────────────
给 Java 开发者的 Python 速读对照（看懂这个文件就够用了）：
  import 模块        ≈ Java 的 import（但 Python 用「模块.函数()」，没有包路径）
  没有分号、没有大括号，靠「缩进」表示代码块（4 个空格）
  def foo(x: str) -> None:   ≈ 方法定义，冒号后面是类型标注（只提示，运行时不检查）
  dict {"a": 1}      ≈ HashMap / Map（键值对，可以用 json 式的字面量直接写）
  list [1, 2, 3]     ≈ ArrayList / List
  字符串 f"Hello {name}"  ≈ Java 15+ 的 "Hello %s".formatted(name) 或 String.format
  None               ≈ null
  if not x:          ≈ if (x == null) 或 if (!x) —— Python 里空字符串/空列表/None 都算「假」
  for line in lines: ≈ for-each 循环
  .strip() / .split(sep, 1)  ≈ String.trim() / split(..., limit)
  if __name__ == "__main__": ≈ 程序入口（相当于 public static void main），
                               只有直接运行本文件时才会执行下面的 main()
──────────────────────────────────────────────
"""

# ── 导入标准库 ────────────────────────────────────────────
import os                          # 读写「环境变量」（操作系统级别的键值对，相当于 System.getenv）
import sys                         # 与 Python 解释器交互：sys.argv（命令行参数）、sys.exit（退出程序）
from pathlib import Path           # 更现代的文件路径操作类（≈ java.nio.file.Path），比 os.path 好用

# ── 导入第三方库 ──────────────────────────────────────────
# requests 不是标准库，需要先 pip install requests；
# pip 相当于 Maven，requests 相当于一个 HTTP 客户端库（≈ Java 的 HttpClient / OkHttp / RestTemplate）
import requests


# ── 自定义函数 ────────────────────────────────────────────
# 语法：def 函数名(参数: 类型标注) -> 返回类型标注:
# 类型标注只是给人和 IDE 看的，Python 运行时不会强制检查（类似 TypeScript 的「擦除」）
def load_dotenv() -> None:
    """从仓库根目录的 .env 读取配置（若存在），不覆盖已设置的环境变量。

    为什么需要它：把 API key 放在 .env 文件里，避免每开一个新终端都重新设环境变量；
    同时 .env 已被 .gitignore 忽略，不会被提交到 GitHub 泄露。
    """
    # __file__ 是「当前这个 .py 文件的路径」，相当于 Java 里取类所在的文件位置。
    #   .resolve()  转成绝对路径
    #   .parents[2] 往上数两级目录：chat.py → 01-hello-llm → labs → AI_LEARN（仓库根目录）
    #   / ".env"    用 / 拼接路径（Python 里最推荐的拼路径写法，比字符串相加安全）
    env_file = Path(__file__).resolve().parents[2] / ".env"

    # 文件不存在就直接返回（None 相当于 return;）
    if not env_file.exists():
        return

    # read_text(encoding="utf-8") 把整个文件读成字符串；.splitlines() 按行切成列表。
    # 中文注释/内容必须显式指定 utf-8，否则 Windows 默认编码可能乱码。
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()                # 去掉行首行尾空白（≈ String.trim()）
        # 跳过空行、以 # 开头的注释行、以及不含 = 的非法行
        if not line or line.startswith("#") or "=" not in line:
            continue                       # ≈ continue
        # split("=", 1) 只切一次，结果是一个两元素列表 [key, value]，用 a, b 解包接收
        key, value = line.split("=", 1)
        # os.environ 是「环境变量」字典（≈ System.getenv() 的 Map 版）
        # setdefault：如果 key 不存在才写入；已经通过命令行设过的环境变量优先，不会被 .env 覆盖
        os.environ.setdefault(key.strip(), value.strip())


# 模块被导入/执行时，这里先跑一次：把 .env 里的配置灌进环境变量
load_dotenv()

# ── 配置项 ────────────────────────────────────────────────
# os.environ.get("KEY", "默认值") ≈ System.getenv().getOrDefault("KEY", "默认值")
# 所有可变配置集中在这里，换模型只改这里/改 .env
API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")  # 去掉末尾多余的 /
MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")


# ── 主流程 ────────────────────────────────────────────────
def main() -> None:
    # 防御性检查：没有 key 就直接退出，避免发出去一个注定 401 的请求
    if not API_KEY:
        print("请先设置环境变量 LLM_API_KEY")
        sys.exit(1)                    # 退出程序并返回退出码 1（≈ System.exit(1)）；0 表示成功

    # sys.argv 是「命令行参数」列表，sys.argv[0] 是脚本名本身，后面的才是用户传入的内容。
    # " ".join(...) 用空格把多个参数拼成一个句子；
    # 用 or 给默认值：如果拼接结果是空字符串（没人传参数），就取后面的默认问题。
    question = " ".join(sys.argv[1:]) or "你好，介绍一下你自己"

    # 请求体：OpenAI 兼容格式，几乎所有国内模型平台（DeepSeek、通义、豆包、Kimi…）都遵循这种结构。
    # Python 的字典 {"key": value} 可以直接原样序列化成 JSON，相当于 Java 里 new 一个 Map/Record 再交给 Jackson。
    #   model       用哪个模型
    #   messages    聊天历史，是一个「数组」，每条消息有 role（谁说的）和 content（说了什么）：
    #               system    = 系统提示词，设定模型的角色和规则
    #               user      = 用户说的话（这里就是命令行传进来的问题）
    #               assistant = 模型说过的话（多轮对话时要把历史回答也放进来）
    #   temperature 采样随机性，0~2 之间。越低越稳定保守，越高越发散有创意
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "你是一个简洁的助手。"},
            {"role": "user", "content": question},
        ],
        "temperature": 0.7,
    }

    # 发送 HTTP POST 请求（≈ RestTemplate.postForObject / OkHttp 的 call）
    # f"..." 是 f-string：花括号里可以写变量/表达式，运行时会自动替换成值
    # json=payload   会自动把字典序列化成 JSON 放进请求体，并加上 Content-Type: application/json
    # headers        Authorization: Bearer <key> 是标准的 API key 认证方式
    # timeout=60     最多等 60 秒，超时会抛异常（一定要设，否则可能一直挂着）
    # resp 是响应对象，下面的 raise_for_status() 遇到 4xx/5xx 会抛异常，相当于手动检查状态码
    resp = requests.post(
        f"{BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()            # 非 2xx 状态码就抛出异常
    data = resp.json()                 # 把响应体解析成 Python 字典/列表（相当于 JSON → Map）

    # 响应 JSON 的关键结构：
    #   data["choices"][0]["message"]["content"]  → 模型的回答文本
    #   data["usage"]                              → token 用量（计费依据）
    #         prompt_tokens    输入消耗；completion_tokens 输出消耗；total_tokens 合计
    # data.get("usage") 比 data["usage"] 更安全：键不存在时返回 None 而不是抛 KeyError
    print("=== 模型回答 ===")
    print(data["choices"][0]["message"]["content"])
    print("=== token 用量 ===")
    print(data.get("usage"))


# 程序入口：只有「直接运行这个文件」（python chat.py）时，下面的 main() 才会执行；
# 如果以后别的文件 import 这个模块，是不会跑的（相当于 Java 的 main 方法入口约定）。
if __name__ == "__main__":
    main()