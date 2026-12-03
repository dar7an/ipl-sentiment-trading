"""Experiment schema and walk-forward evaluation orchestration.

This module evaluates predictive distributions only. It deliberately excludes
fills, bankroll, drawdown, and any other trading metric so predictive evidence
cannot be conflated with simulated trading performance.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ipl_sentiment_trading.eval.baselines import (
    BASELINE_REGISTRY,
    DEFAULT_MODEL_KEYS,
    make_baseline,
    predict_matches,
)
from ipl_sentiment_trading.eval.leak_safe import (
    EvaluationMatch,
    validate_leak_safe_matches,
    walk_forward_splits,
)
from ipl_sentiment_trading.eval.stats import (
    BOOTSTRAP_ASSUMPTIONS,
    CalibrationBin,
    PairedComparison,
    PredictionRecord,
    PredictiveScoreSummary,
    apply_holm_correction,
    calibration_summary,
    multiple_comparison_warning,
    paired_comparison,
    summarize_predictions,
)


class DataQualitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matches: int
    intervals: int
    matches_missing_outcome: int
    intervals_missing_market: int
    intervals_missing_text: int
    intervals_missing_cricket: int
    comments_used: int
    comments_quarantined: int
    matches_with_quarantined_comments: int
    terminal_intervals_censored: int = 0
    matches_with_terminal_censoring: int = 0
    invalid_intervals_quarantined: int = 0
    matches_with_invalid_intervals: int = 0


class ModelFoldResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_key: str
    label: str
    feature_groups: list[str]
    fit_diagnostics: dict[str, Any] = Field(default_factory=dict)
    fit_warnings: list[str] = Field(default_factory=list)
    validation: PredictiveScoreSummary
    test: PredictiveScoreSummary
    calibration_test: list[CalibrationBin]


class FoldEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fold_index: int
    train_match_ids: list[int]
    validation_match_ids: list[int]
    test_match_ids: list[int]
    train_data_quality: DataQualitySummary
    validation_data_quality: DataQualitySummary
    test_data_quality: DataQualitySummary
    models: list[ModelFoldResult]


class PooledModelEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_key: str
    label: str
    feature_groups: list[str]
    test: PredictiveScoreSummary
    calibration_test: list[CalibrationBin]
    folds_fitted: int
    folds_not_fitted: int


class ExperimentResult(BaseModel):
    """Serializable experiment record that preserves null and negative outcomes."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "leak-safe-eval/v1"
    experiment_name: str
    generated_at: datetime
    split_method: str
    trading_metrics_included: bool = False
    n_matches: int
    configuration: dict[str, Any]
    assumptions: list[str]
    limitations: list[str] = Field(default_factory=list)
    warnings: list[str]
    data_quality: DataQualitySummary
    folds: list[FoldEvaluation]
    models: list[PooledModelEvaluation]
    comparisons: list[PairedComparison]


def data_quality_summary(matches: list[EvaluationMatch]) -> DataQualitySummary:
    intervals = [interval for match in matches for interval in match.intervals]
    quarantined_by_match = {
        match.match_id: sum(iv.comments_quarantined for iv in match.intervals)
        for match in matches
    }
    return DataQualitySummary(
        matches=len(matches),
        intervals=len(intervals),
        matches_missing_outcome=sum(1 for match in matches if match.outcome_a is None),
        intervals_missing_market=sum(1 for iv in intervals if not iv.market_available),
        intervals_missing_text=sum(1 for iv in intervals if not iv.text_available),
        intervals_missing_cricket=sum(1 for iv in intervals if not iv.cricket_available),
        comments_used=sum(iv.comments_used for iv in intervals),
        comments_quarantined=sum(iv.comments_quarantined for iv in intervals),
        matches_with_quarantined_comments=sum(
            1 for count in quarantined_by_match.values() if count > 0
        ),
        terminal_intervals_censored=sum(match.terminal_intervals_censored for match in matches),
        matches_with_terminal_censoring=sum(
            1 for match in matches if match.terminal_intervals_censored > 0
        ),
        invalid_intervals_quarantined=sum(match.invalid_intervals_quarantined for match in matches),
        matches_with_invalid_intervals=sum(
            1 for match in matches if match.invalid_intervals_quarantined > 0
        ),
    )


