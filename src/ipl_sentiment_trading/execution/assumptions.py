"""Execution assumptions for the simulated paper market.

This module is intentionally offline-only: it never routes or places real-money
orders. It separates a forecast probability from the price at which a paper bet
is assumed to execute, then records stale/missing quote, capacity, partial-fill,
and no-fill outcomes explicitly.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ipl_sentiment_trading.domain.models import Fill, MarketQuote, TradeGate

ExecutionStatus = Literal[
    "filled",
    "partially_filled",
    "no_fill",
    "pending",
    "cancelled",
    "expired",
]


class ExecutionAssumptions(BaseModel):
    """Configurable frictions for a paper execution.

    `price_cost_bps` is measured in implied-probability basis points: 100 bps
    adds 0.01 to the break-even probability, lowering executable decimal odds.
    This is an explicit assumption, not inferred market microstructure data.
    """

    model_config = ConfigDict(frozen=True)

    profile: str = "instant"
    max_quote_age_seconds: float | None = Field(default=None, gt=0)
    decision_latency_seconds: float = Field(default=0.0, ge=0)
    price_cost_bps: float = Field(default=0.0, ge=0)
    min_executable_edge: float = Field(default=0.0, ge=0, le=1)
    liquidity_cap_fraction_of_starting_bankroll: float | None = Field(
        default=None, gt=0, le=1
    )
    reject_carry_forward: bool = False

    @classmethod
    def instant(cls) -> ExecutionAssumptions:
        """The legacy instant, unlimited-liquidity baseline with no added execution cost."""
        return cls(profile="instant")

    @classmethod
    def conservative(cls) -> ExecutionAssumptions:
        """A conservative offline assumption set for research replays.

        The liquidity cap is a capacity assumption in paper units (2% of the
        starting bankroll per interval), not observed market depth. Stale or
        missing quotes are treated as suspended/unexecutable rather than
        replaced with fabricated prices.
        """
        return cls(
            profile="conservative",
            max_quote_age_seconds=120.0,
            decision_latency_seconds=20.0,
            price_cost_bps=100.0,
            min_executable_edge=0.005,
            liquidity_cap_fraction_of_starting_bankroll=0.02,
        )

    def note(self) -> str:
        age = (
            "unlimited quote age"
            if self.max_quote_age_seconds is None
            else f"max effective quote age {self.max_quote_age_seconds:.0f}s"
        )
        capacity = (
            "no explicit liquidity cap"
            if self.liquidity_cap_fraction_of_starting_bankroll is None
            else (
                "liquidity cap "
                f"{self.liquidity_cap_fraction_of_starting_bankroll:.1%} "
                "of starting bankroll per interval"
            )
        )
        carry = "; carried-forward quotes rejected" if self.reject_carry_forward else ""
        return (
            f"{self.profile} simulated execution: decision latency "
            f"{self.decision_latency_seconds:.0f}s, {age}, price cost "
            f"{self.price_cost_bps:.0f}bp of implied probability, minimum "
            f"post-cost edge {self.min_executable_edge:.1%}, {capacity}{carry}. "
            "Missing or stale quotes are treated as suspended/unexecutable; no "
            "historical prices are fabricated and no real-money order is placed. "
            "Positive-latency proposals remain pending accounting entries until "
            "replay time reaches their execution timestamp; entries still pending "
            "at the end of replay expire unfilled. The quoted raw implied "
            "probability already embeds the observed overround, so no separate "
            "spread is invented."
        )


class ExecutableQuote(BaseModel):
    """A quoted price translated into an executable paper price, or rejected."""

    team: str
    decision_time: datetime
    execution_time: datetime
    quote_as_of: datetime | None = None
    quoted_decimal_odds: float | None = None
    executable_decimal_odds: float | None = None
    quoted_implied_probability: float | None = None
    executable_implied_probability: float | None = None
    quote_age_seconds: float | None = None
    latency_seconds: float = 0.0
    effective_quote_age_seconds: float | None = None
    market_overround: float | None = None
    price_cost_probability: float = 0.0
    executable: bool = False
    rejection_reasons: list[str] = Field(default_factory=list)


def evaluate_executable_quote(
    *,
    team: str,
    quote: MarketQuote | None,
    decision_time: datetime,
    assumptions: ExecutionAssumptions,
) -> ExecutableQuote:
    """Translate a point-in-time quote into conservative executable terms.

    Latency is added to the observed quote age. If that effective age exceeds
    the configured freshness window, the market is treated as suspended or
    unexecutable. No replacement price is synthesized.
    """
    latency = assumptions.decision_latency_seconds
    execution_time = decision_time + timedelta(seconds=latency)
    rejection: list[str] = []
    quoted_decimal = None
    quoted_implied = None
    executable_decimal = None
    executable_implied = None
    quote_age = None
    effective_age = None
    overround = None
    cost_probability = assumptions.price_cost_bps / 10_000.0

    if quote is None:
        rejection.append("missing-market-quote")
    else:
        overround = quote.overround
        quoted_decimal = quote.decimal.get(team)
        if quoted_decimal is None or quoted_decimal <= 1.0:
            rejection.append("missing-or-invalid-team-price")
        raw_age = (decision_time - quote.as_of).total_seconds()
        if raw_age < 0:
            rejection.append("future-quote")
        quote_age = max(0.0, raw_age)
        effective_age = quote_age + latency
        if quote.is_carry_forward and assumptions.reject_carry_forward:
            rejection.append("carried-forward-quote")
        if (
            assumptions.max_quote_age_seconds is not None
            and effective_age > assumptions.max_quote_age_seconds
        ):
            rejection.append("stale-or-suspended-quote")

        if quoted_decimal is not None and quoted_decimal > 1.0:
            quoted_implied = 1.0 / quoted_decimal
            uncapped_implied = quoted_implied + cost_probability
            executable_implied = min(0.999999, uncapped_implied)
            executable_decimal = 1.0 / executable_implied
            if uncapped_implied >= 1.0:
                rejection.append("price-cost-exceeds-quoted-value")

    is_executable = not rejection
    return ExecutableQuote(
        team=team,
        decision_time=decision_time,
        execution_time=execution_time,
        quote_as_of=quote.as_of if quote else None,
        quoted_decimal_odds=quoted_decimal,
        executable_decimal_odds=executable_decimal if is_executable else None,
        quoted_implied_probability=quoted_implied,
        executable_implied_probability=executable_implied if is_executable else None,
        quote_age_seconds=quote_age,
        latency_seconds=latency,
        effective_quote_age_seconds=effective_age,
        market_overround=overround,
        price_cost_probability=cost_probability,
        executable=is_executable,
        rejection_reasons=rejection,
    )


def market_available_at(
    *,
    quote: MarketQuote | None,
    as_of: datetime,
    assumptions: ExecutionAssumptions,
) -> bool:
    """Whether the supplied quote is admissible market evidence at a replay time.

    Pending-order activation uses the quote's age at the activation boundary,
    not merely its age when the order was proposed. When the quote is stale the
    simulator treats the market as suspended rather than assuming the order
    certainly executed inside an unobserved interval.
    """
    if quote is None:
        return False
    age = (as_of - quote.as_of).total_seconds()
    if age < 0:
        return False
    if quote.is_carry_forward and assumptions.reject_carry_forward:
        return False
    return (
        assumptions.max_quote_age_seconds is None
        or age <= assumptions.max_quote_age_seconds
    )


class ExecutionFill(Fill):
    """A paper fill annotated with the execution assumptions that produced it."""

    order_id: str = ""
    decision_time: datetime | None = None
    forecast_probability: float = 0.0
    execution_status: ExecutionStatus = "filled"
    requested_stake: float = 0.0
    unfilled_stake: float = 0.0
    fill_ratio: float = 1.0
    quoted_decimal_odds: float = 0.0
    quote_age_seconds: float | None = None
    latency_seconds: float = 0.0
    executable_implied_probability: float = 0.0
    edge_after_cost: float | None = None
    capacity_limit: float | None = None
    assumptions_profile: str = "instant"


class ExecutionOutcome(BaseModel):
    """Structured outcome for a proposed paper execution.

    The forecast probability is the predictive model output. The executable
    implied probability is the break-even price after explicit execution cost
    assumptions. They are deliberately stored side by side rather than merged.
    """

    interval_name: str
    decision_time: datetime
    execution_time: datetime
    team: str
    order_id: str = ""
    status: ExecutionStatus
    reason: str
    assumptions_profile: str
    forecast_probability: float
    quoted_decimal_odds: float | None = None
    executable_decimal_odds: float | None = None
    quoted_implied_probability: float | None = None
    executable_implied_probability: float | None = None
    edge_after_cost: float | None = None
    quote_age_seconds: float | None = None
    effective_quote_age_seconds: float | None = None
    latency_seconds: float = 0.0
    market_overround: float | None = None
    price_cost_bps: float = 0.0
    requested_stake: float = 0.0
    filled_stake: float = 0.0
    unfilled_stake: float = 0.0
    fill_ratio: float = 0.0
    capacity_limit: float | None = None
    activation_interval_name: str | None = None
    activation_replay_time: datetime | None = None
    gate: TradeGate | None = None
    rejection_reasons: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    def to_feature(self) -> dict:
        return self.model_dump(mode="json")


def not_proposed_feature(reason: str, assumptions: ExecutionAssumptions) -> dict:
    """Compact feature for intervals where no trade was even proposed."""
    return {
        "status": "not_proposed",
        "reason": reason,
        "assumptions_profile": assumptions.profile,
        "notes": [
            "No executable order was proposed because the predictive signal or sizing gate did not produce a candidate."
        ],
    }
