"""Offline synthetic-fixture tests for simulated execution assumptions."""

from __future__ import annotations

from datetime import datetime, timedelta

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
    ExecutionStateMachine,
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

    conservative_book = PaperBook(PARAMS)
    conservative_machine = ExecutionStateMachine(conservative_book)
    pending_fill, pending_outcome = propose(
        ExecutionAssumptions.conservative(),
        book=conservative_book,
        order_machine=conservative_machine,
    )

    assert instant_fill is not None
    assert instant_outcome.status == "filled"
    assert pending_fill is None
    assert pending_outcome.status == "pending"
    assert pending_outcome.reason == "awaiting-execution-time"
    assert conservative_book.cash == pytest.approx(PARAMS.starting_bankroll)
    assert conservative_book.exposure == 0
    assert conservative_book.fills == []

    transitions = conservative_machine.activate_due(
        replay_time=pending_outcome.execution_time,
        interval_name="activation-interval",
    )
    assert len(transitions) == 1
    conservative_fill = transitions[0].fill
    conservative_outcome = transitions[0].outcome
    assert conservative_fill is not None
    assert conservative_outcome.status == "partially_filled"
    assert conservative_outcome.activation_interval_name == "activation-interval"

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


def submit_pending_order(
    book: PaperBook,
    machine: ExecutionStateMachine,
    *,
    decision_time: datetime = DECISION_TIME,
):
    return propose(
        ExecutionAssumptions.conservative(),
        decision_time=decision_time,
        quote=synthetic_quote(as_of=decision_time),
        book=book,
        order_machine=machine,
    )


def test_pending_order_activates_only_when_replay_reaches_execution_time():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    fill, outcome = submit_pending_order(book, machine)

    assert fill is None
    assert outcome.status == "pending"
    assert machine.pending_count == 1
    before_execution = book.mark(synthetic_quote())
    assert before_execution.cash == pytest.approx(PARAMS.starting_bankroll)
    assert before_execution.exposure == 0
    assert before_execution.equity == pytest.approx(PARAMS.starting_bankroll)

    early = machine.activate_due(
        replay_time=outcome.execution_time - timedelta(seconds=1),
        interval_name="too-early",
    )
    assert early == []
    assert book.cash == pytest.approx(PARAMS.starting_bankroll)
    assert book.exposure == 0
    assert book.fills == []

    transitions = machine.activate_due(
        replay_time=outcome.execution_time,
        interval_name="on-time",
    )
    assert len(transitions) == 1
    assert transitions[0].fill is not None
    assert transitions[0].outcome.status == "partially_filled"
    assert book.cash == pytest.approx(PARAMS.starting_bankroll - transitions[0].fill.stake)
    assert book.exposure == pytest.approx(transitions[0].fill.stake)


def test_activation_rejects_price_that_no_longer_supports_exact_order():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    _, outcome = submit_pending_order(book, machine)
    fill = machine.pending_orders[0].fill

    adverse_quote = synthetic_quote().model_copy(
        update={"decimal": {TEAM_A: fill.decimal_odds - 0.01, TEAM_B: 2.0}}
    )
    adverse = machine.activate_due(
        replay_time=outcome.execution_time,
        interval_name="adverse-price",
        activation_quote=adverse_quote,
    )[0]
    assert adverse.fill is None
    assert adverse.outcome.status == "cancelled"
    assert adverse.outcome.reason == "activation-price-no-longer-supports-order"
    assert book.fills == []

    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    _, outcome = submit_pending_order(book, machine)
    fill = machine.pending_orders[0].fill
    supportive_quote = synthetic_quote().model_copy(
        update={"decimal": {TEAM_A: fill.quoted_decimal_odds + 0.01, TEAM_B: 2.0}}
    )
    supportive = machine.activate_due(
        replay_time=outcome.execution_time,
        interval_name="supportive-price",
        activation_quote=supportive_quote,
    )[0]
    assert supportive.fill is not None
    assert supportive.outcome.status in {"filled", "partially_filled"}


