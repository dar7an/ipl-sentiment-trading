"""Leak-aware multi-season pregame cricket-strength outcome baselines.

This module uses only the immutable Cricsheet IPL archive already stored in the
repository.  The primary configuration is date-causal: for a target match it
uses only matches whose conservative availability date is strictly before the
target availability date.  A match listing multiple Cricsheet dates becomes
available on its last listed date because exact completion clocks are absent.
Same-availability-date matches are never used as history for one another.
Their results are applied as a simultaneous batch for later dates, avoiding an
invented doubleheader ordering.

Cricsheet is a retrospectively revised rolling snapshot, not a point-in-time
historical database.  "Causal" here therefore means causal with respect to the
structural match chronology inside this immutable snapshot; it does not prove
that revised data or official players lists were publicly visible in exactly
this form before every historical match.
"""

from __future__ import annotations

import json
import math
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any, Literal

from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.eval.baselines import _RidgeLogisticRegression
from ipl_sentiment_trading.eval.player_strength import (
    SHRINKAGE_BALLS,
    SHRINKAGE_INVOLVEMENTS,
    CricsheetPlayerMatch,
    PlayerPerformanceDelta,
    load_cricsheet_player_dataset,
)
from ipl_sentiment_trading.eval.stats import (
    PairedComparison,
    PredictionRecord,
    apply_holm_correction,
    calibration_summary,
    paired_comparison,
    summarize_predictions,
)
from ipl_sentiment_trading.provenance.ingestion import sha256_file

PREGAME_STRENGTH_SCHEMA = "pregame-cricket-strength/v1"
DEFAULT_CRICSHEET_ZIP = Path("research-output/cricsheet-player-xi/ipl_json.zip")
EXPECTED_CRICSHEET_SHA256 = "46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495"
ELO_INITIAL = 1500.0
ELO_K = 32.0
ELO_SEASON_REGRESSION = 0.75
DEFAULT_MIN_TRAIN_DECISIVE_MATCHES = 100
DEFAULT_RIDGE_L2 = 0.5

TEAM_RESULT_FEATURES = (
    "team_elo_diff",
    "team_win_rate_diff",
    "team_recent_win_rate_diff",
    "team_net_run_rate_proxy_diff",
    "team_prior_matches_log1p_diff",
)
PLAYER_LAGGED_FEATURES = (
    "player_lagged_prior_involvement_logmean_diff",
    "player_lagged_win_rate_mean_diff",
    "player_lagged_batting_strike_rate_mean_diff",
    "player_lagged_bowling_economy_mean_diff",
    "player_lagged_involvement_coverage_min",
    "player_lagged_batting_coverage_min",
    "player_lagged_bowling_coverage_min",
    "player_lagged_roster_recency_logdays_diff",
)
PLAYER_TARGET_FEATURES = tuple(
    name.replace("player_lagged_", "player_target_", 1)
    for name in PLAYER_LAGGED_FEATURES
    if name != "player_lagged_roster_recency_logdays_diff"
)
TOSS_FEATURES = (
    "toss_win_a",
    "toss_decision_field",
    "toss_win_and_field_a",
    "toss_win_and_bat_a",
)

CAUSAL_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "intercept_prior_frequency": {
        "label": "Expanding intercept / prior frequency",
        "kind": "intercept",
        "features": (),
    },
    "team_identity": {
        "label": "Team-identity-only ridge logistic baseline",
        "kind": "team_identity",
        "features": (),
    },
    "team_elo_result": {
        "label": "Prior team results, ratings, and run-rate proxies",
        "kind": "numeric",
        "features": TEAM_RESULT_FEATURES,
    },
    "player_lagged": {
        "label": "Lagged official-players-list strength only",
        "kind": "numeric",
        "features": PLAYER_LAGGED_FEATURES,
    },
    "team_plus_player": {
        "label": "Prior team strength plus lagged player-list strength",
        "kind": "numeric",
        "features": TEAM_RESULT_FEATURES + PLAYER_LAGGED_FEATURES,
    },
}
NONCAUSAL_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "noncausal_target_roster_plus_team": {
        "label": "NON-CAUSAL target-match official players list plus team strength",
        "kind": "numeric",
        "features": TEAM_RESULT_FEATURES + PLAYER_TARGET_FEATURES,
    },
    "noncausal_toss_plus_team": {
        "label": "NON-CAUSAL target-match toss plus team strength",
        "kind": "numeric",
        "features": TEAM_RESULT_FEATURES + TOSS_FEATURES,
    },
}

CAUSALITY_STATEMENT = (
    "Primary causal models do not use the target match's info.players, toss, outcome, or deliveries. "
    "They use only prior conservative availability dates (last listed Cricsheet date) because "
    "exact same-day start/end times are absent. "
    "Target-roster and toss models are post-hoc non-causal sensitivity scenarios because Cricsheet "
    "does not record roster or toss publication/revelation instants."
)
SNAPSHOT_LIMITATION = (
    "Cricsheet is a retrospectively revised rolling snapshot, not point-in-time history; availability-date-causal "
    "feature ordering inside the immutable artifact does not prove historical public availability "
    "of every revision, correction, player-list representation, or delivery annotation."
)


@dataclass(frozen=True)
class TeamTotals:
    runs: int = 0
    legal_balls: int = 0


@dataclass(frozen=True)
class StructuralMatchDetails:
    season_label: str
    start_date: date
    availability_date: date
    outcome_status: Literal["decisive", "no_result"]
    outcome_detail: dict[str, Any]
    toss_winner: str | None
    toss_decision: str | None
    team_totals: dict[str, TeamTotals]
    delivery_count: int


@dataclass(frozen=True)
class PregameMatch:
    sequence: int
    source_id: str
    zip_member: str
    payload_sha256: str
    availability_date: date
    start_date: date
    season_year: int
    season_label: str
    team_a: str
    team_b: str
    winner: str | None
    outcome_a: Literal[0, 1] | None
    outcome_status: Literal["decisive", "no_result"]
    outcome_detail: dict[str, Any]
    toss_winner: str | None
    toss_decision: str | None
    team_totals: dict[str, TeamTotals]
    delivery_count: int
    player_match: CricsheetPlayerMatch


