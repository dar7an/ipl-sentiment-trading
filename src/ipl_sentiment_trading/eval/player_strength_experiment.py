"""Reference reconciliation for the player-strength sensitivity experiment."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ipl_sentiment_trading.artifact_store import artifact_exists, read_artifact_text
from ipl_sentiment_trading.eval.experiment import ExperimentResult

DEFAULT_REFERENCE_ARTIFACTS = (
    Path("docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json"),
    Path("docs/research/experiments/2026-12-02-frozen-walkforward-vader-team-strength.json"),
)

SCORE_FIELDS = (
    "coverage",
    "scored_intervals",
    "abstained_intervals",
    "match_mean_brier",
    "match_mean_log_loss",
)


def _model_index(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["model_key"]: row for row in payload.get("models", [])}


def _close(observed: Any, expected: Any, *, tolerance: float) -> bool:
    if observed is None or expected is None:
        return observed is expected
    if isinstance(observed, int) and isinstance(expected, int):
        return observed == expected
    try:
        return math.isclose(float(observed), float(expected), rel_tol=0.0, abs_tol=tolerance)
    except (TypeError, ValueError):
        return False


def reconcile_frozen_reference_results(
    result: ExperimentResult,
    reference_paths: tuple[Path, ...] = DEFAULT_REFERENCE_ARTIFACTS,
    *,
    tolerance: float = 1e-10,
) -> dict[str, Any]:
    """Reconcile newly fitted shared baselines to frozen reference artifact values.

    This is a reproducibility check, not a refit of the references. Any mismatch
    is preserved explicitly because it may indicate corpus, feature, or solver drift.
    """

    observed_models = _model_index(result.model_dump(mode="json"))
    rows: list[dict[str, Any]] = []
    missing_references: list[str] = []
    for path in reference_paths:
        if not artifact_exists(path):
            missing_references.append(str(path))
            continue
        expected_payload = json.loads(read_artifact_text(path))
        for model_key, expected_model in _model_index(expected_payload).items():
            observed_model = observed_models.get(model_key)
            if observed_model is None:
                rows.append(
                    {
                        "artifact": str(path),
                        "model_key": model_key,
                        "status": "not_run_in_player_strength_experiment",
                    }
                )
                continue
            field_rows = []
            all_close = True
            for field in SCORE_FIELDS:
                observed = observed_model["test"].get(field)
                expected = expected_model["test"].get(field)
                close = _close(observed, expected, tolerance=tolerance)
                all_close = all_close and close
                difference = None
                if observed is not None and expected is not None:
                    difference = float(observed) - float(expected)
                field_rows.append(
                    {
                        "field": field,
                        "observed": observed,
                        "reference": expected,
                        "difference": difference,
                        "matches": close,
                    }
                )
            rows.append(
                {
                    "artifact": str(path),
                    "model_key": model_key,
                    "status": "matched" if all_close else "mismatch",
                    "fields": field_rows,
                }
            )
    mismatches = [row for row in rows if row["status"] == "mismatch"]
    not_run = [row for row in rows if row["status"] == "not_run_in_player_strength_experiment"]
    return {
        "reference_artifacts": [str(path) for path in reference_paths],
        "missing_reference_artifacts": missing_references,
        "tolerance": tolerance,
        "shared_reference_rows": len(rows),
        "note": "not_run rows are frozen-reference models intentionally outside this sensitivity model set",
        "matched_rows": sum(row["status"] == "matched" for row in rows),
        "mismatched_rows": len(mismatches),
        "not_run_rows": len(not_run),
        "not_run_models": [row["model_key"] for row in not_run],
        "all_available_references_matched": not missing_references and not mismatches,
        "rows": rows,
    }