def test_activation_rejects_slightly_shortened_raw_price_after_costs():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    _, outcome = submit_pending_order(book, machine)
    fill = machine.pending_orders[0].fill

    slightly_shortened = synthetic_quote().model_copy(
        update={"decimal": {TEAM_A: 1.77, TEAM_B: 2.0}}
    )
    assert slightly_shortened.decimal[TEAM_A] > fill.decimal_odds
    assert slightly_shortened.decimal[TEAM_A] < fill.quoted_decimal_odds

    transition = machine.activate_due(
        replay_time=outcome.execution_time,
        interval_name="slightly-shortened-price",
        activation_quote=slightly_shortened,
    )[0]

    assert transition.fill is None
    assert transition.outcome.status == "cancelled"
    assert transition.outcome.reason == "activation-price-no-longer-supports-order"


def test_pending_orders_do_not_pyramid_before_execution_and_resolve_conservatively():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    first_fill, first_outcome = submit_pending_order(book, machine)
    second_fill, second_outcome = submit_pending_order(
        book,
        machine,
        decision_time=DECISION_TIME + timedelta(seconds=1),
    )

    assert first_fill is None and second_fill is None
    assert first_outcome.status == second_outcome.status == "pending"
    assert machine.pending_count == 2
    assert book.cash == pytest.approx(PARAMS.starting_bankroll)
    assert book.exposure == 0

    transitions = machine.activate_due(
        replay_time=second_outcome.execution_time,
        interval_name="activation",
    )
    assert [transition.outcome.status for transition in transitions] == [
        "partially_filled",
        "cancelled",
    ]
    assert transitions[1].outcome.reason == "existing-open-position-at-execution"
    assert transitions[1].outcome.unfilled_stake == pytest.approx(
        transitions[1].outcome.requested_stake
    )
    assert len(book.fills) == 1
    assert book.exposure == pytest.approx(book.fills[0].stake)


def test_activation_revalidates_cash_and_exposure_capacity_conservatively():
    cash_book = PaperBook(PARAMS)
    cash_machine = ExecutionStateMachine(cash_book)
    _, cash_outcome = submit_pending_order(cash_book, cash_machine)
    cash_book.cash = 5.0
    cash_transition = cash_machine.activate_due(
        replay_time=cash_outcome.execution_time,
        interval_name="cash-check",
    )[0]
    assert cash_transition.fill is None
    assert cash_transition.outcome.status == "cancelled"
    assert cash_transition.outcome.reason == "insufficient-cash-at-execution"
    assert cash_book.fills == []

    exposure_book = PaperBook(PARAMS)
    exposure_machine = ExecutionStateMachine(exposure_book)
    _, exposure_outcome = submit_pending_order(exposure_book, exposure_machine)
    exposure_book.record_fill(
        Fill(
            interval_name="already-open",
            as_of=DECISION_TIME,
            team=TEAM_B,
            decimal_odds=2.0,
            stake=140.0,
            kelly_raw=0.1,
            reason="existing-position",
        )
    )
    exposure_transition = exposure_machine.activate_due(
        replay_time=exposure_outcome.execution_time,
        interval_name="exposure-check",
    )[0]
    assert exposure_transition.fill is None
    assert exposure_transition.outcome.status == "cancelled"
    assert exposure_transition.outcome.reason == "exposure-capacity-exhausted-at-execution"
    assert len(exposure_book.fills) == 1


