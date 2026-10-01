"""Reviewed search defaults retain exact tenant, source and interrupted-request boundaries."""

from copy import deepcopy
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4, uuid5

import pytest
import test_organization as organization_helpers
from pydantic import ValidationError
from test_story_coordinator import generate, story_request, transport_factory

from app.db.repository import canonical_hash, transaction
from app.intelligence.http import OfficialHTTP
from app.intelligence.schemas import Audience
from app.organization import service
from app.organization.schemas import EditorialProfile
from app.organization.service import discovery_query, discovery_request
from app.services.workflows import ConflictError

organization = organization_helpers.organization


def audience(identity, *, country="AA", keywords=None, nace=None):
    return {
        "id": identity,
        "payload": Audience(
            code="Configured audience",
            name="Reviewed audience",
            country=country,
            keywords=keywords if keywords is not None else ["small business"],
            nace_prefixes=nace or [],
        ).model_dump(mode="json"),
    }


def preferences(*identities, topics=None):
    return EditorialProfile(
        category_ids=["business"], audience_segment_ids=list(identities), topics=topics or []
    )


def test_explicit_topic_precedes_saved_topics_and_audience_defaults():
    identity = uuid4()
    assert (
        discovery_query(
            "User's direction",
            preferences(identity, topics=["Saved direction"]),
            "AA",
            [audience(identity)],
        )
        == "User's direction"
    )


def test_saved_topics_precede_audience_defaults_and_preserve_existing_bound():
    identity = uuid4()
    topics = ["Saved direction", "x" * 150]
    assert (
        discovery_query("", preferences(identity, topics=topics), "AA", [audience(identity)])
        == (" ".join(topics)[:150])
    )


def test_broad_audience_precedes_sector_and_uses_first_curated_keyword():
    sector, broad = UUID(int=1), UUID(int=2)
    rows = [
        audience(sector, keywords=["specialist retail"], nace=["47"]),
        audience(broad, keywords=["small business", "enterprise"]),
    ]
    for ordered in (rows, list(reversed(rows))):
        assert discovery_query("", preferences(sector, broad), "AA", ordered) == "small business"


def test_default_audience_ties_use_stable_id_and_exact_country_and_configured_ids():
    selected, later, unconfigured, wrong_country = [UUID(int=n) for n in (2, 3, 1, 0)]
    rows = [
        audience(later, keywords=["later"]),
        audience(wrong_country, country="BB", keywords=["wrong country"]),
        audience(unconfigured, keywords=["unconfigured"]),
        audience(selected, keywords=["selected"]),
    ]
    saved = preferences(selected, later, wrong_country)
    for ordered in (rows, list(reversed(rows))):
        assert discovery_query("", saved, "AA", ordered) == "selected"


@pytest.mark.parametrize("word", ["", " padded ", "hidden\ntext", "hidden\x7ftext", "x" * 151])
def test_invalid_keyword_is_skipped_without_changing_it(word):
    identity = uuid4()
    saved = preferences(identity)
    assert discovery_query("", saved, "AA", [audience(identity, keywords=[word])]) == ""
    assert (
        discovery_query("", saved, "AA", [audience(identity, keywords=[word, "valid phrase"])])
        == "valid phrase"
    )


def test_absent_or_wrong_country_audience_keeps_bounded_blank_search():
    identity = uuid4()
    saved = preferences(identity)
    assert discovery_query("", saved, "AA", []) == ""
    assert discovery_query("", saved, "AA", [audience(identity, country="BB")]) == ""


def test_audience_default_rejects_invalid_typed_configuration():
    identity = uuid4()
    row = audience(identity)
    row["payload"]["keywords"] = [123]
    with pytest.raises(ValidationError):
        discovery_query("", preferences(identity), "AA", [row])


class SavedIngestions:
    def __init__(self, saved=None):
        self.saved = saved

    def all(self, table, **filters):
        assert table == "ingestion_runs" and set(filters) == {"idempotency_key"}
        return [self.saved] if self.saved is not None else []


def request_context():
    aid, sid = UUID(int=1), UUID(int=2)
    cycle = {
        "id": UUID(int=3),
        "created_at": datetime(2026, 9, 20, 12, tzinfo=UTC),
        "request": {"topic": "", "lookback_days": 7},
    }
    return cycle, preferences(aid), {"source_definition_id": sid, "country": "AA"}, [audience(aid)]


def saved_request(request, *, query=""):
    payload = request.model_copy(update={"query": query}).model_dump(mode="json")
    return {
        "source_definition_id": request.source_definition_id,
        "mode": request.mode,
        "request": payload,
        "input_hash": canonical_hash({k: v for k, v in payload.items() if k != "idempotency_key"}),
    }


