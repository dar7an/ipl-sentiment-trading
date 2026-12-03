"""Causal expanding team-strength features from completed prior matches.

The features in this module are deliberately match-level and pre-match. They
use only matches whose terminal ball was visible strictly before the first
evaluation interval of the match being featurized. Playing XIs are absent from
the frozen corpus, so these are franchise-level strength proxies, not player
strength estimates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.cricket.legal import is_legal_delivery, total_runs
from ipl_sentiment_trading.domain.models import CorpusMatch
from ipl_sentiment_trading.eval.corpus import terminal_ball_update_time
from ipl_sentiment_trading.eval.leak_safe import EvaluationMatch

TEAM_STRENGTH_FEATURE_VERSION = "expanding-team-strength/v1"
TEAM_STRENGTH_FEATURE_ASSUMPTION = (
    "Team-strength features are fixed before the first evaluated interval and use only usable "
    "completed matches whose terminal-ball updated_at proxy is strictly before that interval. "
    "They are expanding franchise-level result and observed-run-rate proxies, not player-strength "
    "estimates; playing XIs are absent from the frozen corpus. Net run rate is a simple observed "
    "runs-per-six-legal-balls differential over balls actually faced/bowled, not official IPL NRR, "
    "because official reduced-over allocations and all-out innings adjustments are absent. Null "
    "early-season rates remain null at feature construction and are represented in logistic models "
    "by explicit missing-indicator coefficients rather than zero-filled performance; prior-match "
    "counts are observed counts."
)

@dataclass(frozen=True)
class TeamStrengthEnrichment:
    """Enriched matches plus auditable construction diagnostics."""

    matches: list[EvaluationMatch]
    missingness: dict[str, Any]
    usable_result_match_ids: tuple[int, ...]
    excluded_result_match_ids: tuple[int, ...]
    availability_fallback_match_ids: tuple[int, ...]


@dataclass(frozen=True)
class _TeamTotals:
    runs: int
    legal_balls: int


@dataclass(frozen=True)
class _ResultObservation:
    match_id: int
    result_available_time: datetime
    team_a: str
    team_b: str
    winning_team: str
    totals: dict[str, _TeamTotals]


@dataclass
class _TeamAccumulator:
    matches: int = 0
    wins: int = 0
    runs_for: int = 0
    legal_balls_faced: int = 0
    runs_against: int = 0
    legal_balls_bowled: int = 0

    def win_rate(self) -> float | None:
        if self.matches == 0:
            return None
        return self.wins / self.matches

    def net_run_rate_proxy(self) -> float | None:
        if self.matches == 0 or self.legal_balls_faced <= 0 or self.legal_balls_bowled <= 0:
            return None
        return 6.0 * (
            self.runs_for / self.legal_balls_faced
            - self.runs_against / self.legal_balls_bowled
        )


def _canonical_team(name: str) -> str:
    return canonicalize_team(name) or name


def _match_team_totals(match: CorpusMatch) -> dict[str, _TeamTotals]:
    team_a = _canonical_team(match.summary.team_a.name)
    team_b = _canonical_team(match.summary.team_b.name)
    runs = {team_a: 0, team_b: 0}
    legal_balls = {team_a: 0, team_b: 0}
    for ball in canonical_ball_order(match.balls):
        batting_team = _canonical_team(ball.name)
        if batting_team not in runs:
            continue
        runs[batting_team] += total_runs(ball.score)
        legal_balls[batting_team] += int(is_legal_delivery(ball.score))
    return {
        team: _TeamTotals(runs=runs[team], legal_balls=legal_balls[team])
        for team in (team_a, team_b)
    }


def _result_observation(
    evaluation: EvaluationMatch,
    corpus_match: CorpusMatch,
) -> tuple[_ResultObservation | None, bool]:
    """Build a usable prior-result observation, returning ``(observation, fallback_used)``."""

    team_a = _canonical_team(corpus_match.summary.team_a.name)
    team_b = _canonical_team(corpus_match.summary.team_b.name)
    winner = corpus_match.summary.winner
    winning_team = _canonical_team(winner) if winner else None
    totals = _match_team_totals(corpus_match)
    ball_totals_usable = all(totals[team].legal_balls > 0 for team in (team_a, team_b))
    if winning_team not in (team_a, team_b) or not ball_totals_usable:
        return None, False

    terminal = terminal_ball_update_time(corpus_match)
    fallback_used = terminal is None
    if terminal is not None:
        available_at = terminal
    elif evaluation.result_available_time is not None:
        available_at = evaluation.result_available_time
    elif evaluation.intervals:
        available_at = max(interval.end_time for interval in evaluation.intervals)
    else:
        available_at = evaluation.start_time
    return (
        _ResultObservation(
            match_id=evaluation.match_id,
            result_available_time=available_at,
            team_a=team_a,
            team_b=team_b,
            winning_team=winning_team,
            totals=totals,
        ),
        fallback_used,
    )


def _aggregate_prior_stats(
    observations: list[_ResultObservation],
) -> dict[str, _TeamAccumulator]:
    stats: dict[str, _TeamAccumulator] = {}
    for observation in sorted(
        observations,
        key=lambda item: (item.result_available_time, item.match_id),
    ):
        for team, opponent in (
            (observation.team_a, observation.team_b),
            (observation.team_b, observation.team_a),
        ):
            accumulator = stats.setdefault(team, _TeamAccumulator())
            accumulator.matches += 1
            accumulator.wins += int(observation.winning_team == team)
            accumulator.runs_for += observation.totals[team].runs
            accumulator.legal_balls_faced += observation.totals[team].legal_balls
            accumulator.runs_against += observation.totals[opponent].runs
            accumulator.legal_balls_bowled += observation.totals[opponent].legal_balls
    return stats


def _prior_features(
    *,
    team_a: str,
    team_b: str,
    observations: list[_ResultObservation],
) -> dict[str, Any]:
    stats = _aggregate_prior_stats(observations)
    a = stats.get(team_a, _TeamAccumulator())
    b = stats.get(team_b, _TeamAccumulator())
    win_rate_a = a.win_rate()
    win_rate_b = b.win_rate()
    net_a = a.net_run_rate_proxy()
    net_b = b.net_run_rate_proxy()
    return {
        "team_strength_history_available": True,
        "team_strength_prior_matches_a": a.matches,
        "team_strength_prior_matches_b": b.matches,
        "team_strength_prior_win_rate_a": win_rate_a,
        "team_strength_prior_win_rate_b": win_rate_b,
        "team_strength_prior_win_rate_diff": (
            None if win_rate_a is None or win_rate_b is None else win_rate_a - win_rate_b
        ),
        "team_strength_prior_net_run_rate_proxy_a": net_a,
        "team_strength_prior_net_run_rate_proxy_b": net_b,
        "team_strength_prior_net_run_rate_proxy_diff": (
            None if net_a is None or net_b is None else net_a - net_b
        ),
        "team_strength_prior_win_rate_missing_a": win_rate_a is None,
        "team_strength_prior_win_rate_missing_b": win_rate_b is None,
        "team_strength_prior_net_run_rate_proxy_missing_a": net_a is None,
        "team_strength_prior_net_run_rate_proxy_missing_b": net_b is None,
    }


def team_strength_missingness_summary(matches: list[EvaluationMatch]) -> dict[str, Any]:
    """Summarize explicit pre-match history missingness without treating it as observed zero."""

    featured = [match for match in matches if match.pregame_features.get("team_strength_history_available")]
    either_missing = []
    both_missing = []
    exactly_one_missing = []
    complete = []
    for match in featured:
        missing_a = bool(match.pregame_features.get("team_strength_prior_win_rate_missing_a"))
        missing_b = bool(match.pregame_features.get("team_strength_prior_win_rate_missing_b"))
        if missing_a or missing_b:
            either_missing.append(match.match_id)
        if missing_a and missing_b:
            both_missing.append(match.match_id)
        elif missing_a or missing_b:
            exactly_one_missing.append(match.match_id)
        else:
            complete.append(match.match_id)
    return {
        "matches": len(matches),
        "matches_with_team_strength_features": len(featured),
        "matches_missing_team_strength_features": len(matches) - len(featured),
        "matches_with_either_team_prior_rate_missing": len(either_missing),
        "match_ids_with_either_team_prior_rate_missing": either_missing,
        "matches_with_both_teams_prior_rate_missing": len(both_missing),
        "match_ids_with_both_teams_prior_rate_missing": both_missing,
        "matches_with_exactly_one_team_prior_rate_missing": len(exactly_one_missing),
        "match_ids_with_exactly_one_team_prior_rate_missing": exactly_one_missing,
        "matches_with_complete_prior_rates": len(complete),
    }


def enrich_evaluation_matches_with_team_strength(
    evaluation_matches: list[EvaluationMatch],
    corpus_matches: list[CorpusMatch],
) -> TeamStrengthEnrichment:
    """Attach causal expanding team-strength features to evaluation matches.

    The function fails closed on duplicate or mismatched match ids. A prior
    result is eligible only when it is usable and its best available visibility
    time is strictly before the target match's first evaluation interval. This
    is intentionally stricter than "before the first ball" whenever pregame
    intervals are part of the evaluation sample.
    """

    evaluation_by_id = {match.match_id: match for match in evaluation_matches}
    corpus_by_id = {match.summary.match_id: match for match in corpus_matches}
    if len(evaluation_by_id) != len(evaluation_matches):
        raise ValueError("duplicate evaluation match ids in team-strength enrichment")
    if len(corpus_by_id) != len(corpus_matches):
        raise ValueError("duplicate corpus match ids in team-strength enrichment")
    missing_corpus = sorted(set(evaluation_by_id) - set(corpus_by_id))
    missing_evaluation = sorted(set(corpus_by_id) - set(evaluation_by_id))
    if missing_corpus or missing_evaluation:
        raise ValueError(
            "evaluation/corpus match id mismatch: "
            f"missing corpus={missing_corpus}, missing evaluation={missing_evaluation}"
        )

    observations: dict[int, _ResultObservation] = {}
    excluded: list[int] = []
    fallback: list[int] = []
    for match_id, evaluation in sorted(evaluation_by_id.items()):
        observation, fallback_used = _result_observation(evaluation, corpus_by_id[match_id])
        if observation is None:
            excluded.append(match_id)
            continue
        observations[match_id] = observation
        if fallback_used:
            fallback.append(match_id)

    enriched = []
    for evaluation in evaluation_matches:
        cutoff = evaluation.start_time
        eligible = [
            observation
            for observation in observations.values()
            if observation.result_available_time < cutoff
        ]
        team_a = _canonical_team(evaluation.team_a)
        team_b = _canonical_team(evaluation.team_b)
        features = _prior_features(team_a=team_a, team_b=team_b, observations=eligible)
        enriched.append(
            evaluation.model_copy(
                update={"pregame_features": {**evaluation.pregame_features, **features}}
            )
        )

    missingness = team_strength_missingness_summary(enriched)
    missingness.update(
        {
            "usable_result_matches": len(observations),
            "usable_result_match_ids": sorted(observations),
            "excluded_result_matches": len(excluded),
            "excluded_result_match_ids": excluded,
            "availability_fallback_matches": len(fallback),
            "availability_fallback_match_ids": fallback,
            "eligibility_rule": (
                "usable prior result visible strictly before the target match's first evaluation interval"
            ),
        }
    )
    return TeamStrengthEnrichment(
        matches=enriched,
        missingness=missingness,
        usable_result_match_ids=tuple(sorted(observations)),
        excluded_result_match_ids=tuple(excluded),
        availability_fallback_match_ids=tuple(fallback),
    )