@dataclass(frozen=True)
class PregameDataset:
    artifact_path: str
    artifact_sha256: str
    artifact_bytes: int
    expected_sha256: str
    hash_validated: bool
    matches: tuple[PregameMatch, ...]
    unresolved_player_list_entries: int
    unresolved_delivery_names: int
    super_over_deliveries_excluded: int


@dataclass
class _TeamAccumulator:
    decisive_matches: int = 0
    wins: int = 0
    runs_for: int = 0
    legal_balls_faced: int = 0
    runs_against: int = 0
    legal_balls_bowled: int = 0
    recent_results: list[int] = field(default_factory=list)

    def win_rate(self) -> float | None:
        if self.decisive_matches == 0:
            return None
        return self.wins / self.decisive_matches

    def recent_win_rate(self) -> float | None:
        if not self.recent_results:
            return None
        return mean(self.recent_results)

    def net_run_rate_proxy(self) -> float | None:
        if self.legal_balls_faced <= 0 or self.legal_balls_bowled <= 0:
            return None
        return 6.0 * (
            self.runs_for / self.legal_balls_faced
            - self.runs_against / self.legal_balls_bowled
        )


@dataclass
class _PlayerAccumulator:
    involvements: int = 0
    decisive_involvements: int = 0
    wins: int = 0
    performance: PlayerPerformanceDelta = field(default_factory=PlayerPerformanceDelta)

    def add_involvement(self, *, decisive: bool, won: bool) -> None:
        self.involvements += 1
        if decisive:
            self.decisive_involvements += 1
            self.wins += int(won)

    def add_performance(self, performance: PlayerPerformanceDelta) -> None:
        self.performance.add(performance)


@dataclass(frozen=True)
class _RosterReference:
    source_id: str
    availability_date: date
    player_ids: tuple[str, ...]


@dataclass(frozen=True)
class FeatureConstructionResult:
    rows: tuple[dict[str, Any], ...]
    diagnostics: dict[str, Any]


def canonical_pregame_team(name: str | None) -> str | None:
    """Canonicalize teams, including explicit historical franchise-name continuity."""

    if name is None:
        return None
    canonical = canonicalize_team(name) or name.strip()
    if canonical in {"Rising Pune Supergiant", "Rising Pune Supergiants"}:
        return "Rising Pune Supergiants"
    return canonical


def _canonical_teams(raw_teams: Iterable[Any], *, zip_member: str) -> tuple[str, str]:
    if not isinstance(raw_teams, list) or len(raw_teams) != 2:
        raise ValueError(f"{zip_member}: info.teams must contain exactly two team names")
    teams = tuple(canonical_pregame_team(item) if isinstance(item, str) else None for item in raw_teams)
    if len(teams) != 2 or any(team is None for team in teams):
        raise ValueError(f"{zip_member}: info.teams must contain string team names")
    if teams[0] == teams[1]:
        raise ValueError(f"{zip_member}: both teams canonicalize to {teams[0]!r}")
    ordered = tuple(sorted(team for team in teams if team is not None))
    return ordered[0], ordered[1]


def _team_totals_from_payload(payload: dict[str, Any], teams: tuple[str, str]) -> tuple[dict[str, TeamTotals], int]:
    runs = {teams[0]: 0, teams[1]: 0}
    legal_balls = {teams[0]: 0, teams[1]: 0}
    delivery_count = 0
    for innings in payload.get("innings", []) or []:
        if not isinstance(innings, dict) or innings.get("super_over"):
            continue
        batting_team = canonical_pregame_team(innings.get("team") if isinstance(innings.get("team"), str) else None)
        if batting_team not in teams:
            continue
        for over in innings.get("overs", []) or []:
            if not isinstance(over, dict):
                continue
            for delivery in over.get("deliveries", []) or []:
                if not isinstance(delivery, dict):
                    continue
                delivery_count += 1
                extras = delivery.get("extras") or {}
                delivery_runs = delivery.get("runs") or {}
                runs[batting_team] += int(delivery_runs.get("total", 0) or 0)
                if not extras.get("wides") and not extras.get("noballs"):
                    legal_balls[batting_team] += 1
    return (
        {
            team: TeamTotals(runs=runs[team], legal_balls=legal_balls[team])
            for team in teams
        },
        delivery_count,
    )


def _load_structural_details(zip_path: Path) -> dict[str, StructuralMatchDetails]:
    details: dict[str, StructuralMatchDetails] = {}
    with zipfile.ZipFile(zip_path) as archive:
        for member in sorted(archive.namelist()):
            if not member.endswith(".json"):
                continue
            payload = json.loads(archive.read(member).decode("utf-8"))
            info = payload.get("info")
            if not isinstance(info, dict):
                raise ValueError(f"{member}: missing object info")
            teams = _canonical_teams(info.get("teams"), zip_member=member)
            raw_dates = info.get("dates")
            if not isinstance(raw_dates, list) or not raw_dates or not all(isinstance(item, str) for item in raw_dates):
                raise ValueError(f"{member}: info.dates must be a non-empty string array")
            try:
                parsed_dates = tuple(date.fromisoformat(item) for item in raw_dates)
            except ValueError as exc:
                raise ValueError(f"{member}: info.dates contains a non-ISO date") from exc
            outcome = info.get("outcome") or {}
            raw_winner = outcome.get("winner") or outcome.get("eliminator")
            winner = canonical_pregame_team(raw_winner) if isinstance(raw_winner, str) else None
            outcome_status: Literal["decisive", "no_result"] = (
                "decisive" if winner in teams else "no_result"
            )
            toss = info.get("toss") or {}
            raw_toss_winner = toss.get("winner")
            toss_winner = canonical_pregame_team(raw_toss_winner) if isinstance(raw_toss_winner, str) else None
            raw_decision = toss.get("decision")
            toss_decision = raw_decision.lower() if isinstance(raw_decision, str) else None
            totals, delivery_count = _team_totals_from_payload(payload, teams)
            season_label = str(info.get("season") or "unknown")
            details[Path(member).stem] = StructuralMatchDetails(
                season_label=season_label,
                start_date=parsed_dates[0],
                availability_date=max(parsed_dates),
                outcome_status=outcome_status,
                outcome_detail=dict(outcome),
                toss_winner=toss_winner if toss_winner in teams else None,
                toss_decision=toss_decision if toss_decision in {"bat", "field"} else None,
                team_totals=totals,
                delivery_count=delivery_count,
            )
    return details


def load_pregame_dataset(
    zip_path: str | Path = DEFAULT_CRICSHEET_ZIP,
    *,
    expected_sha256: str | None = EXPECTED_CRICSHEET_SHA256,
) -> PregameDataset:
    """Load and offline-hash-validate the immutable Cricsheet archive."""

    path = Path(zip_path)
    expected = expected_sha256 or sha256_file(path)
    player_dataset = load_cricsheet_player_dataset(path, expected_sha256=expected)
    details = _load_structural_details(path)
    player_by_source = {match.source_id: match for match in player_dataset.matches}
    if set(player_by_source) != set(details):
        raise ValueError("player and structural Cricsheet parse source-id mismatch")

    unordered: list[PregameMatch] = []
    for source_id, player_match in player_by_source.items():
        structural = details[source_id]
        if player_match.match_date != structural.start_date:
            raise ValueError(f"{source_id}: player and structural first-date mismatch")
        teams = tuple(sorted(canonical_pregame_team(team) or team for team in player_match.teams))
        if len(teams) != 2:
            raise ValueError(f"{source_id}: expected exactly two canonical teams")
        team_a, team_b = teams[0], teams[1]
        winner = canonical_pregame_team(player_match.winner)
        if winner not in (team_a, team_b):
            winner = None
        outcome_a: Literal[0, 1] | None
        if winner == team_a:
            outcome_a = 1
        elif winner == team_b:
            outcome_a = 0
        else:
            outcome_a = None
        unordered.append(
            PregameMatch(
                sequence=0,
                source_id=source_id,
                zip_member=player_match.zip_member,
                payload_sha256=player_match.payload_sha256,
                availability_date=structural.availability_date,
                start_date=structural.start_date,
                season_year=player_match.season,
                season_label=structural.season_label,
                team_a=team_a,
                team_b=team_b,
                winner=winner,
                outcome_a=outcome_a,
                outcome_status=structural.outcome_status,
                outcome_detail=structural.outcome_detail,
                toss_winner=structural.toss_winner,
                toss_decision=structural.toss_decision,
                team_totals=structural.team_totals,
                delivery_count=structural.delivery_count,
                player_match=player_match,
            )
        )
    ordered = sorted(unordered, key=lambda item: (item.availability_date, item.source_id))
    matches = tuple(
        PregameMatch(**{**match.__dict__, "sequence": index + 1})
        for index, match in enumerate(ordered)
    )
    return PregameDataset(
        artifact_path=str(path),
        artifact_sha256=player_dataset.artifact.sha256,
        artifact_bytes=player_dataset.artifact.bytes,
        expected_sha256=expected,
        hash_validated=player_dataset.artifact.sha256.lower() == expected.lower(),
        matches=matches,
        unresolved_player_list_entries=player_dataset.unresolved_player_list_entries,
        unresolved_delivery_names=player_dataset.unresolved_delivery_names,
        super_over_deliveries_excluded=player_dataset.super_over_deliveries_excluded,
    )


def _players_for_team(record: CricsheetPlayerMatch, team: str) -> tuple[str, ...]:
    for raw_team, player_ids in record.players_by_team.items():
        if canonical_pregame_team(raw_team) == team:
            return tuple(player_ids)
    return ()


def _shrunk_rate(
    numerator: int,
    denominator: int,
    league_numerator: int,
    league_denominator: int,
    prior: float,
) -> float | None:
    if league_denominator <= 0:
        return None
    league_rate = league_numerator / league_denominator
    return (numerator + prior * league_rate) / (denominator + prior)


def _player_metric_snapshot(
    accumulator: _PlayerAccumulator | None,
    league: _PlayerAccumulator,
) -> dict[str, float | int | None]:
    if accumulator is None:
        accumulator = _PlayerAccumulator()
    league_win_rate = (
        league.wins / league.decisive_involvements if league.decisive_involvements else None
    )
    win_rate = None
    if league_win_rate is not None:
        win_rate = (
            accumulator.wins + SHRINKAGE_INVOLVEMENTS * league_win_rate
        ) / (accumulator.decisive_involvements + SHRINKAGE_INVOLVEMENTS)
    batting = _shrunk_rate(
        accumulator.performance.batting_runs,
        accumulator.performance.batting_balls,
        league.performance.batting_runs,
        league.performance.batting_balls,
        SHRINKAGE_BALLS,
    )
    bowling = _shrunk_rate(
        accumulator.performance.bowling_conceded,
        accumulator.performance.bowling_legal_balls,
        league.performance.bowling_conceded,
        league.performance.bowling_legal_balls,
        SHRINKAGE_BALLS,
    )
    return {
        "involvements": accumulator.involvements,
        "win_rate": win_rate,
        "batting_strike_rate_proxy": None if batting is None else 100.0 * batting,
        "bowling_economy_proxy": None if bowling is None else 6.0 * bowling,
        "batting_balls": accumulator.performance.batting_balls,
        "bowling_legal_balls": accumulator.performance.bowling_legal_balls,
    }


def _mean_or_none(values: list[float]) -> float | None:
    return mean(values) if values else None


