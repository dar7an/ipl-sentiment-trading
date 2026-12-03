"""Machine-readable synthesis of committed research artifacts for the workbench."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ipl_sentiment_trading.artifact_store import read_artifact_text

ROOT = Path(__file__).resolve().parents[3]
WALKFORWARD_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json"
LEADLAG_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-leadlag-placebo-vader.json"
REDDIT_CENSUS_ARTIFACT = ROOT / "docs/research/reddit-thread-census-pilot/reddit-thread-census-summary.json"
TEAM_STRENGTH_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-frozen-walkforward-vader-team-strength.json"
PLAYER_STRENGTH_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-cricsheet-player-strength-sensitivity.json"
PLAYER_LINKAGE_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-cricsheet-player-linkage.json"
PREGAME_STRENGTH_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-pregame-cricket-strength-baseline.json"
CONSTRUCT_VALIDITY_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-vader-construct-validity.json"
REDDIT_COMMENT_ERA_ARTIFACT = ROOT / "docs/research/reddit-comment-era-provenance-pilot-2016-2026/summary.json"
TEAM_ATTRIBUTED_CONSTRUCT_ARTIFACT = (
    ROOT / "docs/research/experiments/2026-12-02-team-attributed-sentiment-construct.json"
)
EXECUTION_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-simulated-execution-vader.json"
PHASE_ARTIFACT = ROOT / "docs/research/experiments/2026-12-02-phase-heterogeneity-vader.json"
PHASE_PREDICTIONS_ARTIFACT = (
    ROOT / "docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json"
)
DENOMINATOR_EVIDENCE_ARTIFACT = ROOT / "research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json"
REDDIT_ALL_SEASON_CENSUS_ARTIFACT = (
    ROOT / "docs/research/reddit-thread-census-all-season-benchmarks/reddit-thread-census-summary.json"
)
REDDIT_DENOVO_CENSUS_ARTIFACT = ROOT / "docs/research/reddit-thread-census-denovo-2016-2026/summary.json"
REDDIT_COMMENT_PILOT_ARTIFACT = ROOT / "docs/research/reddit-comment-provenance-pilot-2024-opening/summary.json"
REDDIT_AUTHOR_ERA_CENSUS_ARTIFACT = ROOT / "docs/research/reddit-thread-census-author-era-2016-2026/summary.json"


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(read_artifact_text(path))
    except (OSError, ValueError):
        return None


def _model_row(model: dict[str, Any]) -> dict[str, Any]:
    test = model.get("test", {})
    calibration = model.get("calibration_test", [])
    calibration_rows = [
        row for row in calibration
        if row.get("n") and row.get("calibration_gap") is not None
    ]
    weighted_n = sum(int(row.get("n", 0)) for row in calibration_rows)
    weighted_gap = sum(
        abs(float(row.get("calibration_gap", 0.0))) * int(row.get("n", 0))
        for row in calibration_rows
    )
    return {
        "label": model.get("label"),
        "coverage": test.get("coverage"),
        "scored_intervals": test.get("scored_intervals"),
        "abstained_intervals": test.get("abstained_intervals"),
        "match_mean_brier": test.get("match_mean_brier"),
        "match_mean_log_loss": test.get("match_mean_log_loss"),
        "mean_abs_calibration_gap": (weighted_gap / weighted_n) if weighted_n else None,
    }


def _comparison(rows: list[dict[str, Any]], model: str, reference: str, metric: str) -> dict[str, Any] | None:
    row = next(
        (
            row
            for row in rows
            if row.get("model_key") == model
            and row.get("reference_key") == reference
            and row.get("metric") == metric
        ),
        None,
    )
    if row is None:
        return None
    return {
        "mean_difference": row.get("mean_difference"),
        "ci_lower": row.get("ci_lower"),
        "ci_upper": row.get("ci_upper"),
        "p_value_holm": row.get("p_value_holm"),
        "n_matches": row.get("n_matches"),
        "positive_meaning": row.get("positive_meaning"),
    }


def _phase_comparison(
    rows: list[dict[str, Any]], phase: str, model: str, reference: str, metric: str
) -> dict[str, Any] | None:
    row = next(
        (
            row
            for row in rows
            if row.get("phase") == phase
            and row.get("model_key") == model
            and row.get("reference_key") == reference
            and row.get("metric") == metric
        ),
        None,
    )
    if row is None:
        return None
    comparison = row.get("comparison") or {}
    return {
        "status": row.get("status"),
        "mean_difference": comparison.get("mean_difference"),
        "ci_lower": comparison.get("ci_lower"),
        "ci_upper": comparison.get("ci_upper"),
        "p_value_holm": comparison.get("p_value_holm"),
        "n_matches": comparison.get("n_matches"),
        "joint_coverage": row.get("joint_coverage"),
    }


def research_summary() -> dict[str, Any]:
    """Summarize committed artifacts without treating them as confirmatory evidence."""

    walkforward = _load_json(WALKFORWARD_ARTIFACT) or {}
    leadlag = _load_json(LEADLAG_ARTIFACT) or {}
    reddit = _load_json(REDDIT_CENSUS_ARTIFACT) or {}
    reddit_all = _load_json(REDDIT_ALL_SEASON_CENSUS_ARTIFACT) or {}
    reddit_denovo = _load_json(REDDIT_DENOVO_CENSUS_ARTIFACT) or {}
    reddit_comment = _load_json(REDDIT_COMMENT_PILOT_ARTIFACT) or {}
    reddit_author_era = _load_json(REDDIT_AUTHOR_ERA_CENSUS_ARTIFACT) or {}
    team_strength = _load_json(TEAM_STRENGTH_ARTIFACT) or {}
    player_strength = _load_json(PLAYER_STRENGTH_ARTIFACT) or {}
    player_linkage = _load_json(PLAYER_LINKAGE_ARTIFACT) or {}
    pregame_strength = _load_json(PREGAME_STRENGTH_ARTIFACT) or {}
    construct_validity = _load_json(CONSTRUCT_VALIDITY_ARTIFACT) or {}
    reddit_comment_era = _load_json(REDDIT_COMMENT_ERA_ARTIFACT) or {}
    team_construct = _load_json(TEAM_ATTRIBUTED_CONSTRUCT_ARTIFACT) or {}
    execution = _load_json(EXECUTION_ARTIFACT) or {}
    phase = _load_json(PHASE_ARTIFACT) or {}
    phase_predictions = _load_json(PHASE_PREDICTIONS_ARTIFACT) or {}
    denominator_evidence = _load_json(DENOMINATOR_EVIDENCE_ARTIFACT) or {}
    construct_directionality = construct_validity.get("directionality") or {}
    construct_text_corpus = construct_validity.get("text_quality", {}).get("corpus") or {}
    construct_event_arms = construct_validity.get("event_consistency", {}).get("arms") or {}
    execution_profiles = execution.get("profiles", {})
    instant_profile = execution_profiles.get("instant", {})
    conservative_profile = execution_profiles.get("conservative", {})
    paired_execution = execution.get("paired_comparison", {})
    comparisons = walkforward.get("comparisons", [])
    models = [_model_row(row) for row in walkforward.get("models", [])]
    strongest_reaction = next(
        (
            row
            for row in leadlag.get("effects", [])
            if row.get("target_key") == "market_revision"
            and row.get("offset") == -1
            and row.get("direction") == "lag/reaction"
        ),
        None,
    )
    missing_artifacts = [
        str(path.relative_to(ROOT))
        for path, payload in (
            (WALKFORWARD_ARTIFACT, walkforward),
            (LEADLAG_ARTIFACT, leadlag),
            (REDDIT_CENSUS_ARTIFACT, reddit),
            (REDDIT_ALL_SEASON_CENSUS_ARTIFACT, reddit_all),
            (REDDIT_DENOVO_CENSUS_ARTIFACT, reddit_denovo),
            (REDDIT_COMMENT_PILOT_ARTIFACT, reddit_comment),
            (REDDIT_AUTHOR_ERA_CENSUS_ARTIFACT, reddit_author_era),
            (EXECUTION_ARTIFACT, execution),
            (TEAM_STRENGTH_ARTIFACT, team_strength),
            (PLAYER_STRENGTH_ARTIFACT, player_strength),
            (PLAYER_LINKAGE_ARTIFACT, player_linkage),
            (PREGAME_STRENGTH_ARTIFACT, pregame_strength),
            (CONSTRUCT_VALIDITY_ARTIFACT, construct_validity),
            (REDDIT_COMMENT_ERA_ARTIFACT, reddit_comment_era),
            (TEAM_ATTRIBUTED_CONSTRUCT_ARTIFACT, team_construct),
            (PHASE_ARTIFACT, phase),
            (PHASE_PREDICTIONS_ARTIFACT, phase_predictions),
            (DENOMINATOR_EVIDENCE_ARTIFACT, denominator_evidence),
        )
        if not payload
    ]
    return {
        "schema_version": 1,
        "headline": (
            "No predictive advantage over the market has been demonstrated in the frozen IPL 2024 corpus; "
            "aggregate VADER is construct-invalid as team/outcome sentiment, and market baselines remain strongest."
        ),
        "predictive": {
            "artifact": str(WALKFORWARD_ARTIFACT.relative_to(ROOT)),
            "team_strength_artifact": str(TEAM_STRENGTH_ARTIFACT.relative_to(ROOT)),
            "models": models,
            "incremental_text_brier": _comparison(
                comparisons, "cricket+market+text", "cricket+market", "brier"
            ),
            "incremental_text_log_loss": _comparison(
                comparisons, "cricket+market+text", "cricket+market", "log_loss"
            ),
            "cricket_market_vs_market_brier": _comparison(
                comparisons, "cricket+market", "market-only", "brier"
            ),
            "team_strength_incremental_brier": _comparison(
                team_strength.get("comparisons", []),
                "cricket+market+team-strength",
                "cricket+market",
                "brier",
            ),
            "team_strength_models": [
                _model_row(row)
                for row in team_strength.get("models", [])
                if "team strength" in str(row.get("label", "")).lower()
            ],
            "player_strength_artifact": str(PLAYER_STRENGTH_ARTIFACT.relative_to(ROOT)),
            "player_linkage_artifact": str(PLAYER_LINKAGE_ARTIFACT.relative_to(ROOT)),
            "player_validated_joins": (player_linkage.get("validation") or {}).get("validated_joins"),
            "player_join_frozen_matches": (player_linkage.get("validation") or {}).get("frozen_matches"),
            "player_lagged_incremental_brier": _comparison(
                player_strength.get("comparisons", []),
                "cricket+market+player-lagged",
                "cricket+market",
                "brier",
            ),
            "player_firstball_incremental_brier": _comparison(
                player_strength.get("comparisons", []),
                "cricket+market+player-firstball",
                "cricket+market",
                "brier",
            ),
        },
        "phase_heterogeneity": {
            "artifact": str(PHASE_ARTIFACT.relative_to(ROOT)),
            "predictions_artifact": str(PHASE_PREDICTIONS_ARTIFACT.relative_to(ROOT)),
            "pregame_status": _phase_comparison(
                phase.get("comparisons", []),
                "pregame",
                "cricket+market+text",
                "cricket+market",
                "brier",
            ),
            "second_innings_incremental_text_brier": _phase_comparison(
                phase.get("comparisons", []),
                "second_innings",
                "cricket+market+text",
                "cricket+market",
                "brier",
            ),
            "second_innings_cricket_market_vs_market_brier": _phase_comparison(
                phase.get("comparisons", []),
                "second_innings",
                "cricket+market",
                "market-only",
                "brier",
            ),
            "second_innings_cricket_market_vs_market_log_loss": _phase_comparison(
                phase.get("comparisons", []),
                "second_innings",
                "cricket+market",
                "market-only",
                "log_loss",
            ),
        },
        "timing": {
            "artifact": str(LEADLAG_ARTIFACT.relative_to(ROOT)),
            "interpretation": (
                "No positive-offset arm passes the nominal, placebo, and boundary-ordering "
                "criteria; adjacent boundary-contiguous rows cannot establish exact ordering."
            ),
            "strongest_reaction": None
            if strongest_reaction is None
            else {
                "target_label": strongest_reaction.get("target_label"),
                "offset": strongest_reaction.get("offset"),
                "mean_effect": strongest_reaction.get("mean_effect"),
                "placebo_adjusted_mean": strongest_reaction.get("placebo_adjusted_mean"),
                "placebo_adjusted_ci_lower": strongest_reaction.get("placebo_adjusted_ci_lower"),
                "placebo_adjusted_ci_upper": strongest_reaction.get("placebo_adjusted_ci_upper"),
                "p_value_holm": strongest_reaction.get("p_value_holm"),
            },
        },
        "contamination": {
            "status": "inconclusive",
            "artifact": "docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated-strict-cost.md",
            "summary": (
                "A 121-call strict-cost pilot completed under $0.05, but residual clues, "
                "correct-team probability-mass signal, invalid within-fixture dependence handling, "
                "and an instruction-following-only positive control leave contamination inconclusive."
            ),
        },
        "denominator_evidence": {
            "artifact": str(DENOMINATOR_EVIDENCE_ARTIFACT.relative_to(ROOT)),
            "request_count": denominator_evidence.get("request_count"),
            "max_requests": denominator_evidence.get("max_requests"),
            "captured_sources": sum(
                source.get("access_status") == "captured"
                for source in denominator_evidence.get("sources", [])
            ),
            "failed_sources": sum(
                source.get("access_status") != "captured"
                for source in denominator_evidence.get("sources", [])
            ),
            "sources_payload_sha256": denominator_evidence.get("sources_payload_sha256"),
        },
        "execution": {
            "artifact": str(EXECUTION_ARTIFACT.relative_to(ROOT)),
            "instant_mean_pnl_per_match": instant_profile.get("mean_realized_pnl_per_match"),
            "instant_fills": instant_profile.get("fills"),
            "conservative_fills": conservative_profile.get("fills"),
            "instant_order_level_rates": instant_profile.get("execution", {}).get("order_level_rates"),
            "conservative_order_level_rates": conservative_profile.get("execution", {}).get("order_level_rates"),
            "fill_rate_scope": conservative_profile.get("execution", {}).get("fill_rate_by_requested_stake_scope"),
            "conservative_non_fill_reasons": conservative_profile.get("execution", {}).get("non_fill_reasons"),
            "paired_mean_difference": paired_execution.get("mean_realized_pnl_difference_per_match"),
            "paired_ci_lower": paired_execution.get("ci_lower"),
            "paired_ci_upper": paired_execution.get("ci_upper"),
            "interpretation": (
                "Even the zero-added-cost instant sensitivity baseline lost money on average; "
                "the conservative profile had zero fills, so there is no executable return stream."
            ),
        },
        "reddit_census": {
            "artifact": str(REDDIT_CENSUS_ARTIFACT.relative_to(ROOT)),
            "requests_attempted": reddit.get("requests_attempted"),
            "benchmarks": reddit.get("benchmarks"),
            "target_state_counts": reddit.get("target_state_counts"),
            "coverage_state_counts": reddit.get("coverage_state_counts"),
            "denominator_match_count": reddit.get("denominator_match_count"),
        },
        "reddit_all_season_census": {
            "artifact": str(REDDIT_ALL_SEASON_CENSUS_ARTIFACT.relative_to(ROOT)),
            "requests_attempted": reddit_all.get("requests_attempted"),
            "benchmarks": reddit_all.get("benchmarks"),
            "coverage_state_counts": reddit_all.get("coverage_state_counts"),
            "denominator_match_count": reddit_all.get("denominator_match_count"),
        },
        "reddit_denovo_census": {
            "artifact": str(REDDIT_DENOVO_CENSUS_ARTIFACT.relative_to(ROOT)),
            "requests_attempted": reddit_denovo.get("requests_attempted"),
            "reddit_requests_attempted": reddit_denovo.get("reddit_requests_attempted"),
            "benchmark_evaluation": reddit_denovo.get("benchmark_evaluation"),
            "coverage_state_counts": reddit_denovo.get("coverage_state_counts"),
            "denominator_match_count": reddit_denovo.get("denominator_match_count"),
            "fixture_spine_rows": reddit_denovo.get("fixture_spine_rows"),
            "candidate_count": reddit_denovo.get("candidate_count"),
        },
        "reddit_comment_provenance_pilot": {
            "artifact": str(REDDIT_COMMENT_PILOT_ARTIFACT.relative_to(ROOT)),
            "planned_probe_count": reddit_comment.get("planned_probe_count"),
            "completed_probe_count": reddit_comment.get("completed_probe_count"),
            "comparison": reddit_comment.get("comparison"),
            "point_in_time_assessment": reddit_comment.get("point_in_time_assessment"),
            "privacy": reddit_comment.get("privacy"),
        },
        "pregame_strength": {
            "artifact": str(PREGAME_STRENGTH_ARTIFACT.relative_to(ROOT)),
            "evaluation_scope": pregame_strength.get("evaluation_scope"),
            "causal_model_summaries": {
                key: (value.get("test") or {})
                for key, value in (pregame_strength.get("causal_model_summaries") or {}).items()
            },
            "team_plus_player_vs_intercept_brier": _comparison(
                pregame_strength.get("causal_comparisons_holm_family", []),
                "team_plus_player",
                "intercept_prior_frequency",
                "brier",
            ),
            "player_lagged_vs_intercept_brier": _comparison(
                pregame_strength.get("causal_comparisons_holm_family", []),
                "player_lagged",
                "intercept_prior_frequency",
                "brier",
            ),
        },
        "reddit_author_era_census": {
            "artifact": str(REDDIT_AUTHOR_ERA_CENSUS_ARTIFACT.relative_to(ROOT)),
            "author_era_informed": reddit_author_era.get("author_era_informed"),
            "de_novo_independence_claimed": reddit_author_era.get("de_novo_independence_claimed"),
            "targeted_http_requests_attempted": reddit_author_era.get("targeted_http_requests_attempted"),
            "coverage_state_counts": reddit_author_era.get("coverage_state_counts"),
            "season_state_counts": reddit_author_era.get("season_state_counts"),
            "denominator_match_count": reddit_author_era.get("denominator_match_count"),
            "benchmark_evaluation": reddit_author_era.get("benchmark_evaluation"),
            "de_novo_comparison": reddit_author_era.get("de_novo_comparison"),
        },
        "reddit_comment_era_pilot": {
            "artifact": str(REDDIT_COMMENT_ERA_ARTIFACT.relative_to(ROOT)),
            "target_slot_denominator": reddit_comment_era.get("target_slot_denominator"),
            "selected_target_count": reddit_comment_era.get("selected_target_count"),
            "excluded_target_count": reddit_comment_era.get("excluded_target_count"),
            "request_accounting": reddit_comment_era.get("request_accounting"),
            "overall": reddit_comment_era.get("overall"),
            "causal_provenance_assessment": reddit_comment_era.get("causal_provenance_assessment"),
            "endpoint_unavailability_vs_absence": reddit_comment_era.get("endpoint_unavailability_vs_absence"),
        },
        "team_attributed_construct": {
            "artifact": str(TEAM_ATTRIBUTED_CONSTRUCT_ARTIFACT.relative_to(ROOT)),
            "gate_passed": (team_construct.get("predeclared_event_validation") or {}).get("gate_passed"),
            "failure_counts": (
                (team_construct.get("predeclared_event_validation") or {}).get("failure_counts_not_mutually_exclusive")
            ),
            "attribution_summary": team_construct.get("attribution_summary"),
            "predictive_sensitivity": team_construct.get("predictive_sensitivity"),
            "verdict": team_construct.get("verdict"),
        },
        "sentiment_construct_validity": {
            "artifact": str(CONSTRUCT_VALIDITY_ARTIFACT.relative_to(ROOT)),
            "corpus_summary": construct_validity.get("corpus_summary"),
            "team_attributed_share": construct_directionality.get("team_attributed_share"),
            "in_window_shares": construct_directionality.get("in_window_shares"),
            "mean_lexical_cancellation_share": (
                (construct_directionality.get("interval_cancellation_share_distribution") or {}).get("mean")
            ),
            "opposing_signed_camp_intervals": (
                construct_directionality.get("opposing_signed_camp_intervals")
            ),
            "quality": {
                "any_quality_flag": (
                    construct_text_corpus.get("any_quality_flag")
                ),
                "stored_comments": (
                    construct_text_corpus.get("stored_comments")
                ),
                "shares_of_stored": (
                    construct_text_corpus.get("shares_of_stored")
                ),
            },
            "raw_vader_event_reactions": {
                key: (
                    construct_event_arms.get(key, {}).get("metrics", {}).get("raw_vader")
                )
                for key in ("boundary", "wicket", "quiet_control", "terminal")
            },
            "trivial_baseline_correlation": (construct_validity.get("baseline_comparison") or {}).get("pooled_pearson"),
            "verdicts": construct_validity.get("verdicts"),
        },
        "limitations": [
            "Frozen 2024 data are a development/sabotage corpus, not confirmatory evidence.",
            ("Multi-season pregame structural cricket statistics are descriptive only: no causal model "
                 "significantly beat the expanding intercept baseline after Holm correction."),
            "Multi-season odds and timestamped sentiment remain absent.",
            ("Quote receipt times, ball clocks, XI announcement instants, and official reduced-over/DLS "
                 "targets are unreliable or missing."),
            "Trading output is simulated paper accounting only and is evaluated separately from forecast quality.",
            ("Cricsheet player lists include replacements, lack publication times, and come from a revised "
                 "rolling snapshot; the first-ball roster configuration is not causal proof."),
            ("Phase-text inference is conditioned on informative joint coverage; five held-out matches "
                 "contribute zero paired rows and match 32 has impossible chronology."),
            ("Reddit thread-container coverage is strong but not comment coverage: author-era-informed scanning "
                 "validated 719/730 structural rows, while comments, deletion/licensing compliance, and "
                 "point-in-time original-text proof remain unresolved; comment overlap is internally consistent "
                 "but not independently replayable, and the scan exceeded its session request cap by six "
                 "disclosed pre-harness operations."),
            ("Execution order-level rates are descriptive over signal-generated proposals only; "
                 "the conditional requested-stake ratio is explicitly not cross-profile participation evidence."),
            "The provider-backed remediated pilot is only a data-generating pilot; contamination remains inconclusive.",
        ],
        "missing_artifacts": missing_artifacts,
    }
