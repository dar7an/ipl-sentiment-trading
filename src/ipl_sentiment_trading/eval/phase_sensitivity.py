"""Phase-heterogeneity sensitivity analysis for walk-forward predictions.

Phases are causal end-of-interval boundary labels derived only from flags and
cricket state already present in leak-guarded live features.  They are not
learned from outcomes or future match information.  The statistical unit
remains the match: phase filtering changes which prediction occasions are
summarized, but inference still aggregates interval score differences within
matches before bootstrap or sign-flip inference.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ipl_sentiment_trading.artifact_store import read_artifact_text, write_artifact_text
from ipl_sentiment_trading.eval.experiment import (
    DataQualitySummary,
    ExperimentResult,
    run_walk_forward_experiment_with_predictions,
)
from ipl_sentiment_trading.eval.leak_safe import EvaluationMatch
from ipl_sentiment_trading.eval.prediction_artifact import (
    WalkForwardPredictionArtifact,
    outcomes_from_artifact,
    phase_labels_from_artifact,
    pooled_predictions_from_artifact,
)
from ipl_sentiment_trading.eval.stats import (
    ClusterInference,
    PairedComparison,
    PredictionRecord,
    PredictiveScoreSummary,
    apply_holm_correction,
    cluster_mean_inference,
    holm_adjusted_pvalues,
    multiple_comparison_warning,
    paired_comparison,
    paired_score_differences_by_match,
    summarize_predictions,
)

PHASE_PREGAME = "pregame"
PHASE_FIRST_INNINGS = "first_innings"
PHASE_BREAK_MIXED = "innings_break_mixed"
PHASE_SECOND_INNINGS = "second_innings"
PHASE_UNCLASSIFIED = "unclassified"
CANONICAL_PHASES = (
    PHASE_PREGAME,
    PHASE_FIRST_INNINGS,
    PHASE_BREAK_MIXED,
    PHASE_SECOND_INNINGS,
)
PHASE_LABELS = {
    PHASE_PREGAME: "Pregame",
    PHASE_FIRST_INNINGS: "First innings",
    PHASE_BREAK_MIXED: "Innings break / mixed",
    PHASE_SECOND_INNINGS: "Second innings",
    PHASE_UNCLASSIFIED: "Unclassified",
}
PHASE_MODEL_KEYS = (
    "market-only",
    "cricket+market",
    "cricket+market+text",
)
PHASE_COMPARISON_PAIRS = (
    ("cricket+market+text", "cricket+market"),
    ("cricket+market", "market-only"),
)
PHASE_METRICS = ("brier", "log_loss")

PHASE_LABEL_RULE = (
    "End-of-interval causal label: pregame if is_pregame; otherwise innings_break_mixed "
    "if is_innings_break; otherwise first_innings when innings is 0 or 1; otherwise "
    "second_innings when innings is 2. Innings-0 rows after the pregame flag are retained "
    "in first_innings because they are non-pregame rows before any causal ball or innings-break "
    "state is visible."
)

PHASE_ASSUMPTIONS = [
    "Phase labels use only interval-boundary flags and cumulative cricket state already present in live features.",
    "The innings_break_mixed phase pools pure innings-break rows and boundary rows that span the innings change.",
    "Phase filtering occurs only after the chronological train/validation/test walk-forward predictions are fixed.",
    (
        "Paired phase comparisons condition on intervals where both models scored; "
        "coverage selection can therefore be informative and is reported separately."
    ),
    (
        "Cross-phase contrasts condition on matches with estimable paired effects in both phases; "
        "match-overlap counts are reported because that intersection can also be informative."
    ),
]

PHASE_LIMITATIONS = [
    "This is a sensitivity analysis of one 71-match IPL season, not a confirmatory multi-season estimate.",
    "Phase cells remain small after chronological holdout, so even match-clustered uncertainty is wide.",
    (
        "A statistically null phase comparison means insufficient evidence in that phase, "
        "not proof of no incremental value."
    ),
    (
        "The frozen feed lacks official reduced-over allocations and exact match-completion timestamps; "
        "terminal censoring and phase timing use documented proxies."
    ),
    (
        "The analysis does not estimate interactions in a single regression model; "
        "it stratifies frozen out-of-sample predictions by causal boundary phase."
    ),
    (
        "Under the frozen modality rule, cricket-based models abstain on pregame rows because "
        "cricket availability requires a visible innings; pregame incremental comparisons are "
        "therefore structurally inconclusive unless that baseline definition is changed."
    ),
    (
        "Phases contribute different numbers of intervals and missingness patterns, so per-match "
        "phase effects have different precision; the unweighted cross-phase contrast is a "
        "match-clustered sensitivity estimand, not a fully efficient interaction regression."
    ),
    (
        "Innings-0 non-pregame rows reflect ball-feed visibility lag and are grouped with first "
        "innings by elimination; they do not prove that the first delivery had already occurred."
    ),
    (
        "The aggregate frozen walk-forward JSON does not contain interval-level predictions; "
        "regeneration without refitting requires the companion frozen prediction-panel artifact, "
        "which is reconciled against the aggregate experiment before use."
    ),
]


class FoldSplitSummary(BaseModel):
    """Chronological train/validation/test membership for one walk-forward fold."""

    model_config = ConfigDict(extra="forbid")

    fold_index: int
    train_match_ids: list[int]
    validation_match_ids: list[int]
    test_match_ids: list[int]


class PhaseSupport(BaseModel):
    """How many held-out matches and intervals occupy a phase."""

    model_config = ConfigDict(extra="forbid")

    phase: str
    label: str
    total_matches: int
    total_intervals: int
    outcome_match_counts: dict[str, int]


class PhaseCoverage(BaseModel):
    """Coverage and predictive summary for one model within one phase."""

    model_config = ConfigDict(extra="forbid")

    phase: str
    model_key: str
    summary: PredictiveScoreSummary


class PhaseComparisonResult(BaseModel):
    """One phase/metric paired comparison or an explicit inconclusive record."""

    model_config = ConfigDict(extra="forbid")

    phase: str
    model_key: str
    reference_key: str
    metric: Literal["brier", "log_loss"]
    status: Literal[
        "compared",
        "insufficient_matches",
        "degenerate_outcome",
        "no_paired_predictions",
        "not_estimable",
    ]
    reason: str | None = None
    total_intervals: int
    paired_intervals: int
    joint_coverage: float
    comparison: PairedComparison | None = None


class PhaseEffectContrast(BaseModel):
    """Contrast of a paired model effect between two causal phases.

    The estimand is phase effect minus reference-phase effect within matches
    that support both sides of the contrast.  Positive values mean the
    candidate model's relative proper-score disadvantage is larger in ``phase``
    than in ``reference_phase``.
    """

    model_config = ConfigDict(extra="forbid")

    phase: str
    reference_phase: str
    model_key: str
    reference_key: str
    metric: Literal["brier", "log_loss"]
    status: Literal[
        "compared",
        "insufficient_matches",
        "degenerate_outcome",
        "phase_effect_unavailable",
        "not_estimable",
    ]
    reason: str | None = None
    phase_matches: int
    reference_phase_matches: int
    paired_matches: int
    phase_paired_intervals: int
    reference_phase_paired_intervals: int
    inference: ClusterInference | None = None
    p_value_holm: float | None = None
    multiple_comparison_method: str = "none"
    significant_at_0_05: bool | None = None


class PhaseSensitivityResult(BaseModel):
    """Serializable phase sensitivity record preserving null/inconclusive outcomes."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "phase-heterogeneity/v1"
    experiment_name: str
    generated_at: datetime
    source_experiment_name: str
    n_matches: int
    n_walkforward_folds: int
    test_match_ids: list[int]
    folds: list[FoldSplitSummary]
    phases: list[str]
    model_keys: list[str]
    comparison_pairs: list[list[str]]
    min_matches_for_inference: int
    data_quality: DataQualitySummary
    phase_support: list[PhaseSupport]
    coverage: list[PhaseCoverage]
    comparisons: list[PhaseComparisonResult]
    effect_contrasts: list[PhaseEffectContrast]
    warnings: list[str]
    assumptions: list[str]
    limitations: list[str] = Field(default_factory=list)
    configuration: dict[str, Any] = Field(default_factory=dict)