def test_match_end_expires_pending_order_without_fabricating_a_fill():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    fill, outcome = submit_pending_order(book, machine)
    assert fill is None

    transitions = machine.expire_remaining(
        replay_time=outcome.execution_time - timedelta(seconds=1),
        interval_name="final-replay-boundary",
        reason="match-ended-before-execution",
    )
    assert len(transitions) == 1
    assert transitions[0].fill is None
    assert transitions[0].outcome.status == "expired"
    assert transitions[0].outcome.reason == "match-ended-before-execution"
    assert transitions[0].outcome.unfilled_stake == pytest.approx(
        transitions[0].outcome.requested_stake
    )
    assert machine.pending_count == 0
    assert book.cash == pytest.approx(PARAMS.starting_bankroll)
    assert book.exposure == 0
    assert book.fills == []


def test_suspended_market_at_activation_cancels_without_fabricating_a_fill():
    book = PaperBook(PARAMS)
    machine = ExecutionStateMachine(book)
    fill, outcome = submit_pending_order(book, machine)
    assert fill is None

    transitions = machine.activate_due(
        replay_time=outcome.execution_time,
        interval_name="suspended-boundary",
        market_available=False,
    )
    assert len(transitions) == 1
    assert transitions[0].fill is None
    assert transitions[0].outcome.status == "cancelled"
    assert transitions[0].outcome.reason == "market-suspended-at-activation"
    assert book.cash == pytest.approx(PARAMS.starting_bankroll)
    assert book.exposure == 0
    assert book.fills == []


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


def test_pipeline_positive_latency_delays_accounting_without_changing_predictions():
    instant = analyze_match(74, sentiment="vader", execution=ExecutionAssumptions.instant())
    latency_assumptions = ExecutionAssumptions(
        profile="latency-test",
        decision_latency_seconds=20.0,
    )
    delayed = analyze_match(74, sentiment="vader", execution=latency_assumptions)

    assert [iv.signal.model_dump() for iv in delayed.intervals] == [
        iv.signal.model_dump() for iv in instant.intervals
    ]

    first_idx = next(
        idx
        for idx, row in enumerate(instant.intervals)
        if row.live_features["execution"].get("status") == "filled"
    )
    decision_row = delayed.intervals[first_idx]
    decision_execution = decision_row.live_features["execution"]
    assert decision_execution["status"] == "pending"
    assert decision_execution["reason"] == "awaiting-execution-time"
    assert decision_row.fill is None
    assert decision_row.ledger.cash == pytest.approx(delayed.starting_bankroll)
    assert decision_row.ledger.exposure == 0
    assert decision_row.ledger.equity == pytest.approx(delayed.starting_bankroll)

    order_id = decision_execution["order_id"]
    activation_idx, activation_row, activation_event = next(
        (idx, row, event)
        for idx, row in enumerate(delayed.intervals)
        for event in row.live_features.get("execution_events", [])
        if event.get("order_id") == order_id
    )
    assert activation_idx > first_idx
    assert activation_event["status"] == "filled"
    assert activation_event["activation_interval_name"] == activation_row.name
    assert activation_row.fill is not None
    assert activation_row.fill.as_of.isoformat() == activation_event["execution_time"]
    assert activation_row.ledger.exposure == pytest.approx(activation_row.fill.stake)
    assert delayed.n_fills == instant.n_fills

    summary = summarize_execution(delayed)
    assert summary["status_counts"].get("filled", 0) == delayed.n_fills
    assert summary["lifecycle_event_counts"].get("filled", 0) == delayed.n_fills
    assert summary["filled_stake_total"] == pytest.approx(
        sum(fill.stake for fill in delayed.fills)
    )


def test_pipeline_expires_orders_whose_execution_time_is_after_match_replay():
    assumptions = ExecutionAssumptions(
        profile="expiry-test",
        decision_latency_seconds=20_000.0,
    )
    result = analyze_match(74, sentiment="vader", execution=assumptions)

    pending = [
        row.live_features["execution"]
        for row in result.intervals
        if row.live_features["execution"].get("status") == "pending"
    ]
    assert len(pending) >= 2
    assert result.n_fills == 0
    assert result.ending_equity == pytest.approx(result.starting_bankroll)
    assert all(row.fill is None for row in result.intervals)
    assert all(row.ledger.exposure == 0 for row in result.intervals)

    final_events = result.intervals[-1].live_features.get("execution_events", [])
    assert len(final_events) == len(pending)
    assert {event["status"] for event in final_events} == {"expired"}
    assert {event["reason"] for event in final_events} == {"replay-ended-before-execution"}
    assert all(event["filled_stake"] == 0 for event in final_events)

    summary = summarize_execution(result)
    assert summary["status_counts"].get("expired", 0) == len(pending)
    assert summary["filled_stake_total"] == 0


