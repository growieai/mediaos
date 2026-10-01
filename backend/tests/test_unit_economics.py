"""Pure scenario math; no database, accounts, or paid generation."""

import json
from datetime import date, timedelta
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.economics.schemas import EconomicsScenario, Rate
from app.economics.service import calculate_scenario, default_scenario


def configured(value: str) -> dict:
    return {
        "amount": value,
        "provenance": "CONFIGURED",
        "source_reference": "Explicit test scenario assumption, not provider billing",
        "checked_on": "2026-10-01",
    }


def scenario(**updates) -> EconomicsScenario:
    payload = default_scenario().model_dump(mode="json")
    payload["as_of"] = "2026-10-01"
    for name, value in {
        "cutaway_usd_per_second": "0.168",
        "storage_usd_per_gb_month": "0.02",
        "egress_usd_per_gb": "0.05",
        "infra_usd_per_influencer_month": "2",
        "support_usd_per_influencer_month": "1",
        "provider_fixed_usd_per_influencer_month": "0",
        "refund_loss_fraction": "0.02",
    }.items():
        payload["rates"][name] = configured(value)
    payload.update(updates)
    return EconomicsScenario.model_validate(payload)


def test_official_reference_defaults_are_incomplete_not_profit():
    result = calculate_scenario(default_scenario())
    assert result.assessment == "INCOMPLETE_RATES"
    assert "cutaway" in result.missing_rates
    assert "infra" in result.missing_rates
    assert result.estimated_monthly_cost_usd is None
    assert result.estimated_contribution_usd is None
    assert result.estimated_contribution_margin is None
    assert result.observed.provider_actual_usd is None
    assert result.observed.provider_reservations_usd is None


def test_full_explicit_scenario_includes_retries_and_allocated_costs():
    result = calculate_scenario(scenario())
    costs = {line.code: line.estimated_usd for line in result.lines}
    assert costs["voice"] == Decimal("0.288")
    assert costs["presenter"] == Decimal("13.86")
    assert costs["image_output"] == Decimal("0.8064")
    assert costs["image_input"] == Decimal("0.024576")
    assert costs["image_text_output"] == Decimal("0.147456")
    assert costs["cutaway"] == Decimal("10.08")
    assert costs["text_input"] == Decimal("0.0432")
    assert costs["text_output"] == Decimal("0.18")
    assert costs["payment_percentage"] == Decimal("2.45")
    assert costs["payment_fixed"] == Decimal("0.50")
    assert costs["storage"] == Decimal("0.02")
    assert costs["egress"] == Decimal("0.05")
    assert costs["infra"] == Decimal("2")
    assert costs["support"] == Decimal("1")
    assert costs["refund_loss"] == Decimal("0.98")
    assert result.estimated_monthly_cost_usd == Decimal("32.429632")
    assert result.estimated_contribution_usd == Decimal("16.570368")
    assert result.assessment == "BELOW_TARGET"
    assert result.image_reservation_usd == Decimal("50.4")
    assert result.observed.provider_actual_usd is None


def test_presenter_only_does_not_require_hf_or_unused_image_prices():
    payload = scenario().model_dump(mode="json")
    payload["quality_preset"] = "PRESENTER_ONLY"
    for key in (
        "cutaway_usd_per_second",
        "image_input_usd_per_million_tokens",
        "image_text_output_usd_per_million_tokens",
        "image_output_usd_per_million_tokens",
    ):
        payload["rates"][key] = {"provenance": "UNKNOWN"}
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert result.missing_rates == []
    assert result.estimated_monthly_cost_usd == Decimal("21.3712")
    assert result.image_reservation_usd == 0


def test_second_cutaway_is_explicit_increment_not_silent_change():
    one = calculate_scenario(scenario())
    two = calculate_scenario(scenario(quality_preset="TWO_CUTAWAYS"))
    assert two.image_reservation_usd == one.image_reservation_usd * 2
    assert two.estimated_monthly_cost_usd - one.estimated_monthly_cost_usd == Decimal("11.058432")
    assert two.quality_preset == "TWO_CUTAWAYS"


def test_explicit_selective_cutaway_count_and_shorter_script_meet_target():
    payload = scenario().model_dump(mode="json")
    payload["workload"].update(video_seconds=20, cutaway_videos=2)
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert result.estimated_monthly_cost_usd == Decimal("18.962886")
    assert result.assessment == "MEETS_TARGET"
    assert result.image_reservation_usd == Decimal("10.08")
    assert result.headroom_to_target_usd == Decimal("0.637114")
    assert next(line for line in result.lines if line.code == "cutaway").units == 12


def test_retained_image_reservation_never_replaces_estimated_image_charge():
    request = scenario(image_reservation_usd_per_attempt="5")
    result = calculate_scenario(request)
    assert result.image_reservation_usd == Decimal("60")
    assert result.estimated_monthly_cost_usd == Decimal("32.429632")


