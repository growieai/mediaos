"""Topic-only research: reviewed configuration, preserved checkpoints, no content spending."""

from uuid import UUID, uuid4

import test_organization as organization_helpers
from conftest import headers
from sqlalchemy import text
from test_organization import created_business
from test_story_coordinator import configure_default, transport_factory

from app.db.repository import transaction
from app.organization.schemas import EditorialProfile, ResearchRequest, SaveProfile
from app.organization.service import create_cycle, profile, rows, save_profile

# The fixture creates two independent disposable tenants with reviewed source definitions.
organization = organization_helpers.organization


def topic_request(creator):
    return ResearchRequest(
        influencer_id=UUID(creator["influencer_id"]), idempotency_key=uuid4().hex
    )


def create(identity, request):
    return create_cycle(
        UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], request, uuid4()
    )


def test_topic_search_adopts_reviewed_default_without_drafting_or_charging(
    client, organization, database, monkeypatch
):
    identity = organization[0]
    binding = configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    monkeypatch.setattr(
        "app.ai.runtime.execute_creator",
        lambda *args: (_ for _ in ()).throw(AssertionError("Topic lookup must not write content")),
    )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        workflow_count = len(repo.all("workflow_runs"))
        cost_count = len(repo.all("cost_events"))
        approval_count = len(repo.all("approval_records"))
    with database.connect() as conn:
        usage_count = conn.execute(
            text("SELECT count(*) FROM private.billing_usage WHERE tenant_id=:tenant"),
            {"tenant": identity["tenant_id"]},
        ).scalar_one()
    request = topic_request(creator)
    response = client.post(
        "/v1/organization/research-cycles",
        headers=headers(identity),
        json=request.model_dump(mode="json"),
    )
    assert response.status_code == 200, response.text
    cycle_id = UUID(response.json()["cycle"]["id"])
    result = transport_factory(creator)().execute(cycle_id)
    assert result["cycle"]["state"] == "COMPLETED"
    assert result["proposals"] and all(row["status"] == "VERIFIED" for row in result["proposals"])
    assert all(row["workflow_run_id"] is None for row in result["proposals"])
    assert "execution_mode" not in result["cycle"]["request"]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        current = profile(repo, UUID(creator["influencer_id"]))
        assert current["profile"]["geography"] == ["ES"] and current["mission_policy_ready"]
        adopted = rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )
        assert len(adopted) == 1 and adopted[0]["default_binding_id"] == binding["id"]
        assert len(repo.all("workflow_runs")) == workflow_count
        assert len(repo.all("cost_events")) == cost_count
        assert len(repo.all("approval_records")) == approval_count
    with database.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM private.billing_usage WHERE tenant_id=:tenant"),
                {"tenant": identity["tenant_id"]},
            ).scalar_one()
            == usage_count
        )


def test_topic_search_replay_keeps_original_profile_after_default_added(
    client, organization, monkeypatch
):
    identity = organization[0]
    creator = created_business(client, identity, monkeypatch)
    request = topic_request(creator)
    original = create(identity, request)
    configure_default(identity)
    replay = create(identity, request)
    assert replay["cycle"]["id"] == original["cycle"]["id"]
    assert replay["cycle"]["profile_id"] == original["cycle"]["profile_id"]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not profile(repo, UUID(creator["influencer_id"]))["mission_policy_ready"]
        assert not rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )
    fresh = create(identity, topic_request(creator))
    assert fresh["cycle"]["profile_id"] != original["cycle"]["profile_id"]


def test_topic_search_preserves_explicit_incompatible_country(client, organization, monkeypatch):
    identity = organization[0]
    configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(creator["influencer_id"]),
            SaveProfile(
                expected_version=0,
                profile=EditorialProfile(category_ids=["business"], geography=["US"]),
            ),
        )
    saved = create(identity, topic_request(creator))
    calls = []
    result = transport_factory(creator, calls=calls)().execute(saved["cycle"]["id"])
    assert result["cycle"]["state"] == "NEEDS_INPUT" and not calls
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert profile(repo, UUID(creator["influencer_id"]))["profile"]["geography"] == ["US"]
        assert not rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )


def test_topic_search_cannot_adopt_another_tenant_default(client, organization, monkeypatch):
    a, b = organization
    configure_default(a)
    creator = created_business(client, b, monkeypatch)
    saved = create(b, topic_request(creator))
    result = transport_factory(creator)().execute(saved["cycle"]["id"])
    assert result["cycle"]["state"] == "NEEDS_INPUT"
    with transaction(b["tenant_id"], b["tokens"]["OPERATOR"]) as repo:
        assert not profile(repo, UUID(creator["influencer_id"]))["mission_policy_ready"]
        assert not rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )
