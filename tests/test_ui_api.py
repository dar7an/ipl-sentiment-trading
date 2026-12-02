from __future__ import annotations

from fastapi.testclient import TestClient

from ipl_sentiment_trading.ui.server import _archive_odds_path, app


def test_keyless_explicit_jev_returns_actionable_client_error():
    response = TestClient(app).get("/api/analyze", params={"match": 74, "sentiment": "jev"})
    assert response.status_code == 400
    assert "requires TYPESAFE_API_KEY or JEV_API_KEY" in response.json()["error"]


def test_data_quality_endpoint_exposes_quarantine_and_limitations():
    response = TestClient(app).get("/api/data-quality", params={"match": 68})
    assert response.status_code == 200
    payload = response.json()
    assert payload["match_id"] == 68
    assert payload["comments_outside_interval_window"] == 27089
    assert "comments-outside-interval-window" in payload["issues"]
    assert "retrospective-comment-upvotes" in payload["limitations"]
    assert payload["odds_provenance"]["boundary_quotes_unverified"] > 0


def test_analyze_response_includes_data_quality_and_execution_diagnostics():
    response = TestClient(app).get(
        "/api/analyze",
        params={"match": 74, "sentiment": "none", "execution": "conservative"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["_data_quality"]["match_id"] == 74
    assert payload["formula_notes"]["execution"].startswith("conservative simulated execution")
    assert all("execution" in row["live_features"] for row in payload["intervals"])
    assert payload["intervals"][0]["live_features"]["execution"]["status"] == "not_proposed"


def test_archive_path_follows_custom_data_root(tmp_path):
    base = tmp_path / "data"
    archive = tmp_path / "archive" / "data_collection" / "the_odds_api" / "2025" / "74.json"
    archive.parent.mkdir(parents=True)
    archive.write_text("[]")
    assert _archive_odds_path(base, 74) == archive



def test_research_summary_endpoint_exposes_negative_and_inconclusive_evidence():
    response = TestClient(app).get("/api/research-summary")
    assert response.status_code == 200
    payload = response.json()
    assert "No predictive advantage" in payload["headline"]
    assert payload["contamination"]["status"] == "inconclusive"
    assert payload["predictive"]["incremental_text_brier"]["mean_difference"] > 0
    assert payload["timing"]["strongest_reaction"]["offset"] == -1
    assert payload["reddit_census"]["benchmarks"]["rediscovered"] == 3
    assert payload["reddit_census"]["coverage_state_counts"]["not-scanned"] == 188
    assert payload["reddit_all_season_census"]["benchmarks"]["rediscovered"] == 13
    assert payload["reddit_all_season_census"]["coverage_state_counts"]["not-scanned"] == 708
    assert payload["reddit_denovo_census"]["benchmark_evaluation"]["benchmark_validated"] == 11
    assert payload["reddit_denovo_census"]["coverage_state_counts"]["validated-thread-observed"] == 198
    assert payload["reddit_denovo_census"]["coverage_state_counts"]["not-scanned"] == 345
    assert payload["reddit_author_era_census"]["coverage_state_counts"]["validated-thread-observed"] == 719
    assert payload["reddit_author_era_census"]["coverage_state_counts"]["not-scanned"] == 4
    assert payload["reddit_author_era_census"]["author_era_informed"] is True
    assert payload["reddit_author_era_census"]["de_novo_independence_claimed"] is False
    assert payload["reddit_comment_provenance_pilot"]["comparison"]["overlap_rows_clean_top_level_archive"] == 19
    assert payload["reddit_comment_provenance_pilot"]["comparison"]["frozen_rows_in_successful_sample_windows"] == 19
    point_in_time = payload["reddit_comment_provenance_pilot"]["point_in_time_assessment"]
    assert point_in_time["sampled_overlaps_can_be_treated_as_point_in_time_original_text"] is False
    assert payload["execution"]["instant_mean_pnl_per_match"] < 0
    assert payload["execution"]["conservative_fills"] == 0
    assert payload["execution"]["instant_order_level_rates"]["denominator_count"] == 550
    assert payload["execution"]["instant_order_level_rates"]["fill_participation"]["numerator_count"] == 120
    assert payload["execution"]["conservative_order_level_rates"]["fill_participation"]["numerator_count"] == 0
    assert payload["execution"]["conservative_order_level_rates"]["no_fill"]["numerator_count"] == 549
    assert payload["execution"]["conservative_order_level_rates"]["cancellation"]["numerator_count"] == 1
    assert payload["predictive"]["team_strength_incremental_brier"]["p_value_holm"] == 1.0
    assert payload["denominator_evidence"]["request_count"] == 46
    assert payload["denominator_evidence"]["captured_sources"] == 27
    assert payload["denominator_evidence"]["failed_sources"] == 19
    assert payload["predictive"]["team_strength_artifact"].endswith(
        "2026-12-02-frozen-walkforward-vader-team-strength.json"
    )
    phase = payload["phase_heterogeneity"]
    assert phase["pregame_status"]["status"] == "no_paired_predictions"
    assert phase["second_innings_incremental_text_brier"]["p_value_holm"] == 1.0
    assert phase["second_innings_cricket_market_vs_market_brier"]["mean_difference"] > 0
    assert phase["second_innings_cricket_market_vs_market_brier"]["p_value_holm"] < 0.05
    assert payload["predictive"]["player_validated_joins"] == 71
    assert payload["predictive"]["player_join_frozen_matches"] == 71
    assert payload["predictive"]["player_lagged_incremental_brier"]["mean_difference"] > 0
    assert payload["predictive"]["player_lagged_incremental_brier"]["p_value_holm"] > 0.05
    assert payload["predictive"]["player_firstball_incremental_brier"]["p_value_holm"] == 1.0
    assert payload["reddit_comment_era_pilot"]["request_accounting"]["requests_attempted"] == 17
    assert payload["reddit_comment_era_pilot"]["overall"]["retrieval_lag_seconds_distribution"]["median"] == 3711073.0
    comment_assessment = payload["reddit_comment_era_pilot"]["causal_provenance_assessment"]
    assert comment_assessment["adequate_for_causal_point_in_time_research_across_2016_2026"] is False
    assert payload["team_attributed_construct"]["gate_passed"] is False
    assert payload["team_attributed_construct"]["predictive_sensitivity"]["implemented"] is False
    assert payload["team_attributed_construct"]["verdict"]["team_attributed_construct"] == "control-only"
    assert payload["sentiment_construct_validity"]["corpus_summary"]["stored_comments"] == 567567
    assert payload["sentiment_construct_validity"]["team_attributed_share"] == 0.155108
    construct_verdict = payload["sentiment_construct_validity"]["verdicts"]["product_consequence"]
    assert construct_verdict.startswith("Retire aggregate VADER")
    assert payload["pregame_strength"]["evaluation_scope"]["evaluated_decisive_matches"] == 1133
    assert payload["pregame_strength"]["evaluation_scope"]["evaluated_no_result_matches_preserved_unscored"] == 9
    assert payload["pregame_strength"]["team_plus_player_vs_intercept_brier"]["p_value_holm"] == 1.0
    assert payload["pregame_strength"]["player_lagged_vs_intercept_brier"]["p_value_holm"] == 1.0
    assert payload["missing_artifacts"] == []
