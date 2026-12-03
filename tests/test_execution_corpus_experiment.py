"""Focused offline tests for corpus-wide execution aggregation and reporting."""

from __future__ import annotations

import json

import pytest

from ipl_sentiment_trading.artifact_store import read_artifact_text
from ipl_sentiment_trading.execution.corpus_experiment import (
    aggregate_profile,
    bootstrap_mean_interval,
    build_execution_artifact,
    dispersion,
    execution_experiment_markdown,
    offline_decide_guard,
    paired_execution_comparison,
    write_execution_experiment_reports,
)


def execution_summary(
    *,
    requested: float,
    filled: float,
    unfilled: float,
    statuses: dict[str, int],
    non_fill_reasons: dict[str, int] | None = None,
    price_costs: list[float] | None = None,
    capacity_unfilled: float = 0.0,
    overround_mean: float | None = 0.05,
    overround_count: int = 1,
    quote_age_mean: float | None = 20.0,
    quote_age_count: int = 1,
) -> dict:
    return {
        "status_counts": statuses,
        "lifecycle_event_counts": {},
        "no_fill_reasons": {},
        "non_fill_reasons": non_fill_reasons or {},
        "proposals": sum(count for status, count in statuses.items() if status != "not_proposed"),
        "filled_order_count": statuses.get("filled", 0) + statuses.get("partially_filled", 0),
        "non_fill_order_count": sum(statuses.get(status, 0) for status in ("no_fill", "cancelled", "expired")),
        "requested_stake_total": requested,
        "filled_stake_total": filled,
        "unfilled_stake_total": unfilled,
        "fill_rate_by_requested_stake": filled / requested if requested else None,
        "capacity_reduced_order_count": int(capacity_unfilled > 0),
        "capacity_reduced_unfilled_stake_total": capacity_unfilled,
        "price_cost_bps_values": price_costs or [],
        "market_overround_mean": overround_mean,
        "market_overround_max": overround_mean,
        "market_overround_observations": overround_count,
        "effective_quote_age_seconds_mean": quote_age_mean,
        "effective_quote_age_seconds_max": quote_age_mean,
        "effective_quote_age_observations": quote_age_count,
    }


def profile_row(
    match_id: int,
    pnl: float,
    fills: int,
    hits: int,
    execution: dict,
) -> dict:
    return {
        "match_id": match_id,
        "team_a": "A",
        "team_b": "B",
        "intervals": 40,
        "starting_bankroll": 1000.0,
        "ending_equity": 1000.0 + pnl,
        "realized_pnl": pnl,
        "max_drawdown": abs(min(pnl, 0.0)) / 1000.0,
        "max_drawdown_abs": abs(min(pnl, 0.0)),
        "n_fills": fills,
        "n_hits": hits,
        "hit_rate": hits / fills if fills else None,
        "sentiment_source": "vader",
        "execution": execution,
    }


def synthetic_pairs() -> list[dict]:
    pairs = []
    instant_rows = [
        (
            1,
            -10.0,
            2,
            1,
            execution_summary(
                requested=100.0,
                filled=50.0,
                unfilled=0.0,
                statuses={"filled": 2, "not_proposed": 38},
                price_costs=[0.0],
            ),
        ),
        (
            2,
            5.0,
            2,
            1,
            execution_summary(
                requested=10.0,
                filled=1.0,
                unfilled=0.0,
                statuses={"filled": 2, "not_proposed": 38},
                price_costs=[0.0],
            ),
        ),
    ]
    conservative_rows = [
        (
            1,
            -2.0,
            1,
            0,
            execution_summary(
                requested=100.0,
                filled=40.0,
                unfilled=60.0,
                statuses={"partially_filled": 1, "cancelled": 1, "not_proposed": 38},
                non_fill_reasons={"market-suspended-at-activation": 1},
                price_costs=[100.0],
                capacity_unfilled=60.0,
                quote_age_mean=40.0,
            ),
        ),
        (
            2,
            0.0,
            0,
            0,
            execution_summary(
                requested=0.0,
                filled=0.0,
                unfilled=0.0,
                statuses={"no_fill": 2, "not_proposed": 38},
                non_fill_reasons={"negative-ev-after-execution-costs": 2},
                price_costs=[100.0],
                quote_age_mean=30.0,
            ),
        ),
    ]
    for instant_row, conservative_row in zip(instant_rows, conservative_rows, strict=True):
        match_id = instant_row[0]
        pairs.append(
            {
                "match_id": match_id,
                "error": None,
                "input_equivalence": {
                    "compared_intervals": 40,
                    "instant_intervals": 40,
                    "conservative_intervals": 40,
                    "interval_name_mismatches": 0,
                    "field_mismatches": {
                        "cricket": 0,
                        "window": 0,
                        "market": 0,
                        "sentiment": 0,
                        "signal": 0,
                    },
                    "identical": True,
                },
                "instant": profile_row(*instant_row),
                "conservative": profile_row(*conservative_row),
            }
        )
    return pairs