def _roster_features(
    player_ids: tuple[str, ...],
    players: dict[str, _PlayerAccumulator],
    league: _PlayerAccumulator,
) -> dict[str, float | None]:
    snapshots = [_player_metric_snapshot(players.get(player_id), league) for player_id in player_ids]
    if not snapshots:
        return {
            "involvement_mean": None,
            "win_rate_mean": None,
            "batting_strike_rate_mean": None,
            "bowling_economy_mean": None,
            "involvement_coverage": None,
            "batting_coverage": None,
            "bowling_coverage": None,
        }
    return {
        "involvement_mean": mean(float(item["involvements"] or 0) for item in snapshots),
        "win_rate_mean": _mean_or_none([
            float(item["win_rate"]) for item in snapshots if item["win_rate"] is not None
        ]),
        "batting_strike_rate_mean": _mean_or_none([
            float(item["batting_strike_rate_proxy"])
            for item in snapshots
            if item["batting_strike_rate_proxy"] is not None
        ]),
        "bowling_economy_mean": _mean_or_none([
            float(item["bowling_economy_proxy"])
            for item in snapshots
            if item["bowling_economy_proxy"] is not None
        ]),
        "involvement_coverage": mean(
            float(int(item["involvements"] or 0) > 0) for item in snapshots
        ),
        "batting_coverage": mean(
            float(int(item["batting_balls"] or 0) > 0) for item in snapshots
        ),
        "bowling_coverage": mean(
            float(int(item["bowling_legal_balls"] or 0) > 0) for item in snapshots
        ),
    }


def _roster_diff_features(
    prefix: str,
    roster_a: dict[str, float | None],
    roster_b: dict[str, float | None],
    *,
    recency_days_a: int | None,
    recency_days_b: int | None,
) -> dict[str, float | None]:
    def diff(name: str) -> float | None:
        left = roster_a.get(name)
        right = roster_b.get(name)
        return None if left is None or right is None else left - right

    involvement_a = roster_a.get("involvement_mean")
    involvement_b = roster_b.get("involvement_mean")
    recency = None
    if recency_days_a is not None and recency_days_b is not None:
        recency = math.log1p(recency_days_a) - math.log1p(recency_days_b)
    batting_min = None
    if roster_a.get("batting_coverage") is not None and roster_b.get("batting_coverage") is not None:
        batting_min = min(float(roster_a["batting_coverage"]), float(roster_b["batting_coverage"]))
    bowling_min = None
    if roster_a.get("bowling_coverage") is not None and roster_b.get("bowling_coverage") is not None:
        bowling_min = min(float(roster_a["bowling_coverage"]), float(roster_b["bowling_coverage"]))
    involvement_min = None
    if roster_a.get("involvement_coverage") is not None and roster_b.get("involvement_coverage") is not None:
        involvement_min = min(
            float(roster_a["involvement_coverage"]), float(roster_b["involvement_coverage"])
        )
    return {
        f"{prefix}_prior_involvement_logmean_diff": (
            None
            if involvement_a is None or involvement_b is None
            else math.log1p(involvement_a) - math.log1p(involvement_b)
        ),
        f"{prefix}_win_rate_mean_diff": diff("win_rate_mean"),
        f"{prefix}_batting_strike_rate_mean_diff": diff("batting_strike_rate_mean"),
        f"{prefix}_bowling_economy_mean_diff": diff("bowling_economy_mean"),
        f"{prefix}_involvement_coverage_min": involvement_min,
        f"{prefix}_batting_coverage_min": batting_min,
        f"{prefix}_bowling_coverage_min": bowling_min,
        f"{prefix}_roster_recency_logdays_diff": recency,
    }


def _team_features(
    match: PregameMatch,
    team_stats: dict[str, _TeamAccumulator],
    elo_ratings: dict[str, float],
) -> dict[str, float | None]:
    a = team_stats.get(match.team_a, _TeamAccumulator())
    b = team_stats.get(match.team_b, _TeamAccumulator())
    win_rate_a = a.win_rate()
    win_rate_b = b.win_rate()
    recent_a = a.recent_win_rate()
    recent_b = b.recent_win_rate()
    net_a = a.net_run_rate_proxy()
    net_b = b.net_run_rate_proxy()
    return {
        "team_elo_diff": elo_ratings.get(match.team_a, ELO_INITIAL) - elo_ratings.get(match.team_b, ELO_INITIAL),
        "team_win_rate_diff": None if win_rate_a is None or win_rate_b is None else win_rate_a - win_rate_b,
        "team_recent_win_rate_diff": None if recent_a is None or recent_b is None else recent_a - recent_b,
        "team_net_run_rate_proxy_diff": None if net_a is None or net_b is None else net_a - net_b,
        "team_prior_matches_log1p_diff": (
            math.log1p(a.decisive_matches) - math.log1p(b.decisive_matches)
        ),
    }


def _toss_features(match: PregameMatch) -> dict[str, float | None]:
    toss_win_a = None
    if match.toss_winner is not None:
        toss_win_a = float(match.toss_winner == match.team_a)
    decision_field = None
    if match.toss_decision is not None:
        decision_field = float(match.toss_decision == "field")
    win_and_field = None
    win_and_bat = None
    if toss_win_a is not None and decision_field is not None:
        win_and_field = float(bool(toss_win_a) and bool(decision_field))
        win_and_bat = float(bool(toss_win_a) and not bool(decision_field))
    return {
        "toss_win_a": toss_win_a,
        "toss_decision_field": decision_field,
        "toss_win_and_field_a": win_and_field,
        "toss_win_and_bat_a": win_and_bat,
    }


