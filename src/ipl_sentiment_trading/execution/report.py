"""Aggregate simulated-execution diagnostics without mixing them into forecast metrics."""

from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any

from ipl_sentiment_trading.domain.models import AnalysisResult


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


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
    """Summarize paper-execution outcomes recorded in interval live features."""
    outcomes = [
        iv.live_features.get("execution", {})
        for iv in result.intervals
        if isinstance(iv.live_features.get("execution"), dict)
    ]
    status_counts = Counter(str(o.get("status", "missing")) for o in outcomes)
    reason_counts = Counter(
        str(o.get("reason", "unknown"))
        for o in outcomes
        if o.get("status") == "no_fill"
    )
    proposed = [o for o in outcomes if o.get("status") != "not_proposed"]
    ages = [
        float(o["effective_quote_age_seconds"])
        for o in proposed
        if o.get("effective_quote_age_seconds") is not None
    ]
    requested = sum(float(o.get("requested_stake") or 0.0) for o in proposed)
    filled = sum(float(o.get("filled_stake") or 0.0) for o in proposed)
    unfilled = sum(float(o.get("unfilled_stake") or 0.0) for o in proposed)
    profiles = sorted({str(o.get("assumptions_profile")) for o in outcomes if o.get("assumptions_profile")})
    return {
        "profiles": profiles,
        "intervals_with_execution_features": len(outcomes),
        "status_counts": dict(sorted(status_counts.items())),
        "no_fill_reasons": dict(sorted(reason_counts.items())),
        "proposals": len(proposed),
        "requested_stake_total": round(requested, 4),
        "filled_stake_total": round(filled, 4),
        "unfilled_stake_total": round(unfilled, 4),
        "fill_rate_by_requested_stake": round(filled / requested, 4) if requested else None,
        "effective_quote_age_seconds_median": _round(median(ages), 1) if ages else None,
        "effective_quote_age_seconds_max": _round(max(ages), 1) if ages else None,
        "separation_note": (
            "These are simulated trading economics after explicit execution assumptions; "
            "they are not predictive-performance metrics."
        ),
    }
