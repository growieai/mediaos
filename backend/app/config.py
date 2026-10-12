from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_REVISION = "0040"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")
    app_env: str = "development"
    auth_public_origin: str = "http://127.0.0.1:3000"
    app_name: str = "Growie Media OS"
    database_url: SecretStr
    ai_mock_mode: bool = True
    enable_external_creators: bool = False
    enable_auto_publish: bool = False
    enable_auto_replies: bool = False
    enable_video: bool = False
    max_request_bytes: int = 262144
    max_skill_attempts: int = Field(default=3, ge=1, le=5)
    intelligence_tokens: SecretStr | None = None
    organization_tokens: SecretStr | None = None
    billing_checkout_enabled: bool = False
    paddle_environment: Literal["sandbox", "live"] = "sandbox"
    paddle_api_key: SecretStr | None = None
    paddle_webhook_secret: SecretStr | None = None
    paddle_price_id: str | None = None
    paddle_client_token: str | None = None
    asset_storage_path: Path = REPO_ROOT / ".local" / "renders"
    media_storage_path: Path = REPO_ROOT / ".local" / "media"
    media_live_enabled: bool = False
    elevenlabs_api_key: SecretStr | None = None
    heygen_api_key: SecretStr | None = None
    hf_api_key: SecretStr | None = None
    hf_api_key_id: SecretStr | None = None
    hf_api_key_secret: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    generated_visual_live_enabled: bool = False
    character_generation_live_enabled: bool = False
    higgsfield_upload_hosts: str = ""
    higgsfield_public_hosts: str = ""
    higgsfield_output_hosts: str = ""
    conversion_delivery_enabled: bool = False
    conversion_delivery_credentials: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    social_connect_enabled: bool = False
    social_publish_enabled: bool = False
    social_reply_enabled: bool = False
    social_app_id: str | None = None
    social_app_secret: SecretStr | None = None
    social_api_version: str | None = None
    social_redirect_uri: str | None = None
    social_public_base_url: str | None = None
    social_vault_key: SecretStr | None = None
    social_webhook_verify_token: SecretStr | None = None
    social_service_tokens: SecretStr | None = None
    social_storage_path: Path = REPO_ROOT / ".local" / "social"

    @field_validator(
        "hf_api_key", "hf_api_key_id", "hf_api_key_secret", "gemini_api_key", mode="before"
    )
    @classmethod
    def empty_higgsfield_credentials(cls, value: object) -> object:
        # Empty environment placeholders are absent configuration, not a second
        # credential mode. Nonempty values remain unchanged for strict validation.
        if value == "" or (isinstance(value, SecretStr) and not value.get_secret_value()):
            return None
        return value

    @model_validator(mode="after")
    def milestone_scope(self):
        origin = urlsplit(self.auth_public_origin)
        if (
            origin.scheme not in {"http", "https"}
            or not origin.hostname
            or origin.username
            or origin.password
            or origin.path
            or origin.query
            or origin.fragment
            or (
                origin.scheme == "http" and origin.hostname not in {"127.0.0.1", "localhost", "::1"}
            )
        ):
            raise ValueError("AUTH_PUBLIC_ORIGIN must be an exact HTTP(S) origin without a path")
        if self.app_env == "production" and (
            origin.scheme != "https" or "auth_public_origin" not in self.model_fields_set
        ):
            raise ValueError("Production requires an explicit HTTPS AUTH_PUBLIC_ORIGIN")
        url = make_url(self.database_url.get_secret_value())
        if url.drivername != "postgresql+psycopg" or url.username != "mediaos_runtime":
            raise ValueError("Runtime must use its restricted PostgreSQL role")
        if not self.ai_mock_mode and not (
            self.openai_api_key and self.openai_api_key.get_secret_value()
        ):
            raise ValueError("Real text mode requires a configured OpenAI key and tenant policy")
        if any(
            (
                self.enable_auto_publish,
                self.enable_auto_replies,
                self.enable_video,
            )
        ):
            raise ValueError(
                "Automatic publishing/reply and legacy video feature gates must remain off"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings.model_validate({})