def test_negative_margin_is_visible_and_not_clamped_to_zero():
    payload = scenario().model_dump(mode="json")
    payload["rates"]["infra_usd_per_influencer_month"] = configured("100")
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert result.estimated_contribution_margin < 0
    assert result.estimated_contribution_usd < 0
    assert result.assessment == "BELOW_TARGET"
    assert result.allowance_sensitivity.max_videos_at_break_even == 0


def test_rounded_lines_do_not_corrupt_unrounded_total():
    payload = scenario().model_dump(mode="json")
    payload["rates"]["storage_usd_per_gb_month"] = configured("0.0000004")
    payload["rates"]["egress_usd_per_gb"] = configured("0.0000004")
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    lines = {line.code: line.estimated_usd for line in result.lines}
    assert lines["storage"] == lines["egress"] == 0
    assert result.estimated_monthly_cost_usd == Decimal("32.359633")


def test_carousel_image_costs_and_text_are_counted_per_delivered_carousel():
    payload = scenario().model_dump(mode="json")
    payload["workload"]["carousel_images_each"] = 2
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert result.image_reservation_usd == Decimal("151.2")
    assert result.estimated_monthly_cost_usd == Decimal("34.386496")


def test_retry_upper_bound_triples_every_paid_unit_not_payment_fee():
    payload = scenario().model_dump(mode="json")
    payload["retries"] = dict.fromkeys(("voice", "presenter", "image", "cutaway", "text"), "3")
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    costs = {line.code: line.estimated_usd for line in result.lines}
    assert costs["presenter"] == Decimal("34.65")
    assert costs["cutaway"] == Decimal("25.2")
    assert costs["payment_fixed"] == Decimal("0.5")
    assert result.image_reservation_usd == Decimal("126")
    assert result.estimated_contribution_usd < 0


def test_exact_reuse_is_only_an_explicit_scenario_assumption():
    payload = scenario().model_dump(mode="json")
    payload["workload"].update(
        reused_voice_runs=2,
        reused_presenter_runs=2,
        reused_keyframes=2,
        reused_cutaway_clips=2,
        reused_text_items=2,
    )
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert {line.code: line.estimated_usd for line in result.lines}["presenter"] == Decimal(
        "11.088"
    )
    assert result.image_reservation_usd == Decimal("40.32")
    assert any("Reuse is hypothetical" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    "preset, expected", [("PRESENTER_ONLY", 0), ("ONE_CUTAWAY", 1), ("TWO_CUTAWAYS", 2)]
)
def test_presets_never_change_video_duration_or_voice(preset, expected):
    request = scenario(quality_preset=preset)
    before = request.model_dump(mode="json")
    result = calculate_scenario(request)
    assert request.model_dump(mode="json") == before
    assert request.workload.video_seconds == 30
    assert next(line for line in result.lines if line.code == "cutaway").units == 60 * expected


def test_observed_charge_reservation_and_projection_stay_separate():
    request = scenario(
        observed={
            "provider_actual_usd": "3.5",
            "provider_reservations_usd": "42",
            "evidence_reference": "Private accounting export reference",
        }
    )
    result = calculate_scenario(request)
    assert result.observed.provider_actual_usd == Decimal("3.5")
    assert result.observed.provider_reservations_usd == Decimal("42")
    assert result.estimated_monthly_cost_usd == Decimal("32.429632")
    assert result.image_reservation_usd == Decimal("50.4")


def test_actual_unknown_is_not_zero_and_zero_requires_evidence():
    with pytest.raises(ValidationError):
        scenario(observed={"provider_actual_usd": "0"})
    observed = scenario(
        observed={"provider_actual_usd": "0", "evidence_reference": "Authoritative zero invoice"}
    ).observed
    assert observed.provider_actual_usd == 0


def test_break_even_sensitivity_keeps_other_allowance_and_overhead():
    result = calculate_scenario(scenario())
    allowance = result.allowance_sensitivity
    assert allowance.fresh_video_usd == Decimal("2.531803")
    assert allowance.fresh_carousel_usd == Decimal("0.01116")
    assert allowance.max_videos_at_break_even == 16
    assert allowance.max_videos_at_target_margin == 4
    assert allowance.max_carousels_at_target_margin == 0
    assert "Not an entitlement" in allowance.notice


def test_multiple_influencers_share_one_transaction_fixed_fee():
    single = calculate_scenario(scenario())
    many = calculate_scenario(scenario(additional_influencers=2))
    assert many.gross_revenue_usd == Decimal("98")
    assert many.estimated_monthly_cost_usd == single.estimated_monthly_cost_usd * 2 - Decimal("0.5")
    assert next(
        line for line in many.lines if line.code == "payment_fixed"
    ).estimated_usd == Decimal("0.5")