def build_pregame_feature_rows(matches: tuple[PregameMatch, ...]) -> FeatureConstructionResult:
    """Construct strictly prior-availability-date pregame rows with explicit missingness."""

    by_date: dict[date, list[PregameMatch]] = defaultdict(list)
    for match in matches:
        by_date[match.availability_date].append(match)

    team_stats: dict[str, _TeamAccumulator] = {}
    player_stats: dict[str, _PlayerAccumulator] = {}
    league = _PlayerAccumulator()
    elo_ratings: dict[str, float] = {}
    latest_roster: dict[str, _RosterReference] = {}
    rows: list[dict[str, Any]] = []
    current_season_label: str | None = None
    season_regressions = 0
    ambiguous_same_day_rosters = 0

    for match_date in sorted(by_date):
        day_matches = sorted(by_date[match_date], key=lambda item: item.source_id)
        season_labels = {match.season_label for match in day_matches}
        if len(season_labels) != 1:
            raise ValueError(f"mixed season labels on {match_date}: {sorted(season_labels)}")
        season_label = next(iter(season_labels))
        if current_season_label is None:
            current_season_label = season_label
        elif season_label != current_season_label:
            for team in list(elo_ratings):
                elo_ratings[team] = ELO_INITIAL + ELO_SEASON_REGRESSION * (elo_ratings[team] - ELO_INITIAL)
            season_regressions += 1
            current_season_label = season_label

        team_occurrences: dict[str, int] = defaultdict(int)
        for match in day_matches:
            team_occurrences[match.team_a] += 1
            team_occurrences[match.team_b] += 1

        for match in day_matches:
            causal_team = _team_features(match, team_stats, elo_ratings)
            lagged_rosters: dict[str, _RosterReference | None] = {}
            lagged_roster_features: dict[str, dict[str, float | None]] = {}
            for team in (match.team_a, match.team_b):
                roster = latest_roster.get(team)
                lagged_rosters[team] = roster
                lagged_roster_features[team] = _roster_features(
                    roster.player_ids if roster else (), player_stats, league
                )
            recency_a = (
                (match.availability_date - lagged_rosters[match.team_a].availability_date).days
                if lagged_rosters[match.team_a] is not None else None
            )
            recency_b = (
                (match.availability_date - lagged_rosters[match.team_b].availability_date).days
                if lagged_rosters[match.team_b] is not None else None
            )
            causal_player = _roster_diff_features(
                "player_lagged",
                lagged_roster_features[match.team_a],
                lagged_roster_features[match.team_b],
                recency_days_a=recency_a,
                recency_days_b=recency_b,
            )
            target_roster_features = _roster_diff_features(
                "player_target",
                _roster_features(_players_for_team(match.player_match, match.team_a), player_stats, league),
                _roster_features(_players_for_team(match.player_match, match.team_b), player_stats, league),
                recency_days_a=0,
                recency_days_b=0,
            )
            rows.append(
                {
                    "sequence": match.sequence,
                    "source_id": match.source_id,
                    "zip_member": match.zip_member,
                    "payload_sha256": match.payload_sha256,
                    "date": match.start_date.isoformat(),
                    "availability_date": match.availability_date.isoformat(),
                    "multi_date_match": match.start_date != match.availability_date,
                    "season_year": match.season_year,
                    "season_label": match.season_label,
                    "team_a": match.team_a,
                    "team_b": match.team_b,
                    "winner": match.winner,
                    "outcome_a": match.outcome_a,
                    "outcome_status": match.outcome_status,
                    "outcome_detail": match.outcome_detail,
                    "delivery_count": match.delivery_count,
                    "history_cutoff_rule": (
                        "matches with availability date strictly before target availability date only"
                    ),
                    "causal_features": causal_team | causal_player,
                    "noncausal_target_roster_features": target_roster_features,
                    "noncausal_toss_features": _toss_features(match),
                    "toss_winner": match.toss_winner,
                    "toss_decision": match.toss_decision,
                    "lagged_roster_sources": {
                        team: (
                            None
                            if lagged_rosters[team] is None
                            else {
                                "source_id": lagged_rosters[team].source_id,
                                "availability_date": lagged_rosters[team].availability_date.isoformat(),
                                "player_count": len(lagged_rosters[team].player_ids),
                            }
                        )
                        for team in (match.team_a, match.team_b)
                    },
                }
            )

        elo_deltas: dict[str, float] = defaultdict(float)
        for match in day_matches:
            decisive = match.outcome_a is not None
            if decisive:
                rating_a = elo_ratings.get(match.team_a, ELO_INITIAL)
                rating_b = elo_ratings.get(match.team_b, ELO_INITIAL)
                expected_a = 1.0 / (1.0 + 10.0 ** (-(rating_a - rating_b) / 400.0))
                score_a = float(match.outcome_a)
                delta = ELO_K * (score_a - expected_a)
                elo_deltas[match.team_a] += delta
                elo_deltas[match.team_b] -= delta

            for team, opponent, won in (
                (match.team_a, match.team_b, match.winner == match.team_a),
                (match.team_b, match.team_a, match.winner == match.team_b),
            ):
                accumulator = team_stats.setdefault(team, _TeamAccumulator())
                if decisive:
                    accumulator.decisive_matches += 1
                    accumulator.wins += int(won)
                    accumulator.recent_results.append(int(won))
                    accumulator.recent_results[:] = accumulator.recent_results[-5:]
                totals = match.team_totals.get(team, TeamTotals())
                opponent_totals = match.team_totals.get(opponent, TeamTotals())
                accumulator.runs_for += totals.runs
                accumulator.legal_balls_faced += totals.legal_balls
                accumulator.runs_against += opponent_totals.runs
                accumulator.legal_balls_bowled += opponent_totals.legal_balls

        for team, delta in elo_deltas.items():
            elo_ratings[team] = elo_ratings.get(team, ELO_INITIAL) + delta

        for match in day_matches:
            decisive = match.outcome_a is not None
            for team in (match.team_a, match.team_b):
                player_ids = _players_for_team(match.player_match, team)
                won = match.winner == team
                for player_id in player_ids:
                    accumulator = player_stats.setdefault(player_id, _PlayerAccumulator())
                    accumulator.add_involvement(decisive=decisive, won=won)
                    league.add_involvement(decisive=decisive, won=won)
                if team_occurrences[team] == 1 and player_ids:
                    latest_roster[team] = _RosterReference(
                        source_id=match.source_id,
                        availability_date=match.availability_date,
                        player_ids=player_ids,
                    )
                elif team_occurrences[team] > 1:
                    ambiguous_same_day_rosters += 1
            for player_id, performance in match.player_match.performances.items():
                accumulator = player_stats.setdefault(player_id, _PlayerAccumulator())
                accumulator.add_performance(performance)
                league.add_performance(performance)

    same_day_dates = sum(1 for day in by_date.values() if len(day) > 1)
    diagnostics = {
        "dates": len(by_date),
        "same_date_multi_match_dates": same_day_dates,
        "multi_date_matches": sum(match.start_date != match.availability_date for match in matches),
        "same_day_history_policy": (
            "excluded from target history; outcomes batch-applied only after the availability date ends"
        ),
        "same_day_elo_policy": "simultaneous batch update from start-of-availability-date ratings",
        "season_boundary_elo_regressions": season_regressions,
        "season_boundary_elo_regression_fraction_retained": ELO_SEASON_REGRESSION,
        "ambiguous_same_day_team_rosters_not_used": ambiguous_same_day_rosters,
    }
    return FeatureConstructionResult(rows=tuple(rows), diagnostics=diagnostics)


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1.0 / (1.0 + z)
    z = math.exp(value)
    return z / (1.0 + z)


