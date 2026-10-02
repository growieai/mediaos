"""Pure Decimal projections. No provider I/O, persistence, or billing mutation."""

from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, localcontext
from typing import Literal

from .schemas import (
    AllowanceSensitivity,
    CostLine,
    EconomicsResult,
    EconomicsScenario,
    PricingRecommendation,
    Rate,
    Rates,
)

ZERO = Decimal(0)
MILLION = Decimal(1000000)
PRECISION = Decimal("0.000001")
CENT = Decimal("0.01")
CHECKED_ON = "2026-10-01"
GOOGLE_PRICE = "https://ai.google.dev/gemini-api/docs/pricing"
HEYGEN_PRICE = "https://help.heygen.com/en/articles/10060327-heygen-api-pricing-explained"
ELEVEN_PRICE = "https://elevenlabs.io/pricing/api"
PADDLE_PRICE = "https://www.paddle.com/pricing"


def reference(amount: str, source: str) -> Rate:
    return Rate(
        amount=Decimal(amount),
        provenance="PUBLISHED_REFERENCE",
        source_reference=source,
        checked_on=CHECKED_ON,
    )


def default_scenario() -> EconomicsScenario:
    """Dated public references, not account quotes or generation authorization."""
    return EconomicsScenario(
        rates=Rates(
            voice_usd_per_1000_characters=reference("0.08", ELEVEN_PRICE),
            presenter_usd_per_minute=reference("2.31", HEYGEN_PRICE),
            image_input_usd_per_million_tokens=reference("0.50", GOOGLE_PRICE),
            image_text_output_usd_per_million_tokens=reference("3", GOOGLE_PRICE),
            image_output_usd_per_million_tokens=reference("60", GOOGLE_PRICE),
            text_input_usd_per_million_tokens=reference("0.30", GOOGLE_PRICE),
            text_output_usd_per_million_tokens=reference("2.50", GOOGLE_PRICE),
            payment_fraction=reference("0.05", PADDLE_PRICE),
            payment_usd_per_transaction=reference("0.50", PADDLE_PRICE),
        )
    )


def rounded(value: Decimal) -> Decimal:
    return value.quantize(PRECISION, rounding=ROUND_HALF_UP)


def calculate_scenario(scenario: EconomicsScenario) -> EconomicsResult:
    """Expected billed work including explicit extra-attempt factors, never actual cost."""
    # Pydantic models are mutable. Recheck any constructed/edited scenario rather
    # than let a non-finite rate become a supposedly usable price recommendation.
    scenario = EconomicsScenario.model_validate(scenario.model_dump())
    with localcontext() as context:
        context.prec = 40
        return _calculate(scenario)


