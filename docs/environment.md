# 本地环境部署手册（Windows）

给后续 AI 助手 / 换电脑时复现环境用。**每台电脑的路径和代理端口可能不同，按实际情况调整。**

## 0. 环境总览（2026-12-16 这台电脑的实际状态）

| 组件 | 版本 | 路径 / 说明 |
|---|---|---|
| 系统 | Windows | PowerShell 7.6 |
| VS Code | 1.149.1 | 用户级安装：`%LOCALAPPDATA%\Programs\Microsoft Visual Studio Code` |
| Python | 3.13.17 | 用户级安装：`%LOCALAPPDATA%\Programs\Python\Python313\python.exe`，已 `pip install requests` |
| JDK | 25.0.2 (LTS) | `C:\Users\laiju\tools\jdk25\jdk-25.0.2`，用于阶段二 Java 主项目 |
| Maven | 3.9.16 | `C:\Users\laiju\tools\maven\apache-maven-3.9.16`，`~/.m2/settings.xml` 已配阿里云镜像（maven.aliyun.com/repository/public） |
| IntelliJ IDEA | 2023.2.1 | 已有 |
| Git | 2.28.0 | 已有，远程走 SSH |
| 本机代理 | 127.0.0.1:7897 | 代理软件开启时可用（Clash 类，系统代理已指向它） |

## 1. VS Code

### 1.1 安装（用户级，不需要管理员）

```powershell
winget install --id Microsoft.VisualStudioCode --scope user --source winget --accept-package-agreements --accept-source-agreements --silent
```

### 1.2 已装扩展（共 5 个）

| 扩展 | ID | 版本 | 作用 |
|---|---|---|---|
| Python | `ms-python.python` | 2026.14.0 | 运行/调试 Python、解释器选择 |
| Python Debugger | `ms-python.debugpy` | 2026.6.0 | Python 调试器（随 Python 扩展安装） |
| Python Environments | `ms-python.vscode-python-envs` | 1.46.0 | 环境管理（随 Python 扩展安装） |
| **Pylance** | `ms-python.vscode-pylance` | 2026.4.103 | Python 语言服务器（补全、跳转、悬停提示）**必须单独装**，否则回退到 Jedi 会反复崩溃 |
| Markdown Preview Enhanced | `shd101wyy.markdown-preview-enhanced` | 0.8.42 | Markdown 阅读/预览（VS Code 自带的 Ctrl+Shift+V 预览也能用） |

### 1.3 安装命令（新电脑）

```powershell
# 1) Python 扩展（走代理；若卡住/超时，可改用方法二）
$env:HTTP_PROXY="http://127.0.0.1:7897"; $env:HTTPS_PROXY="http://127.0.0.1:7897"
code --install-extension ms-python.python --force

# 2) Pylance：微软扩展源下载 76MB，走代理约 30 秒，再本地装
$vsix = "$env:TEMP\vscode-pylance.vsix"
curl.exe -sL -x http://127.0.0.1:7897 -o $vsix "https://ms-python.gallerycdn.vsassets.io/extensions/ms-python/vscode-pylance/2026.4.103/1797269211726/Microsoft.VisualStudio.Services.VSIXPackage"
code --install-extension $vsix --force

# 3) Markdown Preview Enhanced：微软源很慢，改从 Open VSX 镜像下载，再本地装
$vsix = "$env:TEMP\markdown-preview-enhanced.vsix"
curl.exe -sL -x http://127.0.0.1:7897 -o $vsix "https://open-vsx.org/api/shd101wyy/markdown-preview-enhanced/0.8.42/file/shd101wyy.markdown-preview-enhanced-0.8.42.vsix"
code --install-extension $vsix --force
```

> 经验：`code --install-extension <id>` 走微软市场在国内经常很慢/超时；**用 curl 走代理把 .vsix 下到临时目录再本地安装**更稳。
> 查扩展最新版本号：POST `https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery`；或用 Open VSX 的 REST API（`https://open-vsx.org/api/<publisher>/<name>/latest`）。

### 1.4 工作区设置（`.vscode/settings.json`）

该文件**被 `.gitignore` 忽略，不随仓库同步**，新电脑需手动创建 `C:\Users\laiju\Desktop\AI_LEARN\.vscode\settings.json`：

```json
{
  "python.defaultInterpreterPath": "C:\\Users\\laiju\\AppData\\Local\\Programs\\Python\\Python313\\python.exe",
  "python.terminal.useEnvFile": true,
  "python.languageServer": "Pylance"
}
```

（路径按新电脑的实际 Python 路径改；`useEnvFile: true` 让 VS Code 集成终端也加载 `.env`。）

## 2. Python

### 2.1 安装（用户级）

