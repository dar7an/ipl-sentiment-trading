"""Latency-aware pending-order state machine for simulated paper execution.

A positive-latency proposal is only an intention before its execution timestamp:
it does not change cash, exposure, equity, or the no-pyramiding check. The first
replay boundary at or after that timestamp activates the order if the simulated
account and market state still permit the exact proposed fill; otherwise the
order is cancelled or, when replay ends first, expired without inventing a fill.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ipl_sentiment_trading.domain.models import MarketQuote
from ipl_sentiment_trading.execution.assumptions import (
    ExecutionFill,
    ExecutionOutcome,
    ExecutionStatus,
)
from ipl_sentiment_trading.ledger.book import PaperBook


@dataclass(frozen=True)
class PendingExecutionOrder:
    """An accepted simulated order plus the point-in-time proposal diagnostics."""

    fill: ExecutionFill
    proposal: ExecutionOutcome


@dataclass(frozen=True)
class ExecutionTransition:
    """A lifecycle event emitted at the replay time when it becomes knowable."""

    order: PendingExecutionOrder
    outcome: ExecutionOutcome
    fill: ExecutionFill | None


class ExecutionStateMachine:
    """Track pending simulated orders independently of the paper ledger."""

    def __init__(self, book: PaperBook) -> None:
        self.book = book
        self._pending: list[PendingExecutionOrder] = []

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def pending_orders(self) -> tuple[PendingExecutionOrder, ...]:
        return tuple(self._pending)

    def submit(
        self,
        fill: ExecutionFill,
        proposal: ExecutionOutcome,
    ) -> tuple[ExecutionFill | None, ExecutionOutcome]:
        """Submit an accepted order and return only an actually active fill.

        Zero-latency orders are due at their decision timestamp and activate
        synchronously. Positive-latency orders remain pending and therefore
        return no fill even though their proposed execution terms are recorded
        in the pending outcome.
        """
        order = PendingExecutionOrder(fill=fill, proposal=proposal)
        if proposal.execution_time <= proposal.decision_time:
            transition = self._activate(
                order,
                replay_time=proposal.execution_time,
                interval_name=proposal.interval_name,
                market_available=True,
            )
            return transition.fill, transition.outcome

        self._pending.append(order)
        pending = proposal.model_copy(
            update={
                "status": "pending",
                "reason": "awaiting-execution-time",
                "filled_stake": 0.0,
                "unfilled_stake": 0.0,
                "fill_ratio": 0.0,
                "notes": [
                    *proposal.notes,
                    (
                        "Requested stake is pending and is neither cash nor exposure "
                        "before the execution timestamp; terminal filled/unfilled "
                        "amounts are recorded only by a later activation, cancellation, "
                        "or expiry event."
                    )
                ],
            }
        )
        return None, pending

    def activate_due(
        self,
        *,
        replay_time: datetime,
        interval_name: str,
        market_available: bool = True,
        activation_quote: MarketQuote | None = None,
    ) -> list[ExecutionTransition]:
        """Activate every pending order whose execution time replay has reached."""
        due = [
            order
            for order in self._pending
            if order.proposal.execution_time <= replay_time
        ]
        if not due:
            return []
        due_ids = {id(order) for order in due}
        self._pending = [order for order in self._pending if id(order) not in due_ids]
        return [
            self._activate(
                order,
                replay_time=replay_time,
                interval_name=interval_name,
                market_available=market_available,
                activation_quote=activation_quote,
            )
            for order in sorted(
                due,
                key=lambda order: (
                    order.proposal.execution_time,
                    order.proposal.decision_time,
                    order.proposal.order_id,
                ),
            )
        ]

    def expire_remaining(
        self,
        *,
        replay_time: datetime,
        interval_name: str,
        reason: str = "replay-ended-before-execution",
    ) -> list[ExecutionTransition]:
        """Expire orders whose execution time cannot be reached in this replay."""
        expiring = list(self._pending)
        self._pending.clear()
        return [
            ExecutionTransition(
                order=order,
                outcome=self._terminal_outcome(
                    order,
                    status="expired",
                    reason=reason,
                    replay_time=replay_time,
                    interval_name=interval_name,
                    note=(
                        "Replay or match end arrived before the simulated execution "
                        "timestamp, so the order expired without a fabricated fill."
                    ),
                ),
                fill=None,
            )
            for order in expiring
        ]

    def _activate(
        self,
        order: PendingExecutionOrder,
        *,
        replay_time: datetime,
        interval_name: str,
        market_available: bool,
        activation_quote: MarketQuote | None = None,
    ) -> ExecutionTransition:
        fill = order.fill
        proposal = order.proposal
        cancellation_reason = self._activation_cancellation_reason(
            fill,
            market_available=market_available,
            activation_quote=activation_quote,
        )
        if cancellation_reason is not None:
            return ExecutionTransition(
                order=order,
                outcome=self._terminal_outcome(
                    order,
                    status="cancelled",
                    reason=cancellation_reason,
                    replay_time=replay_time,
                    interval_name=interval_name,
                    note=(
                        "The exact proposed fill was not booked because activation-time "
                        "account or market state did not conservatively support it."
                    ),
                ),
                fill=None,
            )

        self.book.record_fill(fill)
        outcome = proposal.model_copy(
            update={
                "status": fill.execution_status,
                "reason": "executed",
                "requested_stake": fill.requested_stake,
                "filled_stake": fill.stake,
                "unfilled_stake": fill.unfilled_stake,
                "fill_ratio": fill.fill_ratio,
                "activation_interval_name": interval_name,
                "activation_replay_time": replay_time,
                "notes": [
                    *proposal.notes,
                    (
                        "Activated at the first replay boundary at or after the "
                        "simulated execution timestamp; no account state changed "
                        "before that boundary."
                    )
                ],
            }
        )
        return ExecutionTransition(order=order, outcome=outcome, fill=fill)

    def _activation_cancellation_reason(
        self,
        fill: ExecutionFill,
        *,
        market_available: bool,
        activation_quote: MarketQuote | None = None,
    ) -> str | None:
        if not market_available:
            return "market-suspended-at-activation"
        if activation_quote is not None:
            activation_decimal = activation_quote.decimal.get(fill.team)
            # `fill.decimal_odds` is already cost-adjusted, so comparing raw
            # activation odds against it would accept a slightly shortened raw
            # price whose cost-adjusted value cannot support the proposed fill.
            # Because the same cost model is monotone in raw odds, exact-term
            # support is conservatively equivalent to requiring the original raw
            # quoted price or better.
            required_raw_decimal = fill.quoted_decimal_odds or fill.decimal_odds
            if activation_decimal is None or activation_decimal + 1e-9 < required_raw_decimal:
                return "activation-price-no-longer-supports-order"
        if self.book.has_open_on(fill.team):
            return "existing-open-position-at-execution"
        tolerance = 1e-9
        if fill.stake > self.book.cash + tolerance:
            return "insufficient-cash-at-execution"
        exposure_cap = (
            self.book.params.max_exposure_frac * self.book.params.starting_bankroll
        )
        if self.book.exposure + fill.stake > exposure_cap + tolerance:
            return "exposure-capacity-exhausted-at-execution"
        return None

    @staticmethod
    def _terminal_outcome(
        order: PendingExecutionOrder,
        *,
        status: ExecutionStatus,
        reason: str,
        replay_time: datetime,
        interval_name: str,
        note: str,
    ) -> ExecutionOutcome:
        proposal = order.proposal
        return proposal.model_copy(
            update={
                "status": status,
                "reason": reason,
                "requested_stake": proposal.requested_stake,
                "filled_stake": 0.0,
                "unfilled_stake": proposal.requested_stake,
                "fill_ratio": 0.0,
                "activation_interval_name": interval_name,
                "activation_replay_time": replay_time,
                "notes": [*proposal.notes, note],
            }
        )