def synthetic_run() -> dict:
    return {
        "match_ids": [1, 2],
        "match_count": 2,
        "corpus_gaps": [63, 66, 70],
        "pairs": synthetic_pairs(),
        "errors": [],
    }


def test_aggregate_profile_uses_requested_stake_weighted_fill_ratio_and_dispersion():
    aggregate = aggregate_profile(synthetic_pairs(), "instant")

    assert aggregate["matches"] == 2
    assert aggregate["intervals"] == 80
    assert aggregate["fills"] == 4
    assert aggregate["hits"] == 2
    assert aggregate["hit_rate"] == pytest.approx(0.5)
    assert aggregate["execution"]["requested_stake_total"] == pytest.approx(110.0)
    assert aggregate["execution"]["filled_stake_total"] == pytest.approx(51.0)
    assert aggregate["execution"]["fill_rate_by_requested_stake"] == pytest.approx(51.0 / 110.0)
    rates = aggregate["execution"]["order_level_rates"]
    assert rates["denominator_count"] == 4
    assert rates["final_disposition_count"] == 4
    assert rates["status_partition_covers_denominator"] is True
    assert rates["fill_participation"]["numerator_count"] == 4
    assert rates["fill_participation"]["rate"] == 1.0
    assert rates["no_fill"]["rate"] == 0.0
    assert aggregate["per_match_realized_pnl"]["median"] == pytest.approx(-2.5)
    assert aggregate["per_match_realized_pnl"]["min"] == pytest.approx(-10.0)
    assert aggregate["profitable_matches"] == 1
    assert aggregate["losing_matches"] == 1


def test_aggregate_profile_preserves_non_fill_reasons_and_friction_diagnostics():
    aggregate = aggregate_profile(synthetic_pairs(), "conservative")

    assert aggregate["execution"]["status_counts"]["cancelled"] == 1
    assert aggregate["execution"]["status_counts"]["no_fill"] == 2
    assert aggregate["execution"]["non_fill_reasons"] == {
        "market-suspended-at-activation": 1,
        "negative-ev-after-execution-costs": 2,
    }
    assert aggregate["execution"]["capacity_reduced_unfilled_stake_total"] == pytest.approx(60.0)
    assert aggregate["execution"]["price_cost_bps_values"] == [100.0]
    assert aggregate["execution"]["effective_quote_age_seconds_mean"] == pytest.approx(35.0)
    rates = aggregate["execution"]["order_level_rates"]
    assert rates["denominator_count"] == 4
    assert rates["fill_participation"]["numerator_count"] == 1
    assert rates["fill_participation"]["rate"] == pytest.approx(0.25)
    assert rates["no_fill"]["numerator_count"] == 2
    assert rates["no_fill"]["rate"] == pytest.approx(0.5)
    assert rates["cancellation"]["numerator_count"] == 1
    assert rates["cancellation"]["rate"] == pytest.approx(0.25)
    assert rates["expiration"]["numerator_count"] == 0


