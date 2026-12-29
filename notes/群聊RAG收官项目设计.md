# 群聊 RAG 收官项目设计：群友模拟器

> 状态：v0.1（2026-12-29），已完成导出 Markdown 样本分析，处于 P0 设计。
> 项目暂定目录：`projects/group-chat-rag/`。
> 真实群聊文件只放本地 `data/raw/`（gitignore），仓库只提交合成/脱敏样例与结构说明。

## 1. 导出样本分析结论

样本文件来自本地群聊导出工具，格式**适合直接做 RAG 入库**，结构稳定：

- 文件头是 YAML frontmatter：`title / platform / conversation / conversation_id / chat_type / account / exported_at / message_count / time_range`；
- 正文按天分段：`## YYYY-MM-DD`；
- 每条消息固定标题：`**HH:MM · 发送人**`，正文与标题之间空一行；
- 引用回复：正文开头是 `> **引用 昵称（HH:MM）**` 加若干 `> ...` 引用内容，后面再跟回复正文；
- 系统事件（撤回、拍一拍、改群名、红包等）以斜体行混在消息正文里：`*HH:MM · ...*`；
- 非文本消息用方括号占位符，例如 `[图片]`、`[动画表情]`、`[视频]`、`[分享]`、`[文件]`、`[位置]`、`[小程序]`、`[聊天记录]`；
- 群聊转发/收藏的聊天记录可能是一大段带制表符、HTML 实体、URL 的原始内容，长度可达数万字符。

样本规模与切分估算（不记录任何聊天原文）：

| 指标 | 数值 |
| --- | --- |
| 文件大小 | ~1.82 MB |
| frontmatter `message_count` | 26,103 |
| 顶层消息标题解析数 | 25,697 |
| 正文内系统事件行 | 348 |
| 顶层消息 + 系统事件 | 26,045（与声明值差 58，约 0.2%，解析时 WARN 不报错） |
| 日期跨度 | 655 天（2024-04-10 ~ 2026-12-25） |
| 顶层发送人 | 8 个活跃群友 + `我` + 1 条系统消息 |
| 纯占位符消息 | 4,933 条 |
| 带引用的回复 | 811 条 |
| HTML/分享类超长消息 | 2 条 > 10,000 字符 |
| 含 U+FFFD 替换字符 | 0 |
| 文本消息（去纯占位符/系统消息、>5000 字符长消息） | 20,640 条 |
| 30 分钟会话切分 | 约 2,050 个会话 |
| 300 token 切片（无 overlap） | 约 2,408 个切片，总约 68.6 万 CL100K token |

结论：单群 2.6 万条消息最终只有约 2,400–3,000 个切片（带 overlap 后），Qdrant 和 embedding API 都完全无压力。真正需要认真处理的是**解析清洗、会话切分、人设画像和评测**。

## 2. 产品定义

**群友模拟器**：导入本人微信/QQ 群聊导出的 Markdown，让 AI 基于群聊历史：

1. **群友模拟模式（主模式）**：选一个群 + 一个群友，AI 用这个群友的语气/口头禅/关注点和用户聊天；需要回忆群里发生过的事时，从群聊记录里检索真实片段作为“记忆”，不凭空编造。
2. **群聊问答模式**：把整个群当知识库，回答事实问题，必须带 `[日期 时间 发送人]` 引用；群里没聊过就明确拒答。
3. **后续可选**：多群友群聊房间（多个角色轮流回复）——放到核心链路稳定之后再做。

边界约定：

- 仅作为个人和群友消遣，界面明确标注“AI 模拟，非本人”；
- 直接问“你是不是 AI”时如实说明是 AI 模拟，不欺骗；
- 真实原始聊天不提交 Git，评测集里的真实问题也放本地或脱敏；
- 不做微信/QQ 协议抓取，只消费手动导出的 Markdown。

## 3. 总体架构

