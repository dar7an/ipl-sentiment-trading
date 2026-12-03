"""Markdown and JSON rendering for leak-safe experiment results.

The renderer is intentionally neutral: poor, null, missing-data, and abstention
results are rendered with the same prominence as apparent improvements.
"""

from __future__ import annotations

import json
from pathlib import Path

from ipl_sentiment_trading.artifact_store import read_artifact_text, write_artifact_text
from ipl_sentiment_trading.eval.experiment import ExperimentResult
from ipl_sentiment_trading.eval.stats import CalibrationBin


def experiment_json(result: ExperimentResult) -> str:
    """Serialize the complete experiment result, including fold-level detail."""

    return result.model_dump_json(indent=2)


def _format_float(value: float | None, digits: int = 4) -> str:
    return "NA" if value is None else f"{value:.{digits}f}"


def _calibration_digest(bins: list[CalibrationBin]) -> tuple[float | None, int]:
    populated = [row for row in bins if row.n and row.calibration_gap is not None]
    if not populated:
        return None, 0
    total = sum(row.n for row in populated)
    weighted_mean_abs = sum(abs(row.calibration_gap or 0.0) * row.n for row in populated) / total
    return weighted_mean_abs, total


def experiment_markdown(result: ExperimentResult) -> str:
    """Render a concise, reproducibility-oriented Markdown report."""

    team_strength_missingness = result.configuration.get("team_strength_missingness")
    team_strength_rows: list[str] = []
    if isinstance(team_strength_missingness, dict):
        labels = {
            "matches_with_team_strength_features": "Matches with team-strength features",
            "matches_missing_team_strength_features": "Matches missing team-strength features",
            "matches_with_either_team_prior_rate_missing": "Matches with either team's prior rate missing",
            "matches_with_both_teams_prior_rate_missing": "Matches with both teams' prior rates missing",
            "matches_with_exactly_one_team_prior_rate_missing": "Matches with exactly one team's prior rate missing",
            "matches_with_complete_prior_rates": "Matches with complete prior rates",
            "usable_result_matches": "Usable completed prior-result observations",
            "excluded_result_matches": "Excluded result observations",
            "availability_fallback_matches": "Matches using availability fallback",
        }
        team_strength_rows = [
            f"| {label} | {team_strength_missingness[key]} |"
            for key, label in labels.items()
            if key in team_strength_missingness
        ]

    player_missingness = result.configuration.get("player_strength_missingness")
    player_rows: list[str] = []
    if isinstance(player_missingness, dict):
        labels = {
            "validated_target_join_matches": "Validated target joins",
            "lagged_feature_matches": "Matches with causal lagged player features",
            "firstball_scenario_feature_matches": "Matches with first-ball scenario features",
            "unresolved_player_list_entries": "Unresolved player-list entries",
            "unresolved_delivery_names": "Unresolved delivery names",
            "super_over_deliveries_excluded": "Super-over deliveries excluded",
        }
        player_rows = [
            f"| {label} | {player_missingness[key]} |"
            for key, label in labels.items()
            if key in player_missingness
        ]

    lines = [
        f"# {result.experiment_name}",
        "",
        f"Generated: {result.generated_at.isoformat()}",
        f"Schema: `{result.schema_version}`",
        f"Split method: `{result.split_method}`",
        *(
            [f"Cricket feature version: `{result.configuration['cricket_feature_version']}`"]
            if "cricket_feature_version" in result.configuration
            else []
        ),
        "",
        "## Scope",
        "",
        (
            "This report evaluates probability forecasts only. It contains no simulated-trading "
            "performance, so predictive accuracy cannot be conflated with execution, staking, or costs."
        ),
        "Positive paired score differences mean the candidate model is worse than its reference.",
        (
            "A confidence interval crossing zero or a non-significant adjusted p-value is reported as "
            "insufficient evidence of a difference, not as proof that two models are equivalent."
        ),
        "",
        "## Data quality and quarantine",
        "",
        "| Quantity | Count |",
        "|---|---:|",
        f"| Matches | {result.data_quality.matches} |",
        f"| Intervals | {result.data_quality.intervals} |",
        f"| Matches missing binary outcome | {result.data_quality.matches_missing_outcome} |",
        f"| Intervals missing market | {result.data_quality.intervals_missing_market} |",
        f"| Intervals missing text | {result.data_quality.intervals_missing_text} |",
        f"| Intervals missing cricket state | {result.data_quality.intervals_missing_cricket} |",
        f"| Point-in-time comments used | {result.data_quality.comments_used} |",
        f"| Comments quarantined | {result.data_quality.comments_quarantined} |",
        f"| Matches with quarantined comments | {result.data_quality.matches_with_quarantined_comments} |",
        f"| Terminal intervals censored | {result.data_quality.terminal_intervals_censored} |",
        f"| Matches with terminal censoring | {result.data_quality.matches_with_terminal_censoring} |",
        f"| Invalid intervals quarantined | {result.data_quality.invalid_intervals_quarantined} |",
        f"| Matches with invalid intervals | {result.data_quality.matches_with_invalid_intervals} |",
        *(
            [
                "",
                "## Team-strength missingness",
                "",
                (
                    "Missing prior-rate values remain null in feature construction; "
                    "they are not zero-filled as observed performance."
                ),
                "",
                "| Quantity | Count |",
                "|---|---:|",
                *team_strength_rows,
            ]
            if team_strength_rows
            else []
        ),
        *(
            [
                "",
                "## Player-list linkage and feature coverage",
                "",
                (
                    "Cricsheet info.players is an official players list including replacements; "
                    "these rows are coverage diagnostics, not proof of pure-XI or announcement timing."
                ),
                "",
                "| Quantity | Count |",
                "|---|---:|",
                *player_rows,
            ]
            if player_rows
            else []
        ),
        "",
        "## Pooled out-of-sample predictive results",
        "",
        (
            "Scores are computed only on rows where each model did not abstain. "
            "`Match-mean` first averages within each match and then gives every match equal weight."
        ),
        "",
        (
            "| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | "
            "Match-mean log loss | Mean abs calibration gap |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for model in result.models:
        mean_abs_gap, calibration_n = _calibration_digest(model.calibration_test)
        calibration_text = (
            "NA" if mean_abs_gap is None else f"{mean_abs_gap:.4f} (n={calibration_n})"
        )
        brier = _format_float(model.test.match_mean_brier)
        logloss = _format_float(model.test.match_mean_log_loss)
        lines.append(
            f"| {model.label} | {model.test.coverage:.3f} | {model.test.scored_intervals} | "
            f"{model.test.abstained_intervals} | {brier} | {logloss} | {calibration_text} |"
        )
    lines.extend(
        [
            "",
            "## Paired statistical comparisons",
            "",
            (
                "Differences use common non-abstained intervals, aggregate to one mean difference per match, "
                "and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. "
                "Holm-adjusted p-values are shown whenever more than one comparison is present."
            ),
            "",
            (
                "| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | "
                "Raw p | Holm p | Interpretation |"
            ),
            "|---|---|---:|---:|---:|---|---:|---:|---|",
        ]
    )
    if not result.comparisons:
        lines.append("| — | — | 0 | 0 | NA | NA | NA | NA | No paired comparison was possible |")
    for comparison in result.comparisons:
        ci = (
            "not estimable"
            if comparison.ci_lower is None or comparison.ci_upper is None
            else f"[{comparison.ci_lower:.4f}, {comparison.ci_upper:.4f}]"
        )
        holm = "NA" if comparison.p_value_holm is None else f"{comparison.p_value_holm:.4f}"
        adjusted_p = comparison.p_value_holm if comparison.p_value_holm is not None else comparison.p_value
        if (
            comparison.ci_lower is None
            or comparison.ci_upper is None
            or comparison.ci_lower <= 0 <= comparison.ci_upper
            or adjusted_p >= 0.05
        ):
            interpretation = "No statistically defensible difference"
        elif comparison.mean_difference > 0:
            interpretation = "Candidate worse than reference"
        else:
            interpretation = "Candidate better than reference"
        lines.append(
            f"| {comparison.model_key} vs {comparison.reference_key} | {comparison.metric} | "
            f"{comparison.n_matches} | {comparison.n_interval_pairs} | "
            f"{comparison.mean_difference:.4f} | {ci} | {comparison.p_value:.4f} | {holm} | {interpretation} |"
        )

    negative_or_null = []
    for comparison in result.comparisons:
        adjusted_p = comparison.p_value_holm if comparison.p_value_holm is not None else comparison.p_value
        inconclusive = (
            comparison.ci_lower is None
            or comparison.ci_upper is None
            or comparison.ci_lower <= 0 <= comparison.ci_upper
            or adjusted_p >= 0.05
        )
        if inconclusive:
            verdict = "no statistically defensible difference"
        elif comparison.mean_difference > 0:
            verdict = "candidate worse than reference"
        else:
            continue
        negative_or_null.append(
            f"- `{comparison.model_key}` vs `{comparison.reference_key}` on {comparison.metric}: "
            f"{verdict} (mean difference {comparison.mean_difference:.4f}, Holm p {adjusted_p:.4f})"
        )
    lines.extend(["", "## Negative and null results", ""])
    if negative_or_null:
        lines.extend(negative_or_null)
    else:
        lines.append(
            "- No adverse or inconclusive paired comparison was observed; this does not establish equivalence."
        )
    lines.extend(
        [
            "",
            "## Walk-forward folds",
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
            "## Fold-level predictive stability",
            "",
            "| Fold | Model | Test coverage | Test match-mean Brier | Test match-mean log loss | Fit warnings |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    for fold in result.folds:
        for model in fold.models:
            brier = _format_float(model.test.match_mean_brier)
            logloss = _format_float(model.test.match_mean_log_loss)
            lines.append(
                f"| {fold.fold_index} | {model.label} | {model.test.coverage:.3f} | "
                f"{brier} | {logloss} | {len(model.fit_warnings)} |"
            )
    lines.extend(["", "## Warnings", ""])
    if result.warnings:
        lines.extend(f"- {warning}" for warning in result.warnings)
    else:
        lines.append("- None")
    lines.extend(["", "## Assumptions", ""])
    lines.extend(f"- {assumption}" for assumption in result.assumptions)
    if result.limitations:
        lines.extend(["", "## Limitations", ""])
        lines.extend(f"- {limitation}" for limitation in result.limitations)
    lines.extend(
        [
            "",
            "## Null and negative-result policy",
            "",
            (
                "All registered configurations are shown regardless of whether their scores improve on the "
                "market. Models that cannot fit, abstain frequently, or degrade predictive accuracy remain "
                "visible in the schema and this report. These outcomes are valid experimental evidence and "
                "must not be edited away when the research ledger is updated."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def write_experiment_json(result: ExperimentResult, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    return write_artifact_text(output, experiment_json(result) + "\n")


def write_experiment_markdown(result: ExperimentResult, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(experiment_markdown(result), encoding="utf-8")
    return output


def write_experiment_reports(
    result: ExperimentResult, directory: str | Path, *, stem: str = "experiment"
) -> dict[str, str]:
    """Write both report formats and return their paths as strings."""

    root = Path(directory)
    markdown = write_experiment_markdown(result, root / f"{stem}.md")
    json_path = write_experiment_json(result, root / f"{stem}.json")
    return {"markdown": str(markdown), "json": str(json_path)}


def load_experiment_json(path: str | Path) -> ExperimentResult:
    """Load a schema-validated experiment result from disk."""

    payload = json.loads(read_artifact_text(path))
    return ExperimentResult.model_validate(payload)
