"""Frozen interval-level walk-forward prediction artifacts.

Aggregate experiment JSON intentionally omits interval-level predictions.  This
module stores the minimum causal prediction panel needed to regenerate derived
analyses without refitting models, while retaining the aggregate experiment as
the reconciliation reference.  Abstentions remain explicit ``null`` probabilities.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ipl_sentiment_trading.artifact_store import read_artifact_text, write_artifact_text
from ipl_sentiment_trading.eval.experiment import ExperimentResult
from ipl_sentiment_trading.eval.stats import PredictionRecord, summarize_predictions


class FrozenIntervalPrediction(BaseModel):
    """All registered model probabilities for one held-out interval."""

    model_config = ConfigDict(extra="forbid")

    match_id: int
    interval_name: str
    outcome_a: Literal[0, 1]
    phase: str
    probabilities: dict[str, float | None]


class WalkForwardPredictionArtifact(BaseModel):
    """Frozen out-of-sample prediction panel plus its aggregate experiment."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "walk-forward-predictions/v1"
    generated_at: datetime
    experiment: ExperimentResult
    phase_label_rule: str
    interval_predictions: list[FrozenIntervalPrediction]
    source_experiment_artifact: str | None = None
    source_experiment_sha256: str | None = None
    notes: list[str] = Field(default_factory=list)


def validate_walkforward_prediction_artifact(
    artifact: WalkForwardPredictionArtifact,
) -> None:
    """Validate internal consistency beyond the static pydantic schema."""

    expected_models = list(artifact.experiment.configuration.get("model_keys", []))
    if not expected_models:
        raise ValueError("prediction artifact experiment configuration has no model_keys")
    expected_set = set(expected_models)
    seen: set[tuple[int, str]] = set()
    outcomes_by_match: dict[int, int] = {}
    for row in artifact.interval_predictions:
        key = (row.match_id, row.interval_name)
        if key in seen:
            raise ValueError(f"duplicate interval prediction key {key}")
        seen.add(key)
        if set(row.probabilities) != expected_set:
            missing = sorted(expected_set - set(row.probabilities))
            extra = sorted(set(row.probabilities) - expected_set)
            raise ValueError(
                f"interval prediction {key} model keys mismatch; missing={missing} extra={extra}"
            )
        previous = outcomes_by_match.setdefault(row.match_id, row.outcome_a)
        if previous != row.outcome_a:
            raise ValueError(f"match {row.match_id} has inconsistent outcome labels")
    if not artifact.interval_predictions:
        raise ValueError("prediction artifact contains no interval predictions")


def build_walkforward_prediction_artifact(
    experiment: ExperimentResult,
    pooled_predictions: dict[str, list[PredictionRecord]],
    phase_labels: dict[tuple[int, str], str],
    *,
    phase_label_rule: str,
    source_experiment_artifact: str | None = None,
    source_experiment_sha256: str | None = None,
) -> WalkForwardPredictionArtifact:
    """Freeze pooled held-out predictions and causal labels in one row per interval."""

    model_keys = list(experiment.configuration.get("model_keys", []))
    missing = [key for key in model_keys if key not in pooled_predictions]
    if missing:
        raise ValueError(f"pooled predictions missing registered models: {missing}")

    by_model = {}
    row_keys = None
    outcomes = {}
    for model_key in model_keys:
        rows = pooled_predictions[model_key]
        row_map = {(row.match_id, row.interval_name): row for row in rows}
        if len(row_map) != len(rows):
            raise ValueError(f"duplicate prediction rows for model {model_key}")
        keys = set(row_map)
        if row_keys is None:
            row_keys = keys
        elif keys != row_keys:
            raise ValueError(f"model {model_key} held-out interval rows do not match other models")
        for key, row in row_map.items():
            prior = outcomes.setdefault(key, row.outcome_a)
            if prior != row.outcome_a:
                raise ValueError(f"inconsistent outcome labels for interval {key}")
        by_model[model_key] = row_map

    interval_predictions = []
    for match_id, interval_name in sorted(row_keys or set()):
        key = (match_id, interval_name)
        if key not in phase_labels:
            raise ValueError(f"held-out prediction {key} has no causal phase label")
        interval_predictions.append(
            FrozenIntervalPrediction(
                match_id=match_id,
                interval_name=interval_name,
                outcome_a=outcomes[key],
                phase=phase_labels[key],
                probabilities={
                    model_key: by_model[model_key][key].probability_a
                    for model_key in model_keys
                },
            )
        )

    artifact = WalkForwardPredictionArtifact(
        generated_at=datetime.now(UTC),
        experiment=experiment,
        phase_label_rule=phase_label_rule,
        interval_predictions=interval_predictions,
        source_experiment_artifact=source_experiment_artifact,
        source_experiment_sha256=source_experiment_sha256,
        notes=[
            "Null probabilities are model abstentions and are preserved rather than imputed.",
            "Rows are pooled held-out test intervals; train and validation rows are not prediction rows.",
            (
                "Aggregate experiment JSON does not contain interval predictions, so this panel "
                "is required for regeneration without refitting."
            ),
        ],
    )
    validate_walkforward_prediction_artifact(artifact)
    return artifact


