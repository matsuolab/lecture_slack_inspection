"""Violation detection using the complete guideline set and Amazon Bedrock."""
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
_COMMON_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "common", "data")
_PROMPTS_DIR = os.path.join(_DATA_DIR, "prompts")

_DEFAULT_JUDGE_PROMPT = """あなたはSlack投稿のガイドライン違反を判定するアシスタントです。

## 関連する規約条文
{{articles_text}}

## 投稿内容
{{text}}

上記の投稿を規約に照らして判定してください。次のJSONだけを返してください。
{"violation_score": 0から100までの整数, "confidence": 0.0から1.0, "article_id": "該当条文のIDまたはnull", "category": "違反カテゴリまたはnull", "reason": "簡潔な判定理由"}
"""


def _load_json_list(path: str, key: str) -> list:
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f).get(key, [])


def _load_prompt() -> str:
    path = os.path.join(_PROMPTS_DIR, "judge_violation.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read()
    return _DEFAULT_JUDGE_PROMPT


def _articles_text(articles: list) -> str:
    return "\n".join(
        f"- {a['id']} {a.get('article', '')}: {a.get('content', '')}" for a in articles
    )


def _render_template(template: str, **vars: str) -> str:
    out = template
    for key, value in vars.items():
        out = re.sub(r"{{\s*" + re.escape(key) + r"\s*}}", lambda _m: str(value), out)
    return out


def _parse_json_response(content: str) -> dict:
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE)
    result = json.loads(content)
    if not isinstance(result, dict):
        raise ValueError("Bedrock response must be a JSON object")
    return result


@dataclass
class DetectionResult:
    is_violation: bool
    confidence: float
    method: str
    article_id: Optional[str]
    category: Optional[str]
    reason: str


class ViolationDetector:
    def __init__(
        self,
        bedrock_client,
        judge_model: str,
        articles_path: Optional[str] = None,
    ):
        self.client = bedrock_client
        self.judge_model = judge_model
        self.articles = _load_json_list(
            articles_path or os.path.join(_COMMON_DATA_DIR, "articles.json"),
            "articles",
        )
        self._article_title_by_id = {a["id"]: a.get("article", a["id"]) for a in self.articles}
        self._article_id_by_title = {
            a.get("article"): a["id"] for a in self.articles if a.get("article")
        }

    def detect(self, text: str, extra_articles: Optional[list] = None) -> DetectionResult:
        articles = list(self.articles)
        if extra_articles:
            articles.extend(extra_articles)
            for article in extra_articles:
                article_id = article.get("id")
                title = article.get("article", article_id)
                if article_id:
                    self._article_title_by_id[article_id] = title
                if title and article_id:
                    self._article_id_by_title[title] = article_id

        try:
            result = self._judge_by_bedrock(text, articles)
            score = result.get("violation_score", 0)
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                raise ValueError("violation_score must be a number")
            confidence = float(result.get("confidence", 0.5))
            if not 0 <= confidence <= 1:
                raise ValueError("confidence must be between 0 and 1")
        except Exception as e:
            logger.exception("Bedrock violation judgment failed")
            return DetectionResult(
                is_violation=False,
                confidence=0.0,
                method="Bedrock",
                article_id=None,
                category=None,
                reason=f"LLM判定エラー: {e}",
            )

        is_violation = score >= 51
        article_id = self._normalize_article_id(result.get("article_id")) if is_violation else None
        category = result.get("category") if is_violation else None
        if article_id:
            category = next(
                (article.get("category") for article in articles if article.get("id") == article_id),
                category,
            )
        reason = str(result.get("reason", ""))
        title = self._article_title_by_id.get(article_id) if article_id else None
        if article_id and title:
            reason = f"[{article_id} {title}] {reason}"

        return DetectionResult(
            is_violation=is_violation,
            confidence=confidence,
            method="Bedrock",
            article_id=article_id,
            category=category,
            reason=reason,
        )

    def _normalize_article_id(self, article_id: Optional[str]) -> Optional[str]:
        if not article_id or not isinstance(article_id, str):
            return None
        normalized = article_id.strip()
        if normalized.lower() == "null" or not normalized:
            return None
        if normalized in self._article_title_by_id:
            return normalized
        return self._article_id_by_title.get(normalized)

    def _judge_by_bedrock(self, text: str, articles: list) -> dict:
        prompt = _render_template(
            _load_prompt(),
            text=text,
            articles_text=_articles_text(articles),
        )
        response = self.client.converse(
            modelId=self.judge_model,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 1200},
        )
        content = "".join(
            block["text"]
            for block in response["output"]["message"]["content"]
            if "text" in block
        )
        if not content:
            raise ValueError("Bedrock response did not contain text")
        return _parse_json_response(content)
