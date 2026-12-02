"""Offline causality tests for expanding team-strength features.

The matches below are synthetic unit-test fixtures only; they are not empirical
IPL observations and are never reported as evidence.
"""

from __future__ import annotations

from datetime import datetime, timedelta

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
    DEFAULT_MODEL_KEYS,
    TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS,
    extract_baseline_features,
    make_baseline,
    modality_available,
)
from ipl_sentiment_trading.eval.leak_safe import EvaluationInterval, EvaluationMatch
from ipl_sentiment_trading.eval.team_strength import (
    enrich_evaluation_matches_with_team_strength,
)


def _team(name: str) -> TeamRef:
    return TeamRef(name=name, abbreviation=name[:3].upper())


def _ball(ball: float, batting_team: str, runs: int, updated_at: datetime) -> RawBall:
    return RawBall(
        ball=ball,
        updated_at=updated_at,
        name=batting_team,
        score=RawBallScore(name=f"{runs} runs", runs=runs, ball=True),
    )


def _corpus_match(
    match_id: int,
    team_a: str,
    team_b: str,
    *,
    winner: str,
    start: datetime,
    end: datetime,
    runs_a: int = 120,
    runs_b: int = 100,
) -> CorpusMatch:
    midpoint = start + (end - start) / 2
    return CorpusMatch(
        summary=MatchSummary(
            match_id=match_id,
            team_a=_team(team_a),
            team_b=_team(team_b),
            winner=winner,
            missing_xi=True,
        ),
        intervals=[
            Interval(
                name="synthetic",
                start_time=start,
                end_time=end,
            )
        ],
        odds=[],
        balls=[
            _ball(0.1, team_a, runs_a, midpoint),
            _ball(0.1, team_b, runs_b, end - timedelta(minutes=1)),
        ],
    )


def _evaluation_match(
    match_id: int,
    team_a: str,
    team_b: str,
    *,
    start: datetime,
    end: datetime,
    outcome: int = 1,
) -> EvaluationMatch:
    return EvaluationMatch(
        match_id=match_id,
        start_time=start,
        team_a=team_a,
        team_b=team_b,
        outcome_a=outcome,  # type: ignore[arg-type]
        result_available_time=end,
        intervals=[
            EvaluationInterval(
                match_id=match_id,
                name="synthetic",
                end_time=end,
                features={"p_fair_a": 0.55},
                comments_used=1,
                market_available=True,
                text_available=True,
                cricket_available=True,
            )
        ],
    )


def _fixture_triple():
    base = datetime(2024, 3, 1, 10)
    specs = [
        (1, "Alpha", "Beta", "Alpha", base, base + timedelta(hours=4)),
        (2, "Alpha", "Gamma", "Alpha", base + timedelta(days=1), base + timedelta(days=1, hours=4)),
        (3, "Beta", "Gamma", "Gamma", base + timedelta(days=2), base + timedelta(days=2, hours=4)),
    ]
    corpus = [
        _corpus_match(match_id, a, b, winner=winner, start=start, end=end)
        for match_id, a, b, winner, start, end in specs
    ]
    evaluation = [
        _evaluation_match(match_id, a, b, start=start, end=end)
        for match_id, a, b, _, start, end in specs
    ]
    return evaluation, corpus


def _features_by_id(enriched) -> dict[int, dict]:
    return {match.match_id: match.pregame_features for match in enriched.matches}


def _mutate_result_observation(match: CorpusMatch, *, winner: str) -> CorpusMatch:
    """Flip both the synthetic winner and net-run totals for a mutation test."""

    mutated_balls = []
    for ball in match.balls:
        mutated_runs = 100 if ball.score.runs == 120 else 120
        mutated_balls.append(
            ball.model_copy(
                update={"score": ball.score.model_copy(update={"runs": mutated_runs})}
            )
        )
    return match.model_copy(
        update={
            "summary": match.summary.model_copy(update={"winner": winner}),
            "balls": mutated_balls,
        }
    )


def test_current_and_future_match_results_do_not_change_team_strength_features():
    evaluation, corpus = _fixture_triple()
    baseline = _features_by_id(enrich_evaluation_matches_with_team_strength(evaluation, corpus))

    mutated_current = [
        _mutate_result_observation(item, winner="Gamma")
        if item.summary.match_id == 2
        else item
        for item in corpus
    ]
    current_mutated = _features_by_id(
        enrich_evaluation_matches_with_team_strength(evaluation, mutated_current)
    )
    assert current_mutated[2] == baseline[2]

    mutated_future = [
        _mutate_result_observation(item, winner="Beta")
        if item.summary.match_id == 3
        else item
        for item in corpus
    ]
    future_mutated = _features_by_id(
        enrich_evaluation_matches_with_team_strength(evaluation, mutated_future)
    )
    assert future_mutated[2] == baseline[2]


