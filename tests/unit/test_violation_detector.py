import json
from unittest.mock import MagicMock

import pytest

from app_inspect.services.violation_detector import ViolationDetector


@pytest.fixture
def articles_file(tmp_path):
    path = tmp_path / "articles.json"
    path.write_text(
        json.dumps(
            {
                "articles": [
                    {
                        "id": "article-1",
                        "article": "第1条",
                        "content": "禁止事項",
                        "category": "禁止行為",
                    },
                    {
                        "id": "article-2",
                        "article": "第2条",
                        "content": "別の禁止事項",
                        "category": "別カテゴリ",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return str(path)


def _bedrock_response(payload):
    return {
        "output": {
            "message": {
                "content": [{"text": json.dumps(payload, ensure_ascii=False)}],
            }
        }
    }


def test_detect_uses_bedrock_converse_and_maps_result(articles_file):
    client = MagicMock()
    client.converse.return_value = _bedrock_response(
        {
            "violation_score": 72,
            "confidence": 0.9,
            "article_id": "article-1",
            "category": "model category",
            "reason": "投稿に禁止行為がある",
        }
    )
    detector = ViolationDetector(client, "amazon.nova-lite-v1:0", articles_path=articles_file)

    result = detector.detect("投稿本文", extra_articles=[
        {"id": "workspace-1", "article": "ローカル規則", "content": "詳細"}
    ])

    call = client.converse.call_args.kwargs
    assert call["modelId"] == "amazon.nova-lite-v1:0"
    prompt = call["messages"][0]["content"][0]["text"]
    assert "投稿本文" in prompt
    assert "ローカル規則: 詳細" in prompt
    assert result.is_violation is True
    assert result.confidence == 0.9
    assert result.method == "Bedrock"
    assert result.article_id == "article-1"
    assert result.category == "禁止行為"
    assert result.reason == "[article-1 第1条] 投稿に禁止行為がある"


def test_detect_clears_article_for_non_violation(articles_file):
    client = MagicMock()
    client.converse.return_value = _bedrock_response(
        {
            "violation_score": 50,
            "confidence": 0.7,
            "article_id": "article-1",
            "category": "ignored",
            "reason": "境界スコア",
        }
    )
    result = ViolationDetector(client, "model", articles_path=articles_file).detect("投稿")

    assert result.is_violation is False
    assert result.article_id is None
    assert result.category is None
    assert result.reason == "境界スコア"


@pytest.mark.parametrize(
    "response, message",
    [
        ({"output": {"message": {"content": [{"text": "not json"}]}}}, "LLM判定エラー"),
        (_bedrock_response({"violation_score": "high", "confidence": 0.8}), "violation_score"),
        (_bedrock_response({"violation_score": 10, "confidence": 2}), "confidence"),
    ],
)
def test_detect_returns_non_violation_with_explicit_error(articles_file, response, message):
    client = MagicMock()
    client.converse.return_value = response
    result = ViolationDetector(client, "model", articles_path=articles_file).detect("投稿")

    assert result.is_violation is False
    assert result.confidence == 0
    assert message in result.reason
