"""Offline tests for causal phase-heterogeneity sensitivity analysis."""

from __future__ import annotations

import hashlib
import math
from datetime import timedelta
from pathlib import Path

import pytest

from ipl_sentiment_trading.artifact_store import compress_artifact_in_place, read_artifact_bytes, read_artifact_text
from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment_with_predictions
from ipl_sentiment_trading.eval.phase_sensitivity import (
    CANONICAL_PHASES,
    PHASE_BREAK_MIXED,
    PHASE_FIRST_INNINGS,
    PHASE_LABEL_RULE,
    PHASE_PREGAME,
    PHASE_SECOND_INNINGS,
    build_phase_sensitivity_from_prediction_artifact,
    build_phase_sensitivity_result,
    build_phase_sensitivity_result_from_labels,
    causal_phase_label,
    load_phase_sensitivity_json,
    phase_labels_for_matches,
    phase_sensitivity_markdown,
    run_phase_sensitivity,
    write_phase_sensitivity_reports,
)
from ipl_sentiment_trading.eval.prediction_artifact import (
    build_walkforward_prediction_artifact,
    load_walkforward_prediction_artifact,
    pooled_predictions_from_artifact,
    reconciliation_errors,
    write_walkforward_prediction_artifact,
)
from ipl_sentiment_trading.eval.research_report import load_experiment_json
from ipl_sentiment_trading.eval.stats import summarize_predictions
from tests.test_leak_safe_eval import tiny_match

FROZEN_PREDICTIONS_PATH = Path(
    "docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json"
)
FROZEN_EXPERIMENT_PATH = Path(
    "docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json"
)


def test_causal_phase_labels_use_boundary_flags_and_innings_state():
    assert causal_phase_label({"is_pregame": True, "innings": 2}) == PHASE_PREGAME
    assert (
        causal_phase_label({"is_pregame": False, "is_innings_break": True, "innings": 2})
        == PHASE_BREAK_MIXED
    )
    assert causal_phase_label({"is_pregame": False, "innings": 0}) == PHASE_FIRST_INNINGS
    assert causal_phase_label({"is_pregame": False, "innings": 1}) == PHASE_FIRST_INNINGS
    assert causal_phase_label({"is_pregame": False, "innings": 2}) == PHASE_SECOND_INNINGS
    assert causal_phase_label({"is_pregame": False, "innings": None}) == "unclassified"


def _phase_match(match_id: int, outcome: int):
    match = tiny_match(match_id, outcome)
    phase_rows = [
        (True, False, 0),
        (False, False, 1),
        (False, True, 1),
        (False, False, 2),
    ]
    intervals = []
    for index, (is_pregame, is_break, innings) in enumerate(phase_rows):
        interval = match.intervals[index % len(match.intervals)].model_copy(deep=True)
        interval.name = f"phase_{index}"
        interval.end_time = match.start_time + timedelta(minutes=15 * (index + 1))
        interval.features["is_pregame"] = is_pregame
        interval.features["is_innings_break"] = is_break
        interval.features["innings"] = innings
        intervals.append(interval)
    match.intervals = intervals
    return match


def _phase_matches(n: int = 8):
    return [_phase_match(index + 1, index % 2) for index in range(n)]


def test_walk_forward_predictions_are_available_without_changing_public_result():
    matches = _phase_matches(6)
    result, predictions = run_walk_forward_experiment_with_predictions(
        matches,
        model_keys=["market-only", "cricket+market", "cricket+market+text"],
        min_train_matches=2,
        validation_matches=1,
        test_matches=1,
        bootstrap_replicates=100,
    )
    assert set(predictions) == set(result.configuration["model_keys"])
    test_match_ids = {match_id for fold in result.folds for match_id in fold.test_match_ids}
    for key, rows in predictions.items():
        model = next(row for row in result.models if row.model_key == key)
        assert len(rows) == model.test.total_intervals
        assert all(row.match_id in test_match_ids for row in rows)