def _nested_features(row: dict[str, Any], feature_names: tuple[str, ...]) -> dict[str, float | None]:
    combined = (
        row["causal_features"]
        | row["noncausal_target_roster_features"]
        | row["noncausal_toss_features"]
    )
    return {name: combined.get(name) for name in feature_names}


@dataclass
class _FittedPregameModel:
    model_key: str
    kind: str
    feature_names: tuple[str, ...]
    regression: _RidgeLogisticRegression | None = None
    intercept_probability: float | None = None
    known_teams: tuple[str, ...] = ()
    fitted: bool = False
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def predict(self, row: dict[str, Any]) -> float | None:
        if not self.fitted:
            return None
        if self.kind == "intercept":
            return self.intercept_probability
        if self.regression is None:
            return None
        if self.kind == "team_identity":
            if row["team_a"] not in self.known_teams or row["team_b"] not in self.known_teams:
                return None
            vector = _team_identity_vector(row, self.known_teams)
            return self.regression.predict(vector)
        return self.regression.predict(_nested_features(row, self.feature_names))


def _team_identity_vector(row: dict[str, Any], known_teams: tuple[str, ...]) -> dict[str, float]:
    return {
        f"team__{team}": (
            1.0 if row["team_a"] == team else -1.0 if row["team_b"] == team else 0.0
        )
        for team in known_teams
    }


def _fit_intercept(model_key: str, train_rows: list[dict[str, Any]]) -> _FittedPregameModel:
    outcomes = [int(row["outcome_a"]) for row in train_rows if row["outcome_a"] is not None]
    fitted = len(set(outcomes)) == 2
    probability = mean(outcomes) if outcomes else None
    return _FittedPregameModel(
        model_key=model_key,
        kind="intercept",
        feature_names=(),
        intercept_probability=probability,
        fitted=fitted,
        diagnostics={
            "train_matches": len(outcomes),
            "outcome_counts": {str(value): outcomes.count(value) for value in sorted(set(outcomes))},
            "prior_frequency": probability,
            "reason_not_fitted": None if fitted else "training labels contain fewer than two classes",
        },
    )


def _fit_regression_model(
    model_key: str,
    spec: dict[str, Any],
    train_rows: list[dict[str, Any]],
    *,
    l2: float,
) -> _FittedPregameModel:
    decisive = [row for row in train_rows if row["outcome_a"] is not None]
    outcomes = [int(row["outcome_a"]) for row in decisive]
    diagnostics: dict[str, Any] = {
        "train_matches": len(decisive),
        "outcome_counts": {str(value): outcomes.count(value) for value in sorted(set(outcomes))},
        "l2": l2,
    }
    if len(decisive) < 2:
        diagnostics["reason_not_fitted"] = "fewer than two decisive training matches"
        return _FittedPregameModel(model_key, str(spec["kind"]), tuple(spec["features"]), diagnostics=diagnostics)
    if len(set(outcomes)) < 2:
        diagnostics["reason_not_fitted"] = "training labels contain one class"
        return _FittedPregameModel(model_key, str(spec["kind"]), tuple(spec["features"]), diagnostics=diagnostics)

    regression = _RidgeLogisticRegression(l2=l2)
    if spec["kind"] == "team_identity":
        known_teams = tuple(sorted({row["team_a"] for row in decisive} | {row["team_b"] for row in decisive}))
        vectors = [_team_identity_vector(row, known_teams) for row in decisive]
        regression.fit(vectors, outcomes, [1.0] * len(outcomes))
        diagnostics.update(
            {
                "known_teams": list(known_teams),
                "feature_names": list(regression.feature_names),
                "newton_iterations": regression.n_iter,
                "unseen_team_policy": "abstain when either target team is absent from train",
            }
        )
        fitted_model = _FittedPregameModel(
            model_key=model_key,
            kind="team_identity",
            feature_names=(),
            regression=regression,
            known_teams=known_teams,
            fitted=True,
            diagnostics=diagnostics,
        )
        return fitted_model

    features = tuple(spec["features"])
    vectors = [_nested_features(row, features) for row in decisive]
    regression.fit(vectors, outcomes, [1.0] * len(outcomes))
    diagnostics.update(
        {
            "feature_names": list(regression.feature_names),
            "missing_indicator_features": list(regression.missing_names),
            "newton_iterations": regression.n_iter,
            "standardization": "train-fold mean and scale only",
        }
    )
    return _FittedPregameModel(
        model_key=model_key,
        kind="numeric",
        feature_names=features,
        regression=regression,
        fitted=True,
        diagnostics=diagnostics,
    )


