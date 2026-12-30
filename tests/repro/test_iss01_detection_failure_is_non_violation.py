"""Bedrock判定失敗時の扱いを固定する特性テスト。"""
from unittest.mock import MagicMock

from app_inspect.services.moderation import run_moderation
from app_inspect.services.violation_detector import ViolationDetector


def test_bedrock_exception_returns_non_violation():
    client = MagicMock()
    client.converse.side_effect = RuntimeError("Bedrock unavailable")

    result = ViolationDetector(client, "amazon.nova-lite-v1:0").detect("テスト投稿")

    assert result.is_violation is False
    assert result.confidence == 0
    assert "Bedrock unavailable" in result.reason


def test_run_moderation_detector_exception_returns_non_violation(mocker):
    detector = mocker.patch("app_inspect.services.moderation.ViolationDetector")
    detector.return_value.detect.side_effect = RuntimeError("Detector crash")

    result = run_moderation(MagicMock(), "model", "テスト投稿")

    assert result.is_violation is False
    assert result.method is None


def test_moderation_executor_uses_bedrock_client(mocker):
    from app_inspect.handler import _build_moderation_executor
    from common.observability import build_context

    mocker.patch("app_inspect.handler.emit_metric")
    client = MagicMock()
    client.converse.return_value = {
        "output": {
            "message": {
                "content": [
                    {
                        "text": (
                            '{"violation_score":0,"confidence":0.1,'
                            '"article_id":null,"category":null,"reason":"ok"}'
                        )
                    }
                ]
            }
        }
    }
    mocker.patch("app_inspect.handler.boto3.client", return_value=client)
    cfg = MagicMock(
        use_mock_bedrock=False,
        bedrock_model_id="amazon.nova-lite-v1:0",
        bedrock_region="us-east-1",
    )
    notion = MagicMock()
    notion.query_workspace_page_id.return_value = None

    moderate = _build_moderation_executor(
        build_context({}, None, "app_inspect"), cfg, notion, team_id="T_TEST"
    )
    result = moderate("テスト投稿")

    assert result.is_violation is False
    client.converse.assert_called_once()
