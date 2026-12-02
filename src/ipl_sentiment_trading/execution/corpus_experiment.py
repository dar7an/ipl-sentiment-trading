"""Corpus-wide offline comparison of simulated execution assumptions.

This module compares the legacy instant/no-added-cost reference profile with
the conservative pending-order profile on identical point-in-time replays. It
is an economics experiment only: predictive probabilities are checked for input
equivalence but are not treated as trading evidence.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median, stdev
from typing import Any

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.config import TradingParams
from ipl_sentiment_trading.corpus.loader import (
    CORPUS_GAPS,
    CorpusPaths,
    available_match_ids,
    load_match,
)
from ipl_sentiment_trading.domain.models import AnalysisResult
from ipl_sentiment_trading.execution.assumptions import ExecutionAssumptions
from ipl_sentiment_trading.execution.report import order_level_metrics, summarize_execution
from ipl_sentiment_trading.pipeline.analyze import analyze_match

SCHEMA_VERSION = "simulated-execution-corpus/v2"
OFFLINE_SENTIMENT_ENGINES = {"vader", "none"}


def offline_decide_guard(state, questions):
    """Fail closed if an offline experiment accidentally routes to a provider."""
    raise RuntimeError(
        "corpus execution experiment is offline-only and must not call a decision provider: "
        f"{state!r}, {questions!r}"
    )


def _jsonable_model(model) -> dict[str, Any]:
    return model.model_dump(mode="json")


def compare_replay_inputs(
    instant: AnalysisResult,
    conservative: AnalysisResult,
) -> dict[str, Any]:
    """Check that execution profiles saw the same replay inputs and signals.

    Ledger, fill, and execution lifecycle fields are deliberately excluded:
    those are outputs of the economic experiment. Cricket, market, sentiment,
    and signal rows are point-in-time replay evidence and should be identical.
    """
    compared_fields = ("cricket", "window", "market", "sentiment", "signal")
    mismatches = dict.fromkeys(compared_fields, 0)
    names = 0
    compared = 0
    for instant_row, conservative_row in zip(instant.intervals, conservative.intervals, strict=False):
        compared += 1
        if instant_row.name != conservative_row.name:
            names += 1
            continue
        for field in compared_fields:
            instant_value = getattr(instant_row, field)
            conservative_value = getattr(conservative_row, field)
            instant_payload = None if instant_value is None else _jsonable_model(instant_value)
            conservative_payload = (
                None if conservative_value is None else _jsonable_model(conservative_value)
            )
            if instant_payload != conservative_payload:
                mismatches[field] += 1
    mismatch_total = sum(mismatches.values()) + names
    identical_lengths = len(instant.intervals) == len(conservative.intervals)
    return {
        "compared_intervals": compared,
        "instant_intervals": len(instant.intervals),
        "conservative_intervals": len(conservative.intervals),
        "interval_name_mismatches": names,
        "field_mismatches": mismatches,
        "identical": identical_lengths and mismatch_total == 0,
    }


def compact_analysis_result(result: AnalysisResult) -> dict[str, Any]:
    """Extract the economics fields needed for corpus aggregation."""
    return {
        "match_id": result.match_id,
        "team_a": result.team_a,
        "team_b": result.team_b,
        "intervals": len(result.intervals),
        "starting_bankroll": result.starting_bankroll,
        "ending_equity": result.ending_equity,
        "realized_pnl": result.realized_pnl,
        "max_drawdown": result.max_drawdown,
        "max_drawdown_abs": result.max_drawdown_abs,
        "n_fills": result.n_fills,
        "n_hits": result.n_hits,
        "hit_rate": result.hit_rate,
        "sentiment_source": result.sentiment_source,
        "execution": summarize_execution(result),
    }


def analyze_execution_pair(
    match_id: int,
    *,
    data_root=None,
    sentiment: str = "vader",
    params: TradingParams | None = None,
) -> dict[str, Any]:
    """Replay one frozen match under both execution profiles, offline only."""
    if sentiment not in OFFLINE_SENTIMENT_ENGINES:
        raise ValueError("sentiment must be 'vader' or 'none' for the offline execution experiment")
    params = params or TradingParams()
    corpus_match = load_match(match_id, root=CorpusPaths(data_root) if data_root else None)
    instant = analyze_match(
        corpus_match,
        params=params,
        sentiment=sentiment,
        decide=offline_decide_guard,
        use_upvotes=False,
        trade_gate=False,
        execution=ExecutionAssumptions.instant(),
    )
    conservative = analyze_match(
        corpus_match,
        params=params,
        sentiment=sentiment,
        decide=offline_decide_guard,
        use_upvotes=False,
        trade_gate=False,
        execution=ExecutionAssumptions.conservative(),
    )
    return {
        "match_id": corpus_match.summary.match_id,
        "error": None,
        "input_equivalence": compare_replay_inputs(instant, conservative),
        "instant": compact_analysis_result(instant),
        "conservative": compact_analysis_result(conservative),
    }


def _pair_worker(task) -> dict[str, Any]:
    match_id, data_root, sentiment, starting_bankroll = task
    try:
        return analyze_execution_pair(
            match_id,
            data_root=data_root,
            sentiment=sentiment,
            params=TradingParams(starting_bankroll=starting_bankroll),
        )
    except Exception as exc:  # noqa: BLE001 - corpus failures must remain visible per match
        return {
            "match_id": match_id,
            "error": f"{type(exc).__name__}: {exc}",
            "input_equivalence": None,
            "instant": None,
            "conservative": None,
        }


def run_corpus_execution_pairs(
    *,
    data_root=None,
    sentiment: str = "vader",
    starting_bankroll: float = 1000.0,
    jobs: int = 1,
) -> dict[str, Any]:
    """Run both execution profiles for every available frozen match.

    Exceptions are returned as per-match errors rather than silently dropping a
    match from the corpus denominator. Passing an offline guard into the replay
    prevents accidental Jev/API use even when provider keys exist in the shell.
    """
    if sentiment not in OFFLINE_SENTIMENT_ENGINES:
        raise ValueError("sentiment must be 'vader' or 'none' for the offline execution experiment")
    match_ids = available_match_ids(data_root)
    tasks = [(match_id, data_root, sentiment, starting_bankroll) for match_id in match_ids]
    if jobs <= 1:
        pairs = [_pair_worker(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            pairs = list(pool.map(_pair_worker, tasks))
    return {
        "match_ids": match_ids,
        "match_count": len(match_ids),
        "corpus_gaps": list(CORPUS_GAPS),
        "pairs": pairs,
        "errors": [
            {"match_id": pair["match_id"], "error": pair["error"]}
            for pair in pairs
            if pair.get("error")
        ],
    }


def _percentile(sorted_values: list[float], quantile: float) -> float:
    if not sorted_values:
        raise ValueError("cannot take a percentile of an empty sequence")
    position = quantile * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def dispersion(values: list[float]) -> dict[str, Any]:
    """Small numeric dispersion summary for per-match economics."""
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "sample_stdev": None,
            "min": None,
            "q1": None,
            "q3": None,
            "max": None,
        }
    ordered = sorted(values)
    return {
        "count": len(values),
        "mean": mean(values),
        "median": median(values),
        "sample_stdev": stdev(values) if len(values) > 1 else 0.0,
        "min": ordered[0],
        "q1": _percentile(ordered, 0.25),
        "q3": _percentile(ordered, 0.75),
        "max": ordered[-1],
    }


def bootstrap_mean_interval(
    values: list[float],
    *,
    replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 20261202,
) -> dict[str, Any]:
    """Deterministic percentile bootstrap over match-level cluster values."""
    if replicates < 100:
        raise ValueError("bootstrap replicates must be at least 100")
    if not values:
        return {"mean": None, "ci_lower": None, "ci_upper": None, "n_clusters": 0}
    estimate = mean(values)
    if len(values) == 1:
        return {"mean": estimate, "ci_lower": None, "ci_upper": None, "n_clusters": 1}
    rng = random.Random(seed)
    bootstrapped = []
    for _ in range(replicates):
        bootstrapped.append(mean(rng.choice(values) for _ in values))
    bootstrapped.sort()
    alpha = 1.0 - confidence_level
    return {
        "mean": estimate,
        "ci_lower": _percentile(bootstrapped, alpha / 2.0),
        "ci_upper": _percentile(bootstrapped, 1.0 - alpha / 2.0),
        "n_clusters": len(values),
        "confidence_level": confidence_level,
        "bootstrap_replicates": replicates,
        "seed": seed,
    }


def _merge_counts(target: Counter, counts: dict[str, int] | None) -> None:
    for key, value in (counts or {}).items():
        target[str(key)] += int(value)


def _weighted_mean(rows: list[dict[str, Any]], mean_key: str, count_key: str) -> float | None:
    numerator = 0.0
    denominator = 0
    for row in rows:
        value = row.get(mean_key)
        count = int(row.get(count_key) or 0)
        if value is not None and count:
            numerator += float(value) * count
            denominator += count
    return numerator / denominator if denominator else None


def aggregate_profile(pairs: list[dict[str, Any]], profile: str) -> dict[str, Any]:
    """Aggregate per-match simulated-trading economics for one profile."""
    rows = [pair[profile] for pair in pairs if pair.get(profile)]
    execution_rows = [row["execution"] for row in rows]
    status_counts: Counter = Counter()
    lifecycle_counts: Counter = Counter()
    no_fill_reasons: Counter = Counter()
    non_fill_reasons: Counter = Counter()
    for execution in execution_rows:
        _merge_counts(status_counts, execution.get("status_counts"))
        _merge_counts(lifecycle_counts, execution.get("lifecycle_event_counts"))
        _merge_counts(no_fill_reasons, execution.get("no_fill_reasons"))
        _merge_counts(non_fill_reasons, execution.get("non_fill_reasons"))

    realized = [float(row["realized_pnl"]) for row in rows]
    ending = [float(row["ending_equity"]) for row in rows]
    drawdown = [float(row["max_drawdown"]) for row in rows]
    drawdown_abs = [float(row["max_drawdown_abs"]) for row in rows]
    fills = sum(int(row["n_fills"]) for row in rows)
    hits = sum(int(row["n_hits"]) for row in rows)
    requested = sum(float(row["execution"].get("requested_stake_total") or 0.0) for row in rows)
    filled_stake = sum(float(row["execution"].get("filled_stake_total") or 0.0) for row in rows)
    unfilled_stake = sum(float(row["execution"].get("unfilled_stake_total") or 0.0) for row in rows)
    price_costs = sorted(
        {
            cost
            for row in rows
            for cost in row["execution"].get("price_cost_bps_values", [])
        }
    )
    profitable = sum(1 for value in realized if value > 0)
    losing = sum(1 for value in realized if value < 0)
    flat = len(realized) - profitable - losing
    proposal_count = sum(int(row["execution"].get("proposals") or 0) for row in rows)
    filled_order_count = sum(int(row["execution"].get("filled_order_count") or 0) for row in rows)
    final_disposition_count = sum(
        count for status, count in status_counts.items() if status != "not_proposed"
    )
    order_metrics = order_level_metrics(
        proposal_count=proposal_count,
        final_disposition_count=final_disposition_count,
        filled_order_count=filled_order_count,
        status_counts=status_counts,
    )
    return {
        "profile": profile,
        "matches": len(rows),
        "intervals": sum(int(row["intervals"]) for row in rows),
        "starting_bankroll": rows[0]["starting_bankroll"] if rows else None,
        "total_realized_pnl": sum(realized),
        "mean_realized_pnl_per_match": mean(realized) if realized else None,
        "total_ending_equity": sum(ending),
        "mean_ending_equity": mean(ending) if ending else None,
        "fills": fills,
        "hits": hits,
        "hit_rate": hits / fills if fills else None,
        "profitable_matches": profitable,
        "losing_matches": losing,
        "flat_matches": flat,
        "mean_max_drawdown": mean(drawdown) if drawdown else None,
        "worst_max_drawdown": max(drawdown) if drawdown else None,
        "mean_max_drawdown_abs": mean(drawdown_abs) if drawdown_abs else None,
        "worst_max_drawdown_abs": max(drawdown_abs) if drawdown_abs else None,
        "per_match_realized_pnl": dispersion(realized),
        "per_match_ending_equity": dispersion(ending),
        "per_match_max_drawdown": dispersion(drawdown),
        "execution": {
            "status_counts": dict(sorted(status_counts.items())),
            "lifecycle_event_counts": dict(sorted(lifecycle_counts.items())),
            "no_fill_reasons": dict(sorted(no_fill_reasons.items())),
            "non_fill_reasons": dict(sorted(non_fill_reasons.items())),
            "proposals": proposal_count,
            "filled_order_count": filled_order_count,
            "order_level_rates": order_metrics,
            "non_fill_order_count": sum(
                int(row["execution"].get("non_fill_order_count") or 0) for row in rows
            ),
            "requested_stake_total": requested,
            "filled_stake_total": filled_stake,
            "unfilled_stake_total": unfilled_stake,
            "fill_rate_by_requested_stake": filled_stake / requested if requested else None,
            "fill_rate_by_requested_stake_scope": (
                "Conditional stake-weighted ratio over requested stake from proposals that reached "
                "stake sizing under the profile's upstream quote/edge/account gates; upstream no-fills "
                "rejected before sizing carry zero requested stake, so this is not a cross-profile "
                "order-participation metric."
            ),
            "capacity_reduced_order_count": sum(
                int(row["execution"].get("capacity_reduced_order_count") or 0) for row in rows
            ),
            "capacity_reduced_unfilled_stake_total": sum(
                float(row["execution"].get("capacity_reduced_unfilled_stake_total") or 0.0)
                for row in rows
            ),
            "price_cost_bps_values": price_costs,
            "market_overround_mean": _weighted_mean(
                [row["execution"] for row in rows],
                "market_overround_mean",
                "market_overround_observations",
            ),
            "market_overround_max": max(
                (
                    float(row["execution"]["market_overround_max"])
                    for row in rows
                    if row["execution"].get("market_overround_max") is not None
                ),
                default=None,
            ),
            "effective_quote_age_seconds_mean": _weighted_mean(
                [row["execution"] for row in rows],
                "effective_quote_age_seconds_mean",
                "effective_quote_age_observations",
            ),
            "effective_quote_age_seconds_max": max(
                (
                    float(row["execution"]["effective_quote_age_seconds_max"])
                    for row in rows
                    if row["execution"].get("effective_quote_age_seconds_max") is not None
                ),
                default=None,
            ),
        },
    }


def paired_execution_comparison(
    pairs: list[dict[str, Any]],
    *,
    bootstrap_replicates: int = 2000,
    seed: int = 20261202,
) -> dict[str, Any]:
    """Paired conservative-minus-instant economics at match-cluster level."""
    usable = [pair for pair in pairs if pair.get("instant") and pair.get("conservative")]
    pnl_deltas = [
        float(pair["conservative"]["realized_pnl"]) - float(pair["instant"]["realized_pnl"])
        for pair in usable
    ]
    drawdown_deltas = [
        float(pair["conservative"]["max_drawdown"]) - float(pair["instant"]["max_drawdown"])
        for pair in usable
    ]
    fill_deltas = [
        int(pair["conservative"]["n_fills"]) - int(pair["instant"]["n_fills"])
        for pair in usable
    ]
    uncertainty = bootstrap_mean_interval(
        pnl_deltas,
        replicates=bootstrap_replicates,
        seed=seed,
    )
    drawdown_uncertainty = bootstrap_mean_interval(
        drawdown_deltas,
        replicates=bootstrap_replicates,
        seed=seed + 1,
    )
    tolerance = 1e-9
    return {
        "direction": "conservative minus instant sensitivity/reference baseline",
        "n_matches": len(usable),
        "mean_realized_pnl_difference_per_match": uncertainty["mean"],
        "ci_lower": uncertainty["ci_lower"],
        "ci_upper": uncertainty["ci_upper"],
        "confidence_level": uncertainty.get("confidence_level", 0.95),
        "bootstrap_replicates": bootstrap_replicates,
        "seed": seed,
        "positive_matches": sum(1 for value in pnl_deltas if value > tolerance),
        "negative_matches": sum(1 for value in pnl_deltas if value < -tolerance),
        "zero_matches": sum(1 for value in pnl_deltas if abs(value) <= tolerance),
        "zero_delta_share": sum(1 for value in pnl_deltas if abs(value) <= tolerance) / len(pnl_deltas)
        if pnl_deltas
        else None,
        "mean_fill_count_difference_per_match": mean(fill_deltas) if fill_deltas else None,
        "mean_max_drawdown_difference_per_match": drawdown_uncertainty["mean"],
        "max_drawdown_difference_ci_lower": drawdown_uncertainty["ci_lower"],
        "max_drawdown_difference_ci_upper": drawdown_uncertainty["ci_upper"],
        "per_match_realized_pnl_difference": dispersion(pnl_deltas),
        "inference_note": (
            "Bootstrap uncertainty resamples whole matches, but matches are only approximately "
            "independent because teams, venues, season state, and data provenance are shared. "
            "A positive conservative-minus-instant difference can reflect avoided exposure; it is not "
            "evidence of profitable executable edge."
        ),
    }


def _input_equivalence_summary(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [pair["input_equivalence"] for pair in pairs if pair.get("input_equivalence")]
    mismatch_totals: Counter = Counter()
    for row in rows:
        _merge_counts(mismatch_totals, row.get("field_mismatches"))
        mismatch_totals["interval_name"] += int(row.get("interval_name_mismatches") or 0)
    failed = [
        pair["match_id"]
        for pair in pairs
        if pair.get("input_equivalence") and not pair["input_equivalence"]["identical"]
    ]
    return {
        "paired_matches_checked": len(rows),
        "matches_with_mismatches": failed,
        "field_mismatch_totals": dict(sorted(mismatch_totals.items())),
        "identical": bool(rows) and not failed,
    }


def _negative_results(artifact_profiles: dict[str, Any], comparison: dict[str, Any]) -> list[str]:
    instant = artifact_profiles["instant"]
    conservative = artifact_profiles["conservative"]
    results: list[str] = []
    instant_mean = instant.get("mean_realized_pnl_per_match")
    conservative_mean = conservative.get("mean_realized_pnl_per_match")
    if instant_mean is not None and instant_mean < 0:
        results.append(
            "The instant/no-added-cost sensitivity baseline had negative mean per-match realized PnL "
            f"({instant_mean:.2f} paper units), so even the least-friction reference does not show "
            "a positive economic result."
        )
    if conservative["fills"] == 0:
        results.append(
            "The conservative profile produced zero filled orders corpus-wide; there is no simulated "
            "execution return stream to evaluate beyond flat equity."
        )
    elif conservative_mean is not None and conservative_mean < 0:
        results.append(
            "The conservative profile had negative mean per-match realized PnL "
            f"({conservative_mean:.2f} paper units)."
        )
    ci_lower = comparison.get("ci_lower")
    ci_upper = comparison.get("ci_upper")
    if ci_lower is not None and ci_upper is not None and ci_lower <= 0 <= ci_upper:
        results.append(
            "The match-cluster bootstrap interval for the conservative-minus-instant per-match PnL "
            "difference crosses zero; the paired economic difference is inconclusive."
        )
    if not results:
        results.append(
            "No negative economic result was observed in this limited scenario, but this remains a "
            "fragile assumption-driven simulation rather than evidence of executable edge."
        )
    return results


def build_execution_artifact(
    run: dict[str, Any],
    *,
    sentiment: str,
    starting_bankroll: float,
    jobs: int,
    bootstrap_replicates: int,
    seed: int,
    reproducibility: dict[str, Any],
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build the reproducible machine-readable experiment artifact."""
    pairs = list(run.get("pairs", []))
    complete_pairs = [pair for pair in pairs if pair.get("instant") and pair.get("conservative")]
    profiles = {
        "instant": aggregate_profile(complete_pairs, "instant"),
        "conservative": aggregate_profile(complete_pairs, "conservative"),
    }
    comparison = paired_execution_comparison(
        complete_pairs,
        bootstrap_replicates=bootstrap_replicates,
        seed=seed,
    )
    input_equivalence = _input_equivalence_summary(complete_pairs)
    warnings = []
    if run.get("errors"):
        warnings.append(
            f"{len(run['errors'])} matches failed replay and are excluded from paired economics but "
            "retained in errors."
        )
    if not input_equivalence["identical"]:
        warnings.append(
            "At least one replay-input mismatch was detected between execution profiles; inspect "
            "input_equivalence before interpreting economics."
        )
    if comparison.get("zero_delta_share") is not None and comparison["zero_delta_share"] > 0.5:
        warnings.append(
            "More than half of paired per-match PnL differences are exactly zero, so bootstrap "
            "inference is zero-inflated and fragile."
        )
    warnings.append(
        "The instant profile is a sensitivity/reference baseline, not executable truth: it assumes "
        "immediate accounting and adds no explicit latency, cost, or capacity constraint."
    )
    warnings.append(
        "The requested-stake fill ratio is conditional on profile-specific upstream gates and is "
        "not comparable as cross-profile participation; use order-level rates over the explicit "
        "order-proposal denominator for participation, no-fill, cancellation, and expiry comparisons."
    )
    limitations = [
        (
            "This artifact evaluates simulated trading economics only. It does not evaluate forecast "
            "quality and profitable or unprofitable execution must not be interpreted as predictive edge."
        ),
        (
            "The instant profile is a reference sensitivity case, not a historically executable market "
            "order. Conservative assumptions are scenario assumptions, not calibrated microstructure measurements."
        ),
        (
            "Odds timestamps are bookmaker last_update values, not verified receipt/publication times; "
            "exact quote availability at decision and activation boundaries remains unverified."
        ),
        (
            "The frozen corpus has no order-book depth, bid/ask spread, explicit market-suspension state, "
            "or observed fill/queue model. The liquidity cap is a paper-capacity assumption and no "
            "intra-interval fill path is invented."
        ),
        (
            "Quoted decimal odds already embed observed overround; the additional conservative price cost "
            "is an explicit scenario friction rather than separately observed spread."
        ),
        (
            "No explicit commission or fee schedule is calibrated; configured fixed fees are zero, so the "
            "100bp implied-probability price cost is the only added conservative execution-cost scenario."
        ),
        (
            "Match-level bootstrap uncertainty treats matches as approximately independent. Shared teams, "
            "venues, tournament stage, season drift, and common data provenance weaken that approximation; "
            "only one season is available."
        ),
        (
            "Matches 63, 66, and 70 are absent from the frozen corpus. Some matches have missing comments, "
            "retrospective/mutable Reddit metadata, misaligned comment timestamps, and unverified "
            "playing-XI/provenance limitations documented in the foundation audit."
        ),
        (
            "Terminal settlement uses frozen match winners after replay. No real-money order routing or "
            "betting integration exists."
        ),
    ]
    artifact = {
        "schema": SCHEMA_VERSION,
        "generated_at": generated_at or datetime.now(UTC).isoformat(),
        "experiment_name": "frozen IPL 2024 corpus-wide simulated execution comparison",
        "configuration": {
            "sentiment": sentiment,
            "offline_only": True,
            "offline_engines_allowed": sorted(OFFLINE_SENTIMENT_ENGINES),
            "trade_gate": False,
            "narrative": False,
            "use_upvotes": False,
            "starting_bankroll": starting_bankroll,
            "trading_params": asdict(TradingParams(starting_bankroll=starting_bankroll)),
            "jobs": jobs,
            "bootstrap_replicates": bootstrap_replicates,
            "seed": seed,
            "profiles": {
                "instant": ExecutionAssumptions.instant().model_dump(mode="json"),
                "conservative": ExecutionAssumptions.conservative().model_dump(mode="json"),
            },
            "instant_label": (
                "legacy instant/no-added-cost sensitivity-reference baseline; not executable truth"
            ),
        },
        "corpus": {
            "name": "frozen IPL 2024 development corpus",
            "match_ids": run.get("match_ids", []),
            "match_count": run.get("match_count", 0),
            "known_gaps": run.get("corpus_gaps", list(CORPUS_GAPS)),
        },
        "reproducibility": reproducibility,
        "input_equivalence": input_equivalence,
        "profiles": profiles,
        "paired_comparison": comparison,
        "negative_results": _negative_results(profiles, comparison),
        "warnings": warnings,
        "limitations": limitations,
        "errors": run.get("errors", []),
        "per_match": [
            {
                "match_id": pair["match_id"],
                "error": pair.get("error"),
                "input_equivalence": pair.get("input_equivalence"),
                "instant": pair.get("instant"),
                "conservative": pair.get("conservative"),
                "delta_conservative_minus_instant": (
                    {
                        "realized_pnl": float(pair["conservative"]["realized_pnl"])
                        - float(pair["instant"]["realized_pnl"]),
                        "ending_equity": float(pair["conservative"]["ending_equity"])
                        - float(pair["instant"]["ending_equity"]),
                        "fills": int(pair["conservative"]["n_fills"]) - int(pair["instant"]["n_fills"]),
                        "max_drawdown": float(pair["conservative"]["max_drawdown"])
                        - float(pair["instant"]["max_drawdown"]),
                    }
                    if pair.get("instant") and pair.get("conservative")
                    else None
                ),
            }
            for pair in pairs
        ],
    }
    return artifact