def _fit_model(
    model_key: str,
    spec: dict[str, Any],
    train_rows: list[dict[str, Any]],
    *,
    l2: float,
) -> _FittedPregameModel:
    if spec["kind"] == "intercept":
        return _fit_intercept(model_key, train_rows)
    return _fit_regression_model(model_key, spec, train_rows, l2=l2)


def _prediction_record(
    model_key: str,
    row: dict[str, Any],
    probability: float | None,
) -> PredictionRecord | None:
    if row["outcome_a"] is None:
        return None
    return PredictionRecord(
        model_key=model_key,
        match_id=int(row["sequence"]),
        interval_name="pregame",
        outcome_a=int(row["outcome_a"]),  # type: ignore[arg-type]
        probability_a=probability,
    )


def _paired_comparison_job(
    job: tuple[list[PredictionRecord], list[PredictionRecord], str, int, float, int],
) -> PairedComparison | ValueError:
    model_predictions, reference_predictions, metric, bootstrap_replicates, confidence_level, seed = job
    try:
        return paired_comparison(
            model_predictions,
            reference_predictions,
            metric=metric,  # type: ignore[arg-type]
            bootstrap_replicates=bootstrap_replicates,
            confidence_level=confidence_level,
            seed=seed,
        )
    except ValueError as exc:
        return exc


def run_expanding_pregame_evaluation(
    rows: tuple[dict[str, Any], ...],
    *,
    min_train_decisive_matches: int = DEFAULT_MIN_TRAIN_DECISIVE_MATCHES,
    ridge_l2: float = DEFAULT_RIDGE_L2,
    test_block_decisive_matches: int = 40,
    bootstrap_replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 20261202,
    calibration_bins: int = 10,
) -> dict[str, Any]:
    """Run date-expanding walk-forward evaluation and match-clustered inference."""

    if min_train_decisive_matches < 2:
        raise ValueError("min_train_decisive_matches must be at least 2")
    rows_by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_date[str(row.get("availability_date", row["date"]))].append(row)
    dates = sorted(rows_by_date)
    model_keys = list(CAUSAL_MODEL_SPECS) + list(NONCAUSAL_MODEL_SPECS)
    predictions: dict[str, list[PredictionRecord]] = {key: [] for key in model_keys}
    evaluation_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []

    if test_block_decisive_matches < 1:
        raise ValueError("test_block_decisive_matches must be positive")

    evaluation_blocks: list[dict[str, Any]] = []
    current_dates: list[str] = []
    current_decisive = 0
    cumulative_prior_decisive = 0
    for date_key in dates:
        day_rows = rows_by_date[date_key]
        day_decisive = sum(row["outcome_a"] is not None for row in day_rows)
        if cumulative_prior_decisive >= min_train_decisive_matches:
            current_dates.append(date_key)
            current_decisive += day_decisive
            if current_decisive >= test_block_decisive_matches:
                evaluation_blocks.append(
                    {
                        "date_start": current_dates[0],
                        "date_end": current_dates[-1],
                        "dates": list(current_dates),
                        "test_decisive_matches": current_decisive,
                    }
                )
                current_dates = []
                current_decisive = 0
        cumulative_prior_decisive += day_decisive
    if current_dates:
        evaluation_blocks.append(
            {
                "date_start": current_dates[0],
                "date_end": current_dates[-1],
                "dates": list(current_dates),
                "test_decisive_matches": current_decisive,
            }
        )

    for block_index, block in enumerate(evaluation_blocks):
        block_start = str(block["date_start"])
        train_rows = [
            row
            for date_key in dates
            if date_key < block_start
            for row in rows_by_date[date_key]
        ]
        decisive_train = [row for row in train_rows if row["outcome_a"] is not None]
        test_rows = sorted(
            (row for date_key in block["dates"] for row in rows_by_date[date_key]),
            key=lambda item: item["sequence"],
        )
        fitted_models: dict[str, _FittedPregameModel] = {}
        for model_key, spec in (CAUSAL_MODEL_SPECS | NONCAUSAL_MODEL_SPECS).items():
            fitted_models[model_key] = _fit_model(model_key, spec, train_rows, l2=ridge_l2)
        fold_rows.append(
            {
                "block_index": block_index,
                "date_start": block["date_start"],
                "date_end": block["date_end"],
                "train_decisive_matches_at_fit": len(decisive_train),
                "train_matches_including_no_result_at_fit": len(train_rows),
                "test_matches": len(test_rows),
                "test_decisive_matches": sum(row["outcome_a"] is not None for row in test_rows),
                "coefficient_refit_policy": (
                    "fit once at block start using strictly earlier availability dates; feature state still updates "
                    "with strictly prior availability dates inside the block"
                ),
                "fitted_models": {
                    key: {
                        "fitted": model.fitted,
                        "diagnostics": model.diagnostics,
                    }
                    for key, model in fitted_models.items()
                },
            }
        )
        for row in test_rows:
            probabilities: dict[str, float | None] = {}
            for model_key, model in fitted_models.items():
                probability = model.predict(row)
                probabilities[model_key] = probability
                record = _prediction_record(model_key, row, probability)
                if record is not None:
                    predictions[model_key].append(record)
            evaluation_rows.append(
                {
                    "sequence": row["sequence"],
                    "source_id": row["source_id"],
                    "date": row["date"],
                    "availability_date": row.get("availability_date", row["date"]),
                    "season_label": row["season_label"],
                    "season_year": row["season_year"],
                    "team_a": row["team_a"],
                    "team_b": row["team_b"],
                    "winner": row["winner"],
                    "outcome_a": row["outcome_a"],
                    "outcome_status": row["outcome_status"],
                    "coefficient_train_decisive_matches": len(decisive_train),
                    "block_index": block_index,
                    "probabilities": probabilities,
                }
            )

    row_by_sequence = {int(row["sequence"]): row for row in rows}
    causal_predictions = {key: predictions[key] for key in CAUSAL_MODEL_SPECS}
    sensitivity_predictions = {key: predictions[key] for key in NONCAUSAL_MODEL_SPECS}

    def model_summary(key: str, rows_for_model: list[PredictionRecord]) -> dict[str, Any]:
        by_season: dict[str, list[PredictionRecord]] = defaultdict(list)
        for prediction in rows_for_model:
            source_row = row_by_sequence[prediction.match_id]
            by_season[str(source_row["season_label"])].append(prediction)
        season_rows = []
        for season_label in sorted(by_season, key=lambda label: min(p.match_id for p in by_season[label])):
            season_summary = summarize_predictions(by_season[season_label])
            season_rows.append(
                {
                    "season_label": season_label,
                    **season_summary.model_dump(mode="json"),
                }
            )
        return {
            "model_key": key,
            "label": (CAUSAL_MODEL_SPECS | NONCAUSAL_MODEL_SPECS)[key]["label"],
            "test": summarize_predictions(rows_for_model).model_dump(mode="json"),
            "calibration_test": [
                item.model_dump(mode="json")
                for item in calibration_summary(rows_for_model, n_bins=calibration_bins)
            ],
            "by_season": season_rows,
        }

    causal_summaries = {
        key: model_summary(key, causal_predictions[key]) for key in causal_predictions
    }
    sensitivity_summaries = {
        key: model_summary(key, sensitivity_predictions[key]) for key in sensitivity_predictions
    }

    comparison_pairs = [
        ("team_identity", "intercept_prior_frequency"),
        ("team_elo_result", "intercept_prior_frequency"),
        ("player_lagged", "intercept_prior_frequency"),
        ("team_plus_player", "intercept_prior_frequency"),
        ("team_plus_player", "team_identity"),
        ("team_plus_player", "team_elo_result"),
    ]
    raw_comparisons: list[PairedComparison] = []
    comparison_warnings: list[str] = []
    comparison_jobs = [
        (
            causal_predictions[model_key],
            causal_predictions[reference_key],
            metric,
            bootstrap_replicates,
            confidence_level,
            seed,
            model_key,
            reference_key,
        )
        for model_key, reference_key in comparison_pairs
        for metric in ("brier", "log_loss")
    ]
    worker_jobs = [tuple(item[:6]) for item in comparison_jobs]
    if len(worker_jobs) > 1:
        with ProcessPoolExecutor(max_workers=min(8, len(worker_jobs))) as executor:
            comparison_results = list(executor.map(_paired_comparison_job, worker_jobs))
    else:
        comparison_results = [_paired_comparison_job(job) for job in worker_jobs]
    for result, job in zip(comparison_results, comparison_jobs, strict=True):
        model_key = job[6]
        reference_key = job[7]
        metric = job[2]
        if isinstance(result, ValueError):
            comparison_warnings.append(
                f"comparison {model_key} vs {reference_key} on {metric} was not possible: {result}"
            )
        else:
            raw_comparisons.append(result)
    comparisons = [item.model_dump(mode="json") for item in apply_holm_correction(raw_comparisons)]

    feature_names = set(TEAM_RESULT_FEATURES + PLAYER_LAGGED_FEATURES + PLAYER_TARGET_FEATURES + TOSS_FEATURES)
    missingness = {
        name: {
            "missing_rows": sum(row["causal_features"].get(name) is None
                                and row["noncausal_target_roster_features"].get(name) is None
                                and row["noncausal_toss_features"].get(name) is None
                                for row in rows),
            "total_rows": len(rows),
        }
        for name in sorted(feature_names)
    }

    return {
        "model_keys": model_keys,
        "causal_model_keys": list(CAUSAL_MODEL_SPECS),
        "noncausal_model_keys": list(NONCAUSAL_MODEL_SPECS),
        "evaluation_rows": evaluation_rows,
        "folds": fold_rows,
        "predictions": predictions,
        "causal_model_summaries": causal_summaries,
        "noncausal_model_summaries": sensitivity_summaries,
        "causal_comparisons_holm_family": comparisons,
        "comparison_warnings": comparison_warnings,
        "feature_missingness": missingness,
        "configuration": {
            "min_train_decisive_matches": min_train_decisive_matches,
            "ridge_l2": ridge_l2,
            "test_block_decisive_matches": test_block_decisive_matches,
            "bootstrap_replicates": bootstrap_replicates,
            "confidence_level": confidence_level,
            "seed": seed,
            "calibration_bins": calibration_bins,
            "comparison_family": [
                {"model": model, "reference": reference, "metrics": ["brier", "log_loss"]}
                for model, reference in comparison_pairs
            ],
        },
    }