def _calculate(s: EconomicsScenario) -> EconomicsResult:
    w, r, rates = s.workload, s.retries, s.rates
    count = Decimal(s.additional_influencers)
    shots = {"PRESENTER_ONLY": 0, "ONE_CUTAWAY": 1, "TWO_CUTAWAYS": 2}[s.quality_preset]
    cutaway_videos = w.videos if w.cutaway_videos is None else w.cutaway_videos
    clip_count = cutaway_videos * shots
    image_count = clip_count + w.carousels * w.carousel_images_each
    image_attempts = Decimal(image_count - w.reused_keyframes) * r.image * count
    clip_seconds = (
        Decimal(clip_count - w.reused_cutaway_clips) * w.cutaway_seconds * r.cutaway * count
    )
    text_attempts = Decimal(w.videos + w.carousels - w.reused_text_items) * r.text * count
    revenue = s.monthly_price_usd * count
    fee_base = s.payment_fee_base_usd if s.payment_fee_base_usd is not None else revenue
    specs = [
        (
            "voice",
            Decimal(w.videos - w.reused_voice_runs)
            * w.narration_characters
            * r.voice
            * count
            / 1000,
            "1000 characters",
            rates.voice_usd_per_1000_characters,
        ),
        (
            "presenter",
            Decimal(w.videos - w.reused_presenter_runs)
            * w.video_seconds
            * r.presenter
            * count
            / 60,
            "minutes",
            rates.presenter_usd_per_minute,
        ),
        (
            "image_input",
            image_attempts * w.image_input_tokens / MILLION,
            "million input tokens",
            rates.image_input_usd_per_million_tokens,
        ),
        (
            "image_text_output",
            image_attempts * w.image_text_output_tokens / MILLION,
            "million text/thought tokens",
            rates.image_text_output_usd_per_million_tokens,
        ),
        (
            "image_output",
            image_attempts * w.image_output_tokens / MILLION,
            "million image tokens",
            rates.image_output_usd_per_million_tokens,
        ),
        ("cutaway", clip_seconds, "seconds", rates.cutaway_usd_per_second),
        (
            "text_input",
            text_attempts * w.text_input_tokens_per_item / MILLION,
            "million input tokens",
            rates.text_input_usd_per_million_tokens,
        ),
        (
            "text_output",
            text_attempts * w.text_output_tokens_per_item / MILLION,
            "million output/thought tokens",
            rates.text_output_usd_per_million_tokens,
        ),
        ("payment_percentage", fee_base, "USD fee base", rates.payment_fraction),
        (
            "payment_fixed",
            Decimal(s.payment_transactions),
            "transactions",
            rates.payment_usd_per_transaction,
        ),
        ("storage", w.storage_gb_month * count, "GB-month", rates.storage_usd_per_gb_month),
        ("egress", w.egress_gb * count, "GB", rates.egress_usd_per_gb),
        ("infra", count, "influencer-month", rates.infra_usd_per_influencer_month),
        ("support", count, "influencer-month", rates.support_usd_per_influencer_month),
        (
            "provider_fixed",
            count,
            "influencer-month",
            rates.provider_fixed_usd_per_influencer_month,
        ),
        ("refund_loss", revenue, "USD revenue", rates.refund_loss_fraction),
    ]
    lines = []
    unrounded: dict[str, Decimal | None] = {}
    missing = []
    review_required = False
    warnings = [
        "Scenario projections and supplied provenance are not provider invoices or verified account quotes.",
        "Expected token usage and retry factors are assumptions; reservations are retained separately.",
        "Contribution includes supplied allocated overhead, not a claim of net profit or paid output quality.",
        "The default 70% contribution target includes payment fees, modeled losses and allocated operations; it is stricter than a provider-only gross-margin target.",
        "Text tokens must include research, brief/script, QA and revisions across all calls and providers.",
        "Rates reference existing multilingual v2/v3 voice, Photo Avatar IV and Gemini 2.5 Flash text; using another model needs matching reviewed rates.",
        "Break-even allowances are sensitivity analysis, not changes to the billed 10-video/10-carousel plan.",
    ]
    if s.payment_fee_base_usd is None:
        warnings.append(
            "Payment fee uses tax-exclusive revenue; supply the actual fee base for tax/FX/merchant differences."
        )
    if any(
        (
            w.reused_voice_runs,
            w.reused_presenter_runs,
            w.reused_keyframes,
            w.reused_cutaway_clips,
            w.reused_text_items,
        )
    ):
        warnings.append(
            "Reuse is hypothetical unless exact owned bytes, input/config/provider revisions, rights and current approval permit it; no cross-run reuse was enabled by this calculator."
        )
    as_of = date.fromisoformat(s.as_of)
    for code, units, unit, rate in specs:
        cost = ZERO if units == 0 else None if rate.amount is None else units * rate.amount
        unrounded[code] = cost
        if cost is None:
            missing.append(code)
        if units and rate.amount is not None:
            if rate.provenance == "CONFIGURED":
                warnings.append(f"{code}: configured assumption, not an observed charge.")
            if (
                rate.checked_on is None
                or not 0 <= (as_of - date.fromisoformat(rate.checked_on)).days <= 30
            ):
                review_required = True
                warnings.append(
                    f"{code}: price review missing, future-dated or older than 30 days."
                )
        lines.append(
            CostLine(
                code=code,
                units=units,
                unit=unit,
                rate=rate,
                estimated_usd=None if cost is None else rounded(cost),
            )
        )
    subtotal = sum((cost for cost in unrounded.values() if cost is not None), ZERO)
    total = None if missing else subtotal
    target = revenue * (1 - s.target_margin)
    contribution = None if total is None else revenue - total
    margin = None if contribution is None else contribution / revenue
    image_unit = _sum_rates(
        [
            (Decimal(w.image_input_tokens) / MILLION, rates.image_input_usd_per_million_tokens),
            (
                Decimal(w.image_text_output_tokens) / MILLION,
                rates.image_text_output_usd_per_million_tokens,
            ),
            (Decimal(w.image_output_tokens) / MILLION, rates.image_output_usd_per_million_tokens),
        ]
    )
    text_unit = _sum_rates(
        [
            (
                Decimal(w.text_input_tokens_per_item) / MILLION,
                rates.text_input_usd_per_million_tokens,
            ),
            (
                Decimal(w.text_output_tokens_per_item) / MILLION,
                rates.text_output_usd_per_million_tokens,
            ),
        ]
    )
    fresh_video = _sum_optional(
        [
            _sum_rates(
                [
                    (
                        Decimal(w.narration_characters) * r.voice / 1000,
                        rates.voice_usd_per_1000_characters,
                    )
                ]
            ),
            _sum_rates(
                [(Decimal(w.video_seconds) * r.presenter / 60, rates.presenter_usd_per_minute)]
            ),
            ZERO if shots == 0 else None if image_unit is None else image_unit * shots * r.image,
            _sum_rates(
                [(Decimal(shots * w.cutaway_seconds) * r.cutaway, rates.cutaway_usd_per_second)]
            ),
            None if text_unit is None else text_unit * r.text,
        ]
    )
    fresh_carousel = _sum_optional(
        [
            ZERO
            if w.carousel_images_each == 0
            else None
            if image_unit is None
            else image_unit * w.carousel_images_each * r.image,
            None if text_unit is None else text_unit * r.text,
        ]
    )
    fixed = _sum_optional(
        [
            unrounded[key]
            for key in (
                "payment_percentage",
                "payment_fixed",
                "storage",
                "egress",
                "infra",
                "support",
                "provider_fixed",
                "refund_loss",
            )
        ]
    )
    sensitivity = _sensitivity(s, fresh_video, fresh_carousel, fixed)
    assessment: Literal["INCOMPLETE_RATES", "REVIEW_REQUIRED", "BELOW_TARGET", "MEETS_TARGET"] = (
        "INCOMPLETE_RATES"
        if missing
        else "REVIEW_REQUIRED"
        if review_required
        else "MEETS_TARGET"
        if margin is not None and margin >= s.target_margin
        else "BELOW_TARGET"
    )
    return EconomicsResult(
        quality_preset=s.quality_preset,
        gross_revenue_usd=rounded(revenue),
        known_cost_subtotal_usd=rounded(subtotal),
        estimated_monthly_cost_usd=None if total is None else rounded(total),
        estimated_contribution_usd=None if contribution is None else rounded(contribution),
        estimated_contribution_margin=None if margin is None else rounded(margin),
        target_cost_ceiling_usd=rounded(target),
        headroom_to_target_usd=None if total is None else rounded(target - total),
        assessment=assessment,
        missing_rates=missing,
        image_reservation_usd=rounded(image_attempts * s.image_reservation_usd_per_attempt),
        observed=s.observed,
        lines=lines,
        allowance_sensitivity=sensitivity,
        pricing_recommendation=_pricing(s, unrounded, missing, review_required),
        warnings=warnings,
    )