def causal_phase_label(features: dict[str, Any]) -> str:
    """Derive a conservative phase label from point-in-time live features.

    ``innings_break_mixed`` deliberately takes precedence over the numeric
    innings counter because the frozen flag can remain set on a mixed boundary
    interval even after second-innings deliveries have become visible.
    """

    if bool(features.get("is_pregame")):
        return PHASE_PREGAME
    if bool(features.get("is_innings_break")):
        return PHASE_BREAK_MIXED
    innings_raw = features.get("innings")
    try:
        innings = int(innings_raw)
    except (TypeError, ValueError):
        return PHASE_UNCLASSIFIED
    if innings in (0, 1):
        return PHASE_FIRST_INNINGS
    if innings == 2:
        return PHASE_SECOND_INNINGS
    return PHASE_UNCLASSIFIED


def phase_labels_for_matches(
    matches: list[EvaluationMatch],
) -> dict[tuple[int, str], str]:
    """Map every evaluation interval to its causal phase without dropping rows."""

    labels: dict[tuple[int, str], str] = {}
    for match in matches:
        for interval in match.intervals:
            key = (match.match_id, interval.name)
            if key in labels:
                raise ValueError(f"duplicate interval key {key}")
            labels[key] = causal_phase_label(interval.features)
    return labels


def _phase_rows(
    predictions: list[PredictionRecord],
    labels: dict[tuple[int, str], str],
    phase: str,
) -> list[PredictionRecord]:
    rows = []
    for prediction in predictions:
        key = (prediction.match_id, prediction.interval_name)
        if key not in labels:
            raise ValueError(f"prediction {key} has no phase label")
        if labels[key] == phase:
            rows.append(prediction)
    return rows


