"""Offline synthetic-fixture tests for simulated execution assumptions."""

from __future__ import annotations

from datetime import datetime

import pytest

from ipl_sentiment_trading.config import TradingParams
from ipl_sentiment_trading.domain.models import (
    Fill,
    MarketQuote,
    SentimentBucket,
    SentimentSnapshot,
    Signal,
)
from ipl_sentiment_trading.execution import (
    ExecutionAssumptions,
    analysis_payload,
    summarize_execution,
)
from ipl_sentiment_trading.ledger.book import PaperBook
from ipl_sentiment_trading.pipeline.analyze import analyze_match
from ipl_sentiment_trading.policy.decide import propose_execution

TEAM_A = "Synthetic Team A"
TEAM_B = "Synthetic Team B"
DECISION_TIME = datetime(2024, 5, 26, 20, 10, 0)
PARAMS = TradingParams()


def synthetic_quote(*, as_of=DECISION_TIME, carry_forward=False) -> MarketQuote:
    # Explicit synthetic fixture: raw implied probabilities sum to 1.0556,
    # so the observed bookmaker overround is already embedded in decimal odds.
    decimal_a = 1.8
    decimal_b = 2.0
    raw_a = 1 / decimal_a
    raw_b = 1 / decimal_b
    total = raw_a + raw_b
    return MarketQuote(
        as_of=as_of,
        decimal={TEAM_A: decimal_a, TEAM_B: decimal_b},
        p_raw={TEAM_A: raw_a, TEAM_B: raw_b},
        p_fair={TEAM_A: raw_a / total, TEAM_B: raw_b / total},
        overround=total - 1,
        is_carry_forward=carry_forward,
    )


def synthetic_signal(p_view_a: float = 0.68) -> Signal:
    p_market_a = 0.5263157895
    return Signal(
        p_market_a=p_market_a,
        p_sent_a=p_view_a,
        p_view_a=p_view_a,
        edge_a=p_view_a - p_market_a,
        alpha=0.8,
        side=TEAM_A,
        reason="ok",
    )


def synthetic_sentiment() -> SentimentSnapshot:
    return SentimentSnapshot(
        team_a=SentimentBucket(mean=0.5, volume=20, effective_volume=20),
        team_b=SentimentBucket(mean=-0.2, volume=20, effective_volume=20),
        source="vader",
    )


def propose(assumptions: ExecutionAssumptions, **kwargs):
    return propose_execution(
        interval_name="synthetic-interval",
        as_of=kwargs.pop("decision_time", DECISION_TIME),
        signal=kwargs.pop("signal", synthetic_signal()),
        quote=kwargs.pop("quote", synthetic_quote()),
        sentiment=synthetic_sentiment(),
        book=kwargs.pop("book", PaperBook(PARAMS)),
        params=PARAMS,
        execution=assumptions,
        **kwargs,
    )


def test_zero_cost_instant_fills_differ_from_conservative_execution():
    instant_fill, instant_outcome = propose(ExecutionAssumptions.instant())
    conservative_fill, conservative_outcome = propose(ExecutionAssumptions.conservative())

    assert instant_fill is not None and conservative_fill is not None
    assert instant_outcome.status == "filled"
    assert conservative_outcome.status == "partially_filled"

    assert instant_fill.decimal_odds == pytest.approx(1.8)
    assert conservative_fill.decimal_odds < instant_fill.decimal_odds
    assert conservative_outcome.executable_implied_probability > conservative_outcome.quoted_implied_probability
    assert conservative_fill.stake < instant_fill.stake
    assert conservative_fill.stake == pytest.approx(20.0)  # explicit 2% capacity assumption
    assert conservative_fill.requested_stake == pytest.approx(instant_fill.stake)
    assert conservative_fill.fill_ratio == pytest.approx(0.4)
    assert conservative_outcome.unfilled_stake == pytest.approx(
        conservative_fill.requested_stake - conservative_fill.stake
    )

    # Forecast probability is predictive output; executable price is economic input.
    assert instant_outcome.forecast_probability == pytest.approx(0.68)
    assert conservative_outcome.forecast_probability == pytest.approx(0.68)
    assert conservative_outcome.executable_implied_probability == pytest.approx(1 / 1.8 + 0.01)
    assert conservative_outcome.latency_seconds == pytest.approx(20.0)
    assert conservative_outcome.effective_quote_age_seconds == pytest.approx(20.0)


