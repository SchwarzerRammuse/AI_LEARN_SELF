# 09 doc-parsing：多格式文档解析与切分对比

阶段二·收官（RAG 优化）第 ⑦ 步：把 md / txt / html / docx / pdf 统一解析成同一种结构，并对比“固定窗口切分”和“按标题/段落结构化切分”。

## 文件

```
09-doc-parsing/
├── make_samples.py       # 生成 5 种格式的测试样本（可重复运行）
├── parse_documents.py    # 解析 5 种格式 -> 统一 Document 结构
├── compare_chunking.py   # 固定窗口切分 vs 结构化切分对比
├── parent_child_demo.py  # Parent-Child Chunk：子块写 Qdrant、query_points 命中后回填父块
├── samples/
│   ├── rag-guide.md
│   ├── notes.txt
│   ├── faq.html          # 故意带了 nav/script/footer 噪声
│   ├── handbook.docx     # 标题段落 + 表格
│   └── report.pdf        # 2 页，故意带页脚噪声
└── README.md
```

## 运行

```powershell
cd C:\Users\laiju\Desktop\AI_LEARN
$py = "C:\Users\laiju\AppData\Local\Programs\Python\Python313\python.exe"

& $py labs\09-doc-parsing\make_samples.py     # 可选：重新生成样本
& $py labs\09-doc-parsing\parse_documents.py
& $py labs\09-doc-parsing\compare_chunking.py
& $py labs\09-doc-parsing\parent_child_demo.py
```

依赖：`python-docx`、`pypdf`、`beautifulsoup4`、`reportlab`（仅生成 PDF 样本用）、`tiktoken`（切分实验按 CL100K token 计数，和主项目 `TokenTextSplitter` 同一口径）、已有 `.env` 的 `EMBEDDING_API_KEY`、已启动的 Qdrant 服务端（parent-child demo 用独立集合 `rag_parent_child_demo`）。

## 统一结构

```json
{
  "source": "rag-guide.md",
  "type": "md",
  "title": "RAG 知识库指南",
  "blocks": [
    {"heading": "RAG 是什么", "page": null, "text": "..."}
  ]
}
```

`blocks` 是解析后的段落/页面块，后面切分器在这个结构上继续处理。

## 实测观察（2026-12-28）

- **HTML**：`nav` / `script` / `footer` 被清理，只剩正文；heading 保留为 `RAG 常见问题 > 为什么需要混合检索`。
- **DOCX**：标题样式被识别成 heading；表格按行转成 `字段 | 用途` 文本块。
- **PDF**：按页提取文本，`page=1/2` 进入 metadata；页脚“内部资料 · 第 X 页”已用 `clean_pdf_lines()` 按页码行规则清理；生产环境更稳的是跨页重复行识别 + 可配置正则。
- **Markdown**：按 `##` 标题分段，每块带 heading。
- **固定 token 窗口切分**：用 `tiktoken` 的 `cl100k_base` 编码后按 80 token / overlap 15 硬切；实测会把中文从字符/句子中间切开（例如 `rag-guide.md` 第二块开头出现替换字符 U+FFFD ``），且不保留 heading；结构化切分在 120 token 上限内按句子边界合并，保持标题段落完整，并带 `heading` / `page` metadata。
- 注意：主项目 `TokenTextSplitter` 也是按 CL100K token 计数；这里用 Python `tiktoken` 对齐同一 tokenizer 口径。
- **Parent-Child Chunk**：`rag-guide.md` 拆出 3 个父块（章节）和 6 个子块（句子边界合并、≤50 token），子块调 bge-m3 向量化后写入 Qdrant 独立集合 `rag_parent_child_demo`（payload 带 `parent_id`）；问题「切分时要注意什么？」通过 `query_points` 命中子块 `2-0`（score 0.7471），再按 `parent_id` 回填父块 `切分注意事项`。父块暂存本地字典，生产一般放关系库/文档表。

## 验收

已通过（2026-12-28）：能解释统一 `blocks + metadata` 的意义、固定 token 与结构化切分的差异及固定窗口出现替换字符 U+FFFD `` 的原因、Parent-Child 的存储/回填链路。

## 下一步

- 结构化切分接入主项目解析链路（按格式路由 + metadata 保留）；
- 验收通过后进入 9.2 重排 Rerank。