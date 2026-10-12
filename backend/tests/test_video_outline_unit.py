"""Output readiness uses the saved request and never authorizes paid generation."""

from uuid import uuid4

import pytest

from app.organization import stories


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def cycle(**changes):
    return {
        "influencer_id": uuid4(),
        "request": {
            "creation_mode": "AUTO",
            "preferred_output_format": "VIDEO",
            "expected_profile_version": 3,
            "execution_mode": "DETERMINISTIC",
            **changes,
        },
    }


@pytest.mark.parametrize("mode", ["AUTO", "CEO"])
def test_video_outline_readiness_ignores_carousel_quota(monkeypatch, mode):
    saved = cycle(creation_mode=mode)
    sentinel = object()
    called = []

    def allowance(repo, influencer_id):
        assert repo is sentinel
        called.append(influencer_id)
        return {"can_plan": True, "can_generate": False, "blockers": []}

    monkeypatch.setattr(stories, "video_allowance", allowance)
    monkeypatch.setattr(stories, "carousel_blocker", lambda *args: pytest.fail("Wrong quota"))
    assert stories.output_blocker(sentinel, saved) is None
    assert called == [saved["influencer_id"]]


@pytest.mark.parametrize(
    "code", ["VIDEO_ALLOWANCE_EXHAUSTED", "SUBSCRIPTION_INACTIVE", "PAYMENT_REVIEW"]
)
def test_video_outline_readiness_retains_specific_plan_blocker(monkeypatch, code):
    monkeypatch.setattr(
        stories,
        "video_allowance",
        lambda *args: {
            "can_plan": False,
            "blockers": [{"code": code, "message": "Review the saved entitlement."}],
        },
    )
    result = stories.output_blocker(object(), cycle())
    assert result.code == code
    assert result.action == "CHECK_PLAN"
    assert result.message == "Review the saved entitlement."


def test_video_outline_readiness_fails_closed_without_provider_blocker(monkeypatch):
    monkeypatch.setattr(
        stories, "video_allowance", lambda *args: {"can_plan": False, "blockers": []}
    )
    result = stories.output_blocker(object(), cycle())
    assert result.code == "VIDEO_ALLOWANCE_UNAVAILABLE" and result.action == "CHECK_PLAN"


@pytest.mark.parametrize(
    "saved_request",
    [
        {},
        {"preferred_output_format": "VIDEO"},
        cycle(preferred_output_format="CAROUSEL")["request"],
        cycle(creation_mode="INVALID")["request"],
        cycle(execution_mode="MODEL")["request"],
        {
            key: value
            for key, value in cycle()["request"].items()
            if key != "expected_profile_version"
        },
    ],
)
def test_legacy_or_incomplete_requests_keep_carousel_readiness(monkeypatch, saved_request):
    saved = cycle()
    saved["request"] = saved_request
    # A displayed profile intent cannot reclassify an old request.
    saved["intent"] = {"preferred_output_format": "VIDEO", "creation_mode": "AUTO"}
    expected = stories.blocker("CAROUSEL_LIMIT_REACHED", "No carousels remain.", "CHECK_PLAN")
    monkeypatch.setattr(stories, "carousel_blocker", lambda *args: expected)
    monkeypatch.setattr(
        stories, "video_allowance", lambda *args: pytest.fail("No reclassification")
    )
    assert stories.output_blocker(object(), saved) == expected