def _jointly_scored(
    model_predictions: list[PredictionRecord],
    reference_predictions: list[PredictionRecord],
) -> tuple[int, set[int]]:
    model_map = {
        (p.match_id, p.interval_name): p
        for p in model_predictions
        if p.probability_a is not None
    }
    reference_map = {
        (p.match_id, p.interval_name): p
        for p in reference_predictions
        if p.probability_a is not None
    }
    common_keys = sorted(set(model_map) & set(reference_map))
    outcomes = {model_map[key].outcome_a for key in common_keys}
    return len(common_keys), outcomes


def build_phase_sensitivity_result_from_labels(
    experiment: ExperimentResult,
    pooled_predictions: dict[str, list[PredictionRecord]],
    labels: dict[tuple[int, str], str],
    outcome_by_id: dict[int, int | None],
    *,
    min_matches_for_inference: int = 12,
    comparison_pairs: tuple[tuple[str, str], ...] = PHASE_COMPARISON_PAIRS,
    sentiment_label: str = "VADER",
) -> PhaseSensitivityResult:
    """Stratify pooled test predictions using explicit causal labels and outcomes."""

    if min_matches_for_inference < 2:
        raise ValueError("min_matches_for_inference must be at least 2")
    observed_phases = set(labels.values())
    unknown_phases = sorted(observed_phases - {*CANONICAL_PHASES, PHASE_UNCLASSIFIED})
    if unknown_phases:
        raise ValueError(f"unknown causal phase labels: {unknown_phases}")
    phases = list(CANONICAL_PHASES)
    if PHASE_UNCLASSIFIED in observed_phases:
        phases.append(PHASE_UNCLASSIFIED)
    model_keys = list(experiment.configuration["model_keys"])
    missing_models = sorted({key for pair in comparison_pairs for key in pair} - set(model_keys))
    if missing_models:
        raise ValueError(f"comparison models absent from experiment: {missing_models}")

    prediction_match_ids = {
        prediction.match_id
        for rows in pooled_predictions.values()
        for prediction in rows
    }
    support: list[PhaseSupport] = []
    coverage: list[PhaseCoverage] = []
    predictions_by_phase: dict[tuple[str, str], list[PredictionRecord]] = {}
    for phase in phases:
        phase_match_ids = {
            match_id
            for (match_id, _interval_name), label in labels.items()
            if label == phase and match_id in prediction_match_ids
        }
        outcome_counts = {"0": 0, "1": 0, "unknown": 0}
        for match_id in phase_match_ids:
            outcome = outcome_by_id.get(match_id)
            outcome_counts["unknown" if outcome is None else str(outcome)] += 1
        phase_interval_count = sum(
            1
            for (match_id, _interval_name), label in labels.items()
            if label == phase and match_id in phase_match_ids
        )
        support.append(
            PhaseSupport(
                phase=phase,
                label=PHASE_LABELS[phase],
                total_matches=len(phase_match_ids),
                total_intervals=phase_interval_count,
                outcome_match_counts=outcome_counts,
            )
        )
        for model_key in model_keys:
            rows = _phase_rows(pooled_predictions[model_key], labels, phase)
            predictions_by_phase[(phase, model_key)] = rows
            coverage.append(
                PhaseCoverage(
                    phase=phase,
                    model_key=model_key,
                    summary=summarize_predictions(rows),
                )
            )

    comparisons: list[PhaseComparisonResult] = []
    effect_values: dict[tuple[str, str, str, str], dict[int, float]] = {}
    for phase in phases:
        for model_key, reference_key in comparison_pairs:
            for metric in PHASE_METRICS:
                model_rows = predictions_by_phase[(phase, model_key)]
                reference_rows = predictions_by_phase[(phase, reference_key)]
                total_intervals = len(model_rows)
                paired_count, outcomes = _jointly_scored(model_rows, reference_rows)
                joint_coverage = paired_count / total_intervals if total_intervals else 0.0
                status: str = "compared"
                reason = None
                comparison = None
                if paired_count == 0:
                    status = "no_paired_predictions"
                    reason = "the two models share no non-abstained predictions in this phase"
                elif len(outcomes) < 2:
                    status = "degenerate_outcome"
                    reason = "paired rows in this phase contain only one outcome class"
                else:
                    try:
                        candidate_comparison = paired_comparison(
                            model_rows,
                            reference_rows,
                            metric=metric,  # type: ignore[arg-type]
                            bootstrap_replicates=int(experiment.configuration["bootstrap_replicates"]),
                            confidence_level=float(experiment.configuration["confidence_level"]),
                            seed=int(experiment.configuration["seed"]),
                        )
                    except ValueError as exc:
                        status = "not_estimable"
                        reason = str(exc)
                    else:
                        if candidate_comparison.n_matches < min_matches_for_inference:
                            status = "insufficient_matches"
                            reason = (
                                f"only {candidate_comparison.n_matches} held-out matches have paired rows; "
                                f"minimum is {min_matches_for_inference}"
                            )
                        else:
                            comparison = candidate_comparison
                            effect_values[(phase, model_key, reference_key, metric)], _ = (
                                paired_score_differences_by_match(
                                    model_rows,
                                    reference_rows,
                                    metric=metric,  # type: ignore[arg-type]
                                )
                            )
                comparisons.append(
                    PhaseComparisonResult(
                        phase=phase,
                        model_key=model_key,
                        reference_key=reference_key,
                        metric=metric,  # type: ignore[arg-type]
                        status=status,  # type: ignore[arg-type]
                        reason=reason,
                        total_intervals=total_intervals,
                        paired_intervals=paired_count,
                        joint_coverage=joint_coverage,
                        comparison=comparison,
                    )
                )

    compared_indexes = [
        index for index, row in enumerate(comparisons) if row.comparison is not None
    ]
    corrected = apply_holm_correction(
        [comparisons[index].comparison for index in compared_indexes]  # type: ignore[misc]
    )
    for index, corrected_comparison in zip(compared_indexes, corrected, strict=True):
        comparisons[index] = comparisons[index].model_copy(
            update={"comparison": corrected_comparison}
        )

    comparison_lookup = {
        (row.phase, row.model_key, row.reference_key, row.metric): row for row in comparisons
    }
    effect_contrasts: list[PhaseEffectContrast] = []
    contrast_phase_pairs = tuple(combinations(phases, 2))
    for phase, reference_phase in contrast_phase_pairs:
        for model_key, reference_key in comparison_pairs:
            for metric in PHASE_METRICS:
                key_a = (phase, model_key, reference_key, metric)
                key_b = (reference_phase, model_key, reference_key, metric)
                row_a = comparison_lookup[key_a]
                row_b = comparison_lookup[key_b]
                phase_matches = row_a.comparison.n_matches if row_a.comparison is not None else 0
                reference_matches = row_b.comparison.n_matches if row_b.comparison is not None else 0
                phase_intervals = (
                    row_a.comparison.n_interval_pairs if row_a.comparison is not None else row_a.paired_intervals
                )
                reference_intervals = (
                    row_b.comparison.n_interval_pairs if row_b.comparison is not None else row_b.paired_intervals
                )
                status = "compared"
                reason = None
                inference = None
                paired_matches = 0
                if row_a.status != "compared" or row_b.status != "compared":
                    status = "phase_effect_unavailable"
                    reason = (
                        "at least one phase-specific effect was inconclusive, so the cross-phase "
                        "contrast is not estimable"
                    )
                else:
                    effects_a = effect_values.get(key_a)
                    effects_b = effect_values.get(key_b)
                    if effects_a is None or effects_b is None:
                        status = "not_estimable"
                        reason = "phase effect values were unavailable despite a completed comparison"
                    else:
                        common_matches = sorted(set(effects_a) & set(effects_b))
                        paired_matches = len(common_matches)
                        outcome_classes = {outcome_by_id.get(match_id) for match_id in common_matches}
                        if paired_matches < min_matches_for_inference:
                            status = "insufficient_matches"
                            reason = (
                                f"only {paired_matches} held-out matches support both phases; "
                                f"minimum is {min_matches_for_inference}"
                            )
                        elif len(outcome_classes) < 2:
                            status = "degenerate_outcome"
                            reason = "matches supporting both phases contain only one outcome class"
                        else:
                            cluster_values = [
                                effects_a[match_id] - effects_b[match_id]
                                for match_id in common_matches
                            ]
                            inference = cluster_mean_inference(
                                cluster_values,
                                bootstrap_replicates=int(experiment.configuration["bootstrap_replicates"]),
                                confidence_level=float(experiment.configuration["confidence_level"]),
                                seed=int(experiment.configuration["seed"]),
                            )
                effect_contrasts.append(
                    PhaseEffectContrast(
                        phase=phase,
                        reference_phase=reference_phase,
                        model_key=model_key,
                        reference_key=reference_key,
                        metric=metric,  # type: ignore[arg-type]
                        status=status,  # type: ignore[arg-type]
                        reason=reason,
                        phase_matches=phase_matches,
                        reference_phase_matches=reference_matches,
                        paired_matches=paired_matches,
                        phase_paired_intervals=phase_intervals,
                        reference_phase_paired_intervals=reference_intervals,
                        inference=inference,
                        significant_at_0_05=(
                            inference.p_value < 0.05 if inference is not None else None
                        ),
                    )
                )

    contrast_indexes = [
        index for index, row in enumerate(effect_contrasts) if row.inference is not None
    ]
    adjusted_contrast_pvalues = holm_adjusted_pvalues(
        [effect_contrasts[index].inference.p_value for index in contrast_indexes]  # type: ignore[union-attr]
    )
    contrast_method = "holm" if len(contrast_indexes) > 1 else "none"
    for index, adjusted_p in zip(contrast_indexes, adjusted_contrast_pvalues, strict=True):
        row = effect_contrasts[index]
        raw_p = row.inference.p_value if row.inference is not None else 1.0
        effect_contrasts[index] = row.model_copy(
            update={
                "p_value_holm": adjusted_p,
                "multiple_comparison_method": contrast_method,
                "significant_at_0_05": (
                    adjusted_p < 0.05 if contrast_method == "holm" else raw_p < 0.05
                ),
            }
        )

    warnings = list(experiment.warnings)
    inconclusive = sum(1 for row in comparisons if row.status != "compared")
    if inconclusive:
        warnings.append(
            f"{inconclusive} planned phase/metric comparisons were inconclusive before inferential comparison"
        )
    comparison_warning = multiple_comparison_warning(len(compared_indexes))
    if comparison_warning:
        warnings.append(
            comparison_warning.replace(
                "paired comparisons were performed",
                "phase-stratified paired comparisons were performed",
            )
        )
    inconclusive_contrasts = sum(1 for row in effect_contrasts if row.status != "compared")
    if inconclusive_contrasts:
        warnings.append(
            f"{inconclusive_contrasts} planned cross-phase effect contrasts were inconclusive "
            "before inferential comparison"
        )
    contrast_warning = multiple_comparison_warning(len(contrast_indexes))
    if contrast_warning:
        warnings.append(
            contrast_warning.replace(
                "paired comparisons were performed",
                "cross-phase effect contrasts were performed",
            )
        )
    if PHASE_UNCLASSIFIED in phases:
        warnings.append("unclassified causal phase rows were retained and reported rather than silently dropped")

    return PhaseSensitivityResult(
        experiment_name=(
            "frozen IPL 2024 phase-heterogeneity sensitivity analysis "
            f"({sentiment_label}, terminal-censored walk-forward)"
        ),
        generated_at=datetime.now(UTC),
        source_experiment_name=experiment.experiment_name,
        n_matches=experiment.n_matches,
        n_walkforward_folds=len(experiment.folds),
        test_match_ids=sorted(
            {match_id for fold in experiment.folds for match_id in fold.test_match_ids}
        ),
        folds=[
            FoldSplitSummary(
                fold_index=fold.fold_index,
                train_match_ids=list(fold.train_match_ids),
                validation_match_ids=list(fold.validation_match_ids),
                test_match_ids=list(fold.test_match_ids),
            )
            for fold in experiment.folds
        ],
        phases=phases,
        model_keys=model_keys,
        comparison_pairs=[list(pair) for pair in comparison_pairs],
        min_matches_for_inference=min_matches_for_inference,
        data_quality=experiment.data_quality,
        phase_support=support,
        coverage=coverage,
        comparisons=comparisons,
        effect_contrasts=effect_contrasts,
        warnings=warnings,
        assumptions=[*experiment.assumptions, *PHASE_ASSUMPTIONS],
        limitations=[*experiment.limitations, *PHASE_LIMITATIONS],
        configuration={
            "walkforward": experiment.configuration,
            "phase_label_rule": PHASE_LABEL_RULE,
            "comparison_pairs": [list(pair) for pair in comparison_pairs],
            "metrics": list(PHASE_METRICS),
            "holm_family_size": len(compared_indexes),
            "effect_contrast_phase_pairs": [list(pair) for pair in contrast_phase_pairs],
            "effect_contrast_holm_family_size": len(contrast_indexes),
        },
    )


