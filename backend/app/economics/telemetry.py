"""Known costs are subtotals until every recorded paid attempt is accounted for."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.models.schemas import StrictModel

# Telemetry retains aggregate/provider precision; the six-decimal execution-rate
# contract is not suitable for summing arbitrary recorded numeric amounts.
ObservedMoney = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,29})(\.[0-9]{1,30})?$")]


def money_text(value: Decimal) -> str:
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid recorded monetary amount")
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


class ProviderObservation(StrictModel):
    provider: str
    events: int = Field(ge=0)
    unknown_events: int = Field(ge=0)
    known_actual_usd: ObservedMoney


class CostObservation(StrictModel):
    schema_version: Literal[1] = 1
    tenant_id: UUID
    period_start: datetime
    observed_at: datetime
    known_actual_usd: ObservedMoney
    total_actual_usd: ObservedMoney | None
    unknown_cost_events: int = Field(ge=0)
    unaccounted_paid_attempts: int = Field(ge=0)
    media_reserved_usd: ObservedMoney
    text_reserved_usd: ObservedMoney
    combined_reserved_usd: ObservedMoney
    providers: list[ProviderObservation]
    notice: str

    @model_validator(mode="after")
    def complete(self):
        if (self.total_actual_usd is None) != bool(
            self.unknown_cost_events or self.unaccounted_paid_attempts
        ):
            raise ValueError("Incomplete paid accounting cannot present a total")
        return self
