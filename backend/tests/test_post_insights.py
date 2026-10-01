"""Read-only post dashboard; controlled connector fixtures never contact Instagram."""

# ruff: noqa: F811 -- imported pytest fixtures are selected by parameter name.

from datetime import datetime
from uuid import UUID

from conftest import headers
from test_social_integration import (  # noqa: F401
    FakeInstagram,
    authorize,
    execute,
    ready,
    social,
    visual_context,
)

from app.config import get_settings
from app.db.repository import transaction
from app.social import service
from app.studio.insights import PostInsights

ENDPOINT = "/v1/studio/post-insights"


def current_posts(client, identity):
    response = client.get(ENDPOINT, headers=headers(identity))
    assert response.status_code == 200, response.text
    PostInsights.model_validate_json(response.text, strict=True)
    return response


def test_only_confirmed_posts_appear_and_tenant_auth_is_required(client, social):
    identity, other = social["a"], social["b"]
    assert client.get(ENDPOINT).status_code == 401
    wrong = headers(identity) | {"X-Tenant-ID": other["tenant_id"]}
    assert client.get(ENDPOINT, headers=wrong).status_code == 401
    row, _, _, _ = ready(client, social)
    response = current_posts(client, identity)
    assert row["id"] not in {post["publish_run_id"] for post in response.json()["posts"]}
    assert response.json()["network_performed"] is False


def test_confirmed_post_has_unknown_metrics_until_observed_and_get_never_executes(
    client, social, monkeypatch
):
    row, run, _, _ = ready(client, social)
    fake = FakeInstagram(social)
    monkeypatch.setattr(service, "provider", lambda token=None: fake)
    authorize(client, social, row)
    assert execute(client, social, row).json()["status"] == "PUBLISHED"

    def forbidden(*args, **kwargs):
        raise AssertionError("GET must not instantiate or execute a platform provider")

    monkeypatch.setattr(service, "provider", forbidden)
    monkeypatch.setattr(get_settings(), "social_connect_enabled", False)
    response = current_posts(client, social["a"])
    post = next(item for item in response.json()["posts"] if item["publish_run_id"] == row["id"])
    assert post["workflow_run_id"] == run["id"]
    assert post["influencer_id"] == social["a"]["influencer_id"]
    assert post["username"] == "test_account" and post["platform"] == "INSTAGRAM"
    assert post["post_id"] == "10003" and post["published_at"]
    assert post["observation_status"] == "NOT_OBSERVED" and post["captured_at"] is None
    assert all(value is None for value in post["metrics"].values())
    assert fake.calls == ["child", "poll", "publish"]
    assert row["id"] not in {
        item["publish_run_id"] for item in current_posts(client, social["b"]).json()["posts"]
    }


def test_latest_exact_observation_is_displayed_without_private_data_or_writes(
    client, social, monkeypatch
):
    row, _, _, _ = ready(client, social)
    fake = FakeInstagram(social)
    monkeypatch.setattr(service, "provider", lambda token=None: fake)
    authorize(client, social, row)
    assert execute(client, social, row).json()["status"] == "PUBLISHED"
    values = {"reach": 10, "saved": None, "shares": 2, "comments": 0}
    definitions = {key: "Exact lifetime " + key for key in values}

    def observation(media_id):
        return fake.result(
            "insights", {"media_id": media_id, "metrics": values.copy(), "definitions": definitions}
        )

    monkeypatch.setattr(fake, "insights", observation)
    latest = None
    for key, reach in (("first-dashboard-observation", 10), ("second-dashboard-observation", 25)):
        values["reach"] = reach
        response = client.post(
            f"/v1/social-publishes/{row['id']}/insights",
            headers=headers(social["a"]),
            json={"idempotency_key": key},
        )
        assert response.status_code == 200, response.text
        latest = response.json()["insights"][-1]
    assert latest is not None
    identity = social["a"]
    tables = (
        "social_publish_jobs",
        "social_insight_snapshots",
        "skill_runs",
        "cost_events",
        "audit_events",
    )

    def counts():
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            return {table: len(repo.all(table)) for table in tables}

    before = counts()
    calls = fake.calls.copy()
    response = current_posts(client, identity)
    post = next(item for item in response.json()["posts"] if item["publish_run_id"] == row["id"])
    assert (
        post["snapshot_id"] == latest["id"]
        # PostgreSQL may return the same instant in the server's configured timezone.
        and datetime.fromisoformat(post["captured_at"])
        == datetime.fromisoformat(latest["payload"]["captured_at"])
    )
    assert post["observation_status"] == "OBSERVED" and post["provenance"] == "PLATFORM"
    assert post["metrics"]["reach"] == 25 and post["metrics"]["comments"] == 0
    assert post["metrics"]["saved"] is None and post["metrics"]["likes"] is None
    assert post["definitions"] == definitions
    for private_field in (
        "encrypted_token",
        "access_token",
        "plan",
        "jobs",
        "raw_hash",
        "raw",
        "output_url",
    ):
        assert private_field not in post
    assert counts() == before and fake.calls == calls
