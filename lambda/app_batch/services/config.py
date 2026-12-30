import os
from dataclasses import dataclass
from common.secret_manager import get_parameter_by_name, get_secret


@dataclass(frozen=True)
class BatchConfig:
    slack_bot_token: str

    bedrock_model_id: str
    bedrock_region: str

    notion_api_key: str
    notion_db_id: str
    notion_articles_db_id: str

    use_mock_bedrock: bool

    max_messages_per_invoke: int
    sleep_ms: int


def _get_env(name: str, default: str = "", required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise RuntimeError(f"Missing env var: {name}")
    return value


def load_config(team_id: str) -> BatchConfig:
    prefix = _get_env("SLACK_INSTALLATION_PARAM_PREFIX", default="/slack/installation").rstrip("/")
    slack_bot_token = get_parameter_by_name(f"{prefix}/{team_id}/bot_token")
    if not slack_bot_token:
        raise RuntimeError(f"Missing Slack bot token for team {team_id}.")

    return BatchConfig(
        slack_bot_token=slack_bot_token,
        bedrock_model_id=_get_env("BEDROCK_MODEL_ID", required=True),
        bedrock_region=_get_env("BEDROCK_REGION", default=os.environ.get("AWS_REGION", "us-east-1")),
        notion_api_key=get_secret("NOTION_API_KEY_PARAM_NAME"),
        notion_db_id=_get_env("NOTION_DB_ID"),
        notion_articles_db_id=_get_env("NOTION_ARTICLES_DB_ID"),
        use_mock_bedrock=_get_env("USE_MOCK_BEDROCK", default="false").lower() == "true",
        max_messages_per_invoke=int(_get_env("BATCH_MAX_MESSAGES_PER_INVOKE", default="2000")),
        sleep_ms=int(_get_env("BATCH_SLEEP_MS", default="100")),
    )