def _pricing(
    s: EconomicsScenario,
    costs: dict[str, Decimal | None],
    missing: list[str],
    review_required: bool,
) -> PricingRecommendation:
    revenue = s.monthly_price_usd * s.additional_influencers
    fee_base_ratio = (
        Decimal(1) if s.payment_fee_base_usd is None else s.payment_fee_base_usd / revenue
    )
    notice = (
        "Modeled price per additional influencer for the exact workload, retry and cost "
        "assumptions. Payment fees retain the supplied fee-base/revenue ratio and "
        "transaction count. This is not a billable price, invoice, verified profit "
        "or entitlement change. Reservations and observed charges are excluded."
    )

    def unavailable(
        status: Literal["INCOMPLETE_RATES", "REVIEW_REQUIRED", "INFEASIBLE_TARGET"],
    ) -> PricingRecommendation:
        return PricingRecommendation(
            status=status,
            target_contribution_margin=s.target_margin,
            payment_fee_base_ratio=fee_base_ratio,
            minimum_monthly_price_usd=None,
            minimum_total_monthly_revenue_usd=None,
            estimated_cost_at_recommended_price_usd=None,
            increase_over_current_usd=None,
            increase_over_current_fraction=None,
            markup_over_modeled_cost=None,
            notice=notice,
        )

    if missing:
        return unavailable("INCOMPLETE_RATES")
    if review_required:
        return unavailable("REVIEW_REQUIRED")
    payment = ZERO if fee_base_ratio == 0 else s.rates.payment_fraction.amount
    loss = s.rates.refund_loss_fraction.amount
    if payment is None or loss is None:
        return unavailable("INCOMPLETE_RATES")
    variable_fraction = payment * fee_base_ratio + loss
    denominator = Decimal(1) - s.target_margin - variable_fraction
    fixed = sum(
        (
            cost
            for code, cost in costs.items()
            if code not in {"payment_percentage", "refund_loss"} and cost is not None
        ),
        ZERO,
    )
    if denominator < 0 or denominator == 0 and fixed > 0:
        return unavailable("INFEASIBLE_TARGET")
    minimum = (
        CENT if fixed == 0 else max(CENT, fixed / (s.additional_influencers * denominator))
    ).quantize(CENT, rounding=ROUND_CEILING)
    minimum_revenue = minimum * s.additional_influencers
    minimum_cost = fixed + minimum_revenue * variable_fraction
    # Check the inequality with unrounded amounts. A display rounding must never
    # make a below-target cent look like an acceptable minimum retail price.
    if minimum_revenue * (Decimal(1) - s.target_margin) < minimum_cost:
        minimum += CENT
        minimum_revenue = minimum * s.additional_influencers
        minimum_cost = fixed + minimum_revenue * variable_fraction
    increase = max(ZERO, minimum - s.monthly_price_usd)
    return PricingRecommendation(
        status="MODELED",
        target_contribution_margin=s.target_margin,
        payment_fee_base_ratio=fee_base_ratio,
        minimum_monthly_price_usd=minimum,
        minimum_total_monthly_revenue_usd=minimum_revenue,
        estimated_cost_at_recommended_price_usd=rounded(minimum_cost),
        increase_over_current_usd=increase,
        increase_over_current_fraction=rounded(increase / s.monthly_price_usd),
        markup_over_modeled_cost=None
        if minimum_cost == 0
        else rounded((minimum_revenue - minimum_cost) / minimum_cost),
        notice=notice,
    )


