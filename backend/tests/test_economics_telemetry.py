from decimal import Decimal

import pytest

from app.economics.telemetry import ProviderObservation, money_text


@pytest.mark.parametrize(
    ("recorded", "canonical"),
    [("0.01230000000000000000", "0.0123"), ("1E-7", "0.0000001"), ("0E-20", "0")],
)
def test_exact_recorded_costs_are_not_rounded_to_execution_rate_precision(recorded, canonical):
    result = ProviderObservation(
        provider="synthetic",
        events=1,
        unknown_events=0,
        known_actual_usd=money_text(Decimal(recorded)),
    )
    assert result.known_actual_usd == canonical


@pytest.mark.parametrize("recorded", ["NaN", "Infinity", "-0.1"])
def test_invalid_recorded_amounts_cannot_be_presented_as_known(recorded):
    with pytest.raises(ValueError):
        money_text(Decimal(recorded))