def test_prior_match_result_does_change_later_team_strength_features():
    evaluation, corpus = _fixture_triple()
    baseline = _features_by_id(enrich_evaluation_matches_with_team_strength(evaluation, corpus))
    mutated_prior = [
        _mutate_result_observation(item, winner="Beta")
        if item.summary.match_id == 1
        else item
        for item in corpus
    ]
    prior_mutated = _features_by_id(
        enrich_evaluation_matches_with_team_strength(evaluation, mutated_prior)
    )
    assert prior_mutated[2] != baseline[2]
    assert baseline[2]["team_strength_prior_win_rate_a"] == 1.0
    assert prior_mutated[2]["team_strength_prior_win_rate_a"] == 0.0


def test_early_season_missingness_is_null_not_zero_filled():
    evaluation, corpus = _fixture_triple()
    features = _features_by_id(enrich_evaluation_matches_with_team_strength(evaluation, corpus))

    first = features[1]
    assert first["team_strength_prior_matches_a"] == 0
    assert first["team_strength_prior_matches_b"] == 0
    assert first["team_strength_prior_win_rate_a"] is None
    assert first["team_strength_prior_win_rate_b"] is None
    assert first["team_strength_prior_win_rate_diff"] is None
    assert first["team_strength_prior_win_rate_missing_a"] is True
    assert first["team_strength_prior_win_rate_missing_b"] is True

    second = features[2]
    assert second["team_strength_prior_matches_a"] == 1
    assert second["team_strength_prior_matches_b"] == 0
    assert second["team_strength_prior_win_rate_diff"] is None
    assert second["team_strength_prior_win_rate_missing_b"] is True


def test_result_not_visible_before_first_interval_is_not_used():
    evaluation, corpus = _fixture_triple()
    overlapping_start = evaluation[0].start_time + timedelta(hours=2)
    overlapping_end = evaluation[0].start_time + timedelta(hours=6)
    evaluation[1] = _evaluation_match(
        2,
        "Alpha",
        "Gamma",
        start=overlapping_start,
        end=overlapping_end,
    )
    corpus[1] = _corpus_match(
        2,
        "Alpha",
        "Gamma",
        winner="Alpha",
        start=overlapping_start,
        end=overlapping_end,
    )
    features = _features_by_id(enrich_evaluation_matches_with_team_strength(evaluation, corpus))
    assert features[2]["team_strength_prior_matches_a"] == 0
    assert features[2]["team_strength_prior_matches_b"] == 0


def test_team_strength_feature_group_extraction_and_modality():
    evaluation, corpus = _fixture_triple()
    enriched = enrich_evaluation_matches_with_team_strength(evaluation, corpus).matches
    match = next(item for item in enriched if item.match_id == 3)
    row = extract_baseline_features(match, match.intervals[0], ("team_strength",))
    assert row["team_strength_prior_matches_min"] == 1.0
    assert row["team_strength_prior_matches_diff"] == 0.0
    assert row["team_strength_prior_win_rate_diff"] is not None
    assert row["team_strength_prior_net_run_rate_proxy_diff"] is not None
    assert modality_available(match, match.intervals[0], ("team_strength",)) is True

    unenriched = _evaluation_match(
        99,
        "Alpha",
        "Beta",
        start=datetime(2024, 3, 4, 10),
        end=datetime(2024, 3, 4, 14),
    )
    assert modality_available(unenriched, unenriched.intervals[0], ("team_strength",)) is False


def test_team_strength_enhanced_logistic_baseline_fits_offline():
    evaluation, corpus = _fixture_triple()
    evaluation[0].outcome_a = 0
    enriched = enrich_evaluation_matches_with_team_strength(evaluation, corpus).matches
    model = make_baseline("cricket+market+team-strength").fit(enriched)
    assert model.fit_diagnostics["fitted"] is True
    assert any(
        name.startswith("team_strength_")
        for name in model.fit_diagnostics["feature_names"]
    )
    prediction = model.predict_interval(enriched[-1], enriched[-1].intervals[0])
    assert prediction is not None
    assert 0.0 <= prediction <= 1.0


def test_team_strength_sensitivity_is_explicit_not_default():
    assert "team-strength-only" not in DEFAULT_MODEL_KEYS
    assert "team-strength-only" in TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS
    assert "cricket+market+team-strength" in TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS
    assert "cricket+market+text+team-strength" in TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS


def test_enrichment_fails_closed_on_match_id_mismatch():
    evaluation, corpus = _fixture_triple()
    with pytest.raises(ValueError, match="match id mismatch"):
        enrich_evaluation_matches_with_team_strength(evaluation, corpus[1:])