```text
本地 Markdown 群聊
      │
      ▼
MarkdownChatParser ──► H2（chat_message / import_file）
      │                         │
      ├─► ChatChunker ──► 批量 Embedding ──► Qdrant（chat_chunks）
      │
      └─► MemberProfileBuilder（统计 + LLM 风格摘要）──► H2（member_profile）

浏览器（静态 HTML/JS）
      │ POST /api/chat/stream (SSE)
      ▼
ChatController ──► ChatService
                     ├─ 群聊问答：Retrieval → rerank → 严格引用 prompt → DeepSeek
                     └─ 群友模拟：PersonaProfile + Retrieval → rerank → 人设 prompt + 最近对话 → DeepSeek
```

技术栈：Java 25 + Spring Boot 4.x + Spring AI 2.x + Qdrant（本机 server 模式）+ H2 文件库 + 静态 Web GUI + SSE。不依赖 Docker 启动，Docker Compose 作为可选交付。

## 4. 数据模型

### 4.1 H2 表

- `import_file`：`id, group_id, group_name, file_name, file_hash, exported_at, declared_count, parsed_count, imported_at`
- `chat_message`：`id, group_id, msg_seq, msg_date, msg_time, sender, content_raw, content_text, msg_type(text/media/system), quote_sender, quote_time, quote_text, is_placeholder, msg_hash, source_file`
- `member_profile`：`id, group_id, sender, message_count, stats_json, profile_text, updated_at`
- `conversation`：`id, group_id, mode(qa/persona), persona_sender, created_at`
- `chat_turn`：`id, conversation_id, role(user/assistant), content, citations_json, created_at`

用途：H2 保存原始消息和成员画像，引用时可以按 `message_ids` 回查原消息；Qdrant 只负责向量检索。

### 4.2 Qdrant 集合 `chat_chunks`

- 向量：1024 维，Cosine（`BAAI/bge-m3`）；
- Point ID：由 `group_id + chunk_seq + content_hash` 生成的确定性 UUID；
- payload：
  - `chunk_id`、`group_id`、`group_name`、`source_file`
  - `message_ids`（对应 H2 的消息 ID）
  - `start_time`、`end_time`（ISO 字符串 + epoch 秒）
  - `speakers`（keyword 数组）
  - `text`（格式化后的聊天片段，带时间与发送人）
  - `token_count`、`msg_count`、`content_hash`
- 索引：`group_id`、`speakers`、`start_time` 建 payload index。

## 5. 解析与清洗设计

1. YAML frontmatter 用 SnakeYAML 解析，得到 `group_id = conversation_id`、`group_name = title/conversation`；缺失时回退到文件名与 H1。
2. 识别 `## YYYY-MM-DD` 和 `**HH:MM · 发送人**`，支持消息正文多行。
3. 把正文拆成三部分：
   - 引用块：首行匹配 `^> \*\*引用 (.+?)（(\d{2}:\d{2})）\*\*$`，后续 `>` 开头行作为引用内容（保留最多 120 字进切片）；
   - 系统事件行：匹配 `^\*HH:MM · .+\*$` 且命中撤回/拍一拍/修改群名/红包/领取等事件，存为 `msg_type=system`，不进入向量切片；
   - 消息正文：剩余内容。
4. 内容清洗：
   - HTML 实体反转义、去除嵌入的原始 HTML/超长 URL 模板；
   - 超过 5,000 字符的分享/聊天记录先提取可读文本、去重重复片段并截断（默认 2,000 字符），同时记录 WARN；
   - 纯占位符正则 `^(\[[^\]\n]+\]\s*)+$` 判定为 `is_placeholder`；带文字的 `[图片]` 等保留在 `content_raw` 里用于统计，不单独进向量切片。
5. 发送人与身份：
   - `我` 表示导出账号本人，保留为特殊 sender；人设可选列表排除 `我` 和系统消息；
   - 引用里的昵称可能是历史群昵称（群友改过名），**不自动合并身份**，原样显示；人设统计只认顶层消息标题中的发送人；
   - 群名修改等系统事件不产生新成员。