def build_phase_sensitivity_result(
    experiment: ExperimentResult,
    pooled_predictions: dict[str, list[PredictionRecord]],
    matches: list[EvaluationMatch],
    *,
    min_matches_for_inference: int = 12,
    comparison_pairs: tuple[tuple[str, str], ...] = PHASE_COMPARISON_PAIRS,
    sentiment_label: str = "VADER",
) -> PhaseSensitivityResult:
    """Stratify pooled walk-forward test predictions by causal match phase."""

    return build_phase_sensitivity_result_from_labels(
        experiment,
        pooled_predictions,
        phase_labels_for_matches(matches),
        {match.match_id: match.outcome_a for match in matches},
        min_matches_for_inference=min_matches_for_inference,
        comparison_pairs=comparison_pairs,
        sentiment_label=sentiment_label,
    )


def build_phase_sensitivity_from_prediction_artifact(
    artifact: WalkForwardPredictionArtifact,
    *,
    min_matches_for_inference: int = 12,
    comparison_pairs: tuple[tuple[str, str], ...] = PHASE_COMPARISON_PAIRS,
    sentiment_label: str = "VADER",
) -> PhaseSensitivityResult:
    """Regenerate phase sensitivity from frozen predictions without refitting models."""

    return build_phase_sensitivity_result_from_labels(
        artifact.experiment,
        pooled_predictions_from_artifact(artifact),
        phase_labels_from_artifact(artifact),
        outcomes_from_artifact(artifact),
        min_matches_for_inference=min_matches_for_inference,
        comparison_pairs=comparison_pairs,
        sentiment_label=sentiment_label,
    )


