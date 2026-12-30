"""Batch configuration uses the same Bedrock model as live inspection."""
from app_batch.services.config import load_config


def test_batch_config_uses_bedrock_model_from_environment(mocker, monkeypatch):
    monkeypatch.setenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    mocker.patch("app_batch.services.config.get_parameter_by_name", return_value="xoxb-dummy")

    cfg = load_config("T_TEST")

    assert cfg.bedrock_model_id == "amazon.nova-lite-v1:0"
    assert cfg.bedrock_region == "us-east-1"
