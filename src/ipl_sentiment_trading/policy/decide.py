"""Fill policy: thesis sizing rules, execution frictions, then the Jev guardrail."""

from __future__ import annotations

from ipl_sentiment_trading.config import TradingParams
from ipl_sentiment_trading.domain.models import (
    Fill,
    MarketQuote,
    SentimentSnapshot,
    Signal,
    TradeGate,
)
from ipl_sentiment_trading.execution import (
    ExecutionAssumptions,
    ExecutionFill,
    ExecutionOutcome,
    ExecutionStateMachine,
    ExecutionStatus,
    evaluate_executable_quote,
)
from ipl_sentiment_trading.jev.questions import trade_gate_question
from ipl_sentiment_trading.jev.types import DecideFn, NoulA
from ipl_sentiment_trading.ledger.book import PaperBook


def kelly_fraction(p_win: float, decimal_odds: float) -> float:
    if decimal_odds <= 1.0 or not 0.0 < p_win < 1.0:
        return 0.0
    b = decimal_odds - 1.0
    return max(0.0, (p_win * decimal_odds - 1.0) / b)


def gate_state(
    *,
    interval_name: str,
    team: str,
    signal: Signal,
    quote: MarketQuote,
    sentiment: SentimentSnapshot,
    stake: float,
    equity: float,
    executable_decimal: float | None = None,
) -> str:
    edge = signal.edge_a or 0.0
    p_win = signal.p_view_a if edge > 0 else (1.0 - (signal.p_view_a or 0.0))
    verdict = sentiment.interval_verdict
    regime = verdict.regime if verdict else "unknown"
    quality = verdict.signal_quality if verdict else 0.0
    eff_vol = sentiment.team_a.effective_volume + sentiment.team_b.effective_volume
    decimal = executable_decimal or quote.decimal.get(team)
    return (
        f"Paper-trading proposal for interval '{interval_name}'.\n"
        f"Proposed: back {team} at executable decimal {decimal} "
        f"(de-vigged market prob {quote.p_fair.get(team):.3f}, "
        f"sentiment-adjusted view prob {p_win:.3f}, edge {abs(edge):.1%}).\n"
        f"Effective crowd volume {eff_vol:.0f} (alpha={signal.alpha:.2f}); "
        f"regime={regime}, signal_quality={quality:.2f}.\n"
        f"Stake {stake:.2f} on equity {equity:.2f}."
    )