6. 消息 ID 与去重：
   - `msg_hash = sha1(group_id | date | time | sender | content_raw)`，同一秒重复内容追加序号防碰撞；
   - 重复导入时按 `msg_hash` 跳过已导入消息；文件级再算 `file_hash` 做快速判断。

## 6. 会话切分与入库设计

- **先切会话**：相邻消息时间差 > 30 分钟，或跨天，开新会话；不跨会话合并切片。
- **再切切片**：会话内按时间顺序拼接消息行，目标 300 token、上限 450 token；超出时切新切片并保留上一切片末尾 1–2 条消息作为 overlap（约 60 token 内）。
- **格式化文本**：
  `[YYYY-MM-DD HH:MM] 发送人：正文`
  有引用时下一行：`↳ 引用 发送人(HH:MM)：引用内容（截断）`
- **过滤规则**：纯占位符、系统事件不进入向量切片；单条超长消息按 token 窗口切分。
- **批量 embedding**：每批 16–32 条文本，失败指数退避重试；写入 Qdrant 分批 upsert（如每批 64–128 点）。
- **增量导入**：只对新 `msg_hash` 做切片/embedding；如果修改了历史消息或执行重建，则按群清理旧切片后重跑；导入接口返回进度日志。
- 预估：单群 2.6 万条消息 → 约 2,400–3,000 个切片，批量 embedding 几分钟内可完成。

## 7. 群友人设模拟设计

### 7.1 成员画像（离线生成）

1. **确定性统计**（不调 LLM，只按该成员顶层消息统计）：
   - 消息数、平均/中位长度、纯表情/占位符占比；
   - 高频方括号表情/表情符号 Top N、标点习惯（`？`/`！`/`哈哈`/`...`）；
   - 高频口头禅/重复短语（按 2–8 字 n-gram 统计并过滤停用词）；
   - 活跃时间段、常聊话题关键词（对该成员文本做 TF-IDF/Top 词）。
2. **LLM 风格摘要**：分层抽样该成员 120–180 条短消息（近期 + 高活跃时段），让 DeepSeek 输出结构化 JSON：
   `tone`、`humor`、`catchphrases`、`favorite_topics`、`interaction_style`、`do`、`dont`。
   明确禁止把模型推测写成真实履历；画像只描述“说话风格”，不编造现实身份。
3. **少样本示例**：保存 6–10 条该成员典型短消息，作为 prompt 的 few-shot 风格示例（不泄露敏感内容）。

### 7.2 群友模拟对话链路

1. 用户选群 + 选群友，发消息；
2. 对用户消息做 embedding → Qdrant 按 `group_id` 过滤召回 Top 12 → rerank 取 Top 3（过滤低分；阈值按评测集标定）；
3. 拼 prompt：
   - system：角色设定（仅模拟语气，不是本人；直接问身份要承认 AI）+ 风格画像 + few-shot；
   - memory：Top 3 相关群聊片段（`[时间 发送人] 内容`），作为“你记得的群聊内容”；
   - history：最近 10 轮对话；
   - user：当前消息。
4. 规则：
   - 回复尽量短，贴近群聊口吻（1–3 句为主），除非用户要求展开；
   - 记忆里没有的事实不要编造；不确定时用人设口吻说“不记得了/群里没说过”；
   - 不冒充真人做现实承诺、不输出账号隐私；
   - 事实问题优先忠于检索到的聊天记录，风格不能覆盖事实。
5. 返回 SSE 流式文本；响应附带本次使用的 `message_ids` 作为可展开的“记忆来源”。

### 7.3 群聊问答链路

- 与 9.4/9.5 相同思路但换成聊天场景：按群过滤 → 向量 TopN 20 → rerank TopK 5 → 低分过滤 → 严格 system prompt 要求只根据资料回答并标注 `[YYYY-MM-DD HH:MM 发送人]` → 资料不足明确拒答。

