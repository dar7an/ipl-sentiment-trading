"""Aggregate simulated-execution diagnostics without mixing them into forecast metrics."""

from __future__ import annotations

from collections import Counter
from statistics import mean, median
from typing import Any

from ipl_sentiment_trading.domain.models import AnalysisResult

NON_FILL_ORDER_STATUSES = {"no_fill", "cancelled", "expired"}


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def _order_key(outcome: dict[str, Any]) -> str:
    if outcome.get("order_id"):
        return str(outcome["order_id"])
    return "|".join(
        str(outcome.get(part, ""))
        for part in ("interval_name", "decision_time", "team")
    )


def analysis_payload(result: AnalysisResult) -> dict[str, Any]:
    """Serialize an analysis while preserving owning-module fill extensions.

    `AnalysisResult` annotates fills with the shared base `Fill` contract, so
    plain nested-model serialization drops execution-specific subclass fields.
    The base contract stays unchanged; this payload helper serializes the actual
    objects produced by the execution layer.
    """
    payload = result.model_dump(mode="json")
    for row_payload, row in zip(payload["intervals"], result.intervals, strict=False):
        if row.fill is not None:
            row_payload["fill"] = row.fill.model_dump(mode="json")
    payload["fills"] = [fill.model_dump(mode="json") for fill in result.fills]
    return payload


def summarize_execution(result: AnalysisResult) -> dict[str, Any]:
    """Summarize proposal outcomes and pending-order lifecycle events.

    `status_counts` is a final disposition for each decision interval: a pending
    proposal is replaced by its later activation/cancellation/expiry event when
    one exists. Lifecycle events are also counted separately so the timing of
    simulated accounting remains visible.
    """
    proposal_rows: list[dict[str, Any]] = []
    transition_rows: list[dict[str, Any]] = []
    for iv in result.intervals:
        execution = iv.live_features.get("execution", {})
        if isinstance(execution, dict):
            proposal_rows.append(execution)
        events = iv.live_features.get("execution_events", [])
        if isinstance(events, list):
            transition_rows.extend(row for row in events if isinstance(row, dict))

    transitions_by_order: dict[str, dict[str, Any]] = {}
    lifecycle_event_counts = Counter()
    for row in transition_rows:
        transitions_by_order[_order_key(row)] = row
        lifecycle_event_counts[str(row.get("status", "missing"))] += 1

    final_rows: list[dict[str, Any]] = []
    for row in proposal_rows:
        if row.get("status") == "pending":
            final_rows.append(transitions_by_order.get(_order_key(row), row))
        else:
            final_rows.append(row)

    status_counts = Counter(str(o.get("status", "missing")) for o in final_rows)
    reason_counts = Counter(
        str(o.get("reason", "unknown"))
        for o in final_rows
        if o.get("status") == "no_fill"
    )
    non_fill_reason_counts = Counter(
        str(o.get("reason", "unknown"))
        for o in final_rows
        if o.get("status") in NON_FILL_ORDER_STATUSES
    )
    proposed = [o for o in proposal_rows if o.get("status") != "not_proposed"]
    ages = [
        float(o["effective_quote_age_seconds"])
        for o in proposed
        if o.get("effective_quote_age_seconds") is not None
    ]
    requested = sum(float(o.get("requested_stake") or 0.0) for o in proposed)
    final_order_rows = [
        o for o in final_rows if o.get("status") != "not_proposed"
    ]
    filled = sum(float(o.get("filled_stake") or 0.0) for o in final_order_rows)
    unfilled = sum(float(o.get("unfilled_stake") or 0.0) for o in final_order_rows)
    filled_order_rows = [
        o for o in final_order_rows if o.get("status") in {"filled", "partially_filled"}
    ]
    capacity_reduced_rows = [
        o for o in filled_order_rows if float(o.get("unfilled_stake") or 0.0) > 1e-9
    ]
    overrounds = [
        float(o["market_overround"])
        for o in proposed
        if o.get("market_overround") is not None
    ]
    price_costs = sorted(
        {
            float(o["price_cost_bps"])
            for o in proposed
            if o.get("price_cost_bps") is not None
        }
    )
    profiles = sorted(
        {str(o.get("assumptions_profile")) for o in proposal_rows if o.get("assumptions_profile")}
    )
    return {
        "profiles": profiles,
        "intervals_with_execution_features": len(proposal_rows),
        "status_counts": dict(sorted(status_counts.items())),
        "lifecycle_event_counts": dict(sorted(lifecycle_event_counts.items())),
        "no_fill_reasons": dict(sorted(reason_counts.items())),
        "non_fill_reasons": dict(sorted(non_fill_reason_counts.items())),
        "proposals": len(proposed),
        "filled_order_count": len(filled_order_rows),
        "non_fill_order_count": sum(
            count
            for status, count in status_counts.items()
            if status in NON_FILL_ORDER_STATUSES
        ),
        "requested_stake_total": round(requested, 4),
        "filled_stake_total": round(filled, 4),
        "unfilled_stake_total": round(unfilled, 4),
        "fill_rate_by_requested_stake": round(filled / requested, 4) if requested else None,
        "capacity_reduced_order_count": len(capacity_reduced_rows),
        "capacity_reduced_unfilled_stake_total": round(
            sum(float(o.get("unfilled_stake") or 0.0) for o in capacity_reduced_rows), 4
        ),
        "price_cost_bps_values": price_costs,
        "market_overround_mean": _round(mean(overrounds), 6) if overrounds else None,
        "market_overround_max": _round(max(overrounds), 6) if overrounds else None,
        "market_overround_observations": len(overrounds),
        "effective_quote_age_seconds_mean": _round(mean(ages), 1) if ages else None,
        "effective_quote_age_seconds_median": _round(median(ages), 1) if ages else None,
        "effective_quote_age_seconds_max": _round(max(ages), 1) if ages else None,
        "effective_quote_age_observations": len(ages),
        "separation_note": (
            "These are simulated trading economics after explicit execution assumptions; "
            "they are not predictive-performance metrics."
        ),
    }