def propose_execution(
    *,
    interval_name: str,
    as_of,
    signal: Signal,
    quote: MarketQuote | None,
    sentiment: SentimentSnapshot,
    book: PaperBook,
    params: TradingParams,
    gate: DecideFn | None = None,
    execution: ExecutionAssumptions | None = None,
    order_machine: ExecutionStateMachine | None = None,
) -> tuple[Fill | None, ExecutionOutcome | None]:
    """Propose, size, and route one paper order through the state machine.

    The predictive probability (`signal.p_view_a`) is never overwritten. Kelly
    sizing and the fill price use the executable decimal odds after explicit
    cost, latency, staleness, and capacity assumptions. A positive-latency
    proposal returns no fill until the supplied state machine activates it at a
    replay timestamp that has reached the execution timestamp.
    """
    assumptions = execution or ExecutionAssumptions.instant()
    if signal.reason != "ok" or signal.side is None:
        return None, None
    if signal.p_view_a is None or signal.edge_a is None:
        return None, None

    team = signal.side
    order_id = f"{interval_name}:{as_of.isoformat()}:{team}"
    p_win = signal.p_view_a if signal.edge_a > 0 else 1.0 - signal.p_view_a
    executable = evaluate_executable_quote(
        team=team,
        quote=quote,
        decision_time=as_of,
        assumptions=assumptions,
    )
    capacity_limit = (
        None
        if assumptions.liquidity_cap_fraction_of_starting_bankroll is None
        else round(
            assumptions.liquidity_cap_fraction_of_starting_bankroll
            * params.starting_bankroll,
            4,
        )
    )
    edge_after_cost = (
        None
        if executable.executable_implied_probability is None
        else p_win - executable.executable_implied_probability
    )

    def outcome(
        status: ExecutionStatus,
        reason: str,
        *,
        requested_stake: float = 0.0,
        filled_stake: float = 0.0,
        unfilled_stake: float | None = None,
        gate_result: TradeGate | None = None,
        notes: list[str] | None = None,
    ) -> ExecutionOutcome:
        unfilled = (
            max(0.0, requested_stake - filled_stake)
            if unfilled_stake is None
            else unfilled_stake
        )
        fill_ratio = filled_stake / requested_stake if requested_stake > 0 else 0.0
        return ExecutionOutcome(
            interval_name=interval_name,
            decision_time=as_of,
            execution_time=executable.execution_time,
            team=team,
            order_id=order_id,
            status=status,
            reason=reason,
            assumptions_profile=assumptions.profile,
            forecast_probability=p_win,
            quoted_decimal_odds=executable.quoted_decimal_odds,
            executable_decimal_odds=executable.executable_decimal_odds,
            quoted_implied_probability=executable.quoted_implied_probability,
            executable_implied_probability=executable.executable_implied_probability,
            edge_after_cost=edge_after_cost,
            quote_age_seconds=executable.quote_age_seconds,
            effective_quote_age_seconds=executable.effective_quote_age_seconds,
            latency_seconds=executable.latency_seconds,
            market_overround=executable.market_overround,
            price_cost_bps=assumptions.price_cost_bps,
            requested_stake=requested_stake,
            filled_stake=filled_stake,
            unfilled_stake=unfilled,
            fill_ratio=fill_ratio,
            capacity_limit=capacity_limit,
            gate=gate_result,
            rejection_reasons=list(executable.rejection_reasons),
            notes=notes or [],
        )

    if book.has_open_on(team):
        return None, outcome(
            "no_fill",
            "existing-open-position",
            notes=["No pyramiding is allowed on a team with an open paper position."],
        )
    cap = params.max_exposure_frac * params.starting_bankroll
    room = cap - book.exposure
    if room < params.min_stake:
        return None, outcome(
            "no_fill",
            "exposure-capacity-exhausted",
            notes=["The paper exposure cap leaves less than the minimum stake available."],
        )
    if not executable.executable:
        return None, outcome(
            "no_fill",
            "+".join(executable.rejection_reasons),
            notes=[
                (
                    "Missing or stale quotes are treated as suspended/unexecutable; "
                    "no replacement price is fabricated."
                )
            ],
        )

    decimal = executable.executable_decimal_odds
    if decimal is None or decimal <= 1.0 or edge_after_cost is None:
        return None, outcome("no_fill", "invalid-executable-price")

    f_star = kelly_fraction(p_win, decimal)
    if f_star <= 0:
        return None, outcome(
            "no_fill",
            "negative-ev-after-execution-costs",
            notes=["The forecast probability does not exceed the executable break-even probability."],
        )
    if edge_after_cost < assumptions.min_executable_edge:
        return None, outcome(
            "no_fill",
            "edge-below-executable-minimum",
            notes=["The post-cost edge is positive but below the configured uncertainty buffer."],
        )

    equity = book.equity_path[-1] if book.equity_path else book.cash + book.exposure
    requested_stake = round(
        min(
            params.kelly_fraction * f_star * equity,
            params.max_stake_frac * equity,
            book.cash,
            room,
        ),
        4,
    )
    stake = requested_stake if capacity_limit is None else min(requested_stake, capacity_limit)
    stake = round(stake, 4)
    if requested_stake < params.min_stake or stake < params.min_stake:
        return None, outcome(
            "no_fill",
            "capacity-or-size-below-min-stake",
            requested_stake=requested_stake,
            notes=["Account sizing or the explicit liquidity-cap assumption leaves less than the minimum stake."],
        )

    execution_status = (
        "partially_filled" if stake + 1e-9 < requested_stake else "filled"
    )
    gate_result: TradeGate | None = None
    if gate is not None and quote is not None:
        state = gate_state(
            interval_name=interval_name,
            team=team,
            signal=signal,
            quote=quote,
            sentiment=sentiment,
            stake=stake,
            equity=equity,
            executable_decimal=decimal,
        )
        res = gate(state, trade_gate_question())
        ans = res.answers.get("gate")
        if isinstance(ans, NoulA):
            gate_result = TradeGate(
                approved=ans.noul >= 0.5,
                p_genuine=ans.noul,
            )
            if not gate_result.approved:
                return None, outcome(
                    "no_fill",
                    "jev-gate-veto",
                    requested_stake=requested_stake,
                    unfilled_stake=requested_stake,
                    gate_result=gate_result,
                )
        else:
            gate_result = TradeGate(approved=True, skipped=True)

    fill = ExecutionFill(
        interval_name=interval_name,
        as_of=executable.execution_time,
        team=team,
        order_id=order_id,
        decision_time=as_of,
        forecast_probability=p_win,
        decimal_odds=decimal,
        stake=stake,
        kelly_raw=f_star,
        reason=signal.reason,
        gate=gate_result,
        execution_status=execution_status,
        requested_stake=requested_stake,
        unfilled_stake=max(0.0, requested_stake - stake),
        fill_ratio=stake / requested_stake if requested_stake > 0 else 0.0,
        quoted_decimal_odds=executable.quoted_decimal_odds or decimal,
        quote_age_seconds=executable.quote_age_seconds,
        latency_seconds=executable.latency_seconds,
        executable_implied_probability=executable.executable_implied_probability or 0.0,
        edge_after_cost=edge_after_cost,
        capacity_limit=capacity_limit,
        assumptions_profile=assumptions.profile,
    )
    proposal_outcome = outcome(
        execution_status,
        "accepted-for-execution",
        requested_stake=requested_stake,
        filled_stake=stake,
        gate_result=gate_result,
    )
    machine = order_machine
    if machine is None:
        if executable.execution_time > as_of:
            raise ValueError(
                "positive-latency execution requires an ExecutionStateMachine"
            )
        machine = ExecutionStateMachine(book)
    return machine.submit(fill, proposal_outcome)


def propose_fill(
    *,
    interval_name: str,
    as_of,
    signal: Signal,
    quote: MarketQuote | None,
    sentiment: SentimentSnapshot,
    book: PaperBook,
    params: TradingParams,
    gate: DecideFn | None = None,
    execution: ExecutionAssumptions | None = None,
) -> Fill | None:
    """Backward-compatible zero-latency wrapper returning only an active fill.

    Positive-latency assumptions require an explicit long-lived
    ExecutionStateMachine so pending orders can be activated by later replay
    time; use `propose_execution` in that case.
    """
    fill, _ = propose_execution(
        interval_name=interval_name,
        as_of=as_of,
        signal=signal,
        quote=quote,
        sentiment=sentiment,
        book=book,
        params=params,
        gate=gate,
        execution=execution,
    )
    return fill