def run_phase_sensitivity_with_predictions(
    matches: list[EvaluationMatch],
    *,
    experiment_name: str = (
        "frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=True)"
    ),
    model_keys: list[str] | None = None,
    min_train_matches: int = 20,
    validation_matches: int = 5,
    test_matches: int = 5,
    bootstrap_replicates: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 202412,
    calibration_bins: int = 10,
    min_matches_for_inference: int = 12,
    sentiment_label: str = "VADER",
    limitations: list[str] | None = None,
) -> tuple[PhaseSensitivityResult, ExperimentResult, dict[str, list[PredictionRecord]]]:
    """Run walk-forward machinery and expose the fixed predictions it stratifies."""

    experiment, pooled_predictions = run_walk_forward_experiment_with_predictions(
        matches,
        experiment_name=experiment_name,
        model_keys=list(model_keys or PHASE_MODEL_KEYS),
        min_train_matches=min_train_matches,
        validation_matches=validation_matches,
        test_matches=test_matches,
        bootstrap_replicates=bootstrap_replicates,
        confidence_level=confidence_level,
        seed=seed,
        calibration_bins=calibration_bins,
        include_comparisons=False,
        limitations=limitations,
    )
    result = build_phase_sensitivity_result(
        experiment,
        pooled_predictions,
        matches,
        min_matches_for_inference=min_matches_for_inference,
        sentiment_label=sentiment_label,
    )
    return result, experiment, pooled_predictions


