"""Offline tests for the leak-safe evaluation framework.

The tiny fixtures are synthetic unit-test inputs only. They are never reported
as empirical IPL evidence.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from ipl_sentiment_trading.eval.baselines import (
    BASELINE_REGISTRY,
    DEFAULT_MODEL_KEYS,
    extract_baseline_features,
    make_baseline,
    predict_matches,
)
from ipl_sentiment_trading.eval.experiment import (
    data_quality_summary,
    run_walk_forward_experiment,
)
from ipl_sentiment_trading.eval.leak_safe import (
    EvaluationInterval,
    EvaluationMatch,
    censor_intervals_at_or_after,
    chronological_match_split,
    evaluation_match_from_analysis,
    validate_leak_safe_matches,
    walk_forward_splits,
)
from ipl_sentiment_trading.eval.research_report import (
    experiment_markdown,
    load_experiment_json,
    write_experiment_reports,
)
from ipl_sentiment_trading.eval.stats import (
    PredictionRecord,
    apply_holm_correction,
    calibration_summary,
    holm_adjusted_pvalues,
    paired_comparison,
    summarize_predictions,
)


def _features(outcome: int, *, market: bool = True, text: bool = True) -> dict:
    market_probability = 0.68 if outcome else 0.32
    sentiment_a = 0.45 if outcome else -0.25
    sentiment_b = -0.2 if outcome else 0.35
    return {
        "team_a": "Alpha",
        "team_b": "Beta",
        "innings": 2,
        "batting_team": "Beta",
        "innings_runs": 92,
        "innings_wickets": 3,
        "innings_legal_balls": 62,
        "run_rate": 8.9,
        "dot_ball_pct": 0.31,
        "boundary_ball_pct": 0.14,
        "partnership_runs": 24,
        "partnership_legal_balls": 18,
        "window_runs": 13,
        "window_legal_balls": 8,
        "window_wickets": 0,
        "p_fair_a": market_probability if market else None,
        "overround": 0.051,
        "market_carry_forward": False,
        "sent_mean_a": sentiment_a if text else 0.0,
        "sent_mean_b": sentiment_b if text else 0.0,
        "sent_vol_a": 4 if text else 0,
        "sent_vol_b": 3 if text else 0,
        "sent_eff_a": 3.5 if text else 0.0,
        "sent_eff_b": 2.5 if text else 0.0,
        "sent_match_mean": 0.1,
        "sent_comments_used": 7 if text else 0,
        "signal_quality": 0.7 if text else 0.0,
    }


def tiny_match(
    match_id: int,
    outcome: int | None,
    *,
    quarantined: int = 0,
    market: bool = True,
    text: bool = True,
) -> EvaluationMatch:
    start = datetime(2024, 3, 1, 14) + timedelta(days=match_id)
    intervals = []
    for index in range(2):
        intervals.append(
            EvaluationInterval(
                match_id=match_id,
                name=f"i{index}",
                end_time=start + timedelta(hours=index + 1),
                features=_features(outcome or 0, market=market, text=text),
                comments_used=7 if text else 0,
                comments_quarantined=quarantined if index == 0 else 0,
                market_available=market,
                text_available=text,
                cricket_available=True,
            )
        )
    return EvaluationMatch(
        match_id=match_id,
        start_time=start,
        team_a="Alpha",
        team_b="Beta",
        outcome_a=outcome,  # type: ignore[arg-type]
        intervals=intervals,
    )


def tiny_matches(n: int = 8) -> list[EvaluationMatch]:
    return [tiny_match(index + 1, index % 2) for index in range(n)]


def test_terminal_prediction_occasions_are_censored_explicitly():
    match = tiny_match(1, 1)
    cutoff = match.intervals[-1].end_time
    censored = censor_intervals_at_or_after(match, cutoff, reason="test terminal cutoff")
    assert len(censored.intervals) == len(match.intervals) - 1
    assert "censored 1 terminal interval" in censored.source_notes[-1]


def test_overlapping_match_results_are_not_used_for_training():
    overlapping = tiny_matches(3)
    overlapping[1].start_time = overlapping[0].start_time + timedelta(minutes=30)
    for index, interval in enumerate(overlapping[1].intervals):
        interval.end_time = overlapping[1].start_time + timedelta(hours=index + 1)
    overlapping[2].start_time = overlapping[0].start_time + timedelta(hours=3)
    with pytest.raises(ValueError, match="not enough matches"):
        walk_forward_splits(
            overlapping,
            min_train_matches=1,
            validation_matches=1,
            test_matches=1,
        )


def test_overlap_scan_advances_one_match_until_a_valid_fold_exists():
    matches = tiny_matches(6)
    matches[1].result_available_time = matches[2].start_time + timedelta(hours=1)
    folds = walk_forward_splits(
        matches,
        min_train_matches=2,
        validation_matches=1,
        test_matches=1,
    )
    assert folds
    assert len(folds[0].train) >= 2
    latest_train_result = max(
        m.result_available_time or m.intervals[-1].end_time for m in folds[0].train
    )
    assert latest_train_result < folds[0].validation[0].start_time


def test_analysis_adapter_removes_execution_and_disabled_text():
    from ipl_sentiment_trading.execution import ExecutionAssumptions
    from ipl_sentiment_trading.pipeline.analyze import analyze_match

    result = analyze_match(74, sentiment="none")
    converted = evaluation_match_from_analysis(result)
    row = next(iv for iv in converted.intervals if iv.comments_used > 0)
    assert row.text_available is False
    assert "execution" not in row.features

    traded = analyze_match(
        74,
        sentiment="vader",
        execution=ExecutionAssumptions(
            profile="latency-test",
            decision_latency_seconds=20.0,
        ),
    )
    assert any(
        "execution_events" in interval.live_features
        for interval in traded.intervals
    )
    converted_traded = evaluation_match_from_analysis(traded)
    assert all(
        "execution" not in interval.features
        and "execution_events" not in interval.features
        for interval in converted_traded.intervals
    )


def test_negative_duration_intervals_are_explicitly_quarantined():
    from ipl_sentiment_trading.pipeline.analyze import analyze_match

    result = analyze_match(32, sentiment="none")
    converted = evaluation_match_from_analysis(result)
    assert converted.invalid_intervals_quarantined == 1
    assert len(converted.intervals) == len(result.intervals) - 1
    assert "end_time precedes start_time" in converted.source_notes[-1]


def test_match_44_terminal_proxy_censors_post_result_intervals():
    from ipl_sentiment_trading.eval.corpus import evaluation_match_from_corpus

    uncensored = evaluation_match_from_corpus(44, sentiment="none", censor_post_completion=False)
    censored = evaluation_match_from_corpus(44, sentiment="none", censor_post_completion=True)
    assert len(uncensored.intervals) - len(censored.intervals) == 3
    assert "censored 3 terminal interval" in censored.source_notes[-1]


def test_experiment_runs_without_raw_market_control_selected():
    result = run_walk_forward_experiment(
        tiny_matches(8),
        model_keys=["cricket-state-only", "text-only"],
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
    )
    assert result.models
    assert all(comp.reference_key != "market-only" for comp in result.comparisons)


def test_chronological_split_keeps_whole_matches_together():
    matches = tiny_matches(10)
    split = chronological_match_split(
        matches, train_fraction=0.6, validation_fraction=0.2
    )
    assert [m.match_id for m in split.train] == [1, 2, 3, 4, 5, 6]
    assert [m.match_id for m in split.validation] == [7, 8]
    assert [m.match_id for m in split.test] == [9, 10]
    grouped = {
        match.match_id: group
        for group, rows in (
            ("train", split.train),
            ("validation", split.validation),
            ("test", split.test),
        )
        for match in rows
    }
    assert len(grouped) == len(matches)
    assert all(len(match.intervals) == 2 for match in matches)


def test_walk_forward_folds_are_chronological_and_match_disjoint():
    folds = walk_forward_splits(
        tiny_matches(8),
        min_train_matches=3,
        validation_matches=1,
        test_matches=1,
    )
    assert len(folds) == 4
    for fold in folds:
        train_end = max(match.start_time for match in fold.train)
        validation_start = min(match.start_time for match in fold.validation)
        test_start = min(match.start_time for match in fold.test)
        assert train_end < validation_start < test_start
        train_ids = {m.match_id for m in fold.train}
        validation_ids = {m.match_id for m in fold.validation}
        test_ids = {m.match_id for m in fold.test}
        assert not (train_ids & validation_ids)
        assert not (train_ids & test_ids)
        assert not (validation_ids & test_ids)


def test_input_validation_rejects_result_like_feature_keys():
    match = tiny_match(1, 1)
    match.intervals[0].features["winner_team"] = "Alpha"
    with pytest.raises(ValueError, match="result-like feature key"):
        validate_leak_safe_matches([match])


def test_input_validation_rejects_result_like_pregame_feature_keys():
    match = tiny_match(1, 1)
    match.pregame_features["winner_team"] = "Alpha"
    with pytest.raises(ValueError, match="result-like pregame feature key"):
        validate_leak_safe_matches([match])


def test_baseline_registry_separates_input_modalities():
    assert list(DEFAULT_MODEL_KEYS) == [
        "market-only",
        "calibrated-market-only",
        "cricket-state-only",
        "text-only",
        "cricket+market",
        "cricket+market+text",
    ]
    assert all(key in BASELINE_REGISTRY for key in DEFAULT_MODEL_KEYS)
    assert BASELINE_REGISTRY["market-only"].feature_groups == ("market",)
    assert BASELINE_REGISTRY["text-only"].feature_groups == ("text",)
    assert BASELINE_REGISTRY["cricket+market+text"].feature_groups == (
        "cricket",
        "market",
        "text",
    )


def test_cricket_baseline_features_are_team_a_oriented_and_outcome_independent():
    winning = tiny_match(1, 1)
    losing = tiny_match(2, 0)
    causal_values = {
        "is_pregame": False,
        "is_innings_break": False,
        "current_innings_completion_fraction_lower_bound": 0.5,
        "team_a_current_innings_balls_remaining_signed": -60.0,
        "innings_phase_opening": False,
        "innings_phase_middle": True,
        "innings_phase_late": False,
        "team_a_batting": False,
        "team_a_chasing": False,
        "team_a_innings_runs_signed": -80.0,
        "team_a_run_rate_signed": -8.0,
        "team_a_score_differential": 60,
        "nominal_target_runs": 141,
        "team_a_nominal_target_differential": 61.0,
        "team_a_chase_balls_remaining_signed": -60.0,
        "team_a_nominal_required_run_rate_pressure": -6.1,
        "chase_wickets_in_hand": 5,
        "team_a_chasing_wickets_signed": -5.0,
        "team_a_window_runs_signed": -9.0,
        "team_a_window_wickets_signed": 1.0,
    }
    winning.intervals[0].features.update(causal_values)
    losing.intervals[0].features.update(causal_values)
    winning_row = extract_baseline_features(winning, winning.intervals[0], ("cricket",))
    losing_row = extract_baseline_features(losing, losing.intervals[0], ("cricket",))
    assert winning_row == losing_row
    assert winning_row["cricket_team_a_nominal_target_differential"] == 61.0
    assert winning_row["cricket_team_a_nominal_required_run_rate_pressure"] == -6.1
    assert winning_row["cricket_team_a_chasing_wickets_signed"] == -5.0
    assert "cricket_completion_lower_bound" not in winning_row
    assert winning_row["cricket_team_a_balls_remaining_signed"] == -60.0
    assert winning_row["cricket_team_a_chase_balls_remaining_signed"] == -60.0
    assert winning_row["cricket_team_a_window_runs_signed"] == -9.0
    assert winning_row["cricket_team_a_window_wickets_signed"] == 1.0
    assert "cricket_wickets" not in winning_row


def test_market_baseline_uses_market_probability_and_abstains_when_missing():
    present = tiny_match(1, 1, market=True)
    missing = tiny_match(2, 0, market=False)
    model = make_baseline("market-only").fit([present, missing])
    assert model.predict_interval(present, present.intervals[0]) == pytest.approx(0.68)
    assert model.predict_interval(missing, missing.intervals[0]) is None

    negative_with_market = tiny_match(3, 0, market=True)
    calibrated = make_baseline("calibrated-market-only").fit([present, negative_with_market])
    assert calibrated.fit_diagnostics["fitted"] is True
    assert calibrated.predict_interval(present, present.intervals[0]) is not None
    assert calibrated.predict_interval(missing, missing.intervals[0]) is None


def test_logistic_baseline_fits_offline_and_preserves_missing_modality_abstention():
    matches = tiny_matches(6)
    model = make_baseline("cricket+market+text").fit(matches[:4])
    assert model.fit_diagnostics["fitted"] is True
    assert model.fit_diagnostics["matches_used"] == 4
    predictions = predict_matches(model, matches[4:])
    assert predictions
    assert all(p.probability_a is not None for p in predictions)
    assert all(0.0 <= p.probability_a <= 1.0 for p in predictions if p.probability_a is not None)

    missing_text = tiny_match(99, 1, text=False)
    assert model.predict_interval(missing_text, missing_text.intervals[0]) is None


def test_prediction_summary_and_calibration_expose_coverage_and_abstention():
    predictions = [
        PredictionRecord(model_key="m", match_id=1, interval_name="a", outcome_a=1, probability_a=0.8),
        PredictionRecord(model_key="m", match_id=1, interval_name="b", outcome_a=1, probability_a=None),
        PredictionRecord(model_key="m", match_id=2, interval_name="a", outcome_a=0, probability_a=0.4),
        PredictionRecord(model_key="m", match_id=2, interval_name="b", outcome_a=0, probability_a=0.2),
    ]
    summary = summarize_predictions(predictions)
    assert summary.total_intervals == 4
    assert summary.scored_intervals == 3
    assert summary.abstained_intervals == 1
    assert summary.coverage == pytest.approx(0.75)
    assert summary.scored_matches == 2
    assert summary.match_mean_brier is not None

    bins = calibration_summary(predictions, n_bins=5)
    assert len(bins) == 5
    assert sum(row.n for row in bins) == 3
    assert any(row.observed_rate is not None for row in bins)


def test_paired_comparison_uses_match_clusters_not_interval_count():
    model = []
    reference = []
    for match_id, outcome in ((1, 1), (2, 0)):
        for index in range(2):
            probability = 0.9 if outcome else 0.1
            kwargs = {
                "match_id": match_id,
                "interval_name": f"i{index}",
                "outcome_a": outcome,
            }
            model.append(PredictionRecord(model_key="candidate", probability_a=probability, **kwargs))
            reference.append(PredictionRecord(model_key="market-only", probability_a=0.5, **kwargs))
    comparison = paired_comparison(
        model,
        reference,
        metric="brier",
        bootstrap_replicates=200,
        seed=7,
    )
    assert comparison.n_matches == 2
    assert comparison.n_interval_pairs == 4
    assert comparison.mean_difference < 0
    assert comparison.ci_upper < 0
    assert "Match-level clusters" in comparison.assumptions[0]


def test_holm_correction_controls_multiple_comparisons():
    assert holm_adjusted_pvalues([0.01, 0.04, 0.2]) == pytest.approx([0.03, 0.08, 0.2])
    comparisons = [
        paired_comparison(
            [
                PredictionRecord(model_key="a", match_id=1, interval_name="x", outcome_a=1, probability_a=0.9),
                PredictionRecord(model_key="a", match_id=2, interval_name="x", outcome_a=0, probability_a=0.1),
            ],
            [
                PredictionRecord(model_key="b", match_id=1, interval_name="x", outcome_a=1, probability_a=0.5),
                PredictionRecord(model_key="b", match_id=2, interval_name="x", outcome_a=0, probability_a=0.5),
            ],
            bootstrap_replicates=100,
        )
        for _ in range(2)
    ]
    adjusted = apply_holm_correction(comparisons)
    assert all(row.multiple_comparison_method == "holm" for row in adjusted)
    assert all(row.p_value_holm is not None for row in adjusted)


def test_experiment_runner_schema_reports_and_quarantine_counts(tmp_path):
    matches = tiny_matches(9)
    matches[1] = tiny_match(2, 0, quarantined=3)
    result = run_walk_forward_experiment(
        matches,
        experiment_name="tiny offline fixture",
        min_train_matches=3,
        validation_matches=1,
        test_matches=1,
        bootstrap_replicates=100,
        seed=11,
    )
    assert result.trading_metrics_included is False
    assert len(result.folds) == 5
    assert [model.model_key for model in result.models] == list(DEFAULT_MODEL_KEYS)
    assert result.data_quality.comments_quarantined == 3
    assert result.data_quality.matches_with_quarantined_comments == 1
    assert result.comparisons
    assert any(row.multiple_comparison_method == "holm" for row in result.comparisons)
    assert any("multiple comparisons" in warning.lower() for warning in result.warnings)
    assert all("drawdown" not in row.model_dump_json() for row in result.models)

    markdown = experiment_markdown(result)
    assert "Comments quarantined | 3" in markdown
    assert "Negative and null results" in markdown
    assert "Null and negative-result policy" in markdown
    assert "Fold-level predictive stability" in markdown
    assert "Positive paired score differences" in markdown
    assert "Market only" in markdown
    assert "Cricket + market + text" in markdown

    enriched_report = result.model_copy(
        update={
            "configuration": result.configuration
            | {
                "team_strength_missingness": {
                    "matches_with_team_strength_features": 9,
                    "matches_with_either_team_prior_rate_missing": 2,
                }
            },
            "limitations": ["synthetic limitation"],
        }
    )
    enriched_markdown = experiment_markdown(enriched_report)
    assert "Team-strength missingness" in enriched_markdown
    assert "Matches with either team's prior rate missing | 2" in enriched_markdown
    assert "## Limitations" in enriched_markdown
    assert "synthetic limitation" in enriched_markdown

    paths = write_experiment_reports(result, tmp_path, stem="tiny")
    loaded = load_experiment_json(paths["json"])
    assert loaded.schema_version == result.schema_version
    assert loaded.data_quality.comments_quarantined == 3


def test_data_quality_counts_missing_modalities_and_outcomes():
    matches = [
        tiny_match(1, 1, market=False),
        tiny_match(2, 0, text=False),
        tiny_match(3, None),
    ]
    quality = data_quality_summary(matches)
    assert quality.matches == 3
    assert quality.intervals == 6
    assert quality.matches_missing_outcome == 1
    assert quality.intervals_missing_market == 2
    assert quality.intervals_missing_text == 2
    assert quality.intervals_missing_cricket == 0