def _fit_warnings(model_key: str, diagnostics: dict[str, Any]) -> list[str]:
    warnings = []
    if model_key != "market-only" and not diagnostics.get("fitted"):
        reason = diagnostics.get("reason_not_fitted", "unknown reason")
        warnings.append(f"{model_key} did not fit: {reason}")
    if diagnostics.get("skipped_missing_modality"):
        warnings.append(
            f"{model_key} skipped {diagnostics['skipped_missing_modality']} training intervals "
            "because a required modality was unavailable"
        )
    return warnings


def _comparison_jobs(model_keys: list[str]) -> list[tuple[str, str]]:
    jobs = []
    if "market-only" in model_keys:
        jobs.extend(
            (key, "market-only")
            for key in model_keys
            if key != "market-only"
        )
    incremental_pairs = (
        ("cricket+market", "calibrated-market-only"),
        ("cricket+market+text", "cricket+market"),
        ("team-strength+market", "calibrated-market-only"),
        ("cricket+market+team-strength", "cricket+market"),
        ("cricket+market+text+team-strength", "cricket+market+text"),
        ("cricket+market+player-lagged", "cricket+market"),
        ("cricket+market+player-firstball", "cricket+market"),
        ("cricket+market+team-strength+player-lagged", "cricket+market+team-strength"),
        ("cricket+market+team-strength+player-firstball", "cricket+market+team-strength"),
    )
    for candidate, reference in incremental_pairs:
        pair = (candidate, reference)
        if candidate in model_keys and reference in model_keys and pair not in jobs:
            jobs.append(pair)
    return jobs