def test_legacy_blank_request_and_new_derived_request_resume_exact_payload():
    context = request_context()
    proposed = discovery_request(SavedIngestions(), *context)
    assert proposed.query == "small business"
    for query in ("", proposed.query):
        saved = saved_request(proposed, query=query)
        assert (
            discovery_request(SavedIngestions(saved), *context).model_dump(mode="json")
            == saved["request"]
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_definition_id", str(UUID(int=9))),
        ("idempotency_key", "another operation"),
        ("since", "2026-09-12"),
        ("until", "2026-09-21"),
        ("max_pages", 2),
        ("page_size", 20),
        ("mode", "SCHEDULE_READY"),
        ("query", "unrelated direction"),
    ],
)
def test_existing_ingestion_cannot_change_cycle_source_window_bounds_mode_or_query(field, value):
    context = request_context()
    saved = saved_request(discovery_request(SavedIngestions(), *context))
    saved["request"][field] = value
    saved["input_hash"] = canonical_hash(
        {k: v for k, v in saved["request"].items() if k != "idempotency_key"}
    )
    with pytest.raises(ConflictError, match="does not match"):
        discovery_request(SavedIngestions(saved), *context)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_definition_id", UUID(int=9)),
        ("mode", "SCHEDULE_READY"),
        ("input_hash", "fabricated"),
    ],
)
def test_existing_ingestion_columns_and_hash_must_match_frozen_request(field, value):
    context = request_context()
    saved = saved_request(discovery_request(SavedIngestions(), *context))
    saved[field] = value
    with pytest.raises(ConflictError, match="does not match"):
        discovery_request(SavedIngestions(saved), *context)


@pytest.mark.parametrize("explicit", [True, False])
def test_legacy_blank_is_not_allowed_for_explicit_or_saved_topic(explicit):
    cycle, saved, source, audiences = request_context()
    if explicit:
        cycle["request"]["topic"] = "Explicit direction"
    else:
        saved = saved.model_copy(update={"topics": ["Saved direction"]})
    context = cycle, saved, source, audiences
    original = saved_request(discovery_request(SavedIngestions(), *context))
    with pytest.raises(ConflictError, match="does not match"):
        discovery_request(SavedIngestions(original), *context)


def test_generated_default_is_persisted_sent_to_source_and_replayed_without_search(organization):
    identity = organization[0]
    calls = []
    request = story_request(identity)
    factory = transport_factory(identity, calls=calls)
    output = generate(identity, request, factory)
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        broad = repo.one(
            "audience_segments", id=uuid5(UUID(identity["tenant_id"]), "audience:GENERIC_SMB")
        )
        expected_query = broad["payload"]["keywords"][0]
        assert output.cycle.cycle["request"]["topic"] == ""
        for item in output.cycle.ingestions:
            assert item["request"]["query"] == expected_query
            assert item["input_hash"] == canonical_hash(
                {k: v for k, v in item["request"].items() if k != "idempotency_key"}
            )
        assert not repo.all("approval_records", workflow_run_id=output.workflow.id)
    search = next(urlsplit(url) for url in calls if "busqueda" in urlsplit(url).path)
    assert parse_qs(search.query)["descripcion"] == [expected_query]
    previous_calls = len(calls)
    replay = generate(identity, request, factory)
    assert replay.workflow == output.workflow
    assert len(calls) == previous_calls


def test_interrupted_legacy_blank_ingestion_resumes_original_hash_without_duplicate(
    organization, monkeypatch
):
    identity = organization[0]
    request = story_request(identity)
    factory = transport_factory(identity)

    def interruption(self, url):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(service, "discovery_query", lambda *args: "")
        patch.setattr(OfficialHTTP, "get", interruption)
        with pytest.raises(KeyboardInterrupt):
            generate(identity, request, factory)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        original = deepcopy(repo.all("ingestion_runs")[0])
        assert original["request"]["query"] == ""
        assert original["status"] != "SUCCEEDED"
    output = generate(identity, request, factory)
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        resumed = repo.one("ingestion_runs", id=original["id"])
        assert resumed["request"] == original["request"]
        assert resumed["input_hash"] == original["input_hash"]
        assert resumed["status"] == "SUCCEEDED"
        assert (
            len(repo.all("ingestion_runs", source_definition_id=original["source_definition_id"]))
            == 1
        )
        assert not repo.all("approval_records", workflow_run_id=output.workflow.id)
