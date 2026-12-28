"""把 5 种格式的文档统一解析成同一种结构。

统一结构（给 Java 开发者的对照：差不多就是一个 DocumentDTO）：
{
  "source": "rag-guide.md",
  "type": "md",
  "title": "RAG 知识库指南",
  "blocks": [
    {"heading": "RAG 是什么", "page": None, "text": "..."},
    ...
  ]
}

运行：python labs/09-doc-parsing/parse_documents.py
"""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from pypdf import PdfReader

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


def _clean(text: str) -> str:
    # 统一换行和空白，去掉行首尾空格
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def parse_markdown(path: Path) -> dict:
    """Markdown：保留标题层级，按标题分段。"""
    title = path.stem
    blocks: list[dict] = []
    current_heading = ""
    current_text: list[str] = []

    def flush() -> None:
        nonlocal current_text
        text = "\n".join(current_text).strip()
        if text:
            blocks.append({"heading": current_heading, "page": None, "text": text})
        current_text = []

    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
        if m:
            flush()
            level = len(m.group(1))
            heading = m.group(2).strip()
            if level == 1 and title == path.stem:
                title = heading
            current_heading = heading
        else:
            if line.strip():
                current_text.append(line.rstrip())
    flush()
    return {"source": path.name, "type": "md", "title": title, "blocks": blocks}


def parse_txt(path: Path) -> dict:
    """纯文本：没有结构信息，按空行分段，标题取文件名。"""
    raw = path.read_text(encoding="utf-8")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    blocks = [{"heading": "", "page": None, "text": _clean(p)} for p in paragraphs]
    return {"source": path.name, "type": "txt", "title": path.stem, "blocks": blocks}


def parse_html(path: Path) -> dict:
    """HTML：先清掉 nav/script/style/footer 等噪声，再按标题层级提取正文。"""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    title = (soup.title.get_text(strip=True) if soup.title else path.stem)
    blocks: list[dict] = []
    current_heading = ""
    heading_stack: list[tuple[int, str]] = []

    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name.startswith("h"):
            level = int(el.name[1])
            # 维护简化的标题路径：同级标题替换，下级标题追加
            heading_stack = [(lvl, h) for lvl, h in heading_stack if lvl < level]
            heading_stack.append((level, text))
            current_heading = " > ".join(h for _, h in heading_stack)
            if level == 1 and title == path.stem:
                title = text
        else:
            blocks.append({"heading": current_heading, "page": None, "text": text})
    return {"source": path.name, "type": "html", "title": title, "blocks": blocks}


def parse_docx(path: Path) -> dict:
    """DOCX：读取标题段落和普通段落，表格按行拼成文本。"""
    doc = DocxDocument(str(path))
    title = doc.core_properties.title or path.stem
    blocks: list[dict] = []
    current_heading = ""

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name or "") if para.style else ""
        if style_name.startswith("Heading") or style_name == "Title":
            if style_name == "Title":
                title = text
            current_heading = text
        else:
            blocks.append({"heading": current_heading, "page": None, "text": text})

    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        if rows:
            blocks.append({"heading": current_heading, "page": None, "text": "\n".join(rows)})

    return {"source": path.name, "type": "docx", "title": title, "blocks": blocks}


def clean_pdf_lines(text: str) -> str:
    """清理 PDF 抽取后常见的页码/页脚行。

    示例规则：整行包含“第 N 页”就丢弃（如“内部资料 · 第 1 页”）。
    生产环境更稳的做法是按多页重复出现的首/尾行自动识别页眉页脚，并允许配置正则规则。
    """
    kept = []
    for line in text.split("\n"):
        if re.search(r"第\s*\d+\s*页\s*$", line):
            continue
        kept.append(line)
    return _clean("\n".join(kept))


def parse_pdf(path: Path) -> dict:
    """PDF：按页提取文本；清洗页码/页脚噪声后保留页码 metadata。"""
    reader = PdfReader(str(path))
    blocks: list[dict] = []
    for page_no, page in enumerate(reader.pages, 1):
        text = clean_pdf_lines(page.extract_text() or "")
        if text:
            blocks.append({"heading": "", "page": page_no, "text": text})
    meta_title = ""
    try:
        meta_title = (reader.metadata.title or "").strip() if reader.metadata else ""
    except Exception:
        pass
    return {"source": path.name, "type": "pdf", "title": meta_title or path.stem, "blocks": blocks}


PARSERS = {
    ".md": parse_markdown,
    ".txt": parse_txt,
    ".html": parse_html,
    ".docx": parse_docx,
    ".pdf": parse_pdf,
}


def parse_file(path: Path) -> dict:
    parser = PARSERS.get(path.suffix.lower())
    if parser is None:
        raise ValueError(f"暂不支持的格式：{path.suffix}")
    return parser(path)


def parse_all() -> list[dict]:
    return [parse_file(p) for p in sorted(SAMPLES_DIR.iterdir()) if p.suffix.lower() in PARSERS]


def main() -> None:
    docs = parse_all()
    print("统一解析结果：")
    for doc in docs:
        total_chars = sum(len(b["text"]) for b in doc["blocks"])
        print(f"\n[{doc['type']}] {doc['source']} | title={doc['title']} | blocks={len(doc['blocks'])} | chars={total_chars}")
        for i, block in enumerate(doc["blocks"][:3]):
            preview = block["text"].replace("\n", " ")[:80]
            print(f"  block[{i}] heading={block['heading']!r} page={block['page']} text={preview!r}")


if __name__ == "__main__":
    main()