def test_phase_sensitivity_reports_coverage_and_holm_corrected_comparisons(tmp_path):
    result = run_phase_sensitivity(
        _phase_matches(8),
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
        min_matches_for_inference=2,
    )
    assert result.phases == list(CANONICAL_PHASES)
    assert len(result.coverage) == len(CANONICAL_PHASES) * 3
    assert len(result.comparisons) == len(CANONICAL_PHASES) * 2 * 2
    assert len(result.effect_contrasts) == 6 * 2 * 2
    assert all(row.status == "compared" for row in result.comparisons)
    assert all(row.comparison is not None for row in result.comparisons)
    assert all(row.status == "compared" for row in result.effect_contrasts)
    assert all(row.inference is not None for row in result.effect_contrasts)
    assert result.configuration["holm_family_size"] == len(result.comparisons)
    assert result.configuration["effect_contrast_holm_family_size"] == len(result.effect_contrasts)
    assert all(
        row.summary.total_intervals == row.summary.scored_intervals + row.summary.abstained_intervals
        for row in result.coverage
    )
    markdown = phase_sensitivity_markdown(result)
    assert "Coverage and abstention by phase" in markdown
    assert "Joint coverage" in markdown
    assert "Cross-phase effect contrasts" in markdown
    assert "Negative and inconclusive results" in markdown
    paths = write_phase_sensitivity_reports(result, tmp_path, stem="phase-test")
    loaded = load_phase_sensitivity_json(paths["json"])
    assert loaded == result


def test_low_match_support_is_explicitly_inconclusive():
    matches = _phase_matches(8)
    experiment, predictions = run_walk_forward_experiment_with_predictions(
        matches,
        model_keys=["market-only", "cricket+market", "cricket+market+text"],
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
    )
    result = build_phase_sensitivity_result(
        experiment,
        predictions,
        matches,
        min_matches_for_inference=5,
    )
    assert result.comparisons
    assert all(row.status == "insufficient_matches" for row in result.comparisons)
    assert all(row.comparison is None for row in result.comparisons)
    assert all(row.status == "phase_effect_unavailable" for row in result.effect_contrasts)
    assert "inconclusive before inferential comparison" in "\n".join(result.warnings)
    assert "Inconclusive: only" in phase_sensitivity_markdown(result)


def test_degenerate_phase_outcomes_are_explicitly_inconclusive():
    matches = _phase_matches(8)
    experiment, predictions = run_walk_forward_experiment_with_predictions(
        matches,
        model_keys=["market-only", "cricket+market", "cricket+market+text"],
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
    )
    degenerate_predictions = {
        key: [
            row.model_copy(update={"outcome_a": 0}) if row.interval_name == "phase_0" else row
            for row in rows
        ]
        for key, rows in predictions.items()
    }
    result = build_phase_sensitivity_result(
        experiment,
        degenerate_predictions,
        matches,
        min_matches_for_inference=2,
    )
    pregame_rows = [row for row in result.comparisons if row.phase == PHASE_PREGAME]
    assert pregame_rows
    assert all(row.status == "degenerate_outcome" for row in pregame_rows)
    assert all(row.comparison is None for row in pregame_rows)
    pregame_contrasts = [
        row for row in result.effect_contrasts if PHASE_PREGAME in (row.phase, row.reference_phase)
    ]
    assert pregame_contrasts
    assert all(row.status == "phase_effect_unavailable" for row in pregame_contrasts)


def test_unknown_phase_labels_fail_instead_of_silently_dropping_rows():
    matches = _phase_matches(8)
    experiment, predictions = run_walk_forward_experiment_with_predictions(
        matches,
        model_keys=["market-only", "cricket+market", "cricket+market+text"],
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
    )
    labels = phase_labels_for_matches(matches)
    labels[next(iter(labels))] = "first-innings"
    with pytest.raises(ValueError, match="unknown causal phase labels"):
        build_phase_sensitivity_result_from_labels(
            experiment,
            predictions,
            labels,
            {match.match_id: match.outcome_a for match in matches},
            min_matches_for_inference=2,
        )