def dataset_summary(dataset: PregameDataset) -> dict[str, Any]:
    decisive = sum(match.outcome_a is not None for match in dataset.matches)
    no_result = len(dataset.matches) - decisive
    by_season: dict[str, int] = defaultdict(int)
    outcome_details: dict[str, int] = defaultdict(int)
    for match in dataset.matches:
        by_season[match.season_label] += 1
        outcome_details[json.dumps(match.outcome_detail, sort_keys=True)] += 1
    return {
        "matches": len(dataset.matches),
        "decisive_matches": decisive,
        "no_result_matches": no_result,
        "first_date": min(match.start_date for match in dataset.matches).isoformat(),
        "last_date": max(match.start_date for match in dataset.matches).isoformat(),
        "season_labels": dict(sorted(by_season.items())),
        "teams": sorted({team for match in dataset.matches for team in (match.team_a, match.team_b)}),
        "unresolved_player_list_entries": dataset.unresolved_player_list_entries,
        "unresolved_delivery_names": dataset.unresolved_delivery_names,
        "super_over_deliveries_excluded": dataset.super_over_deliveries_excluded,
        "outcome_status_note": (
            "Tie/eliminator outcomes are treated as decisive because the eliminator is the match winner; "
            "matches without a winner remain no-result rows and are excluded only from binary scoring."
        ),
    }


def serialize_feature_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe copy of one feature row."""

    return json.loads(json.dumps(row, sort_keys=True))
