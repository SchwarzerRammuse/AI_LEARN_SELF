# 09 doc-parsing：多格式文档解析与切分对比

阶段二·收官（RAG 优化）第 ⑦ 步：把 md / txt / html / docx / pdf 统一解析成同一种结构，并对比“固定窗口切分”和“按标题/段落结构化切分”。

## 文件

```
09-doc-parsing/
├── make_samples.py       # 生成 5 种格式的测试样本（可重复运行）
├── parse_documents.py    # 解析 5 种格式 -> 统一 Document 结构
├── compare_chunking.py   # 固定窗口切分 vs 结构化切分对比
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
```

依赖：`python-docx`、`pypdf`、`beautifulsoup4`、`reportlab`（仅生成 PDF 样本用）。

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
- **PDF**：按页提取文本，`page=1/2` 进入 metadata；页脚“内部资料 · 第 X 页”原样保留，说明真实项目还需要页眉页脚清洗规则。
- **Markdown**：按 `##` 标题分段，每块带 heading。
- **固定窗口切分**：会从句子中间切开，例如把“相似度检索”切成“相 / 索 -> 带引用回答”；结构化切分保持标题段落完整，并带 `heading` / `page` metadata。
- 注意：`compare_chunking.py` 用字符窗口模拟固定 token 切分（不依赖 tiktoken），真实项目仍按 token 计数。

## 下一步

- 增加 PDF 页眉/页脚清洗规则；
- parent-child chunk 实验：小块检索、父块提供给大模型；
- 验收通过后把结论写进 `notes/rag-全流程.md`。