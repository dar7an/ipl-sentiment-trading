"""Offline tests for causal phase-heterogeneity sensitivity analysis."""

from __future__ import annotations

from datetime import timedelta

from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment_with_predictions
from ipl_sentiment_trading.eval.phase_sensitivity import (
    CANONICAL_PHASES,
    PHASE_BREAK_MIXED,
    PHASE_FIRST_INNINGS,
    PHASE_PREGAME,
    PHASE_SECOND_INNINGS,
    build_phase_sensitivity_result,
    causal_phase_label,
    load_phase_sensitivity_json,
    phase_sensitivity_markdown,
    run_phase_sensitivity,
    write_phase_sensitivity_reports,
)
from tests.test_leak_safe_eval import tiny_match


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