def test_pipeline_records_execution_diagnostics_and_summary():
    result = analyze_match(74, sentiment="vader", execution=ExecutionAssumptions.instant())
    assert result.formula_notes["execution"].startswith("instant simulated execution")
    assert all("execution" in iv.live_features for iv in result.intervals)
    summary = summarize_execution(result)
    assert summary["profiles"] == ["instant"]
    assert summary["intervals_with_execution_features"] == len(result.intervals)
    assert summary["status_counts"].get("filled", 0) == result.n_fills
    assert summary["filled_order_count"] == result.n_fills
    assert summary["non_fill_order_count"] == summary["status_counts"].get("no_fill", 0)
    assert summary["price_cost_bps_values"] == [0.0]
    assert summary["market_overround_mean"] is not None
    assert summary["market_overround_observations"] >= result.n_fills
    assert summary["effective_quote_age_observations"] >= result.n_fills
    assert summary["capacity_reduced_order_count"] == 0
    assert summary["separation_note"].startswith("These are simulated trading economics")
    payload = analysis_payload(result)
    assert "quoted_decimal_odds" in payload["fills"][0]
    assert "execution_status" in payload["fills"][0]


def test_order_level_rates_count_pre_sizing_no_fills_in_common_denominator():
    result = analyze_match(74, sentiment="vader", execution=ExecutionAssumptions.conservative())

    summary = summarize_execution(result)

    assert summary["proposals"] == 3
    assert summary["status_counts"] == {"no_fill": 3, "not_proposed": 35}
    assert summary["no_fill_reasons"] == {"stale-or-suspended-quote": 3}
    assert summary["requested_stake_total"] == 0
    assert summary["fill_rate_by_requested_stake"] is None
    assert "not a cross-profile order-participation metric" in summary[
        "fill_rate_by_requested_stake_scope"
    ]
    rates = summary["order_level_rates"]
    assert rates["denominator"] == "order_proposals"
    assert rates["denominator_count"] == 3
    assert rates["final_disposition_count"] == 3
    assert rates["status_partition_covers_denominator"] is True
    assert "rejected before stake sizing" in rates["denominator_definition"]
    assert rates["fill_participation"]["numerator_count"] == 0
    assert rates["fill_participation"]["rate"] == 0.0
    assert rates["no_fill"]["numerator_count"] == 3
    assert rates["no_fill"]["rate"] == 1.0
    assert rates["cancellation"]["numerator_count"] == 0
    assert rates["cancellation"]["rate"] == 0.0
    assert rates["expiration"]["numerator_count"] == 0
    assert rates["expiration"]["rate"] == 0.0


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


def test_activation_market_availability_rejects_quote_stale_at_replay_boundary():
    from ipl_sentiment_trading.execution import market_available_at

    quote = synthetic_quote(as_of=datetime(2024, 5, 26, 20, 0, 0))
    assumptions = ExecutionAssumptions.conservative()
    assert market_available_at(
        quote=quote,
        as_of=datetime(2024, 5, 26, 20, 1, 59),
        assumptions=assumptions,
    )
    assert not market_available_at(
        quote=quote,
        as_of=datetime(2024, 5, 26, 20, 2, 1),
        assumptions=assumptions,
    )
    assert not market_available_at(
        quote=None,
        as_of=datetime(2024, 5, 26, 20, 1, 0),
        assumptions=assumptions,
    )
