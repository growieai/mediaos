"""Dependency metadata validates configuration without DB or provider requests."""

import json

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.media import service


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def settings(**updates):
    return Settings(
        _env_file=None,
        database_url=SecretStr(
            "postgresql+psycopg://mediaos_runtime:unused@127.0.0.1:55433/mediaos_test"
        ),
        app_env="development",
        auth_public_origin="http://127.0.0.1:3000",
        ai_mock_mode=True,
        media_live_enabled=False,
        enable_auto_publish=False,
        enable_auto_replies=False,
        enable_video=False,
        hf_api_key=updates.get("hf_api_key"),
        hf_api_key_id=updates.get("hf_api_key_id"),
        hf_api_key_secret=updates.get("hf_api_key_secret"),
    )


@pytest.mark.parametrize(
    ("credentials", "configured"),
    [
        ({}, False),
        ({"hf_api_key": SecretStr("fixture-opaque-credential")}, True),
        ({"hf_api_key": SecretStr("fixture-id:fixture-secret")}, True),
        (
            {
                "hf_api_key": SecretStr("fixture-opaque-credential"),
                "hf_api_key_id": "",
                "hf_api_key_secret": "",
            },
            True,
        ),
        (
            {
                "hf_api_key_id": SecretStr("fixture-id"),
                "hf_api_key_secret": SecretStr("fixture-secret"),
            },
            True,
        ),
        (
            {
                "hf_api_key": "",
                "hf_api_key_id": SecretStr("fixture-id"),
                "hf_api_key_secret": SecretStr("fixture-secret"),
            },
            True,
        ),
        ({"hf_api_key_id": SecretStr("fixture-id")}, False),
        ({"hf_api_key_secret": SecretStr("fixture-secret")}, False),
        ({"hf_api_key": SecretStr("")}, False),
        ({"hf_api_key": SecretStr("fixture\nsecret")}, False),
        (
            {"hf_api_key": SecretStr("fixture-opaque"), "hf_api_key_id": SecretStr("fixture-id")},
            False,
        ),
    ],
)
def test_dependency_metadata_accepts_exactly_one_credential_mode(
    credentials, configured, monkeypatch
):
    monkeypatch.setattr(service, "get_settings", lambda: settings(**credentials))
    result = service.dependencies()
    assert result["higgsfield_configured"] is configured
    assert result["live_enabled"] is False
    assert result["text_mode"] == "mock"
    assert result["automatic_publishing"] is False
    assert "fixture" not in json.dumps(result)


def test_complete_higgsfield_credential_is_redacted_in_settings():
    value = "fixture-private-complete-credential"
    configured = settings(hf_api_key=SecretStr(value))
    assert configured.hf_api_key is not None
    assert configured.hf_api_key.get_secret_value() == value
    assert value not in repr(configured)
    assert value not in configured.model_dump_json()


def test_full_key_environment_configuration_accepts_empty_legacy_placeholders(monkeypatch):
    monkeypatch.setenv("HF_API_KEY", "fixture-complete-credential")
    monkeypatch.setenv("HF_API_KEY_ID", "")
    monkeypatch.setenv("HF_API_KEY_SECRET", "")
    configured = Settings(
        _env_file=None,
        database_url=SecretStr(
            "postgresql+psycopg://mediaos_runtime:unused@127.0.0.1:55433/mediaos_test"
        ),
        app_env="development",
        auth_public_origin="http://127.0.0.1:3000",
        ai_mock_mode=True,
        media_live_enabled=False,
        enable_auto_publish=False,
        enable_auto_replies=False,
        enable_video=False,
    )
    assert configured.hf_api_key_id is None
    assert configured.hf_api_key_secret is None
    monkeypatch.setattr(service, "get_settings", lambda: configured)
    assert service.dependencies()["higgsfield_configured"] is True