def test_explicit_fee_base_handles_taxes_without_changing_revenue():
    result = calculate_scenario(scenario(payment_fee_base_usd="60"))
    assert result.gross_revenue_usd == Decimal("49")
    assert next(
        line for line in result.lines if line.code == "payment_percentage"
    ).estimated_usd == Decimal("3")
    assert not any("Payment fee uses" in warning for warning in result.warnings)


def test_old_or_future_references_require_review_even_if_math_complete():
    for value in ("2026-08-01", "2026-10-02"):
        payload = scenario().model_dump(mode="json")
        payload["rates"]["presenter_usd_per_minute"]["checked_on"] = value
        result = calculate_scenario(EconomicsScenario.model_validate(payload))
        assert result.assessment == "REVIEW_REQUIRED"
        assert result.estimated_monthly_cost_usd is not None
    fresh = date(2026, 10, 1) + timedelta(days=30)
    assert calculate_scenario(scenario(as_of=fresh.isoformat())).assessment == "BELOW_TARGET"


def test_missing_active_rate_never_returns_partial_total_as_complete():
    payload = scenario().model_dump(mode="json")
    payload["rates"]["support_usd_per_influencer_month"] = {"provenance": "UNKNOWN"}
    result = calculate_scenario(EconomicsScenario.model_validate(payload))
    assert result.missing_rates == ["support"]
    assert result.known_cost_subtotal_usd == Decimal("31.429632")
    assert result.estimated_monthly_cost_usd is None
    assert result.headroom_to_target_usd is None
    assert result.allowance_sensitivity.max_videos_at_target_margin is None


def test_zero_cost_rate_is_explicit_and_decimal_precision_is_context_independent():
    request = scenario()
    with localcontext() as ctx:
        ctx.prec = 5
        result = calculate_scenario(request)
    assert result.estimated_monthly_cost_usd == Decimal("32.429632")
    assert (
        next(line for line in result.lines if line.code == "provider_fixed").rate.provenance
        == "CONFIGURED"
    )
    assert result.model_dump(mode="json")["estimated_monthly_cost_usd"] == "32.429632"


@pytest.mark.parametrize(
    "value",
    [
        0.08,
        True,
        False,
        "NaN",
        "Infinity",
        "-1",
        "1e-3",
        " 0.1",
        "+1",
        "01",
        "1000001",
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_reject_invalid_decimal_inputs(value):
    with pytest.raises(ValidationError):
        Rate.model_validate({**configured("0.1"), "amount": value})


@pytest.mark.parametrize(
    "field, value",
    [
        ("video_seconds", 31),
        ("narration_characters", 301),
        ("videos", 11),
        ("carousels", 11),
        ("videos", True),
        ("reused_voice_runs", 11),
        ("reused_keyframes", 11),
        ("reused_cutaway_clips", 11),
        ("cutaway_seconds", 10),
    ],
)
def test_workload_and_reuse_bounds(field, value):
    payload = scenario().model_dump(mode="json")
    payload["workload"][field] = value
    with pytest.raises(ValidationError):
        EconomicsScenario.model_validate(payload)


@pytest.mark.parametrize(
    "field, value",
    [
        ("target_margin", "1"),
        ("target_margin", "-0.1"),
        ("image_reservation_usd_per_attempt", "4.19"),
        ("monthly_price_usd", "0"),
        ("additional_influencers", True),
        ("schema_version", True),
        ("as_of", "2026-02-30"),
    ],
)
def test_scenario_bounds(field, value):
    with pytest.raises(ValidationError):
        scenario(**{field: value})


@pytest.mark.parametrize("value", ["0.9", "3.01", True, 1.2])
def test_retry_factor_bounds(value):
    payload = scenario().model_dump(mode="json")
    payload["retries"]["presenter"] = value
    with pytest.raises(ValidationError):
        EconomicsScenario.model_validate(payload)


def test_sources_unknown_rates_and_extra_fields_are_not_silently_accepted():
    for payload in (
        {"amount": "0", "provenance": "UNKNOWN"},
        {"amount": "0.1", "provenance": "CONFIGURED"},
        {
            "amount": "0.1",
            "provenance": "PUBLISHED_REFERENCE",
            "source_reference": "http://example.com",
        },
        {**configured("0.1"), "secret": "not allowed"},
        {**configured("0.1"), "checked_on": "2026-02-30"},
    ):
        with pytest.raises(ValidationError):
            Rate.model_validate(payload)
    payload = scenario().model_dump(mode="json")
    payload["rates"]["payment_fraction"] = configured("1")
    with pytest.raises(ValidationError):
        EconomicsScenario.model_validate_json(json.dumps(payload))
