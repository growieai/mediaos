"""Tenant/price/version guards; all voice metadata/audio in these tests is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
import test_media_integration as media_tests
import test_text_ai_integration as text_tests
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.billing.admin import enroll
from app.db.repository import transaction
from app.economics.routes import observation_snapshot
from app.media.schemas import MediaProfile
from app.voices import service
from app.voices.admin import publish
from app.voices.policy import CatalogImport, CuratedVoice
from app.voices.schemas import VerifiedLanguage, VoiceMetadata


@pytest.fixture
def media_identities(database):
    return media_tests.media_identities.__wrapped__(database)


@pytest.fixture
def paid_mock(monkeypatch):
    return text_tests.paid_mock.__wrapped__(monkeypatch)


def imported_catalog(database, identity, **overrides):
    now = datetime.now(UTC)
    entries = []
    for index in range(4):
        voice = f"synthetic_voice_{index}"
        url = (
            f"https://storage.googleapis.com/eleven-public-prod/synthetic/voices/{voice}/sample.mp3"
        )
        entries.append(
            CuratedVoice(
                metadata=VoiceMetadata(
                    voice_id=voice,
                    source="SHARED",
                    name=f"Voice {index}",
                    language="en",
                    accent="neutral",
                    premium="STANDARD",
                    live_moderation_enabled=False,
                    preview_url=url,
                    verified_languages=[
                        VerifiedLanguage(
                            language="en", model_id="eleven_multilingual_v2", preview_url=url
                        )
                    ],
                ),
                profile=MediaProfile(
                    voice_id=voice,
                    tts_usd_per_1000_characters="0.08",
                    avatar_usd_per_second="0.0385",
                    price_reference="Synthetic test rate; not a provider quote",
                    price_checked_at=now,
                ),
            )
        )
    data = CatalogImport(
        observed_at=now,
        expires_at=now + timedelta(days=1),
        source_reference="synthetic:disposable-test",
        maintenance_reason="Synthetic fixture for isolated DB tests",
        voices=entries,
        **overrides,
    )
    with database.begin() as conn:
        catalog_id = publish(conn, UUID(identity["tenant_id"]), data)
    return catalog_id, data


def choose(client, identity):
    response = client.get(
        f"/v1/influencers/{identity['influencer_id']}/voice-options", headers=headers(identity)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body, {
        "catalog_version_id": body["catalog_version_id"],
        "visual_config_version_id": body["visual_config_version_id"],
        "character_config_version_id": body["character_config_version_id"],
        "voice_key": body["recommended_voice_key"],
    }


def test_curated_options_save_round_trip_and_idempotent(client, database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    body, choice = choose(client, identity)
    assert len(body["options"]) == 3 and body["available"]
    assert "synthetic_voice" not in str(body) and "storage.googleapis" not in str(body)
    path = f"/v1/influencers/{identity['influencer_id']}/voice-selection"
    a = client.post(path, headers=headers(identity), json=choice)
    b = client.post(path, headers=headers(identity), json=choice)
    assert a.status_code == b.status_code == 200, a.text
    assert a.json() == b.json()
    current, _ = choose(client, identity)
    assert current["selection"]["profile_id"] == a.json()["profile_id"]
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert len(repo.all("voice_selection_events")) == 1
        assert (
            repo.one("media_profiles", id=UUID(a.json()["profile_id"]))["payload"][
                "tts_usd_per_1000_characters"
            ]
            == "0.08"
        )


@pytest.mark.parametrize("primary_language", ["French", "fr"])
def test_multilingual_option_saves_with_exact_reviewed_model(
    client, database, media_identities, primary_language
):
    identity = media_identities[0]
    _, initial = imported_catalog(database, identity)
    changed = initial.model_dump()
    changed["maintenance_reason"] = "Synthetic exact-model multilingual selection regression"
    for item in changed["voices"]:
        item["metadata"]["language"] = primary_language
        item["metadata"]["verified_languages"][0]["language"] = "English"
    with database.begin() as conn:
        publish(conn, UUID(identity["tenant_id"]), CatalogImport.model_validate(changed))
    body, selection = choose(client, identity)
    assert body["available"]
    response = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=selection,
    )
    assert response.status_code == 200, response.text


def test_wrong_model_language_support_cannot_make_option_selectable(
    client, database, media_identities
):
    identity = media_identities[0]
    _, initial = imported_catalog(database, identity)
    changed = initial.model_dump()
    changed["maintenance_reason"] = "Synthetic mismatched model language regression"
    for item in changed["voices"]:
        item["metadata"]["language"] = "fr"
        item["metadata"]["verified_languages"][0]["model_id"] = "eleven_v3"
    with database.begin() as conn:
        publish(conn, UUID(identity["tenant_id"]), CatalogImport.model_validate(changed))
    body, selection = choose(client, identity)
    assert not body["available"] and body["options"] == []
    selection["voice_key"] = service.voice_key(initial.voices[0].metadata)
    selection["visual_config_version_id"] = str(identity["visual_id"])
    response = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=selection,
    )
    assert response.status_code == 404
    with pytest.raises(DBAPIError) as error:
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT select_curated_voice(:i,:v,:cfg,:c,:k)"),
                {
                    "i": UUID(identity["influencer_id"]),
                    "v": UUID(selection["visual_config_version_id"]),
                    "cfg": UUID(selection["character_config_version_id"]),
                    "c": UUID(selection["catalog_version_id"]),
                    "k": selection["voice_key"],
                },
            )
    assert error.value.orig.sqlstate == "23514"


@pytest.mark.parametrize("recorded_cost", [None, "0.0000001234567"])
def test_observations_include_prior_timestamp_event_of_current_paid_attempt(
    client, database, media_identities, paid_mock, recorded_cost
):
    identity = media_identities[0]
    text_tests.configure(client, identity)
    from conftest import create

    run = create(client, identity, execute=False)
    assert text_tests.execute(client, identity, run).status_code == 200
    attempt = text_tests.attempts(client, identity, run)[0]
    # Administrator-only fixture arrangement models a transaction timestamp on
    # the previous side of month rollover; runtime immutability remains enabled.
    with database.begin() as conn:
        conn.execute(text("ALTER TABLE cost_events DISABLE TRIGGER immutable"))
        conn.execute(
            text(
                "UPDATE cost_events SET created_at=date_trunc('month',clock_timestamp())-interval '1 second',cost=CAST(:cost AS numeric) WHERE skill_run_id=:skill"
            ),
            {"skill": UUID(str(attempt["skill_run_id"])), "cost": recorded_cost},
        )
        conn.execute(text("ALTER TABLE cost_events ENABLE TRIGGER immutable"))
    # Internal accounting verification is distinct from the customer-facing route,
    # which intentionally denies an ordinary tenant ADMIN access to provider costs.
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["ADMIN"]) as repo:
        body = observation_snapshot(repo, UUID(identity["tenant_id"]))
    assert body["unaccounted_paid_attempts"] == 0
    if recorded_cost is None:
        assert body["unknown_cost_events"] == 1 and body["total_actual_usd"] is None
    else:
        assert body["total_actual_usd"] == recorded_cost
    assert body["text_reserved_usd"] != "0"


def test_same_choice_concurrent_no_duplicate_profile(client, database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)

    def run():
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            return repo.connection.execute(
                text("SELECT select_curated_voice(:i,:v,:cfg,:c,:k)"),
                {
                    "i": UUID(identity["influencer_id"]),
                    "v": UUID(choice["visual_config_version_id"]),
                    "cfg": UUID(choice["character_config_version_id"]),
                    "c": UUID(choice["catalog_version_id"]),
                    "k": choice["voice_key"],
                },
            ).scalar_one()

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(lambda _: run(), range(4)))) == 1


def test_tenant_cannot_read_select_or_preview_other_voice(client, database, media_identities):
    a, b = media_identities
    imported_catalog(database, a)
    _, choice = choose(client, a)
    for suffix, method, payload in (
        ("voice-options", "GET", None),
        ("voice-selection", "POST", choice),
    ):
        response = client.request(
            method,
            f"/v1/influencers/{a['influencer_id']}/{suffix}",
            headers=headers(b),
            json=payload,
        )
        assert response.status_code == 404
    response = client.get(
        f"/v1/influencers/{b['influencer_id']}/voice-options/{choice['voice_key']}/preview",
        headers=headers(b),
        params={k: v for k, v in choice.items() if k != "voice_key"},
    )
    assert response.status_code == 409
    with transaction(UUID(b["tenant_id"]), b["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.connection.execute(text("SELECT count(*) FROM voice_catalog_entries")).scalar_one()
            == 0
        )


@pytest.mark.parametrize(
    "field", ["catalog_version_id", "character_config_version_id", "visual_config_version_id"]
)
def test_stale_exact_selection_rejected(client, database, media_identities, field):
    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)
    choice[field] = str(uuid4())
    result = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=choice,
    )
    assert result.status_code == 409


def test_customer_cannot_supply_rates_or_provider_id(client, database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)
    for key, value in (("voice_id", "changed"), ("tts_usd_per_1000_characters", "0.000001")):
        result = client.post(
            f"/v1/influencers/{identity['influencer_id']}/voice-selection",
            headers=headers(identity),
            json={**choice, key: value},
        )
        assert result.status_code == 422


def test_approver_cannot_select(client, database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)
    result = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity, "APPROVER"),
        json=choice,
    )
    assert result.status_code == 403


def test_runtime_cannot_mutate_catalogue_even_admin(database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    with pytest.raises(DBAPIError) as error:
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["ADMIN"]) as repo:
            repo.connection.execute(
                text(
                    'UPDATE voice_catalog_entries SET profile=profile||\'{"tts_usd_per_1000_characters":"0.000001"}\'::jsonb'
                )
            )
    assert error.value.orig.sqlstate == "42501"


def test_commercial_customer_selects_maintenance_prices(database, client, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    with database.begin() as conn:
        owner = conn.execute(
            text(
                "SELECT p.id FROM principals p JOIN tenant_memberships m ON p.id=m.principal_id WHERE m.tenant_id=:t AND 'ADMIN'=ANY(m.roles)"
            ),
            {"t": UUID(identity["tenant_id"])},
        ).scalar_one()
        enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=owner,
            reason="Synthetic customer for guarded choice test",
        )
    _, choice = choose(client, identity)
    result = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=choice,
    )
    assert result.status_code == 200, result.text


def test_reference_economics_requires_platform_operator(client, identities):
    identity = identities[0]
    for suffix in ("", "/observations"):
        assert (
            client.get("/v1/billing/unit-economics" + suffix, headers=headers(identity)).status_code
            == 403
        )
        result = client.get(
            "/v1/billing/unit-economics" + suffix, headers=headers(identity, "ADMIN")
        )
        assert result.status_code == 403, result.text


def test_no_catalog_does_not_send_customer_to_provider(client, media_identities):
    body, _ = choose(client, media_identities[0])
    assert not body["available"] and body["options"] == []
    assert "do not need a provider account" in body["notice"]


def test_free_preview_cache_and_corrupt_refetch(
    client, database, media_identities, monkeypatch, tmp_path
):
    from app.config import get_settings

    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)
    monkeypatch.setattr(get_settings(), "media_storage_path", tmp_path)
    calls = []
    monkeypatch.setattr(
        service.files, "_download", lambda *a, **k: calls.append(a[0]) or b"synthetic audio"
    )
    monkeypatch.setattr(service.files, "_probe", lambda *a: (12.0, {}))
    monkeypatch.setattr(service.files, "_decode_speech", lambda *a: None)
    path = (
        f"/v1/influencers/{identity['influencer_id']}/voice-options/{choice['voice_key']}/preview"
    )
    params = {k: v for k, v in choice.items() if k != "voice_key"}
    for _ in range(2):
        result = client.get(path, headers=headers(identity), params=params)
        assert result.status_code == 200 and result.content == b"synthetic audio", result.text
    assert len(calls) == 1
    cached = next(tmp_path.rglob("*.mp3"))
    cached.write_bytes(b"corrupted")
    assert client.get(path, headers=headers(identity), params=params).status_code == 200
    assert len(calls) == 2


def test_catalogue_refresh_rejects_old_sample_and_selection(client, database, media_identities):
    identity = media_identities[0]
    imported_catalog(database, identity)
    _, choice = choose(client, identity)
    saved = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=choice,
    )
    assert saved.status_code == 200
    imported_catalog(database, identity)
    current, _ = choose(client, identity)
    assert current["selection"] is None
    assert (
        client.post(
            f"/v1/influencers/{identity['influencer_id']}/voice-selection",
            headers=headers(identity),
            json=choice,
        ).status_code
        == 409
    )
    params = {k: v for k, v in choice.items() if k != "voice_key"}
    assert (
        client.get(
            f"/v1/influencers/{identity['influencer_id']}/voice-options/{choice['voice_key']}/preview",
            headers=headers(identity),
            params=params,
        ).status_code
        == 409
    )


def test_catalog_expired_at_db_boundary(database, client, media_identities):
    identity = media_identities[0]
    _, data = imported_catalog(database, identity)
    past = datetime.now(UTC) - timedelta(days=2)
    expired = data.model_copy(update={"observed_at": past, "expires_at": past + timedelta(days=1)})
    with pytest.raises(ValueError):
        with database.begin() as conn:
            publish(conn, UUID(identity["tenant_id"]), expired)


def test_runtime_cannot_use_unknown_cross_tenant_catalogue(database, client, media_identities):
    a, b = media_identities
    imported_catalog(database, a)
    _, choice = choose(client, a)
    with transaction(UUID(b["tenant_id"]), b["tokens"]["OPERATOR"]) as repo:
        creator = repo.all("influencer_versions", influencer_id=UUID(b["influencer_id"]))[-1]
        b_config = creator["character_config_version_id"]
    with pytest.raises(DBAPIError) as error:
        with transaction(UUID(b["tenant_id"]), b["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT select_curated_voice(:i,:v,:cfg,:c,:k)"),
                {
                    "i": UUID(b["influencer_id"]),
                    "v": UUID(str(b["visual_id"])),
                    "cfg": b_config,
                    "c": UUID(choice["catalog_version_id"]),
                    "k": choice["voice_key"],
                },
            )
    assert error.value.orig.sqlstate == "P0002"