def test_prediction_artifact_roundtrip_regenerates_tiny_phase_result(tmp_path):
    matches = _phase_matches(8)
    experiment, predictions = run_walk_forward_experiment_with_predictions(
        matches,
        model_keys=["market-only", "cricket+market", "cricket+market+text"],
        min_train_matches=3,
        validation_matches=1,
        test_matches=2,
        bootstrap_replicates=100,
    )
    artifact = build_walkforward_prediction_artifact(
        experiment,
        predictions,
        phase_labels_for_matches(matches),
        phase_label_rule=PHASE_LABEL_RULE,
    )
    path = write_walkforward_prediction_artifact(artifact, tmp_path / "predictions.json")
    compressed = compress_artifact_in_place(path, force_compress=True)
    assert compressed.name == "predictions.json.gz"
    loaded = load_walkforward_prediction_artifact(path)
    assert loaded == artifact
    assert load_walkforward_prediction_artifact(compressed) == artifact
    assert reconciliation_errors(loaded, experiment) == []

    direct = build_phase_sensitivity_result(
        experiment,
        predictions,
        matches,
        min_matches_for_inference=2,
    )
    regenerated = build_phase_sensitivity_from_prediction_artifact(
        loaded,
        min_matches_for_inference=2,
    )
    assert regenerated.coverage == direct.coverage
    assert regenerated.comparisons == direct.comparisons
    assert regenerated.effect_contrasts == direct.effect_contrasts
    assert regenerated.phase_support == direct.phase_support


def _assert_summary_close(actual, expected):
    for field in (
        "total_matches",
        "scored_matches",
        "total_intervals",
        "scored_intervals",
        "abstained_intervals",
    ):
        assert getattr(actual, field) == getattr(expected, field)
    for field in (
        "coverage",
        "interval_brier",
        "interval_log_loss",
        "match_mean_brier",
        "match_mean_log_loss",
    ):
        left = getattr(actual, field)
        right = getattr(expected, field)
        assert (left is None) == (right is None)
        if left is not None:
            assert math.isclose(left, right, rel_tol=0.0, abs_tol=1e-12)


def test_frozen_prediction_artifact_reconciles_and_regresses_key_statistics():
    artifact = load_walkforward_prediction_artifact(FROZEN_PREDICTIONS_PATH)
    reference = load_experiment_json(FROZEN_EXPERIMENT_PATH)
    assert artifact.source_experiment_artifact == str(FROZEN_EXPERIMENT_PATH)
    assert artifact.source_experiment_sha256 == hashlib.sha256(
        read_artifact_bytes(FROZEN_EXPERIMENT_PATH)
    ).hexdigest()
    assert reconciliation_errors(artifact, reference) == []
    assert len(artifact.interval_predictions) == 2123
    assert sum(row.phase == PHASE_PREGAME for row in artifact.interval_predictions) == 86
    assert sum(row.phase == PHASE_FIRST_INNINGS for row in artifact.interval_predictions) == 1064
    assert sum(row.phase == PHASE_BREAK_MIXED for row in artifact.interval_predictions) == 139
    assert sum(row.phase == PHASE_SECOND_INNINGS for row in artifact.interval_predictions) == 834

    pooled = pooled_predictions_from_artifact(artifact)
    reference_models = {model.model_key: model for model in reference.models}
    for model_key, rows in pooled.items():
        _assert_summary_close(summarize_predictions(rows), reference_models[model_key].test)

    result = build_phase_sensitivity_from_prediction_artifact(artifact)
    coverage = {
        (row.phase, row.model_key): row.summary for row in result.coverage
    }
    expected_coverage = {
        (PHASE_PREGAME, "market-only"): (44, 86),
        (PHASE_PREGAME, "cricket+market"): (0, 86),
        (PHASE_FIRST_INNINGS, "cricket+market+text"): (892, 1064),
        (PHASE_BREAK_MIXED, "cricket+market+text"): (125, 139),
        (PHASE_SECOND_INNINGS, "cricket+market+text"): (727, 834),
    }
    for key, (scored, total) in expected_coverage.items():
        assert coverage[key].scored_intervals == scored
        assert coverage[key].total_intervals == total

    comparisons = {
        (row.phase, row.model_key, row.reference_key, row.metric): row
        for row in result.comparisons
    }
    pregame = comparisons[
        (PHASE_PREGAME, "cricket+market+text", "cricket+market", "brier")
    ]
    assert pregame.status == "no_paired_predictions"
    assert pregame.comparison is None

    second_brier = comparisons[
        (PHASE_SECOND_INNINGS, "cricket+market", "market-only", "brier")
    ].comparison
    assert second_brier is not None
    assert math.isclose(second_brier.mean_difference, 0.03714257182626181, abs_tol=1e-12)
    assert math.isclose(second_brier.ci_lower, 0.013320625213659652, abs_tol=1e-12)
    assert math.isclose(second_brier.ci_upper, 0.05667494303389019, abs_tol=1e-12)
    assert math.isclose(second_brier.p_value, 0.001999600079984003, abs_tol=1e-12)
    assert math.isclose(second_brier.p_value_holm, 0.021995600879824034, abs_tol=1e-12)

    second_log = comparisons[
        (PHASE_SECOND_INNINGS, "cricket+market", "market-only", "log_loss")
    ].comparison
    assert second_log is not None
    assert math.isclose(second_log.mean_difference, 0.11437320092825964, abs_tol=1e-12)
    assert math.isclose(second_log.p_value_holm, 0.007198560287942411, abs_tol=1e-12)

    text_rows = [
        row.comparison
        for row in result.comparisons
        if row.model_key == "cricket+market+text" and row.comparison is not None
    ]
    assert len(text_rows) == 6
    assert all(row.p_value_holm == 1.0 for row in text_rows)
    assert all(row.mean_difference > 0 for row in text_rows)
    assert sum(row.status != "compared" for row in result.comparisons) == 4
    assert sum(row.status != "compared" for row in result.effect_contrasts) == 12


