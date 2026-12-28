"""生成 09 文档解析实验用的 5 种格式样本（可重复运行，覆盖旧样本）。

格式：Markdown / TXT / HTML / DOCX / PDF。
样本内容围绕 RAG，故意放了标题、多段落、HTML 噪声、PDF 页脚，方便观察解析差异。
"""

from __future__ import annotations

from pathlib import Path

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


def make_md() -> None:
    (SAMPLES_DIR / "rag-guide.md").write_text(
        """# RAG 知识库指南

## RAG 是什么

RAG 是检索增强生成：先从外部知识库找出相关片段，再把片段和问题一起交给大模型回答。
它的价值是让回答有依据、可更新、可追溯。

## 标准流程

加载文档 -> 切分 -> 向量化 -> 存入向量库 -> 相似度检索 -> 带引用回答。
其中加载文档和切分决定了后续检索的上限。

## 切分注意事项

切分时尽量不要把完整答案切断，也不要把多个主题揉进同一个切片。
优先按标题和段落边界切，并保留来源文件名和标题路径。
""",
        encoding="utf-8",
    )


def make_txt() -> None:
    (SAMPLES_DIR / "notes.txt").write_text(
        """RAG 学习笔记

向量检索负责找语义相近的切片，关键词检索负责精确词命中。
两者可以通过 RRF 融合，避免只用一种召回方式漏掉答案。

切分后的每个切片都建议保留来源、类型等元数据，
方便回答时标注引用，也方便按来源过滤。
""",
        encoding="utf-8",
    )


def make_html() -> None:
    (SAMPLES_DIR / "faq.html").write_text(
        """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>RAG 常见问题</title>
  <style>.nav { color: red; }</style>
</head>
<body>
  <nav>首页 | 文档 | 登录</nav>
  <script>console.log("这是一段应该被清理的脚本")</script>
  <h1>RAG 常见问题</h1>
  <h2>为什么需要混合检索</h2>
  <p>向量检索擅长语义相似，但对型号、缩写等精确词不一定稳定。</p>
  <p>关键词检索能补充精确匹配，两者用 RRF 融合通常更稳。</p>
  <h2>为什么要重排</h2>
  <p>向量召回追求快，先把候选找出来；重排模型再对少量候选精排。</p>
  <footer>版权所有 · 页脚噪声</footer>
</body>
</html>
""",
        encoding="utf-8",
    )


def make_docx() -> None:
    from docx import Document

    doc = Document()
    doc.core_properties.title = "技术文档处理手册"
    doc.add_heading("技术文档处理手册", level=0)
    doc.add_heading("1. 文档解析", level=1)
    doc.add_paragraph("不同格式需要统一成同一种文档结构，再进入切分和向量化。")
    doc.add_paragraph("解析时要去掉导航和页脚等噪声，同时保留标题层级。")
    doc.add_heading("2. 切片元数据", level=1)
    doc.add_paragraph("每个切片建议保存 source、type、page、heading 等字段。")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "字段"
    table.cell(0, 1).text = "用途"
    table.cell(1, 0).text = "source"
    table.cell(1, 1).text = "标记来源文件，便于引用和过滤"
    doc.save(SAMPLES_DIR / "handbook.docx")


def make_pdf() -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    font_path = Path(r"C:\Windows\Fonts\simhei.ttf")
    if not font_path.exists():
        raise RuntimeError(r"未找到 C:\Windows\Fonts\simhei.ttf，无法生成中文 PDF 样本")
    pdfmetrics.registerFont(TTFont("SimHei", str(font_path)))

    body = ParagraphStyle("body", fontName="SimHei", fontSize=11, leading=18, spaceAfter=8)
    heading = ParagraphStyle("heading", fontName="SimHei", fontSize=15, leading=22, spaceAfter=10)

    def draw_footer(canvas, doc):
        # 故意写页脚，模拟真实 PDF 里需要清理/识别的页眉页脚噪声
        canvas.setFont("SimHei", 8)
        canvas.drawString(40, 20, f"内部资料 · 第 {doc.page} 页")

    pdf_path = SAMPLES_DIR / "report.pdf"
    pdf = SimpleDocTemplate(str(pdf_path), pagesize=A4, title="RAG 实践报告")
    story = [
        Paragraph("RAG 实践报告", heading),
        Paragraph("一、为什么做 RAG", heading),
        Paragraph("RAG 通过外部知识库为模型提供依据，减少只靠参数记忆带来的编造。", body),
        Paragraph("二、文档解析要点", heading),
        Paragraph("PDF 可能有页眉页脚和分页，解析时应尽量识别并清理噪声。", body),
        Spacer(1, 12),
        PageBreak(),
        Paragraph("三、检索与评测", heading),
        Paragraph("检索效果需要用 Hit@k、Recall@k 和 MRR@k 等指标衡量。", body),
        Paragraph("任何优化都要在同一批评测集上做前后对比，避免凭感觉判断。", body),
    ]
    pdf.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    make_md()
    make_txt()
    make_html()
    make_docx()
    make_pdf()
    print(f"已生成样本目录：{SAMPLES_DIR}")
    for path in sorted(SAMPLES_DIR.iterdir()):
        print(f"  {path.name:<16} {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()