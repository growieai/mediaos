"""Persisted tenant and guarded dispatch checks using only synthetic provider doubles."""

# ruff: noqa: F811 -- imported pytest fixtures are injected by name.

from datetime import UTC, datetime

from conftest import headers
from test_social_integration import (  # noqa: F401
    FakeInstagram,
    authorize,
    execute,
    ready,
    social,
    visual_context,
)

from app.platforms.validation import validate_images
from app.social import service


def test_owned_platform_artifact_check_rejects_cross_tenant(client, social):
    row, _, rendered, _ = ready(client, social)
    for field, identity in (
        ("social_publish_run_id", row["id"]),
        ("render_run_id", rendered["id"]),
    ):
        body = {"profile_id": "instagram.carousel", field: identity}
        own = client.post("/v1/platforms/validate", headers=headers(social["a"]), json=body)
        assert own.status_code == 200, own.text
        assert own.json()["status"] == "PASS", own.text
        assert own.json()["publication_authorized"] is False
        other = client.post("/v1/platforms/validate", headers=headers(social["b"]), json=body)
        assert other.status_code == 404
    assert client.get("/v1/platforms/profiles").status_code == 401


def test_rules_expiring_after_authorization_block_before_external_call(client, social, monkeypatch):
    row, _, _, _ = ready(client, social)
    authorize(client, social, row)
    fake = FakeInstagram(social)
    monkeypatch.setattr(service, "provider", lambda token=None: fake)

    def expired(*args, **kwargs):
        return validate_images(*args, **kwargs, now=datetime(2027, 1, 1, tzinfo=UTC))

    monkeypatch.setattr(service, "validate_images", expired)
    response = execute(client, social, row)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "BLOCKED"
    assert result["jobs"][-1]["error_category"] == "POLICY_BLOCKED"
    assert result["jobs"][-1]["retryable"] is False
    assert fake.calls == []
    assert execute(client, social, row).json()["status"] == "BLOCKED"
    assert fake.calls == []


def test_profile_preview_does_not_authorize_post_and_stale_ui_policy_fails(client, social):
    row, _, _, _ = ready(client, social)
    request = {
        "profile_id": "instagram.carousel",
        "social_publish_run_id": row["id"],
        "expected_policy_hash": "0" * 64,
    }
    response = client.post("/v1/platforms/validate", headers=headers(social["a"]), json=request)
    assert response.status_code == 200
    assert response.json()["status"] == "BLOCKED"
    assert "POLICY_CHANGED" in {item["code"] for item in response.json()["findings"]}
    detail = client.get(f"/v1/social-publishes/{row['id']}", headers=headers(social["a"])).json()
    assert detail["status"] == "AWAITING_PUBLISH_APPROVAL"