def test_phase_sensitivity_from_artifact_cli_is_offline_and_writes_reports(tmp_path, monkeypatch):
    from ipl_sentiment_trading.cli import main

    monkeypatch.setenv("IPL_DATA_DIR", str(tmp_path / "missing-corpus"))
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "phase-sensitivity-from-artifact",
                "--input",
                str(FROZEN_PREDICTIONS_PATH),
                "--reference-artifact",
                str(FROZEN_EXPERIMENT_PATH),
                "--output-dir",
                str(tmp_path),
                "--stem",
                "cli-phase-regression",
            ]
        )
    assert exc.value.code == 0
    result = load_phase_sensitivity_json(tmp_path / "cli-phase-regression.json")
    assert (tmp_path / "cli-phase-regression.md").exists()
    assert result.configuration["regeneration_method"] == (
        "frozen interval-level walk-forward predictions; no model refitting"
    )
    assert result.configuration["regeneration_command"].startswith(
        "ipl-analyze phase-sensitivity-from-artifact"
    )
    row = next(
        item
        for item in result.comparisons
        if item.phase == PHASE_SECOND_INNINGS
        and item.model_key == "cricket+market"
        and item.reference_key == "market-only"
        and item.metric == "brier"
    )
    assert row.comparison is not None
    assert math.isclose(row.comparison.mean_difference, 0.03714257182626181, abs_tol=1e-12)
    assert math.isclose(row.comparison.p_value_holm, 0.021995600879824034, abs_tol=1e-12)


def test_phase_sensitivity_from_artifact_cli_rejects_reference_hash_mismatch(tmp_path, capsys):
    from ipl_sentiment_trading.cli import main

    altered_reference = tmp_path / "altered-reference.json"
    altered_reference.write_text(
        read_artifact_text(FROZEN_EXPERIMENT_PATH) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "phase-sensitivity-from-artifact",
                "--input",
                str(FROZEN_PREDICTIONS_PATH),
                "--reference-artifact",
                str(altered_reference),
                "--output-dir",
                str(tmp_path),
            ]
        )
    assert exc.value.code == 1
    assert "source experiment sha256 differs" in capsys.readouterr().err
