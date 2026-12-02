"""Offline tests for Cricsheet player-list linkage and player-strength causality.

All matches in this file are synthetic fixtures. They are not empirical IPL
observations and are never reported as evidence.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ipl_sentiment_trading.domain.models import (
    CorpusMatch,
    Interval,
    MatchSummary,
    RawBall,
    RawBallScore,
    TeamRef,
)
from ipl_sentiment_trading.eval.baselines import (
    PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS,
    extract_baseline_features,
    modality_available,
)
from ipl_sentiment_trading.eval.leak_safe import EvaluationInterval, EvaluationMatch
from ipl_sentiment_trading.eval.player_strength import (
    enrich_evaluation_matches_with_player_strength,
    linkage_payload,
    load_cricsheet_player_dataset,
    validate_frozen_cricsheet_joins,
    write_linkage_reports,
)


def _team(name: str) -> TeamRef:
    return TeamRef(name=name, abbreviation=name[:3].upper())


def _payload(
    *,
    match_date: str,
    match_number: int | None,
    stage: str | None,
    teams: tuple[str, str],
    players: dict[str, list[str]],
    winner: str | None,
    batter: str,
    bowler: str,
    batter_runs: int = 4,
) -> dict:
    event: dict[str, object] = {"name": "Indian Premier League"}
    if match_number is not None:
        event["match_number"] = match_number
    if stage is not None:
        event["stage"] = stage
    registry = {
        name: hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
        for names in players.values()
        for name in names
    }
    outcome = {"winner": winner, "by": {"runs": 1}} if winner else {"result": "no result"}
    return {
        "meta": {"data_version": "1.3.0", "created": "2026-01-01", "revision": 1},
        "info": {
            "balls_per_over": 6,
            "dates": [match_date],
            "event": event,
            "gender": "male",
            "match_type": "T20",
            "overs": 20,
            "outcome": outcome,
            "players": players,
            "registry": {"people": registry},
            "season": int(match_date[:4]),
            "team_type": "club",
            "teams": list(teams),
            "toss": {"decision": "bat", "winner": teams[0]},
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


def _corpus_match(
    match_id: int,
    *,
    round_name: str,
    start: datetime,
    team_a: str,
    team_b: str,
    terminal: datetime | None = None,
) -> CorpusMatch:
    terminal = terminal or start + timedelta(hours=3)
    return CorpusMatch(
        summary=MatchSummary(
            match_id=match_id,
            team_a=_team(team_a),
            team_b=_team(team_b),
            round=round_name,
            date=start.strftime("%Y-%m-%d %I:%M:%S %p IST"),
            winner=team_a,
        ),
        intervals=[Interval(name="synthetic", start_time=start, end_time=start + timedelta(hours=3))],
        odds=[],
        balls=[
            RawBall(
                ball=0.1,
                updated_at=terminal,
                name=team_a,
                score=RawBallScore(runs=1, ball=True),
            )
        ],
    )


def _evaluation_match(
    match_id: int,
    *,
    start: datetime,
    team_a: str,
    team_b: str,
    cricket_available: bool = True,
) -> EvaluationMatch:
    end = start + timedelta(hours=3)
    return EvaluationMatch(
        match_id=match_id,
        start_time=start,
        team_a=team_a,
        team_b=team_b,
        outcome_a=1,  # type: ignore[arg-type]
        result_available_time=end,
        intervals=[
            EvaluationInterval(
                match_id=match_id,
                name="synthetic",
                end_time=end,
                features={"p_fair_a": 0.55},
                market_available=True,
                cricket_available=cricket_available,
            )
        ],
    )


def _players(a: str, b: str) -> dict[str, list[str]]:
    return {"Alpha": [a], "Gamma": [b]}


def test_strict_join_validates_team_date_and_playoff_structure(tmp_path: Path):
    zip_path = tmp_path / "players.zip"
    playoff = _payload(
        match_date="2024-05-26",
        match_number=None,
        stage="Final",
        teams=("Alpha", "Gamma"),
        players=_players("A1", "G1"),
        winner="Alpha",
        batter="A1",
        bowler="G1",
    )
    _write_zip(zip_path, {"9001.json": playoff})
    dataset = load_cricsheet_player_dataset(zip_path)
    start = datetime(2024, 5, 26, 19, 30)
    corpus = [
        _corpus_match(74, round_name="Final", start=start, team_a="Alpha", team_b="Gamma")
    ]
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)
    assert linkage.rows[0].status == "validated"
    assert linkage.rows[0].expected_key == "ipl-2024-playoff-final"
    assert linkage.rows[0].cricsheet_source_id == "9001"
    assert 74 in linkage.validated

    wrong_date = [
        _corpus_match(
            74,
            round_name="Final",
            start=start + timedelta(days=1),
            team_a="Alpha",
            team_b="Gamma",
        )
    ]
    mismatch = validate_frozen_cricsheet_joins(wrong_date, dataset)
    assert mismatch.rows[0].status == "mismatch"
    assert any("date mismatch" in reason for reason in mismatch.rows[0].mismatch_reasons)
    assert not mismatch.validated

    wrong_teams = [
        _corpus_match(74, round_name="Final", start=start, team_a="Alpha", team_b="Beta")
    ]
    mismatch = validate_frozen_cricsheet_joins(wrong_teams, dataset)
    assert mismatch.rows[0].status == "mismatch"
    assert any("team-set mismatch" in reason for reason in mismatch.rows[0].mismatch_reasons)
    assert not mismatch.validated


def test_join_missingness_is_explicit_and_players_field_is_not_called_pure_xi(tmp_path: Path):
    zip_path = tmp_path / "players.zip"
    payload = _payload(
        match_date="2024-03-22",
        match_number=1,
        stage=None,
        teams=("Alpha", "Gamma"),
        players={"Alpha": [f"A{i}" for i in range(12)], "Gamma": [f"G{i}" for i in range(12)]},
        winner="Alpha",
        batter="A0",
        bowler="G0",
    )
    _write_zip(zip_path, {"9001.json": payload})
    dataset = load_cricsheet_player_dataset(zip_path)
    start = datetime(2024, 3, 22, 20)
    corpus = [_corpus_match(1, round_name="1st Match", start=start, team_a="Alpha", team_b="Gamma")]
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)
    assert linkage.summary["validated_joins"] == 1
    assert {63, 66, 70}.issubset(
        linkage.summary["structural_matches_absent_from_both_frozen_and_cricsheet"]
    )
    assert "ipl-2024-league-63" in linkage.summary["cricsheet_structural_keys_missing_after_validated_joins"]
    report = linkage_payload(linkage, dataset)
    assert "not treated as a validated pure playing XI" in report["source_interpretation"]["players_field"]
    assert linkage.rows[0].player_list_sizes == {"Alpha": 12, "Gamma": 12}


def _causal_dataset(tmp_path: Path, *, target_batter_runs: int, prior_batter_runs: int = 4):
    prior_alpha = _payload(
        match_date="2023-05-20",
        match_number=1,
        stage=None,
        teams=("Alpha", "Beta"),
        players={"Alpha": ["A1"], "Beta": ["B1"]},
        winner="Alpha",
        batter="A1",
        bowler="B1",
        batter_runs=prior_batter_runs,
    )
    prior_gamma = _payload(
        match_date="2023-05-21",
        match_number=2,
        stage=None,
        teams=("Gamma", "Delta"),
        players={"Gamma": ["G1"], "Delta": ["D1"]},
        winner="Gamma",
        batter="G1",
        bowler="D1",
    )
    target = _payload(
        match_date="2024-03-22",
        match_number=1,
        stage=None,
        teams=("Alpha", "Gamma"),
        players=_players("A1", "G1"),
        winner="Alpha",
        batter="A1",
        bowler="G1",
        batter_runs=target_batter_runs,
    )
    zip_path = tmp_path / "players.zip"
    _write_zip(zip_path, {"8001.json": prior_alpha, "8002.json": prior_gamma, "9001.json": target})
    return load_cricsheet_player_dataset(zip_path)


def test_lagged_player_features_ignore_target_match_but_use_prior_history(tmp_path: Path):
    start = datetime(2024, 3, 22, 20)
    corpus = [_corpus_match(1, round_name="1st Match", start=start, team_a="Alpha", team_b="Gamma")]
    evaluation = [_evaluation_match(1, start=start, team_a="Alpha", team_b="Gamma")]

    (tmp_path / "low").mkdir(parents=True, exist_ok=True)
    low_target = _causal_dataset(tmp_path / "low", target_batter_runs=0)
    (tmp_path / "high").mkdir(parents=True, exist_ok=True)
    high_target = _causal_dataset(tmp_path / "high", target_batter_runs=12)

    low_linkage = validate_frozen_cricsheet_joins(corpus, low_target)
    high_linkage = validate_frozen_cricsheet_joins(corpus, high_target)
    low = enrich_evaluation_matches_with_player_strength(evaluation, corpus, low_target, low_linkage)
    high = enrich_evaluation_matches_with_player_strength(evaluation, corpus, high_target, high_linkage)

    low_features = low.matches[0].pregame_features
    high_features = high.matches[0].pregame_features
    assert {
        key: value for key, value in low_features.items() if key.startswith("player_lagged")
    } == {
        key: value for key, value in high_features.items() if key.startswith("player_lagged")
    }
    assert low_features["player_lagged_batting_strike_rate_mean_diff"] is not None
    assert low.match_diagnostics[0]["eligible_history_matches"] == 2

    (tmp_path / "prior").mkdir(parents=True, exist_ok=True)
    changed_prior = _causal_dataset(tmp_path / "prior", target_batter_runs=0, prior_batter_runs=0)
    changed_linkage = validate_frozen_cricsheet_joins(corpus, changed_prior)
    changed = enrich_evaluation_matches_with_player_strength(evaluation, corpus, changed_prior, changed_linkage)
    assert (
        changed.matches[0].pregame_features["player_lagged_batting_strike_rate_mean_diff"]
        != low_features["player_lagged_batting_strike_rate_mean_diff"]
    )


def test_same_day_history_requires_terminal_visibility_before_target_start(tmp_path: Path):
    prior = _payload(
        match_date="2024-03-23",
        match_number=2,
        stage=None,
        teams=("Alpha", "Beta"),
        players={"Alpha": ["A1"], "Beta": ["B1"]},
        winner="Alpha",
        batter="A1",
        bowler="B1",
    )
    gamma_prior = _payload(
        match_date="2023-05-21",
        match_number=1,
        stage=None,
        teams=("Gamma", "Delta"),
        players={"Gamma": ["G1"], "Delta": ["D1"]},
        winner="Gamma",
        batter="G1",
        bowler="D1",
    )
    target = _payload(
        match_date="2024-03-23",
        match_number=3,
        stage=None,
        teams=("Alpha", "Gamma"),
        players=_players("A1", "G1"),
        winner="Alpha",
        batter="A1",
        bowler="G1",
    )
    zip_path = tmp_path / "players.zip"
    _write_zip(zip_path, {"9002.json": prior, "8001.json": gamma_prior, "9003.json": target})
    dataset = load_cricsheet_player_dataset(zip_path)
    prior_start = datetime(2024, 3, 23, 15, 30)
    target_start = datetime(2024, 3, 23, 19, 30)
    corpus = [
        _corpus_match(
            2,
            round_name="2nd Match",
            start=prior_start,
            team_a="Alpha",
            team_b="Beta",
            terminal=target_start + timedelta(minutes=1),
        ),
        _corpus_match(3, round_name="3rd Match", start=target_start, team_a="Alpha", team_b="Gamma"),
    ]
    evaluation = [
        _evaluation_match(2, start=prior_start, team_a="Alpha", team_b="Beta"),
        _evaluation_match(3, start=target_start, team_a="Alpha", team_b="Gamma"),
    ]
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)
    hidden = enrich_evaluation_matches_with_player_strength(evaluation, corpus, dataset, linkage)
    assert hidden.match_diagnostics[1]["eligible_history_matches"] == 1

    corpus[0] = _corpus_match(
        2,
        round_name="2nd Match",
        start=prior_start,
        team_a="Alpha",
        team_b="Beta",
        terminal=target_start - timedelta(minutes=1),
    )
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)
    visible = enrich_evaluation_matches_with_player_strength(evaluation, corpus, dataset, linkage)
    assert visible.match_diagnostics[1]["eligible_history_matches"] == 2


def test_player_feature_extraction_and_firstball_availability(tmp_path: Path):
    start = datetime(2024, 3, 22, 20)
    corpus = [_corpus_match(1, round_name="1st Match", start=start, team_a="Alpha", team_b="Gamma")]
    pregame = _evaluation_match(1, start=start, team_a="Alpha", team_b="Gamma", cricket_available=False)
    inplay = _evaluation_match(1, start=start, team_a="Alpha", team_b="Gamma", cricket_available=True)
    dataset = _causal_dataset(tmp_path, target_batter_runs=4)
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)
    enriched = enrich_evaluation_matches_with_player_strength([inplay], corpus, dataset, linkage).matches[0]

    row = extract_baseline_features(enriched, enriched.intervals[0], ("player_strength_lagged",))
    assert row["player_lagged_prior_involvement_logmean_diff"] is not None
    assert row["player_lagged_win_rate_mean_diff"] is not None
    assert modality_available(enriched, enriched.intervals[0], ("player_strength_lagged",)) is True
    assert modality_available(enriched, enriched.intervals[0], ("player_strength_firstball",)) is True

    pregame_enriched = pregame.model_copy(update={"pregame_features": enriched.pregame_features})
    assert modality_available(pregame_enriched, pregame_enriched.intervals[0], ("player_strength_firstball",)) is False
    assert "cricket+market+player-lagged" in PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS
    assert "cricket+market+team-strength+player-firstball" in PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS


def test_artifact_sha256_mismatch_fails_closed(tmp_path: Path):
    zip_path = tmp_path / "players.zip"
    payload = _payload(
        match_date="2024-03-22",
        match_number=1,
        stage=None,
        teams=("Alpha", "Gamma"),
        players=_players("A1", "G1"),
        winner="Alpha",
        batter="A1",
        bowler="G1",
    )
    _write_zip(zip_path, {"9001.json": payload})
    with pytest.raises(ValueError, match="sha256 mismatch"):
        load_cricsheet_player_dataset(zip_path, expected_sha256="0" * 64)


def test_linkage_report_json_uses_compressed_artifact_store(tmp_path: Path):
    from ipl_sentiment_trading.artifact_store import read_artifact_text

    players = _players("Alpha Batter", "Gamma Bowler")
    zip_path = tmp_path / "players.zip"
    payloads = {
        f"{index:07d}.json": _payload(
            match_date="2024-03-22",
            match_number=index,
            stage=None,
            teams=("Alpha", "Gamma"),
            players=players,
            winner="Alpha",
            batter="Alpha Batter",
            bowler="Gamma Bowler",
        )
        for index in range(1, 71)
    }
    _write_zip(zip_path, payloads)
    dataset = load_cricsheet_player_dataset(zip_path)
    corpus = [
        _corpus_match(
            index,
            round_name=f"{index}th Match",
            start=datetime(2024, 3, 22, 20),
            team_a="Alpha",
            team_b="Gamma",
        )
        for index in range(1, 71)
    ]
    linkage = validate_frozen_cricsheet_joins(corpus, dataset)

    paths = write_linkage_reports(linkage, dataset, tmp_path, stem="linkage")
    logical_path = tmp_path / "linkage.json"

    assert Path(paths["json"]) == tmp_path / "linkage.json.gz"
    assert not logical_path.exists()
    stored_payload = json.loads(read_artifact_text(logical_path))
    assert stored_payload["validation"]["validated_joins"] == 70


def test_reference_reconciliation_reads_compressed_artifacts(tmp_path: Path):
    from datetime import UTC

    from ipl_sentiment_trading.artifact_store import write_artifact_text
    from ipl_sentiment_trading.eval.experiment import (
        DataQualitySummary,
        ExperimentResult,
        PooledModelEvaluation,
    )
    from ipl_sentiment_trading.eval.player_strength_experiment import reconcile_frozen_reference_results
    from ipl_sentiment_trading.eval.stats import PredictiveScoreSummary

    score = PredictiveScoreSummary(
        total_matches=1,
        scored_matches=1,
        total_intervals=2,
        scored_intervals=2,
        abstained_intervals=0,
        coverage=1.0,
        match_mean_brier=0.2,
        match_mean_log_loss=0.5,
    )
    result = ExperimentResult(
        experiment_name="synthetic reconciliation fixture",
        generated_at=datetime.now(UTC),
        split_method="synthetic",
        n_matches=1,
        configuration={},
        assumptions=[],
        warnings=[],
        data_quality=DataQualitySummary(
            matches=1,
            intervals=2,
            matches_missing_outcome=0,
            intervals_missing_market=0,
            intervals_missing_text=0,
            intervals_missing_cricket=0,
            comments_used=0,
            comments_quarantined=0,
            matches_with_quarantined_comments=0,
        ),
        folds=[],
        models=[
            PooledModelEvaluation(
                model_key="market-only",
                label="Market only",
                feature_groups=["market"],
                test=score,
                calibration_test=[],
                folds_fitted=1,
                folds_not_fitted=0,
            )
        ],
        comparisons=[],
    )
    reference_path = tmp_path / "reference.json"
    reference_payload = {
        "models": [
            {
                "model_key": "market-only",
                "test": score.model_dump(mode="json"),
            }
        ]
    }
    stored_path = write_artifact_text(
        reference_path,
        json.dumps(reference_payload) + "\n",
        force_compress=True,
    )

    assert stored_path == tmp_path / "reference.json.gz"
    assert not reference_path.exists()
    reconciliation = reconcile_frozen_reference_results(result, (reference_path,))
    assert reconciliation["missing_reference_artifacts"] == []
    assert reconciliation["matched_rows"] == 1
    assert reconciliation["mismatched_rows"] == 0
    assert reconciliation["all_available_references_matched"] is True


def test_player_strength_logistic_baselines_fit_offline():
    start = datetime(2024, 3, 22, 20)
    rows = []
    for index, (outcome, diff) in enumerate(((0, -0.2), (1, 0.2)), start=1):
        match = _evaluation_match(index, start=start + timedelta(days=index), team_a="Alpha", team_b="Gamma")
        match.outcome_a = outcome  # type: ignore[assignment]
        match.pregame_features.update(
            {
                "player_lagged_history_available": True,
                "player_firstball_history_available": True,
                "player_lagged_prior_involvement_logmean_diff": diff,
                "player_lagged_win_rate_mean_diff": diff,
                "player_lagged_batting_strike_rate_mean_diff": 100 * diff,
                "player_lagged_bowling_economy_mean_diff": -diff,
                "player_lagged_involvement_coverage_min": 1.0,
                "player_lagged_batting_coverage_min": 1.0,
                "player_lagged_bowling_coverage_min": 1.0,
                "player_firstball_prior_involvement_logmean_diff": diff,
                "player_firstball_win_rate_mean_diff": diff,
                "player_firstball_batting_strike_rate_mean_diff": 100 * diff,
                "player_firstball_bowling_economy_mean_diff": -diff,
                "player_firstball_involvement_coverage_min": 1.0,
                "player_firstball_batting_coverage_min": 1.0,
                "player_firstball_bowling_coverage_min": 1.0,
            }
        )
        rows.append(match)

    from ipl_sentiment_trading.eval.baselines import make_baseline

    for key in ("cricket+market+player-lagged", "cricket+market+player-firstball"):
        model = make_baseline(key).fit(rows)
        assert model.fit_diagnostics["fitted"] is True
        prediction = model.predict_interval(rows[-1], rows[-1].intervals[0])
        assert prediction is not None
        assert 0.0 <= prediction <= 1.0


def test_frozen_reference_reconciliation_reads_compressed_artifacts():
    import json

    from ipl_sentiment_trading.artifact_store import read_artifact_text
    from ipl_sentiment_trading.eval.experiment import ExperimentResult
    from ipl_sentiment_trading.eval.player_strength_experiment import reconcile_frozen_reference_results

    payload = json.loads(
        read_artifact_text("docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json")
    )
    result = ExperimentResult.model_validate(payload)
    reconciliation = reconcile_frozen_reference_results(result)

    assert reconciliation["missing_reference_artifacts"] == []
    assert reconciliation["matched_rows"] > 0
    assert reconciliation["mismatched_rows"] == 0
    assert reconciliation["all_available_references_matched"] is True