def test_paired_comparison_is_match_clustered_and_deterministic():
    pairs = synthetic_pairs()
    comparison = paired_execution_comparison(pairs, bootstrap_replicates=200, seed=7)
    repeat = paired_execution_comparison(pairs, bootstrap_replicates=200, seed=7)

    # Conservative-minus-instant per-match deltas are +8 and -5 paper units.
    assert comparison["n_matches"] == 2
    assert comparison["mean_realized_pnl_difference_per_match"] == pytest.approx(1.5)
    assert comparison["positive_matches"] == 1
    assert comparison["negative_matches"] == 1
    assert comparison["zero_matches"] == 0
    assert comparison["mean_fill_count_difference_per_match"] == pytest.approx(-1.5)
    assert comparison == repeat


def test_dispersion_and_bootstrap_edge_cases_are_explicit():
    assert dispersion([])["count"] == 0
    one = bootstrap_mean_interval([2.0], replicates=100)
    assert one["mean"] == 2.0
    assert one["ci_lower"] is None
    with pytest.raises(ValueError, match="at least 100"):
        bootstrap_mean_interval([1.0, 2.0], replicates=99)


def build_synthetic_artifact() -> dict:
    return build_execution_artifact(
        synthetic_run(),
        sentiment="vader",
        starting_bankroll=1000.0,
        jobs=1,
        bootstrap_replicates=200,
        seed=7,
        reproducibility={"corpus_fingerprint": "abc123", "git_commit": "def456", "git_dirty": False},
        generated_at="2026-12-02T00:00:00+00:00",
    )


def test_build_artifact_separates_economics_from_prediction_and_preserves_nulls():
    artifact = build_synthetic_artifact()

    assert artifact["schema"] == "simulated-execution-corpus/v2"
    assert artifact["configuration"]["offline_only"] is True
    assert artifact["configuration"]["trade_gate"] is False
    assert "not executable truth" in artifact["configuration"]["instant_label"]
    assert artifact["input_equivalence"]["identical"] is True
    assert artifact["negative_results"]
    assert any("predictive edge" in row for row in artifact["limitations"])
    assert any("last_update" in row for row in artifact["limitations"])
    assert artifact["errors"] == []
    assert not any("did not fully fill requested stake" in row for row in artifact["negative_results"])
    assert any("not comparable as cross-profile participation" in row for row in artifact["warnings"])
    assert len(artifact["per_match"]) == 2
    assert artifact["per_match"][0]["delta_conservative_minus_instant"]["realized_pnl"] == pytest.approx(8.0)


def test_markdown_report_labels_instant_as_reference_and_reports_required_economics():
    markdown = execution_experiment_markdown(build_synthetic_artifact())

    assert "not executable truth" in markdown
    assert "separate from forecast quality" in markdown
    assert "Conditional fill ratio by requested stake" in markdown
    assert "not valid cross-profile participation evidence" in markdown
    assert "Order-level outcomes on a common proposal denominator" in markdown
    assert "Fill participation" in markdown
    assert "No-fill orders" in markdown
    assert "4/4 (100.0%)" in markdown
    assert "1/4 (25.0%)" in markdown
    assert "2/4 (50.0%)" in markdown
    assert "Cancellations" in markdown
    assert "Expirations" in markdown
    assert "Hit rate" in markdown
    assert "match-cluster bootstrap" in markdown
    assert "Negative and null results preserved" in markdown


def test_write_reports_creates_machine_and_human_artifacts(tmp_path):
    artifact = build_synthetic_artifact()
    paths = write_execution_experiment_reports(artifact, tmp_path, stem="execution-test")

    assert paths["json"].is_file()
    assert paths["markdown"].is_file()
    payload = json.loads(read_artifact_text(paths["json"]))
    assert payload["reproducibility"]["corpus_fingerprint"] == "abc123"
    assert "simulated-execution experiment" in paths["markdown"].read_text(encoding="utf-8")


def test_offline_guard_fails_closed_if_provider_path_is_reached():
    with pytest.raises(RuntimeError, match="offline-only"):
        offline_decide_guard("state", [])