```powershell
winget install --id Python.Python.3.13 --scope user --source winget --accept-package-agreements --accept-source-agreements --silent
```

装完路径为 `%LOCALAPPDATA%\Programs\Python\Python313\python.exe`，命令行里 `python` 即可用（新开终端生效）。

### 2.2 依赖

```powershell
python -m pip install requests
```

目前练习（`labs/`）按需安装的 Python 依赖：`requests`、`psycopg[binary]`、`qdrant-client`；文档解析实验（`labs/09-doc-parsing/`）另用 `python-docx`、`pypdf`、`beautifulsoup4`、`reportlab`、`tiktoken`。不需要建虚拟环境。

## 3. Git 与 GitHub（SSH）

```powershell
# 仓库已克隆在 C:\Users\laiju\Desktop\AI_LEARN，远程为：
#   git@github.com:SchwarzerRammuse/AI_LEARN_SELF.git（master 分支）
# SSH 走 443 端口 + 本机代理，写入 ~/.ssh/config：
```

`~/.ssh/config`：

```
Host github.com
  HostName ssh.github.com
  Port 443
  User git
  IdentityFile ~/.ssh/id_rsa
  IdentitiesOnly yes
  ProxyCommand "C:/Program Files/Git/mingw64/bin/connect.exe" -S 127.0.0.1:7897 %h %p
```

说明：
- GitHub 已不再支持账号密码做 git 认证，只能用 SSH 密钥或 PAT。
- 公钥需已添加到 GitHub 账号（Settings → SSH and GPG keys）。
- git 全局也配了 HTTPS 备用代理：`git config --global http.https://github.com.proxy http://127.0.0.1:7897`。
- 推送偶尔报 `kex_exchange_identification` / `Connection closed by remote host`，是代理抖动，重试一次即可。

## 4. 模型 API 与向量库配置（`.env`）

- 仓库根目录需有 `.env`（已被 `.gitignore` 忽略，**绝不提交**）。换电脑时把旧电脑的 `.env` 用私密方式拷过去，或按下面模板重填：

```
LLM_API_KEY=你的DeepSeek key
# LLM_BASE_URL=https://api.deepseek.com
# LLM_MODEL=deepseek-chat
# RAG 向量模型（硅基流动，免费 BAAI/bge-m3，1024 维）
EMBEDDING_API_KEY=你的硅基流动 key
# 向量库：Neon 云端 PostgreSQL + pgvector（注意是 jdbc: 前缀，且去掉 Neon 自带串里的 channel_binding 参数）
PG_JDBC_URL=jdbc:postgresql://<你的Neon主机>:5432/neondb?sslmode=require
PG_USER=<Neon用户名>
PG_PASSWORD=<Neon密码>
```

- 所有练习脚本都会自动从仓库根目录的 `.env` 读取 `LLM_API_KEY`，也可用环境变量临时覆盖。
- 接口为 OpenAI 兼容格式：`POST {BASE_URL}/chat/completions`。
- `application.yml` 用 `spring.config.import` 兼容三种启动目录（仓库根 `.env`、`projects/../.env`、`projects/spring-ai-demo/../../.env`），所以从哪一级启动都能读到。
- **Neon 连接串转换**：Neon 控制台（Connect）给的是 `postgresql://user:pass@ep-xxx-pooler.c-5.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require`，要拆成三项：
  - `PG_JDBC_URL=jdbc:postgresql://ep-xxx-pooler.c-5.ap-southeast-1.aws.neon.tech:5432/neondb?sslmode=require`（加 `jdbc:` 前缀、补 `:5432`、删掉 `channel_binding=require`——pgjdbc 不认它）
  - `PG_USER=neondb_owner`、`PG_PASSWORD=...`
- **Neon 免费档**：免信用卡、无时间限制；5 分钟无请求计算自动休眠（不计费），下次请求自动唤醒（首次连接约 2–5 秒）；每项目 1GB 存储。控制台：`https://console.neon.tech`，区域选 Singapore。`vector` 扩展不用手动开，应用启动时 `PgVectorStore` 的 `initialize-schema: true` 会自动 `CREATE EXTENSION` + 建表 `rag_documents` + HNSW 索引。
- 本机不需要 Docker / PostgreSQL / WSL（云端库，任何电脑连同一个 `PG_JDBC_URL` 就行；多个电脑看到同一份向量数据）。

## 5. Java 主项目环境（`projects/spring-ai-demo`）

| 组件 | 版本 | 本机路径 |
|---|---|---|
| JDK | 25.0.2 (LTS) | `C:\Users\laiju\tools\jdk25\jdk-25.0.2` |
| Maven | 3.9.16 | `C:\Users\laiju\tools\maven\apache-maven-3.9.16` |
| IntelliJ IDEA | 2023.2.1 (Ultimate) | 已有（版本偏老，见下方说明） |