def write_walkforward_prediction_artifact(
    artifact: WalkForwardPredictionArtifact,
    path: str | Path,
) -> Path:
    """Write a schema-validated prediction artifact as JSON."""

    validate_walkforward_prediction_artifact(artifact)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    return write_artifact_text(destination, artifact.model_dump_json(indent=2) + "\n")


def load_walkforward_prediction_artifact(path: str | Path) -> WalkForwardPredictionArtifact:
    """Load and validate a frozen walk-forward prediction artifact."""

    payload = json.loads(read_artifact_text(path))
    artifact = WalkForwardPredictionArtifact.model_validate(payload)
    validate_walkforward_prediction_artifact(artifact)
    return artifact


def pooled_predictions_from_artifact(
    artifact: WalkForwardPredictionArtifact,
) -> dict[str, list[PredictionRecord]]:
    """Expand the compact interval panel into per-model prediction records."""

    validate_walkforward_prediction_artifact(artifact)
    model_keys = list(artifact.experiment.configuration["model_keys"])
    rows = {model_key: [] for model_key in model_keys}
    for interval in artifact.interval_predictions:
        for model_key in model_keys:
            rows[model_key].append(
                PredictionRecord(
                    model_key=model_key,
                    match_id=interval.match_id,
                    interval_name=interval.interval_name,
                    outcome_a=interval.outcome_a,
                    probability_a=interval.probabilities[model_key],
                )
            )
    return rows


def phase_labels_from_artifact(
    artifact: WalkForwardPredictionArtifact,
) -> dict[tuple[int, str], str]:
    """Return causal phase labels keyed by match and interval."""

    return {
        (row.match_id, row.interval_name): row.phase
        for row in artifact.interval_predictions
    }


def outcomes_from_artifact(artifact: WalkForwardPredictionArtifact) -> dict[int, int]:
    """Return one binary outcome per held-out match."""

    return {row.match_id: row.outcome_a for row in artifact.interval_predictions}


def _summary_reconciliation_errors(
    actual,
    expected,
    *,
    label: str,
) -> list[str]:
    errors = []
    for field in (
        "total_matches",
        "scored_matches",
        "total_intervals",
        "scored_intervals",
        "abstained_intervals",
    ):
        if getattr(actual, field) != getattr(expected, field):
            errors.append(f"{label} {field} differs")
    for field in (
        "coverage",
        "interval_brier",
        "interval_log_loss",
        "match_mean_brier",
        "match_mean_log_loss",
    ):
        left = getattr(actual, field)
        right = getattr(expected, field)
        none_mismatch = (left is None) != (right is None)
        value_mismatch = (
            left is not None
            and right is not None
            and not math.isclose(left, right, rel_tol=0.0, abs_tol=1e-12)
        )
        if none_mismatch or value_mismatch:
            errors.append(f"{label} {field} differs")
    return errors


def reconciliation_errors(
    artifact: WalkForwardPredictionArtifact,
    reference: ExperimentResult,
) -> list[str]:
    """Compare frozen predictions' aggregate experiment with a reference artifact.

    The comparison is intentionally limited to identities and predictive summaries
    that must be invariant when predictions are correct: match count, data quality,
    fold membership, model keys, embedded pooled summaries, and pooled test score
    summaries recomputed from interval-level rows.
    """

    errors = []
    experiment = artifact.experiment
    if experiment.experiment_name != reference.experiment_name:
        errors.append("experiment_name differs")
    if experiment.n_matches != reference.n_matches:
        errors.append("n_matches differs")
    if experiment.data_quality != reference.data_quality:
        errors.append("data_quality differs")
    if len(experiment.folds) != len(reference.folds):
        errors.append("fold count differs")
    else:
        for left, right in zip(experiment.folds, reference.folds, strict=True):
            if (
                left.fold_index != right.fold_index
                or left.train_match_ids != right.train_match_ids
                or left.validation_match_ids != right.validation_match_ids
                or left.test_match_ids != right.test_match_ids
            ):
                errors.append(f"fold {left.fold_index} match membership differs")
    left_models = {model.model_key: model for model in experiment.models}
    right_models = {model.model_key: model for model in reference.models}
    if set(left_models) != set(right_models):
        errors.append("pooled model keys differ")
    heldout_match_ids = {
        match_id for fold in reference.folds for match_id in fold.test_match_ids
    }
    artifact_match_ids = {row.match_id for row in artifact.interval_predictions}
    if not artifact_match_ids <= heldout_match_ids:
        errors.append("interval predictions contain non-held-out match ids")
    pooled_rows = pooled_predictions_from_artifact(artifact)
    for key in sorted(set(left_models) & set(right_models)):
        if left_models[key].test != right_models[key].test:
            errors.append(f"pooled test summary differs for {key}")
        if left_models[key].calibration_test != right_models[key].calibration_test:
            errors.append(f"pooled calibration differs for {key}")
        if key in pooled_rows:
            recomputed = summarize_predictions(pooled_rows[key])
            errors.extend(
                _summary_reconciliation_errors(
                    recomputed,
                    right_models[key].test,
                    label=f"recomputed pooled test summary for {key}",
                )
            )
    return errors
