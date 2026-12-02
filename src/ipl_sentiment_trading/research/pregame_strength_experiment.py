"""Offline runner and report writer for the pregame cricket-strength baseline."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ipl_sentiment_trading.artifact_store import (
    compressed_path_for,
    load_artifact_index,
    write_artifact_index,
    write_artifact_text,
)
from ipl_sentiment_trading.eval.pregame_strength import (
    CAUSALITY_STATEMENT,
    DEFAULT_CRICSHEET_ZIP,
    EXPECTED_CRICSHEET_SHA256,
    NONCAUSAL_MODEL_SPECS,
    PREGAME_STRENGTH_SCHEMA,
    SNAPSHOT_LIMITATION,
    build_pregame_feature_rows,
    dataset_summary,
    load_pregame_dataset,
    run_expanding_pregame_evaluation,
    serialize_feature_row,
)

REPORT_LIMITATIONS = [
    SNAPSHOT_LIMITATION,
    (
        "Dates are the finest reliable time resolution in the archive; same-availability-date matches are excluded "
        "from one another's history, which is conservative but discards information from completed "
        "first matches on doubleheader days. Multi-date matches are available only on their last listed date."
    ),
    (
        "The binary estimand is alphabetically first canonical team win versus loss among decisive "
        "matches; it is not a market outcome, home/away outcome, or probability of a decisive match occurring."
    ),
    (
        "Team run-rate proxies are observed scoring-rate differentials, not official IPL net run rate, "
        "because reduced-over allocations and all-out adjustments are outside this structural calculation."
    ),
    (
        "Elo uses fixed K=32, no home advantage, simultaneous same-day updates, and 75% between-season "
        "retention; these fixed choices are simple ratings rather than optimized hyperparameters."
    ),
    (
        "Official players lists include replacements/substitutes and are not validated pure starting XIs; "
        "lagged rosters are prior structural proxies rather than confirmed target lineups."
    ),
    (
        "Logistic coefficients are refit only at chronological block boundaries to keep the multi-season "
        "evaluation tractable; pregame feature state still updates using strictly prior availability "
        "dates inside each block."
    ),
    (
        "Match-level bootstrap and sign-flip inference treat matches as approximately independent despite "
        "shared teams, players, venues, season drift, and tournament structure."
    ),
    (
        "No odds, sentiment, venue, home advantage, injury, auction, or point-in-time availability data "
        "are included; this is a lower-bound structural baseline, not a best possible cricket model."
    ),
]


def _json_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _jsonl_payload(rows: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows)


def _metric(value: float | None) -> str:
    return "null" if value is None else f"{value:.6f}"


def _signed(value: float | None) -> str:
    return "null" if value is None else f"{value:+.6f}"


def has_significant_improvement(comparisons: list[dict[str, Any]]) -> bool:
    return any(
        comparison.get("p_value_holm") is not None
        and float(comparison["p_value_holm"]) < 0.05
        and float(comparison["mean_difference"]) < 0.0
        for comparison in comparisons
    )


def _negative_results(comparisons: list[dict[str, Any]]) -> list[str]:
    rows = []
    for comparison in comparisons:
        model = comparison["model_key"]
        reference = comparison["reference_key"]
        metric = comparison["metric"]
        difference = float(comparison["mean_difference"])
        holm = comparison.get("p_value_holm")
        if holm is not None and holm >= 0.05:
            rows.append(
                f"{model} was not significantly different from {reference} on {metric} "
                f"after Holm correction (mean paired difference {difference:+.6f}, Holm p={holm:.4f})."
            )
        elif difference > 0:
            rows.append(
                f"{model} was significantly worse than {reference} on {metric} "
                f"after Holm correction (mean paired difference {difference:+.6f}, Holm p={holm:.4f})."
            )
    return rows


def build_experiment_artifact(
    dataset,
    feature_result,
    evaluation: dict[str, Any],
) -> dict[str, Any]:
    comparisons = evaluation["causal_comparisons_holm_family"]
    evaluated_sequences = {row["sequence"] for row in evaluation["evaluation_rows"]}
    decisive_evaluated = sum(
        row["outcome_a"] is not None for row in evaluation["evaluation_rows"]
    )
    no_result_evaluated = sum(
        row["outcome_a"] is None for row in evaluation["evaluation_rows"]
    )
    return {
        "schema_version": PREGAME_STRENGTH_SCHEMA,
        "experiment_name": "leak-aware multi-season pregame cricket-strength outcome baseline",
        "generated_at": datetime.now(UTC).isoformat(),
        "offline_only": True,
        "synthetic_data_used_in_empirical_evaluation": False,
        "artifact_validation": {
            "path": dataset.artifact_path,
            "sha256": dataset.artifact_sha256,
            "expected_sha256": dataset.expected_sha256,
            "bytes": dataset.artifact_bytes,
            "hash_validated_offline": dataset.hash_validated,
            "expected_hash_source": "research-output/cricsheet-player-xi/ipl_json.retrieval.txt",
        },
        "causality": {
            "statement": CAUSALITY_STATEMENT,
            "primary_configuration": (
                "strictly prior availability dates only; no target roster, toss, outcome, or deliveries"
            ),
            "noncausal_sensitivity_models": {
                key: spec["label"] for key, spec in NONCAUSAL_MODEL_SPECS.items()
            },
        },
        "dataset": dataset_summary(dataset),
        "feature_construction": {
            "diagnostics": feature_result.diagnostics,
            "feature_missingness": evaluation["feature_missingness"],
            "configuration": evaluation["configuration"],
        },
        "evaluation_scope": {
            "archive_matches": len(dataset.matches),
            "evaluated_match_rows": len(evaluated_sequences),
            "evaluated_decisive_matches": decisive_evaluated,
            "evaluated_no_result_matches_preserved_unscored": no_result_evaluated,
            "training_only_or_burnin_matches": len(dataset.matches) - len(evaluated_sequences),
            "fold_count": len(evaluation["folds"]),
        },
        "walk_forward_folds": evaluation["folds"],
        "causal_model_summaries": evaluation["causal_model_summaries"],
        "noncausal_sensitivity_summaries": evaluation["noncausal_model_summaries"],
        "causal_comparisons_holm_family": comparisons,
        "comparison_warnings": evaluation["comparison_warnings"],
        "negative_results": _negative_results(comparisons),
        "limitations": REPORT_LIMITATIONS,
    }


def write_markdown_report(artifact: dict[str, Any], path: Path) -> None:
    causal = artifact["causal_model_summaries"]
    sensitivity = artifact["noncausal_sensitivity_summaries"]
    comparisons = artifact["causal_comparisons_holm_family"]
    scope = artifact["evaluation_scope"]
    dataset = artifact["dataset"]
    feature_diagnostics = artifact["feature_construction"]["diagnostics"]
    configuration = artifact["feature_construction"]["configuration"]
    lines = [
        "# Leak-aware multi-season pregame cricket-strength baseline",
        "",
        f"Generated: `{artifact['generated_at']}`",
        "",
        "## Primary verdict",
        "",
    ]
    primary_negative = artifact["negative_results"]
    significant_improvement = has_significant_improvement(comparisons)
    if not significant_improvement:
        lines.extend(
            [
                (
                    "**Negative result:** structurally prior cricket-strength statistics did not show robust, "
                    "statistically significant predictive improvement over the expanding intercept/prior-frequency "
                    "baseline in this match-level walk-forward evaluation."
                ),
                "",
                (
                    "This is evidence about simple structural priors only. It is not evidence about market "
                    "efficiency and uses no odds or sentiment."
                ),
            ]
        )
    else:
        lines.extend(
            [
                (
                    "At least one causal structural model showed a statistically significant improvement in "
                    "the Holm-controlled comparison family; inspect the paired table before interpreting magnitude."
                ),
                "",
            ]
        )
    lines.extend(
        [
            "",
            "## Data integrity and causal construction",
            "",
            f"- Immutable archive: `{artifact['artifact_validation']['path']}`",
            (
                f"- Offline SHA-256 validated: `{artifact['artifact_validation']['sha256']}` "
                f"({artifact['artifact_validation']['bytes']} bytes)"
            ),
            (
                f"- Archive rows: {dataset['matches']} matches, {dataset['first_date']} through "
                f"{dataset['last_date']}; {dataset['decisive_matches']} decisive and "
                f"{dataset['no_result_matches']} no-result rows preserved."
            ),
            (
                f"- Evaluated rows after burn-in: {scope['evaluated_match_rows']} "
                f"({scope['evaluated_decisive_matches']} decisive; "
                f"{scope['evaluated_no_result_matches_preserved_unscored']} no-result rows preserved but unscored)."
            ),
            (
                "- Exact same-day start/end times are absent, so same-availability-date matches are never used in one "
                "another's feature history. Same-day Elo changes are batch-applied only for later dates. "
                f"The archive has {feature_diagnostics['same_date_multi_match_dates']} multi-match availability dates "
                f"and {feature_diagnostics['multi_date_matches']} multi-date matches."
            ),
            (
                f"- Walk-forward burn-in required {configuration['min_train_decisive_matches']} decisive "
                f"training matches; logistic coefficients refit every "
                f"{configuration['test_block_decisive_matches']} decisive test matches at block starts."
            ),
            "- Primary causal models use no target-match `info.players`, toss, outcome, or target deliveries.",
            (
                "- Target-roster and toss configurations below are explicitly non-causal post-hoc sensitivity "
                "scenarios because publication/revelation times are absent."
            ),
            f"- {SNAPSHOT_LIMITATION}",
            "",
            "## Causal predictive scores",
            "",
            "| model | coverage | scored decisive matches | Brier | log loss |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, summary in causal.items():
        test = summary["test"]
        lines.append(
            f"| `{key}` | {test['coverage']:.3f} | {test['scored_matches']} | "
            f"{_metric(test['match_mean_brier'])} | {_metric(test['match_mean_log_loss'])} |"
        )
    lines.extend(
        [
            "",
            (
                "Positive paired differences mean the first model is worse than the reference. Intervals are "
                "percentile bootstrap intervals over match-level mean differences; p-values use the match-level "
                "sign-flip test with Holm correction across the predeclared comparison family."
            ),
            "",
            "## Holm-controlled causal comparisons",
            "",
            "| comparison | metric | mean diff | 95% CI | raw p | Holm p |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in comparisons:
        lines.append(
            f"| `{row['model_key']}` vs `{row['reference_key']}` | {row['metric']} | "
            f"{_signed(row['mean_difference'])} | [{_signed(row['ci_lower'])}, {_signed(row['ci_upper'])}] | "
            f"{row['p_value']:.4f} | {row['p_value_holm']:.4f} |"
        )
    lines.extend(["", "## Negative and null results", ""])
    if primary_negative:
        lines.extend(f"- {row}" for row in primary_negative)
    else:
        lines.append("- None of the Holm-controlled causal comparisons was a negative or null result.")
    lines.extend(
        [
            "",
            "## Non-causal sensitivity scenarios",
            "",
            (
                "These are not primary evidence. They condition on target-match roster or toss fields whose "
                "publication/revelation times are absent from the archive."
            ),
            "",
            "| scenario | coverage | scored decisive matches | Brier | log loss |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, summary in sensitivity.items():
        test = summary["test"]
        lines.append(
            f"| `{key}` | {test['coverage']:.3f} | {test['scored_matches']} | "
            f"{_metric(test['match_mean_brier'])} | {_metric(test['match_mean_log_loss'])} |"
        )
    lines.extend(
        [
            "",
            "## Calibration among scored causal predictions",
            "",
            (
                "Empty uniform bins are omitted. Small extreme bins are unstable and are descriptive rather "
                "than independent binomial evidence."
            ),
            "",
            "| model | bin | n | mean predicted | observed | observed - predicted |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for key, summary in causal.items():
        for row in summary["calibration_test"]:
            if row["n"] == 0:
                continue
            lines.append(
                f"| `{key}` | [{row['lower']:.1f}, {row['upper']:.1f}) | {row['n']} | "
                f"{_metric(row['mean_predicted'])} | {_metric(row['observed_rate'])} | "
                f"{_signed(row['calibration_gap'])} |"
            )
    lines.extend(
        [
            "",
            "## Season-level stability",
            "",
            (
                "The full causal structural model is compared descriptively with the intercept baseline by season; "
                "these slices are small and are not separate Holm-controlled hypotheses."
            ),
            "",
            "| season | scored | intercept Brier | full-model Brier | full minus intercept |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    intercept_by_season = {
        row["season_label"]: row for row in causal["intercept_prior_frequency"]["by_season"]
    }
    for row in causal["team_plus_player"]["by_season"]:
        reference = intercept_by_season.get(row["season_label"])
        difference = None
        if reference is not None and row["match_mean_brier"] is not None and reference["match_mean_brier"] is not None:
            difference = row["match_mean_brier"] - reference["match_mean_brier"]
        lines.append(
            f"| {row['season_label']} | {row['scored_matches']} | "
            f"{_metric(reference['match_mean_brier'] if reference else None)} | "
            f"{_metric(row['match_mean_brier'])} | {_signed(difference)} |"
        )
    lines.extend(
        [
            "",
            "## Missingness and data-quality notes",
            "",
            (
                "- Tie/eliminator outcomes count as decisive match winners; explicit no-results remain "
                "preserved in panels but outside binary scoring."
            ),
            (
                f"- Unresolved player-list entries: {dataset['unresolved_player_list_entries']}; unresolved "
                f"delivery names: {dataset['unresolved_delivery_names']}; super-over deliveries excluded from "
                f"performance aggregates: {dataset['super_over_deliveries_excluded']}."
            ),
            (
                "- Team win/Elo states use decisive matches only; observed no-result deliveries still contribute "
                "to team run-rate and player performance states because they are valid pre-target play."
            ),
            (
                "- Null feature values are preserved at construction and represented inside ridge logistic models "
                "by train-fold missingness indicators rather than silently treating absent history as zero performance."
            ),
            (
                "- Team-identity coverage below 1.0 reflects abstention when either franchise had never appeared "
                "in the training history."
            ),
            "",
            "## Limitations",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in artifact["limitations"])
    lines.extend(
        [
            "",
            "## Reproduction",
            "",
            "Offline command:",
            "",
            "```bash",
            ".venv/bin/python -m ipl_sentiment_trading.research.pregame_strength_experiment",
            "```",
            "",
            (
                "The JSON artifact contains exact configuration, fold membership, model summaries, calibration "
                "bins, match-cluster inference, missingness, negative results, and limitations. JSONL artifacts "
                "contain the compressed feature and prediction panels."
            ),
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def refresh_artifact_index(paths: list[Path], *, repo_root: Path) -> None:
    index_path = repo_root / "docs/research/artifact-index.jsonl"
    existing = (
        [repo_root / row["path"] for row in load_artifact_index(index_path)]
        if index_path.exists()
        else []
    )
    by_logical: dict[str, Path] = {}
    for path in existing + paths:
        compressed_input = compressed_path_for(path)
        compressed = (
            compressed_input if compressed_input.is_absolute() else repo_root / compressed_input
        ).resolve()
        logical = compressed.with_name(compressed.name[:-3])
        by_logical[logical.as_posix()] = compressed
    write_artifact_index(by_logical.values(), index_path, root=repo_root)


def run(
    *,
    zip_path: Path = DEFAULT_CRICSHEET_ZIP,
    output_dir: Path = Path("docs/research/experiments"),
    stem: str = "2026-12-02-pregame-cricket-strength-baseline",
    min_train_decisive_matches: int = 100,
    test_block_decisive_matches: int = 40,
    bootstrap_replicates: int = 2000,
    update_index: bool = True,
    expected_sha256: str | None = EXPECTED_CRICSHEET_SHA256,
) -> dict[str, Path]:
    dataset = load_pregame_dataset(zip_path, expected_sha256=expected_sha256)
    feature_result = build_pregame_feature_rows(dataset.matches)
    evaluation = run_expanding_pregame_evaluation(
        feature_result.rows,
        min_train_decisive_matches=min_train_decisive_matches,
        test_block_decisive_matches=test_block_decisive_matches,
        bootstrap_replicates=bootstrap_replicates,
    )
    artifact = build_experiment_artifact(dataset, feature_result, evaluation)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / f"{stem}.json"
    feature_path = output_dir / f"{stem}-feature-panel.jsonl"
    prediction_path = output_dir / f"{stem}-predictions.jsonl"
    report_path = output_dir / f"{stem}.md"
    stored_json = write_artifact_text(json_path, _json_payload(artifact), force_compress=True)
    stored_features = write_artifact_text(
        feature_path,
        _jsonl_payload([serialize_feature_row(row) for row in feature_result.rows]),
        force_compress=True,
    )
    stored_predictions = write_artifact_text(
        prediction_path,
        _jsonl_payload(evaluation["evaluation_rows"]),
        force_compress=True,
    )
    write_markdown_report(artifact, report_path)
    outputs = {
        "json": stored_json,
        "feature_panel": stored_features,
        "predictions": stored_predictions,
        "report": report_path,
    }
    if update_index:
        repo_root = Path(__file__).resolve().parents[3]
        refresh_artifact_index([stored_json, stored_features, stored_predictions], repo_root=repo_root)
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip-path", type=Path, default=DEFAULT_CRICSHEET_ZIP)
    parser.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    parser.add_argument("--stem", default="2026-12-02-pregame-cricket-strength-baseline")
    parser.add_argument("--min-train-decisive-matches", type=int, default=100)
    parser.add_argument("--test-block-decisive-matches", type=int, default=40)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--expected-sha256", default=EXPECTED_CRICSHEET_SHA256)
    parser.add_argument("--no-update-index", action="store_true")
    args = parser.parse_args(argv)
    outputs = run(
        zip_path=args.zip_path,
        output_dir=args.output_dir,
        stem=args.stem,
        min_train_decisive_matches=args.min_train_decisive_matches,
        test_block_decisive_matches=args.test_block_decisive_matches,
        bootstrap_replicates=args.bootstrap_replicates,
        update_index=not args.no_update_index,
        expected_sha256=args.expected_sha256,
    )
    print(json.dumps({key: str(value) for key, value in outputs.items()}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