def run_phase_sensitivity(
    matches: list[EvaluationMatch],
    *,
    experiment_name: str = (
        "frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=True)"
    ),
    model_keys: list[str] | None = None,
    min_train_matches: int = 20,
    validation_matches: int = 5,
    test_matches: int = 5,
    bootstrap_replicates: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 202412,
    calibration_bins: int = 10,
    min_matches_for_inference: int = 12,
    sentiment_label: str = "VADER",
    limitations: list[str] | None = None,
) -> PhaseSensitivityResult:
    """Run the existing walk-forward machinery, then stratify its test predictions."""

    result, _experiment, _pooled_predictions = run_phase_sensitivity_with_predictions(
        matches,
        experiment_name=experiment_name,
        model_keys=model_keys,
        min_train_matches=min_train_matches,
        validation_matches=validation_matches,
        test_matches=test_matches,
        bootstrap_replicates=bootstrap_replicates,
        confidence_level=confidence_level,
        seed=seed,
        calibration_bins=calibration_bins,
        min_matches_for_inference=min_matches_for_inference,
        sentiment_label=sentiment_label,
        limitations=limitations,
    )
    return result


def _format_float(value: float | None, digits: int = 4) -> str:
    return "NA" if value is None else f"{value:.{digits}f}"


def _interpretation(row: PhaseComparisonResult) -> str:
    if row.status != "compared" or row.comparison is None:
        return f"Inconclusive: {row.reason or row.status}"
    comparison = row.comparison
    adjusted_p = comparison.p_value_holm if comparison.p_value_holm is not None else comparison.p_value
    if (
        comparison.ci_lower is None
        or comparison.ci_upper is None
        or comparison.ci_lower <= 0 <= comparison.ci_upper
        or adjusted_p >= 0.05
    ):
        return "No statistically defensible difference"
    if comparison.mean_difference > 0:
        return "Candidate worse than reference"
    return "Candidate better than reference"


def _contrast_interpretation(row: PhaseEffectContrast) -> str:
    if row.status != "compared" or row.inference is None:
        return f"Inconclusive: {row.reason or row.status}"
    inference = row.inference
    adjusted_p = row.p_value_holm if row.p_value_holm is not None else inference.p_value
    if (
        inference.ci_lower is None
        or inference.ci_upper is None
        or inference.ci_lower <= 0 <= inference.ci_upper
        or adjusted_p >= 0.05
    ):
        return "No statistically defensible phase heterogeneity"
    if inference.mean_difference > 0:
        return f"Candidate-relative disadvantage larger in {PHASE_LABELS[row.phase]}"
    return f"Candidate-relative disadvantage larger in {PHASE_LABELS[row.reference_phase]}"


def phase_sensitivity_json(result: PhaseSensitivityResult) -> str:
    return result.model_dump_json(indent=2)