def _sum_rates(values: list[tuple[Decimal, Rate]]) -> Decimal | None:
    return _sum_optional(
        [
            ZERO if units == 0 else None if rate.amount is None else units * rate.amount
            for units, rate in values
        ]
    )


def _sum_optional(values: list[Decimal | None]) -> Decimal | None:
    return (
        None
        if any(value is None for value in values)
        else sum((value for value in values if value is not None), ZERO)
    )


def _sensitivity(
    s: EconomicsScenario, video: Decimal | None, carousel: Decimal | None, fixed: Decimal | None
) -> AllowanceSensitivity:
    def maximum(
        unit: Decimal | None, other: Decimal | None, other_count: int, target: Decimal
    ) -> int | None:
        if unit is None or unit <= 0 or other is None or fixed is None:
            return None
        per_influencer_fixed = fixed / s.additional_influencers
        remaining = s.monthly_price_usd * (1 - target) - per_influencer_fixed - other * other_count
        return max(0, int((remaining / unit).to_integral_value(rounding=ROUND_FLOOR)))

    return AllowanceSensitivity(
        fresh_video_usd=None if video is None else rounded(video),
        fresh_carousel_usd=None if carousel is None else rounded(carousel),
        max_videos_at_break_even=maximum(video, carousel, s.workload.carousels, ZERO),
        max_videos_at_target_margin=maximum(video, carousel, s.workload.carousels, s.target_margin),
        max_carousels_at_break_even=maximum(carousel, video, s.workload.videos, ZERO),
        max_carousels_at_target_margin=maximum(carousel, video, s.workload.videos, s.target_margin),
        notice="Per influencer, holding the other requested allowance and allocated monthly overhead fixed, with fresh uncached work and selected retry factors. Not an entitlement or unlimited-use guarantee; storage/support costs may rise with volume.",
    )
