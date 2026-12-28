"""9.5 答案质量 LLM Judge：对生成回答打 relevance / faithfulness / citation_correct 分。

说明：
  - LLM judge 适合做批量、低成本的相对比较，但存在偏差（偏爱长回答、对格式敏感等）；
  - 关键结论仍需人工抽检，且评测集和评分标准要固定版本，才能做前后回归对比。

测试：python labs/13-eval-upgrade/judge.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
QUERY_LAB_DIR = SCRIPT_DIR.parent / "11-query-optimize"
sys.path.insert(0, str(QUERY_LAB_DIR))

import common as qopt  # noqa: E402

JUDGE_SYSTEM = """你是严格的 RAG 答案质量评审员。根据【问题】【参考资料】【模型回答】打分。
只输出一个 JSON 对象，不要输出 Markdown 代码块，不要额外解释。JSON 字段如下：
{
  "relevance": 1-5 的整数,
  "faithfulness": 1-5 的整数,
  "citation_correct": 0 或 1,
  "reason": "不超过 50 字的中文理由"
}

评分标准：
- relevance（相关性/有用性）：
  5 = 直接、准确、完整回答了问题；
  3 = 只回答了部分，或有较多无关内容；
  1 = 完全没回答问题（包括资料里有答案却拒答，或答非所问）。
- faithfulness（忠实度，是否忠于参考资料）：
  5 = 所有事实性陈述都能在参考资料中找到依据，没有编造；
  3 = 部分有依据、部分没有依据或表述含糊；
  1 = 大量内容与资料矛盾或主要靠资料外知识编造。
- citation_correct（引用是否正确）：
  1 = 回答使用了 [资料N] 引用，且编号存在、引用到的资料确实支持对应陈述；
  0 = 没有引用、引用了不存在的编号、或引用与陈述不匹配。
"""

REFUSAL_START_RE = re.compile(
    r"^\s*(?:根据提供的?资料[，,：:]?\s*)?(?:\*\*)?"
    r"(资料不足|无法回答|无法确定|知识库中没有|没有找到相关|"
    r"资料中没有(?:提到|提及|相关)?|资料中未(?:提到|提及)|资料未(?:提及|提到)|"
    r"没有提到|并未(?:包含|提及)|抱歉|根据提供的?资料[，,：:]?\s*(?:我)?无法)"
)
# 注意不要用“不知道”做关键词：回答正文可能出现“不知道私有数据”这类正常内容
REFUSAL_KEYWORD_RE = re.compile(
    r"(资料不足|无法回答|无法确定|未提及|没有提到|没有相关信息|知识库中没有|没有涉及|没有给出|并未给出)"
)


def is_refusal(answer: str) -> bool:
    """识别回答是否在拒答/表达资料不足。

    不能简单在全文中搜索关键词：正常回答里也可能出现“不知道私有数据”“资料未提及机制细节”
    这类局部表述。这里采用更稳的规则：
      - 开头就是拒答表达（可带“根据提供的资料，”前缀）；或
      - 整段回答很短（<=100 字）且包含强拒答关键词。
    """
    text = (answer or "").strip()
    if not text:
        return True
    if REFUSAL_START_RE.search(text):
        return True
    if len(text) <= 100 and REFUSAL_KEYWORD_RE.search(text):
        return True
    return False


def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # 去掉 ```json ... ``` 外壳
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.S)
    if not match:
        raise ValueError(f"judge 响应里没有 JSON: {text[:200]}")
    return json.loads(match.group(0))


def judge_answer(question: str, context: str, answer: str) -> dict:
    """返回 {relevance, faithfulness, citation_correct, reason, usage}；解析失败时分数为 None。"""
    user_prompt = (
        f"【问题】\n{question}\n\n"
        f"【参考资料】\n{context or '（无参考资料）'}\n\n"
        f"【模型回答】\n{answer}\n\n"
        "请按 system 规则输出 JSON 评分。"
    )
    text, usage = qopt.chat(JUDGE_SYSTEM, user_prompt, temperature=0.0)
    try:
        data = _extract_json(text)
        relevance = int(data.get("relevance", 1))
        faithfulness = int(data.get("faithfulness", 1))
        citation_correct = int(data.get("citation_correct", 0))
        # 防止模型输出越界值
        relevance = max(1, min(5, relevance))
        faithfulness = max(1, min(5, faithfulness))
        citation_correct = 1 if citation_correct > 0 else 0
        return {
            "relevance": relevance,
            "faithfulness": faithfulness,
            "citation_correct": citation_correct,
            "reason": str(data.get("reason", "")),
            "usage": usage,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "relevance": None,
            "faithfulness": None,
            "citation_correct": None,
            "reason": f"judge 解析失败: {exc}",
            "usage": usage,
        }


if __name__ == "__main__":
    sample_context = "【资料1】来源：rag.md｜切片：rag.md-4\nRAG 不改模型，知识在外部，可随时增删，答案可溯源。微调改模型权重，成本高，知识写死进参数，难更新。"
    sample_answer = "RAG 不改模型、知识在外部且可溯源 [资料1]；微调改模型权重、成本高且知识难更新 [资料1]。"
    print(judge_answer("RAG和微调有什么区别？", sample_context, sample_answer))