## 8. 接口与 GUI

### 8.1 后端接口

- `POST /api/groups/import`：上传/指定本地 Markdown 导入，返回 `group_id`、解析统计、跳过重复数、切片数；
- `GET /api/groups`：群列表（群名、消息数、成员数、状态）；
- `GET /api/groups/{groupId}/members`：群友列表与画像状态；
- `POST /api/groups/{groupId}/profiles/rebuild`：重建成员画像；
- `POST /api/chat/stream`：`{groupId, mode, persona, conversationId?, message}`，SSE 事件 `meta`（conversationId + citations）→ `delta` → `done`；
- `GET /api/conversations/{id}`：历史消息与引用；
- `POST /api/groups/{groupId}/rebuild-index`：清空并重建该群切片。

### 8.2 本地 Web GUI（静态页面，无前端构建）

- 左侧：群列表；模式切换“群友模拟 / 群聊问答”；群友选择列表；
- 中间：聊天气泡、流式输出、顶部固定“AI 模拟，非本人”提示；
- 消息下方：可展开“记忆来源 / 引用”，显示 `[日期 时间 发送人] 原文`；
- 顶部/弹窗：导入 Markdown、重建画像、显示导入进度与统计；
- 技术：`src/main/resources/static/index.html + app.js + style.css`，用 `fetch` 读取 SSE 流。

## 9. 评测设计

- 固定一个群构造 30–50 题评测集，分类：
  1. 事实题：谁说过某话、某个决定是什么时候定的、某件事的经过；
  2. 跨片段/多跳题：把几段聊天里的信息合起来；
  3. 群友风格题：让某群友用其口吻回答，LLM judge 评“像不像 + 有没有出戏”；
  4. 无答案题：群里没聊过的话题，检查问答模式是否拒答、人设模式是否不编造事实；
- 指标：
  - 解析：顶层消息数、引用数、系统事件数、纯占位符数、WARN 数；
  - 检索：Hit@1/3/5、Recall@K、MRR；
  - 问答：引用正确率、拒答率、LLM judge 的 relevance / faithfulness；
  - 人设：风格相似度打分（1–5）抽检、事实幻觉抽检、直接问“你是 AI 吗”是否正确披露；
  - 性能：检索耗时、rerank 耗时、首 token 延迟、总耗时。
- 真实群评测题不提交 Git；仓库留一份合成样例的 eval JSON 模板。

## 10. 实施阶段（P0–P4）

- **P0 设计（当前）**：设计文档、接口、数据模型、目录骨架；准备合成测试 Markdown 固件（覆盖普通消息、引用、占位符、系统事件、超长分享）和解析单测。
- **P1 导入与入库**：`MarkdownChatParser`、`ContentNormalizer`、`ChatChunker`、`ChatImportService`、H2 存储、批量 embedding、Qdrant upsert、群/成员列表接口；用真实大群联调。
- **P2 检索与问答**：按群过滤 + 向量召回 + rerank + 严格引用 prompt + 拒答 + SSE + 静态 Web GUI 基础聊天界面。
- **P3 群友模拟与评测**：成员画像生成（统计 + LLM）、人设 prompt、记忆注入、历史对话、30–50 题评测 + 报告。
- **P4 工程化收口**：导入进度、重建索引、错误重试、日志、README、架构图、演示脚本、可选 Docker 文件。

## 11. 待确认事项

1. 你其他群的导出文件是否来自同一个工具（同一套 frontmatter/标题格式）？如果还有 QQ 群或其他工具格式，需要再给一份样本，解析器按 platform 做适配。
2. GUI 先用本地 Web 页面（推荐，浏览器打开 `localhost`）是否确认？
3. 群友模拟默认只支持“单群友 1:1 聊天”，多群友群聊房间放到后面，是否可以？