def run_walk_forward_experiment_with_predictions(
    matches: list[EvaluationMatch],
    *,
    experiment_name: str = "walk-forward predictive baseline comparison",
    model_keys: list[str] | None = None,
    min_train_matches: int = 20,
    validation_matches: int = 5,
    test_matches: int = 5,
    bootstrap_replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 202412,
    calibration_bins: int = 10,
    include_comparisons: bool = True,
    limitations: list[str] | None = None,
) -> tuple[ExperimentResult, dict[str, list[PredictionRecord]]]:
    """Fit and score baselines, returning both the experiment and pooled test predictions.

    Test blocks are non-overlapping because the step is fixed to the test block
    size. This makes pooled test predictions a coherent out-of-sample evaluation
    set while preserving the chronological ordering inside every fold.
    """

    keys = list(model_keys or DEFAULT_MODEL_KEYS)
    unknown = sorted(set(keys) - set(BASELINE_REGISTRY))
    if unknown:
        raise KeyError(f"unknown baseline keys: {unknown}")
    warnings = validate_leak_safe_matches(matches)
    quality = data_quality_summary(matches)
    if quality.matches_missing_outcome:
        warnings.append(
            f"{quality.matches_missing_outcome} matches lack a binary team-A outcome and cannot be scored"
        )
    folds = walk_forward_splits(
        matches,
        min_train_matches=min_train_matches,
        validation_matches=validation_matches,
        test_matches=test_matches,
        step_matches=test_matches,
    )

    pooled_predictions: dict[str, list[PredictionRecord]] = {key: [] for key in keys}
    fold_results: list[FoldEvaluation] = []
    fit_counts = {key: {"fitted": 0, "not_fitted": 0} for key in keys}

    for fold in folds:
        fold_model_results = []
        for key in keys:
            model = make_baseline(key).fit(list(fold.train))
            validation_predictions = predict_matches(model, list(fold.validation))
            test_predictions = predict_matches(model, list(fold.test))
            pooled_predictions[key].extend(test_predictions)
            diagnostics = dict(model.fit_diagnostics)
            fitted = key == "market-only" or bool(diagnostics.get("fitted"))
            fit_counts[key]["fitted" if fitted else "not_fitted"] += 1
            fold_model_results.append(
                ModelFoldResult(
                    model_key=key,
                    label=BASELINE_REGISTRY[key].label,
                    feature_groups=list(BASELINE_REGISTRY[key].feature_groups),
                    fit_diagnostics=diagnostics,
                    fit_warnings=_fit_warnings(key, diagnostics),
                    validation=summarize_predictions(validation_predictions),
                    test=summarize_predictions(test_predictions),
                    calibration_test=calibration_summary(
                        test_predictions, n_bins=calibration_bins
                    ),
                )
            )
        fold_results.append(
            FoldEvaluation(
                fold_index=fold.index,
                train_match_ids=[match.match_id for match in fold.train],
                validation_match_ids=[match.match_id for match in fold.validation],
                test_match_ids=[match.match_id for match in fold.test],
                train_data_quality=data_quality_summary(list(fold.train)),
                validation_data_quality=data_quality_summary(list(fold.validation)),
                test_data_quality=data_quality_summary(list(fold.test)),
                models=fold_model_results,
            )
        )

    pooled_models = [
        PooledModelEvaluation(
            model_key=key,
            label=BASELINE_REGISTRY[key].label,
            feature_groups=list(BASELINE_REGISTRY[key].feature_groups),
            test=summarize_predictions(pooled_predictions[key]),
            calibration_test=calibration_summary(
                pooled_predictions[key], n_bins=calibration_bins
            ),
            folds_fitted=fit_counts[key]["fitted"],
            folds_not_fitted=fit_counts[key]["not_fitted"],
        )
        for key in keys
    ]

    raw_comparisons: list[PairedComparison] = []
    if include_comparisons:
        for model_key, reference_key in _comparison_jobs(keys):
            for metric in ("brier", "log_loss"):
                try:
                    raw_comparisons.append(
                        paired_comparison(
                            pooled_predictions[model_key],
                            pooled_predictions[reference_key],
                            metric=metric,  # type: ignore[arg-type]
                            bootstrap_replicates=bootstrap_replicates,
                            confidence_level=confidence_level,
                            seed=seed,
                        )
                    )
                except ValueError as exc:
                    warnings.append(
                        f"comparison {model_key} vs {reference_key} on {metric} was not possible: {exc}"
                    )
    comparisons = apply_holm_correction(raw_comparisons)
    if include_comparisons:
        comparison_warning = multiple_comparison_warning(len(comparisons))
        if comparison_warning:
            warnings.append(comparison_warning)
    if len(folds) < 3:
        warnings.append(
            "fewer than three walk-forward folds; temporal stability cannot be assessed reliably"
        )
    if quality.matches < 30:
        warnings.append(
            "small match sample; match-clustered inference will have wide uncertainty"
        )

    assumptions = [
        "Only whole matches are assigned to train, validation, or test partitions.",
        "Models are fitted using train rows only within each walk-forward fold.",
        "Validation rows are reported for model-development diagnostics; the test rows remain chronologically later.",
        "Rows missing a required modality are abstentions, not silently imputed predictions.",
        "Proper scores evaluate probability forecasts only; no trading performance is included.",
        *BOOTSTRAP_ASSUMPTIONS,
    ]
    result = ExperimentResult(
        experiment_name=experiment_name,
        generated_at=datetime.now(UTC),
        split_method="expanding_match_level_walk_forward",
        n_matches=len(matches),
        configuration={
            "model_keys": keys,
            "min_train_matches": min_train_matches,
            "validation_matches": validation_matches,
            "test_matches": test_matches,
            "step_matches": test_matches,
            "bootstrap_replicates": bootstrap_replicates,
            "confidence_level": confidence_level,
            "seed": seed,
            "calibration_bins": calibration_bins,
            "include_comparisons": include_comparisons,
        },
        assumptions=assumptions,
        limitations=list(limitations or []),
        warnings=warnings,
        data_quality=quality,
        folds=fold_results,
        models=pooled_models,
        comparisons=comparisons,
    )
    return result, pooled_predictions


def run_walk_forward_experiment(
    matches: list[EvaluationMatch],
    *,
    experiment_name: str = "walk-forward predictive baseline comparison",
    model_keys: list[str] | None = None,
    min_train_matches: int = 20,
    validation_matches: int = 5,
    test_matches: int = 5,
    bootstrap_replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 202412,
    calibration_bins: int = 10,
    limitations: list[str] | None = None,
) -> ExperimentResult:
    """Fit and score registered baselines in expanding walk-forward folds.

    Test blocks are non-overlapping because the step is fixed to the test block
    size. This makes pooled test predictions a coherent out-of-sample evaluation
    set while preserving the chronological ordering inside every fold.
    """

    result, _ = run_walk_forward_experiment_with_predictions(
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
        limitations=limitations,
    )
    return result