def phase_sensitivity_markdown(result: PhaseSensitivityResult) -> str:
    """Render phase coverage, comparisons, and explicit negative results."""

    lines = [
        f"# {result.experiment_name}",
        "",
        f"Generated: {result.generated_at.isoformat()}",
        f"Schema: `{result.schema_version}`",
        f"Source experiment: `{result.source_experiment_name}`",
        "",
        "## Scope",
        "",
        (
            "This artifact asks whether predictive differences are heterogeneous by causal match phase. "
            "It evaluates frozen chronological walk-forward probability predictions only; "
            "no trading performance is included."
        ),
        (
            "Positive paired score differences mean the candidate model is worse than its reference. "
            "Phase filtering happens after the walk-forward predictions are fixed; it does not retrain "
            "inside phases or treat intervals as independent."
        ),
        (
            "Joint scoring is conditional on both models not abstaining. Coverage and abstention are "
            "therefore reported before the paired comparisons because jointly scored rows can be an "
            "informative subset."
        ),
        "",
        "## Causal phase labels",
        "",
        result.configuration.get("phase_label_rule", "See configuration."),
        "",
        "## Phase support in pooled held-out test predictions",
        "",
        (
            "| Phase | Matches with phase | Intervals | Team-A loss matches | "
            "Team-A win matches | Unknown outcome matches |"
        ),
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in result.phase_support:
        lines.append(
            f"| {row.label} | {row.total_matches} | {row.total_intervals} | "
            f"{row.outcome_match_counts.get('0', 0)} | {row.outcome_match_counts.get('1', 0)} | "
            f"{row.outcome_match_counts.get('unknown', 0)} |"
        )
    lines.extend(
        [
            "",
            "## Coverage and abstention by phase",
            "",
            (
            "Coverage denominators are all pooled held-out prediction occasions in the phase for that model. "
            "Abstentions remain visible rather than being imputed."
        ),
            "",
            (
            "| Phase | Model | Coverage | Scored intervals | Total intervals | Abstentions | "
            "Scored matches | Match-mean Brier | Match-mean log loss |"
        ),
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in result.coverage:
        summary = row.summary
        lines.append(
            f"| {PHASE_LABELS[row.phase]} | `{row.model_key}` | {summary.coverage:.3f} | "
            f"{summary.scored_intervals} | {summary.total_intervals} | {summary.abstained_intervals} | "
            f"{summary.scored_matches} | {_format_float(summary.match_mean_brier)} | "
            f"{_format_float(summary.match_mean_log_loss)} |"
        )
    lines.extend(
        [
            "",
            "## Phase-stratified paired comparisons",
            "",
            (
            "Differences are interval score differences averaged to one value per match within each phase. "
            "Match-cluster bootstrap intervals and sign-flip p-values come from the existing inference "
            "machinery; Holm correction is applied across the successful phase/metric comparison family."
        ),
            "",
            (
            "| Phase | Comparison | Metric | Matches | Paired intervals | Joint coverage | "
            "Mean difference | CI | Raw p | Holm p | Interpretation |"
        ),
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in result.comparisons:
        comparison = row.comparison
        if comparison is None:
            lines.append(
                f"| {PHASE_LABELS[row.phase]} | `{row.model_key}` vs `{row.reference_key}` | {row.metric} | "
                f"NA | {row.paired_intervals} | {row.joint_coverage:.3f} | NA | NA | NA | NA | {_interpretation(row)} |"
            )
            continue
        ci = (
            "not estimable"
            if comparison.ci_lower is None or comparison.ci_upper is None
            else f"[{comparison.ci_lower:.4f}, {comparison.ci_upper:.4f}]"
        )
        holm = "NA" if comparison.p_value_holm is None else f"{comparison.p_value_holm:.4f}"
        lines.append(
            f"| {PHASE_LABELS[row.phase]} | `{row.model_key}` vs `{row.reference_key}` | {row.metric} | "
            f"{comparison.n_matches} | {row.paired_intervals} | {row.joint_coverage:.3f} | "
            f"{comparison.mean_difference:.4f} | {ci} | {comparison.p_value:.4f} | {holm} | {_interpretation(row)} |"
        )

    lines.extend(
        [
            "",
            "## Cross-phase effect contrasts",
            "",
            (
                "For each model comparison and metric, a phase effect is first computed as the per-match "
                "mean paired proper-score difference within a phase. The contrast subtracts the "
                "reference-phase effect from the phase effect within matches supporting both phases. "
                "Positive values therefore mean the candidate-relative disadvantage is larger in the "
                "first-named phase. Holm correction is applied separately across successful contrasts."
            ),
            "",
            (
                "| Phase contrast | Comparison | Metric | Matches A/B/shared | "
                "Mean effect contrast | CI | Raw p | Holm p | Interpretation |"
            ),
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in result.effect_contrasts:
        contrast_name = f"{PHASE_LABELS[row.phase]} − {PHASE_LABELS[row.reference_phase]}"
        match_counts = f"{row.phase_matches}/{row.reference_phase_matches}/{row.paired_matches}"
        inference = row.inference
        if inference is None:
            lines.append(
                f"| {contrast_name} | `{row.model_key}` vs `{row.reference_key}` | {row.metric} | "
                f"{match_counts} | NA | NA | NA | NA | {_contrast_interpretation(row)} |"
            )
            continue
        ci = (
            "not estimable"
            if inference.ci_lower is None or inference.ci_upper is None
            else f"[{inference.ci_lower:.4f}, {inference.ci_upper:.4f}]"
        )
        holm = "NA" if row.p_value_holm is None else f"{row.p_value_holm:.4f}"
        lines.append(
            f"| {contrast_name} | `{row.model_key}` vs `{row.reference_key}` | {row.metric} | "
            f"{match_counts} | {inference.mean_difference:.4f} | {ci} | "
            f"{inference.p_value:.4f} | {holm} | {_contrast_interpretation(row)} |"
        )

    lines.extend(["", "## Negative and inconclusive results", ""])
    negative_or_inconclusive = []
    for row in result.comparisons:
        interpretation = _interpretation(row)
        if row.status != "compared" or interpretation != "Candidate better than reference":
            comparison_text = ""
            if row.comparison is not None:
                adjusted_p = (
                    row.comparison.p_value_holm
                    if row.comparison.p_value_holm is not None
                    else row.comparison.p_value
                )
                comparison_text = (
                    f"; mean difference {row.comparison.mean_difference:.4f}, "
                    f"Holm p {adjusted_p:.4f}"
                )
            negative_or_inconclusive.append(
                f"- {PHASE_LABELS[row.phase]}, `{row.model_key}` vs `{row.reference_key}` on {row.metric}: "
                f"{interpretation.lower()}{comparison_text}"
            )
    for row in result.effect_contrasts:
        interpretation = _contrast_interpretation(row)
        comparison_text = ""
        if row.inference is not None:
            adjusted_p = row.p_value_holm if row.p_value_holm is not None else row.inference.p_value
            comparison_text = (
                f"; mean effect contrast {row.inference.mean_difference:.4f}, "
                f"Holm p {adjusted_p:.4f}"
            )
        negative_or_inconclusive.append(
            f"- {PHASE_LABELS[row.phase]} minus {PHASE_LABELS[row.reference_phase]}, "
            f"`{row.model_key}` vs `{row.reference_key}` on {row.metric}: "
            f"{interpretation.lower()}{comparison_text}"
        )
    lines.extend(
        negative_or_inconclusive
        or ["- No adverse or inconclusive phase comparison was observed; this does not establish equivalence."]
    )
    lines.extend(
        [
            "",
            "## Walk-forward structure",
            "",
            f"- Source matches: {result.n_matches}",
            f"- Expanding walk-forward folds: {result.n_walkforward_folds}",
            f"- Distinct pooled test matches: {len(result.test_match_ids)}",
            f"- Test match ids: {', '.join(str(match_id) for match_id in result.test_match_ids)}",
            "",
            "| Fold | Train matches | Validation matches | Test matches |",
            "|---:|---:|---:|---:|",
        ]
    )
    for fold in result.folds:
        lines.append(
            f"| {fold.fold_index} | {len(fold.train_match_ids)} | "
            f"{len(fold.validation_match_ids)} | {len(fold.test_match_ids)} |"
        )
    lines.extend(
        [
            "",
            "## Warnings",
            "",
        ]
    )
    if result.warnings:
        lines.extend(f"- {warning}" for warning in result.warnings)
    else:
        lines.append("- None")
    lines.extend(["", "## Assumptions", ""])
    lines.extend(f"- {assumption}" for assumption in result.assumptions)
    if result.limitations:
        lines.extend(["", "## Limitations", ""])
        lines.extend(f"- {limitation}" for limitation in result.limitations)
    reproducibility = result.configuration.get("walkforward", {}).get("reproducibility", {})
    regeneration_command = result.configuration.get("regeneration_command")
    if (isinstance(reproducibility, dict) and reproducibility) or regeneration_command:
        lines.extend(["", "## Reproducibility", ""])
        if regeneration_command:
            lines.extend(
                [
                    "Regenerate this derived artifact without refitting models:",
                    "",
                    f"```bash\n{regeneration_command}\n```",
                    "",
                ]
            )
        for key in (
            "git_commit",
            "git_dirty",
            "corpus_fingerprint",
            "corpus_file_count",
            "corpus_byte_size",
        ):
            if isinstance(reproducibility, dict) and key in reproducibility:
                lines.append(f"- `{key}`: `{reproducibility[key]}`")
    lines.extend(
        [
            "",
            "## Null and negative-result policy",
            "",
            (
                "All planned phase/model/metric comparisons are represented, including rows that cannot "
                "support inference. Missing rows, abstentions, adverse effects, and statistically null "
                "effects are evidence and are not edited away."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def write_phase_sensitivity_reports(
    result: PhaseSensitivityResult,
    directory: str | Path,
    *,
    stem: str,
) -> dict[str, str]:
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    markdown = root / f"{stem}.md"
    json_path = root / f"{stem}.json"
    markdown.write_text(phase_sensitivity_markdown(result), encoding="utf-8")
    stored_json = write_artifact_text(json_path, phase_sensitivity_json(result) + "\n")
    return {"markdown": str(markdown), "json": str(stored_json)}


def load_phase_sensitivity_json(path: str | Path) -> PhaseSensitivityResult:
    payload = json.loads(read_artifact_text(path))
    return PhaseSensitivityResult.model_validate(payload)