def test_vetoed_capacity_limited_trade_marks_full_request_unfilled():
    from ipl_sentiment_trading.jev.types import DecideResult, NoulA, Usage

    def veto_gate(state, questions):
        return DecideResult(
            model="fake",
            answers={"gate": NoulA(type="noul", noul=0.1)},
            usage=Usage(input_tokens=1),
        )

    fill, outcome = propose(ExecutionAssumptions.conservative(), gate=veto_gate)
    assert fill is None
    assert outcome.status == "no_fill"
    assert outcome.reason == "jev-gate-veto"
    assert outcome.requested_stake == pytest.approx(50.0)
    assert outcome.filled_stake == 0
    assert outcome.unfilled_stake == pytest.approx(50.0)


def test_conservative_execution_treats_stale_quote_as_suspended_or_unexecutable():
    stale_quote = synthetic_quote(as_of=datetime(2024, 5, 26, 20, 4, 0))
    fill, outcome = propose(
        ExecutionAssumptions.conservative(),
        quote=stale_quote,
    )
    assert fill is None
    assert outcome.status == "no_fill"
    assert outcome.reason == "stale-or-suspended-quote"
    assert outcome.executable_decimal_odds is None  # no counterfactual executable price
    assert outcome.filled_stake == 0


def test_conservative_execution_records_missing_quote_without_fabricating_a_price():
    fill, outcome = propose(ExecutionAssumptions.conservative(), quote=None)
    assert fill is None
    assert outcome.status == "no_fill"
    assert outcome.reason == "missing-market-quote"
    assert outcome.quoted_decimal_odds is None
    assert outcome.executable_decimal_odds is None


def test_cost_can_erase_a_small_forecast_edge():
    signal = synthetic_signal(p_view_a=0.56)
    instant_fill, _ = propose(ExecutionAssumptions.instant(), signal=signal)
    conservative_fill, conservative_outcome = propose(
        ExecutionAssumptions.conservative(), signal=signal
    )

    assert instant_fill is not None
    assert conservative_fill is None
    assert conservative_outcome.status == "no_fill"
    assert conservative_outcome.reason == "negative-ev-after-execution-costs"
    assert conservative_outcome.edge_after_cost < 0


def test_carry_forward_quotes_can_be_rejected_as_not_demonstrably_live():
    assumptions = ExecutionAssumptions.conservative().model_copy(
        update={"reject_carry_forward": True}
    )
    fill, outcome = propose(
        assumptions,
        quote=synthetic_quote(carry_forward=True),
    )
    assert fill is None
    assert outcome.status == "no_fill"
    assert outcome.reason == "carried-forward-quote"


def test_pipeline_records_execution_diagnostics_and_summary():
    result = analyze_match(74, sentiment="vader", execution=ExecutionAssumptions.instant())
    assert result.formula_notes["execution"].startswith("instant simulated execution")
    assert all("execution" in iv.live_features for iv in result.intervals)
    summary = summarize_execution(result)
    assert summary["profiles"] == ["instant"]
    assert summary["intervals_with_execution_features"] == len(result.intervals)
    assert summary["status_counts"].get("filled", 0) == result.n_fills
    assert summary["separation_note"].startswith("These are simulated trading economics")
    payload = analysis_payload(result)
    assert "quoted_decimal_odds" in payload["fills"][0]
    assert "execution_status" in payload["fills"][0]


def test_explicit_zero_cost_baseline_remains_reproducible():
    result = analyze_match(74, sentiment="vader", execution=ExecutionAssumptions.instant())
    assert result.n_fills == 2
    assert result.ending_equity == pytest.approx(991.22009, abs=0.001)
    assert result.realized_pnl == pytest.approx(-8.77991, abs=0.001)
    assert result.formula_notes["execution"].startswith("instant simulated execution")


def test_percent_equity_sizing_uses_latest_marked_equity():
    signal = Signal(
        side=TEAM_A,
        p_view_a=0.8,
        edge_a=0.3,
        reason="ok",
    )
    quote = MarketQuote(
        as_of=datetime(2024, 1, 1, 11, 59), decimal={TEAM_A: 2.0, TEAM_B: 2.0},
        p_raw={TEAM_A: 0.5, TEAM_B: 0.5}, overround=0.0,
        p_fair={TEAM_A: 0.5, TEAM_B: 0.5},
    )
    book = PaperBook(TradingParams(starting_bankroll=1000.0))
    book.cash = 900.0
    book.open = [
        Fill(
            interval_name="open", as_of=datetime(2024, 1, 1, 11, 0), team=TEAM_B,
            decimal_odds=2.0, stake=100.0, kelly_raw=0.1, reason="open",
        )
    ]
    book.equity_path.append(947.619)
    fill, _ = propose_execution(
        interval_name="i", as_of=datetime(2024, 1, 1, 12, 0), signal=signal,
        quote=quote, sentiment=SentimentSnapshot(source="none"), book=book,
        params=book.params, execution=ExecutionAssumptions.instant(),
    )
    assert fill is not None
    assert fill.requested_stake <= book.params.max_stake_frac * 947.619 + 0.001