- 新电脑没有 JDK 时：`winget install --id EclipseAdoptium.Temurin.25.JDK`（或手动下载 Temurin 25 解压到 `C:\Users\laiju\tools\jdk25\`）；确认 `java -version` 是 25。
- Maven 手动解压到 `C:\Users\laiju\tools\maven\apache-maven-3.9.16`，`~/.m2/settings.xml` 配阿里云镜像：

```xml
<settings>
  <mirrors>
    <mirror>
      <id>aliyun</id>
      <mirrorOf>central</mirrorOf>
      <url>https://maven.aliyun.com/repository/public</url>
    </mirror>
  </mirrors>
</settings>
```

- 命令行启动（任选一个）：
  - `mvn spring-boot:run`（工作目录 `projects/spring-ai-demo`，默认 8080 端口）
  - 或 `java -jar target/spring-ai-demo-0.0.1-SNAPSHOT.jar`
  - PowerShell 临时指定 JDK：`$env:JAVA_HOME="C:\Users\laiju\tools\jdk25\jdk-25.0.2"`
- IDEA 说明：2023.2.1 对 Java 25 / Spring Boot 4 / Spring AI 2.x 支持不全，代码里可能有**红色/黄色波浪线**；以 `mvn compile` 通过、服务能起为准。IDEA 里只给 `projects` 这一个项目指定使用 Maven 3.9.16（Settings → Build Tools → Maven → Maven home path），**不要改全局配置**，其他工作项目还要用。IDEA 里若以 `projects` 为项目根启动，工作目录是 `projects`，`application.yml` 的 `.env` 多路径导入已兼容。
- pom 关键依赖（Spring AI 版本由 `spring-ai-bom:2.1.0` 管理）：`spring-ai-starter-model-openai`、`spring-ai-vector-store`、`spring-ai-starter-vector-store-pgvector`、`org.postgresql:postgresql`（runtime）、`spring-boot-starter-webflux`。
- `application.yml` 关键配置：`server.port: 8080`；`spring.datasource.url/username/password` 取 `.env` 的 `PG_*`；`spring.ai.vectorstore.pgvector` 下 `dimensions: 1024`、`index-type: HNSW`、`distance-type: COSINE_DISTANCE`、`id-type: TEXT`、`table-name: rag_documents`、`initialize-schema: true`。

## 6. 新电脑从零部署顺序（checklist）

1. 装 Git；生成/拷贝 SSH 密钥并加到 GitHub，按第 3 节写 `~/.ssh/config`（代理端口按新电脑实际改）。
2. `git clone git@github.com:SchwarzerRammuse/AI_LEARN_SELF.git`（或 `git pull` 到本地目录）。
3. 装 JDK 25 + Maven 3.9.16 + 配阿里云镜像（第 5 节）；装 Python 3.13 + `pip install requests`（第 2 节）；VS Code 可选（第 1 节）。
4. 在仓库根建 `.env`：填 `LLM_API_KEY`、`EMBEDDING_API_KEY`、`PG_JDBC_URL`、`PG_USER`、`PG_PASSWORD`（第 4 节；可直接从旧电脑拷）。
5. 验证 Python：`python .\labs\01-hello-llm\chat.py "你好"`，能打印回答和 token 用量。
6. 验证 Java：`cd projects\spring-ai-demo` → `mvn -q compile` → `mvn spring-boot:run`，看到 `Started SpringAiDemoApplication`。
7. 验证 RAG + 向量库：`curl.exe "http://localhost:8080/rag?question=RAG和微调有什么区别"`，应返回 `answer` + `sources`（带相似度）；此时库里 `rag_documents` 表有 7 行切片。
8. 改完东西立刻 `git add -A && git commit && git push`（推送抖动重试即可；代理没开时 git 会连不上）。

> 网络：git 推拉/Neon 控制台通常需要本机代理（Clash 类，端口 7897）开启；DeepSeek / 硅基流动 / Neon 的 5432 数据库连接在国内直连一般可用，不稳时再考虑代理（JDBC 需要 Clash 开 TUN 模式或在 JVM 参数里加 socks 代理）。

## 7. 验证环境是否就绪

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
python .\labs\01-hello-llm\chat.py "你好"
```

能打印出「模型回答」和 token 用量即说明 Python、依赖、`.env` 都通了。

VS Code 里打开 `AI_LEARN` 文件夹：右下角显示 Python 3.13.17、无红色报错弹窗、`.md` 可按 `Ctrl+Shift+V` 预览即就绪。

Java 侧验证见第 6 节第 6、7 步。