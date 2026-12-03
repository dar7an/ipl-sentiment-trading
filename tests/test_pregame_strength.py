"""Offline synthetic tests for leak-aware pregame cricket-strength evaluation.

The fixtures in this file are synthetic structural validation data only. They
are not empirical IPL observations and are never substituted for missing
historical data.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from ipl_sentiment_trading.artifact_store import (
    load_artifact_index,
    read_artifact_text,
    write_artifact_text,
)
from ipl_sentiment_trading.eval.pregame_strength import (
    CAUSAL_MODEL_SPECS,
    NONCAUSAL_MODEL_SPECS,
    build_pregame_feature_rows,
    load_pregame_dataset,
    run_expanding_pregame_evaluation,
)
from ipl_sentiment_trading.provenance.ingestion import sha256_file
from ipl_sentiment_trading.research.pregame_strength_experiment import (
    has_significant_improvement,
    refresh_artifact_index,
)
from ipl_sentiment_trading.research.pregame_strength_experiment import (
    run as run_experiment,
)


def _registry(names: list[str]) -> dict[str, str]:
    return {name: hashlib.sha256(name.encode("utf-8")).hexdigest()[:8] for name in names}


def _payload(
    *,
    match_date: str,
    match_number: int,
    teams: tuple[str, str],
    players: dict[str, list[str]],
    winner: str | None,
    batter_runs: int = 4,
    toss_winner: str | None = None,
    toss_decision: str = "field",
    dates: list[str] | None = None,
) -> dict:
    all_names = [name for names in players.values() for name in names]
    batter = all_names[0]
    bowler = all_names[-1]
    outcome = {"winner": winner, "by": {"runs": 1}} if winner else {"result": "no result"}
    return {
        "meta": {"data_version": "1.3.0", "created": "2026-01-01", "revision": 1},
        "info": {
            "balls_per_over": 6,
            "dates": dates or [match_date],
            "event": {"name": "Indian Premier League", "match_number": match_number},
            "gender": "male",
            "match_type": "T20",
            "overs": 20,
            "outcome": outcome,
            "players": players,
            "registry": {"people": _registry(all_names)},
            "season": int(match_date[:4]),
            "team_type": "club",
            "teams": list(teams),
            "toss": {"decision": toss_decision, "winner": toss_winner or teams[0]},
            "venue": "Synthetic Ground",
        },
        "innings": [
            {
                "team": teams[0],
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            {
                                "actual_delivery": "0.1",
                                "batter": batter,
                                "bowler": bowler,
                                "non_striker": batter,
                                "runs": {"batter": batter_runs, "extras": 0, "total": batter_runs},
                            }
                        ],
                    }
                ],
            }
        ],
    }


def _write_zip(path: Path, matches: dict[str, dict]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("README.txt", "synthetic\n")
        archive.writestr("LICENSE.txt", "ODC-By\n")
        for name, payload in matches.items():
            archive.writestr(name, json.dumps(payload))


def _two_team_players(prefix_a: str, prefix_b: str) -> dict[str, list[str]]:
    return {
        "Alpha": [f"{prefix_a}{index}" for index in range(11)],
        "Gamma": [f"{prefix_b}{index}" for index in range(11)],
    }


def test_recorded_immutable_archive_hash_matches_repository_artifact():
    repo = Path(__file__).resolve().parents[1]
    retrieval = (repo / "research-output/cricsheet-player-xi/ipl_json.retrieval.txt").read_text(
        encoding="utf-8"
    )
    zip_path = repo / "research-output/cricsheet-player-xi/ipl_json.zip"
    assert "46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495" in retrieval
    assert sha256_file(zip_path) == "46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495"
    assert "byte_count: 5214168" in retrieval
    assert zip_path.stat().st_size == 5214168


def test_immutable_hash_validation_and_no_result_preservation(tmp_path: Path):
    zip_path = tmp_path / "players.zip"
    players = _two_team_players("A", "G")
    decisive = _payload(
        match_date="2024-03-22",
        match_number=1,
        teams=("Alpha", "Gamma"),
        players=players,
        winner="Alpha",
    )
    no_result = _payload(
        match_date="2024-03-23",
        match_number=2,
        teams=("Alpha", "Gamma"),
        players=players,
        winner=None,
    )
    _write_zip(zip_path, {"9001.json": decisive, "9002.json": no_result})
    digest = sha256_file(zip_path)

    dataset = load_pregame_dataset(zip_path, expected_sha256=digest)

    assert dataset.hash_validated is True
    assert dataset.artifact_sha256 == digest
    assert len(dataset.matches) == 2
    assert [match.outcome_status for match in dataset.matches] == ["decisive", "no_result"]
    assert dataset.matches[1].outcome_a is None
    with pytest.raises(ValueError, match="sha256 mismatch"):
        load_pregame_dataset(zip_path, expected_sha256="0" * 64)


def test_same_day_history_is_excluded_and_target_match_fields_do_not_change_causal_features(tmp_path: Path):
    prior = _payload(
        match_date="2023-05-20",
        match_number=1,
        teams=("Alpha", "Beta"),
        players={"Alpha": [f"A{i}" for i in range(11)], "Beta": [f"B{i}" for i in range(11)]},
        winner="Alpha",
        batter_runs=8,
    )
    def target(*, batter_runs: int, toss_decision: str, prefixes: tuple[str, str] = ("A", "G")) -> dict:
        return _payload(
            match_date="2024-03-22",
            match_number=1,
            teams=("Alpha", "Gamma"),
            players=_two_team_players(*prefixes),
            winner="Alpha",
            batter_runs=batter_runs,
            toss_decision=toss_decision,
        )

    same_day_gamma = _payload(
        match_date="2024-03-22",
        match_number=2,
        teams=("Gamma", "Delta"),
        players={"Gamma": [f"G{i}" for i in range(11)], "Delta": [f"D{i}" for i in range(11)]},
        winner="Gamma",
        batter_runs=12,
    )

    def load_rows(directory: Path, target_payload: dict):
        zip_path = directory / "players.zip"
        _write_zip(
            zip_path,
            {"8001.json": prior, "9001.json": target_payload, "9002.json": same_day_gamma},
        )
        dataset = load_pregame_dataset(zip_path, expected_sha256=sha256_file(zip_path))
        return build_pregame_feature_rows(dataset.matches).rows

    (tmp_path / "low").mkdir()
    (tmp_path / "high").mkdir()
    low_rows = load_rows(tmp_path / "low", target(batter_runs=0, toss_decision="bat"))
    high_rows = load_rows(
        tmp_path / "high",
        target(batter_runs=12, toss_decision="field", prefixes=("X", "Y")),
    )
    low_target = next(row for row in low_rows if row["source_id"] == "9001")
    high_target = next(row for row in high_rows if row["source_id"] == "9001")

    assert low_target["causal_features"] == high_target["causal_features"]
    assert low_target["noncausal_toss_features"]["toss_decision_field"] == 0.0
    assert high_target["noncausal_toss_features"]["toss_decision_field"] == 1.0
    assert (
        low_target["noncausal_target_roster_features"]
        != high_target["noncausal_target_roster_features"]
    )
    assert low_target["causal_features"]["team_prior_matches_log1p_diff"] > 0.0
    assert low_target["causal_features"]["player_lagged_involvement_coverage_min"] is None


def test_multi_date_match_is_not_history_until_last_listed_date(tmp_path: Path):
    spillover = _payload(
        match_date="2024-03-20",
        match_number=1,
        teams=("Alpha", "Gamma"),
        players=_two_team_players("A", "G"),
        winner="Alpha",
        dates=["2024-03-20", "2024-03-21"],
    )
    target = _payload(
        match_date="2024-03-21",
        match_number=2,
        teams=("Alpha", "Beta"),
        players={"Alpha": [f"A{i}" for i in range(11)], "Beta": [f"B{i}" for i in range(11)]},
        winner="Alpha",
    )
    zip_path = tmp_path / "players.zip"
    _write_zip(zip_path, {"9001.json": spillover, "9002.json": target})

    dataset = load_pregame_dataset(zip_path, expected_sha256=sha256_file(zip_path))
    rows = build_pregame_feature_rows(dataset.matches).rows
    target_row = next(row for row in rows if row["source_id"] == "9002")
    spillover_row = next(row for row in rows if row["source_id"] == "9001")

    assert spillover_row["date"] == "2024-03-20"
    assert spillover_row["availability_date"] == "2024-03-21"
    assert spillover_row["multi_date_match"] is True
    assert target_row["causal_features"]["team_prior_matches_log1p_diff"] == 0.0
    assert target_row["causal_features"]["team_elo_diff"] == 0.0
    assert target_row["lagged_roster_sources"]["Alpha"] is None
    assert target_row["lagged_roster_sources"]["Beta"] is None


def test_no_result_deliveries_update_run_rate_proxy_but_not_win_results(tmp_path: Path):
    players = _two_team_players("A", "G")
    no_result = _payload(
        match_date="2024-03-20",
        match_number=1,
        teams=("Alpha", "Gamma"),
        players=players,
        winner=None,
        batter_runs=6,
    )
    decisive = _payload(
        match_date="2024-03-21",
        match_number=2,
        teams=("Alpha", "Gamma"),
        players=players,
        winner="Alpha",
    )
    no_result["innings"].append(
        {
            "team": "Gamma",
            "overs": [
                {
                    "over": 0,
                    "deliveries": [
                        {
                            "actual_delivery": "0.1",
                            "batter": "G0",
                            "bowler": "A10",
                            "non_striker": "G0",
                            "runs": {"batter": 2, "extras": 0, "total": 2},
                        }
                    ],
                }
            ],
        }
    )
    zip_path = tmp_path / "players.zip"
    _write_zip(zip_path, {"9001.json": no_result, "9002.json": decisive})
    dataset = load_pregame_dataset(zip_path, expected_sha256=sha256_file(zip_path))
    rows = build_pregame_feature_rows(dataset.matches).rows
    target = next(row for row in rows if row["source_id"] == "9002")

    assert target["causal_features"]["team_win_rate_diff"] is None
    assert target["causal_features"]["team_recent_win_rate_diff"] is None
    assert target["causal_features"]["team_elo_diff"] == 0.0
    assert target["causal_features"]["team_net_run_rate_proxy_diff"] == pytest.approx(48.0)


def test_no_result_rows_are_preserved_but_not_binary_scored(tmp_path: Path):
    matches = {
        "9001.json": _payload(
            match_date="2024-03-20",
            match_number=1,
            teams=("Alpha", "Beta"),
            players={"Alpha": [f"A{i}" for i in range(11)], "Beta": [f"B{i}" for i in range(11)]},
            winner="Alpha",
        ),
        "9002.json": _payload(
            match_date="2024-03-21",
            match_number=2,
            teams=("Gamma", "Delta"),
            players={"Gamma": [f"G{i}" for i in range(11)], "Delta": [f"D{i}" for i in range(11)]},
            winner="Gamma",
        ),
        "9003.json": _payload(
            match_date="2024-03-22",
            match_number=3,
            teams=("Alpha", "Gamma"),
            players=_two_team_players("A", "G"),
            winner=None,
        ),
        "9004.json": _payload(
            match_date="2024-03-23",
            match_number=4,
            teams=("Alpha", "Gamma"),
            players=_two_team_players("A", "G"),
            winner="Alpha",
        ),
    }
    zip_path = tmp_path / "players.zip"
    _write_zip(zip_path, matches)
    dataset = load_pregame_dataset(zip_path, expected_sha256=sha256_file(zip_path))
    rows = build_pregame_feature_rows(dataset.matches).rows

    evaluation = run_expanding_pregame_evaluation(
        rows,
        min_train_decisive_matches=2,
        test_block_decisive_matches=1,
        bootstrap_replicates=100,
    )

    no_result_rows = [row for row in evaluation["evaluation_rows"] if row["outcome_status"] == "no_result"]
    assert len(no_result_rows) == 1
    assert no_result_rows[0]["outcome_a"] is None
    scored_intercept = evaluation["predictions"]["intercept_prior_frequency"]
    assert {row.match_id for row in scored_intercept} != {row["sequence"] for row in evaluation["evaluation_rows"]}
    assert all(row.outcome_a in (0, 1) for row in scored_intercept)


def test_causal_model_specs_do_not_use_target_roster_or_toss():
    causal_features = set().union(
        *(set(spec["features"]) for spec in CAUSAL_MODEL_SPECS.values())
    )
    assert not any(name.startswith("player_target_") for name in causal_features)
    assert not any(name.startswith("toss_") for name in causal_features)
    assert any(
        any(name.startswith("player_target_") for name in spec["features"])
        for spec in NONCAUSAL_MODEL_SPECS.values()
    )
    assert any(
        any(name.startswith("toss_") for name in spec["features"])
        for spec in NONCAUSAL_MODEL_SPECS.values()
    )


def test_significant_improvement_is_not_masked_by_other_null_comparisons():
    comparisons = [
        {"mean_difference": 0.001, "p_value_holm": 1.0},
        {"mean_difference": -0.001, "p_value_holm": 0.04},
    ]

    assert has_significant_improvement(comparisons) is True
    assert has_significant_improvement(comparisons[:1]) is False
    assert has_significant_improvement([{**comparisons[1], "mean_difference": 0.001}]) is False


def test_artifact_index_refresh_deduplicates_relative_and_absolute_paths(tmp_path: Path):
    repo = tmp_path / "repo"
    artifact_path = repo / "docs/research/index-test.json"
    write_artifact_text(artifact_path, "{\"ok\": true}", force_compress=True)
    compressed = artifact_path.with_suffix(artifact_path.suffix + ".gz")

    refresh_artifact_index([compressed], repo_root=repo)
    refresh_artifact_index([Path("docs/research/index-test.json.gz")], repo_root=repo)

    entries = load_artifact_index(repo / "docs/research/artifact-index.jsonl")
    assert len(entries) == 1
    assert entries[0]["logical_path"] == "docs/research/index-test.json"


def test_runner_writes_compressed_artifacts_and_offline_report(tmp_path: Path):
    zip_path = tmp_path / "players.zip"
    _write_zip(
        zip_path,
        {
            "9001.json": _payload(
                match_date="2024-03-20",
                match_number=1,
                teams=("Alpha", "Beta"),
                players={"Alpha": [f"A{i}" for i in range(11)], "Beta": [f"B{i}" for i in range(11)]},
                winner="Alpha",
            ),
            "9002.json": _payload(
                match_date="2024-03-21",
                match_number=2,
                teams=("Gamma", "Delta"),
                players={"Gamma": [f"G{i}" for i in range(11)], "Delta": [f"D{i}" for i in range(11)]},
                winner="Gamma",
            ),
            "9003.json": _payload(
                match_date="2024-03-22",
                match_number=3,
                teams=("Alpha", "Gamma"),
                players=_two_team_players("A", "G"),
                winner="Alpha",
            ),
        },
    )
    output_dir = tmp_path / "out"

    outputs = run_experiment(
        zip_path=zip_path,
        output_dir=output_dir,
        stem="synthetic-pregame",
        min_train_decisive_matches=2,
        test_block_decisive_matches=1,
        bootstrap_replicates=100,
        update_index=False,
        expected_sha256=sha256_file(zip_path),
    )

    assert outputs["json"].name.endswith(".json.gz")
    assert outputs["feature_panel"].name.endswith(".jsonl.gz")
    assert outputs["predictions"].name.endswith(".jsonl.gz")
    artifact = json.loads(read_artifact_text(outputs["json"]))
    assert artifact["offline_only"] is True
    assert artifact["synthetic_data_used_in_empirical_evaluation"] is False
    assert artifact["artifact_validation"]["hash_validated_offline"] is True
    report = outputs["report"].read_text(encoding="utf-8")
    assert "retrospectively revised rolling snapshot" in report
    assert "NON-CAUSAL" in report or "non-causal" in report