def _fmt(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def _pct(value: float | None, digits: int = 1) -> str:
    return "—" if value is None else f"{value:.{digits}%}"


def execution_experiment_markdown(artifact: dict[str, Any]) -> str:
    """Render the artifact as a compact human-readable research report."""
    instant = artifact["profiles"]["instant"]
    conservative = artifact["profiles"]["conservative"]
    comparison = artifact["paired_comparison"]
    reproducibility = artifact.get("reproducibility", {})
    lines = [
        "# Frozen IPL 2024 corpus-wide simulated-execution experiment",
        "",
        f"Generated: {artifact['generated_at']}",
        f"Schema: `{artifact['schema']}`",
        "",
        "## Scope and interpretation",
        "",
        (
            "This experiment compares simulated-trading economics under two execution assumption sets on "
            "identical point-in-time replays of the frozen IPL 2024 development corpus."
        ),
        "It is offline-only and uses no Jev or external API calls.",
        (
            "These economics are deliberately separate from forecast quality: no fill, profit, or loss in "
            "this artifact validates or refutes predictive edge."
        ),
        "The instant profile is a legacy no-added-cost sensitivity/reference baseline, not executable truth.",
        "",
        "## Configuration and reproducibility",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Sentiment engine | `{artifact['configuration']['sentiment']}` |",
        "| Trade gate | off |",
        f"| Starting bankroll per match | {_fmt(float(artifact['configuration']['starting_bankroll']))} |",
        f"| Explicit fixed fees | {_fmt(float(artifact['configuration']['trading_params']['fees']))} |",
        f"| Matches available | {artifact['corpus']['match_count']} |",
        f"| Known corpus gaps | {', '.join(map(str, artifact['corpus']['known_gaps']))} |",
        f"| Corpus fingerprint | `{reproducibility.get('corpus_fingerprint', 'unavailable')}` |",
        f"| Git commit at generation | `{reproducibility.get('git_commit', 'unavailable')}` |",
        (
            f"| Git dirty at generation | `{reproducibility.get('git_dirty', 'unavailable')}` "
            f"({reproducibility.get('git_dirty_scope', 'unknown scope')}) |"
        ),
        "",
        "Execution assumptions:",
        "",
        (
            "| Profile | Latency | Max effective quote age | Added price cost | Min post-cost edge | "
            "Capacity assumption |"
        ),
        "|---|---:|---:|---:|---:|---|",
    ]
    for profile_name in ("instant", "conservative"):
        config = artifact["configuration"]["profiles"][profile_name]
        age = config.get("max_quote_age_seconds")
        capacity = config.get("liquidity_cap_fraction_of_starting_bankroll")
        lines.append(
            f"| {profile_name} | {_fmt(config.get('decision_latency_seconds'), 0)}s | "
            f"{'unlimited' if age is None else _fmt(age, 0) + 's'} | "
            f"{_fmt(config.get('price_cost_bps'), 0)}bp implied probability | "
            f"{_pct(config.get('min_executable_edge'), 1)} | "
            f"{'none explicit' if capacity is None else _pct(capacity, 1) + ' of starting bankroll per interval'} |"
        )
    eq = artifact["input_equivalence"]
    lines.extend([
        "",
        "## Replay-input equivalence",
        "",
        (
            f"Paired matches checked: {eq['paired_matches_checked']}; "
            f"mismatched matches: {len(eq['matches_with_mismatches'])}."
        ),
        (
            "Compared fields: cricket state, window state, market quote, sentiment snapshot, and signal. "
            "Economics fields are excluded by design."
        ),
        "",
        "## Headline simulated economics",
        "",
        (
            "Each match starts with the same bankroll independently. Totals are accounting sums across "
            "independent match replays, not a continuously compounded portfolio."
        ),
        "",
        "| Metric | Instant sensitivity/reference baseline | Conservative pending-order profile |",
        "|---|---:|---:|",
    ])
    ix = instant["execution"]
    cx = conservative["execution"]
    metric_rows = [
        ("Matches", instant["matches"], conservative["matches"], 0),
        ("Intervals", instant["intervals"], conservative["intervals"], 0),
        ("Order proposals", ix["proposals"], cx["proposals"], 0),
        ("Filled positions", instant["fills"], conservative["fills"], 0),
        ("No-fill dispositions", ix["status_counts"].get("no_fill", 0), cx["status_counts"].get("no_fill", 0), 0),
        ("Cancellations", ix["status_counts"].get("cancelled", 0), cx["status_counts"].get("cancelled", 0), 0),
        ("Expirations", ix["status_counts"].get("expired", 0), cx["status_counts"].get("expired", 0), 0),
        ("Requested stake", ix["requested_stake_total"], cx["requested_stake_total"], 2),
        ("Filled stake", ix["filled_stake_total"], cx["filled_stake_total"], 2),
        (
            "Conditional fill ratio by requested stake",
            ix["fill_rate_by_requested_stake"],
            cx["fill_rate_by_requested_stake"],
            None,
        ),
        (
            "Capacity-reduced unfilled stake",
            ix["capacity_reduced_unfilled_stake_total"],
            cx["capacity_reduced_unfilled_stake_total"],
            2,
        ),
        ("Total realized PnL", instant["total_realized_pnl"], conservative["total_realized_pnl"], 2),
        ("Total ending equity", instant["total_ending_equity"], conservative["total_ending_equity"], 2),
        (
            "Mean realized PnL / match",
            instant["mean_realized_pnl_per_match"],
            conservative["mean_realized_pnl_per_match"],
            2,
        ),
        ("Mean ending equity", instant["mean_ending_equity"], conservative["mean_ending_equity"], 2),
        ("Mean max drawdown", instant["mean_max_drawdown"], conservative["mean_max_drawdown"], None),
        ("Worst max drawdown", instant["worst_max_drawdown"], conservative["worst_max_drawdown"], None),
        ("Hit rate", instant["hit_rate"], conservative["hit_rate"], None),
    ]
    for label, instant_value, conservative_value, digits in metric_rows:
        if label in {
            "Conditional fill ratio by requested stake",
            "Mean max drawdown",
            "Worst max drawdown",
            "Hit rate",
        }:
            left = _pct(instant_value)
            right = _pct(conservative_value)
        else:
            left = _fmt(instant_value, digits or 0)
            right = _fmt(conservative_value, digits or 0)
        lines.append(f"| {label} | {left} | {right} |")

    def order_rate_cell(execution: dict[str, Any], key: str) -> str:
        rates = execution["order_level_rates"]
        metric = rates[key]
        return (
            f"{metric['numerator_count']}/{rates['denominator_count']} "
            f"({_pct(metric['rate'])})"
        )

    lines.extend([
        "",
        (
            "The conditional requested-stake ratio is retained only as a sizing-conditional diagnostic. "
            "Because upstream no-fills can be rejected before requested stake exists, it is not valid "
            "cross-profile participation evidence."
        ),
        "",
        "## Order-level outcomes on a common proposal denominator",
        "",
        ix["order_level_rates"]["denominator_definition"],
        "",
        "| Metric | Instant | Conservative |",
        "|---|---:|---:|",
    ])
    for label, key in (
        ("Fill participation", "fill_participation"),
        ("No-fill orders", "no_fill"),
        ("Cancellations", "cancellation"),
        ("Expirations", "expiration"),
    ):
        lines.append(f"| {label} | {order_rate_cell(ix, key)} | {order_rate_cell(cx, key)} |")
    lines.extend([
        "",
        "## Final dispositions and friction diagnostics",
        "",
        (
            "`not_proposed` rows are intervals where the signal layer did not generate an order "
            "candidate; they are not order failures. Order proposals rejected before sizing remain "
            "inside the order-proposal denominator."
        ),
        "",
        "| Diagnostic | Instant | Conservative |",
        "|---|---:|---:|",
    ])
    all_statuses = sorted(
        set(instant["execution"]["status_counts"]) | set(conservative["execution"]["status_counts"])
    )
    for status in all_statuses:
        lines.append(
            f"| status `{status}` | {instant['execution']['status_counts'].get(status, 0)} | "
            f"{conservative['execution']['status_counts'].get(status, 0)} |"
        )
    instant_costs = ", ".join(_fmt(value, 0) for value in ix["price_cost_bps_values"]) or "—"
    conservative_costs = ", ".join(_fmt(value, 0) for value in cx["price_cost_bps_values"]) or "—"
    lines.extend([
        (
            f"| mean effective quote age (s) | {_fmt(ix['effective_quote_age_seconds_mean'], 1)} | "
            f"{_fmt(cx['effective_quote_age_seconds_mean'], 1)} |"
        ),
        (
            f"| max effective quote age (s) | {_fmt(ix['effective_quote_age_seconds_max'], 1)} | "
            f"{_fmt(cx['effective_quote_age_seconds_max'], 1)} |"
        ),
        (
            f"| mean observed market overround | {_pct(ix['market_overround_mean'], 2)} | "
            f"{_pct(cx['market_overround_mean'], 2)} |"
        ),
        (
            f"| max observed market overround | {_pct(ix['market_overround_max'], 2)} | "
            f"{_pct(cx['market_overround_max'], 2)} |"
        ),
        f"| represented added price cost (bp) | {instant_costs} | {conservative_costs} |",
    ])
    lines.extend([
        "",
        "Non-fill/cancellation/expiry reasons:",
        "",
        "| Reason | Instant | Conservative |",
        "|---|---:|---:|",
    ])
    all_reasons = sorted(set(ix["non_fill_reasons"]) | set(cx["non_fill_reasons"]))
    for reason in all_reasons:
        lines.append(
            f"| `{reason}` | {ix['non_fill_reasons'].get(reason, 0)} | "
            f"{cx['non_fill_reasons'].get(reason, 0)} |"
        )
    if not all_reasons:
        lines.append("| none | 0 | 0 |")
    dispersion_row = comparison["per_match_realized_pnl_difference"]
    lines.extend([
        "",
        "## Paired match-cluster uncertainty",
        "",
        (
            "The paired estimand is the mean per-match realized-PnL difference, conservative minus "
            "instant. Whole matches are resampled; intervals within matches are not treated as independent."
        ),
        "",
        "| Estimand | Mean | 95% match-cluster bootstrap interval | Positive / negative / zero matches |",
        "|---|---:|---:|---:|",
        (
            "| Conservative − instant realized PnL | "
            f"{_fmt(comparison['mean_realized_pnl_difference_per_match'], 3)} | "
            f"[{_fmt(comparison['ci_lower'], 3)}, {_fmt(comparison['ci_upper'], 3)}] | "
            f"{comparison['positive_matches']} / {comparison['negative_matches']} / {comparison['zero_matches']} |"
        ),
        "",
        (
            f"Per-match paired difference dispersion: median {_fmt(dispersion_row['median'], 3)}, "
            f"IQR [{_fmt(dispersion_row['q1'], 3)}, {_fmt(dispersion_row['q3'], 3)}], "
            f"range [{_fmt(dispersion_row['min'], 3)}, {_fmt(dispersion_row['max'], 3)}]."
        ),
        comparison["inference_note"],
        "",
        "## Per-match dispersion",
        "",
        "| Profile | PnL mean | PnL median | PnL IQR | PnL range | Profitable / losing / flat matches |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for profile in (instant, conservative):
        d = profile["per_match_realized_pnl"]
        lines.append(
            f"| {profile['profile']} | {_fmt(d['mean'])} | {_fmt(d['median'])} | "
            f"[{_fmt(d['q1'])}, {_fmt(d['q3'])}] | [{_fmt(d['min'])}, {_fmt(d['max'])}] | "
            f"{profile['profitable_matches']} / {profile['losing_matches']} / {profile['flat_matches']} |"
        )
    lines.extend([
        "",
        "## Negative and null results preserved",
        "",
    ])
    lines.extend(f"- {result}" for result in artifact["negative_results"])
    lines.extend([
        "",
        "## Warnings",
        "",
    ])
    lines.extend(f"- {warning}" for warning in artifact["warnings"])
    lines.extend([
        "",
        "## Limitations",
        "",
    ])
    lines.extend(
        f"{index}. {limitation}"
        for index, limitation in enumerate(artifact["limitations"], start=1)
    )
    lines.extend([
        "",
        "## Machine-readable artifact",
        "",
        (
            "The sibling JSON file contains the complete configuration, corpus fingerprint, git metadata, "
            "per-match rows, warnings, negative results, and limitations."
        ),
    ])
    return "\n".join(lines) + "\n"


def write_execution_experiment_reports(
    artifact: dict[str, Any],
    output_dir: str | Path,
    *,
    stem: str,
) -> dict[str, Path]:
    """Write sibling JSON and Markdown artifacts."""
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / f"{stem}.json"
    md_path = target / f"{stem}.md"
    stored_json = write_artifact_text(json_path, json.dumps(artifact, indent=2) + "\n")
    md_path.write_text(execution_experiment_markdown(artifact), encoding="utf-8")
    return {"json": stored_json, "markdown": md_path}
