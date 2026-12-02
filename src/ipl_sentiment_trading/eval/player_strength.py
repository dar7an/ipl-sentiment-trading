"""Cricsheet player-list linkage and conservative player-strength sensitivities.

Cricsheet's documented ``info.players`` field is not a pure playing-XI field: it
contains the starting eleven plus replacements or substitutes officially involved
in the match. This module therefore calls it an *official players list* and never
relabels it as a validated playing XI. It also separates immutable source
structure (teams, dates, structural keys, player identities, and delivery data)
from availability assumptions. No XI announcement instant is present in the
source artifact.

Two explicitly separated feature definitions are implemented:

* ``player_lagged``: a causal pre-match sensitivity using the most recent prior
  official players list for each franchise. The target match's own players list
  is not used, so no announcement-time assumption is needed.
* ``player_firstball``: a clearly separated scenario sensitivity using the target
  match's official players list only on rows with visible in-match cricket state.
  Because Cricsheet does not distinguish starting XIs from replacements or prove
  when either was public, this is not presented as a certainly causal pregame or
  first-ball feature; it is a bounded sensitivity scenario.

Historical player statistics are aggregated only from matches available before
the target match under conservative rules. Matches before the frozen 2024 season
must have a strictly earlier date. Joined 2024 matches may be used only when the
frozen terminal-ball ``updated_at`` proxy is strictly before the target match's
first evaluation interval; otherwise the same strict prior-date rule applies.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.corpus.timeutil import parse_corpus_datetime
from ipl_sentiment_trading.domain.models import CorpusMatch
from ipl_sentiment_trading.eval.corpus import terminal_ball_update_time
from ipl_sentiment_trading.eval.leak_safe import EvaluationMatch
from ipl_sentiment_trading.provenance.cricsheet import IPL_EVENT_NAME, validate_cricsheet_zip
from ipl_sentiment_trading.provenance.ingestion import sha256_file

PLAYER_STRENGTH_FEATURE_VERSION = "cricsheet-player-strength/v1"
PLAYER_LAGGED_FEATURE_DEFINITION = "lagged-official-players-list/v1"
PLAYER_FIRSTBALL_FEATURE_DEFINITION = "firstball-official-players-list-scenario/v1"

PLAYER_STRENGTH_ASSUMPTION = (
    "Cricsheet info.players is an official players list containing the starting eleven plus replacements, "
    "not a validated pure playing XI. The causal player_lagged sensitivity uses only prior-match official "
    "players lists and player statistics visible strictly before the target match. The player_firstball "
    "configuration is a separated scenario that conditions target-match roster use on visible in-match "
    "cricket rows; because announcement/replacement timing is absent, it is not evidence that the full "
    "players list was certainly public at the first ball. Non-super-over delivery statistics are shrunk "
    "toward causal league means using fixed prior strengths of 5 match involvements or 30 balls."
)

PLAYOFF_ID_BY_KEY = {"qualifier-1": 71, "eliminator": 72, "qualifier-2": 73, "final": 74}
PLAYOFF_KEY_BY_ID = {value: key for key, value in PLAYOFF_ID_BY_KEY.items()}
PLAYOFF_KEY_BY_ROUND = {
    "qualifier 1": "qualifier-1",
    "eliminator": "eliminator",
    "qualifier 2": "qualifier-2",
    "final": "final",
}
EXPECTED_2024_LEAGUE_MATCHES = 70
EXPECTED_2024_PLAYOFF_KEYS = ("qualifier-1", "eliminator", "qualifier-2", "final")
BOWLER_CREDIT_WICKETS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
SHRINKAGE_INVOLVEMENTS = 5.0
SHRINKAGE_BALLS = 30.0


@dataclass(frozen=True)
class CricsheetArtifactMetadata:
    path: str
    sha256: str
    bytes: int
    source_url: str = "https://cricsheet.org/downloads/ipl_json.zip"


@dataclass
class PlayerPerformanceDelta:
    batting_runs: int = 0
    batting_balls: int = 0
    bowling_conceded: int = 0
    bowling_legal_balls: int = 0
    bowling_wickets: int = 0

    def add(self, other: PlayerPerformanceDelta) -> None:
        self.batting_runs += other.batting_runs
        self.batting_balls += other.batting_balls
        self.bowling_conceded += other.bowling_conceded
        self.bowling_legal_balls += other.bowling_legal_balls
        self.bowling_wickets += other.bowling_wickets


@dataclass(frozen=True)
class CricsheetPlayerMatch:
    source_id: str
    zip_member: str
    payload_sha256: str
    season: int
    match_date: date
    join_key: str
    teams: tuple[str, ...]
    players_by_team: dict[str, tuple[str, ...]]
    player_names: dict[str, str]
    player_list_sizes: dict[str, int]
    winner: str | None
    performances: dict[str, PlayerPerformanceDelta]
    unresolved_player_list_entry_names: tuple[str, ...] = ()
    unresolved_delivery_names: tuple[str, ...] = ()
    super_over_deliveries_excluded: int = 0


@dataclass(frozen=True)
class CricsheetPlayerDataset:
    artifact: CricsheetArtifactMetadata
    matches: tuple[CricsheetPlayerMatch, ...]
    match_count: int
    seasons: tuple[int, ...]
    unresolved_player_list_entries: int
    unresolved_delivery_names: int
    super_over_deliveries_excluded: int


@dataclass(frozen=True)
class JoinValidationRow:
    match_id: int
    expected_key: str
    status: str
    frozen_round: str | None
    frozen_date: str | None
    frozen_teams: tuple[str, ...]
    cricsheet_key: str | None = None
    cricsheet_source_id: str | None = None
    zip_member: str | None = None
    payload_sha256: str | None = None
    cricsheet_date: str | None = None
    cricsheet_teams: tuple[str, ...] = ()
    player_list_sizes: dict[str, int] = field(default_factory=dict)
    mismatch_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class FrozenCricsheetLinkage:
    season: int
    rows: tuple[JoinValidationRow, ...]
    validated: dict[int, CricsheetPlayerMatch]
    summary: dict[str, Any]


@dataclass
class _PlayerAccumulator:
    involvements: int = 0
    wins: int = 0
    performance: PlayerPerformanceDelta = field(default_factory=PlayerPerformanceDelta)

    def add_involvement(self, *, won: bool) -> None:
        self.involvements += 1
        self.wins += int(won)

    def add_performance(self, performance: PlayerPerformanceDelta) -> None:
        self.performance.add(performance)


@dataclass(frozen=True)
class PlayerStrengthEnrichment:
    matches: list[EvaluationMatch]
    missingness: dict[str, Any]
    match_diagnostics: tuple[dict[str, Any], ...]


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise ValueError("empty structural stage after slugification")
    return slug


def _event_join_key(season: int, event: dict[str, Any], *, zip_member: str) -> str:
    match_number = event.get("match_number")
    if isinstance(match_number, int):
        return f"ipl-{season}-league-{match_number:02d}"
    stage = event.get("stage")
    if isinstance(stage, str) and stage.strip():
        return f"ipl-{season}-playoff-{_slugify(stage)}"
    raise ValueError(f"{zip_member}: event lacks match_number and stage")


def _canonical_teams(raw_teams: list[Any], *, zip_member: str) -> tuple[str, ...]:
    if not isinstance(raw_teams, list) or len(raw_teams) != 2 or not all(isinstance(x, str) for x in raw_teams):
        raise ValueError(f"{zip_member}: info.teams must contain exactly two team names")
    return tuple(canonicalize_team(name) or name for name in raw_teams)


def _extract_performances(
    payload: dict[str, Any],
    registry: dict[str, str],
) -> tuple[dict[str, PlayerPerformanceDelta], tuple[str, ...], int]:
    performances: dict[str, PlayerPerformanceDelta] = {}
    unresolved: set[str] = set()
    super_over_deliveries = 0

    def delta(player_id: str) -> PlayerPerformanceDelta:
        return performances.setdefault(player_id, PlayerPerformanceDelta())

    for innings in payload.get("innings", []):
        if not isinstance(innings, dict):
            continue
        inning_delivery_count = sum(
            len(over.get("deliveries", []))
            for over in innings.get("overs", [])
            if isinstance(over, dict)
        )
        if innings.get("super_over"):
            super_over_deliveries += inning_delivery_count
            continue
        for over in innings.get("overs", []):
            if not isinstance(over, dict):
                continue
            for delivery in over.get("deliveries", []):
                if not isinstance(delivery, dict):
                    continue
                extras = delivery.get("extras") or {}
                runs = delivery.get("runs") or {}
                batter_name = delivery.get("batter")
                bowler_name = delivery.get("bowler")
                batter_id = registry.get(batter_name) if isinstance(batter_name, str) else None
                bowler_id = registry.get(bowler_name) if isinstance(bowler_name, str) else None
                if isinstance(batter_name, str) and batter_id is None:
                    unresolved.add(batter_name)
                if isinstance(bowler_name, str) and bowler_id is None:
                    unresolved.add(bowler_name)
                if batter_id is not None:
                    batter = delta(batter_id)
                    batter.batting_runs += int(runs.get("batter", 0) or 0)
                    if not extras.get("wides"):
                        batter.batting_balls += 1
                if bowler_id is not None:
                    bowler = delta(bowler_id)
                    total = int(runs.get("total", 0) or 0)
                    non_bowler_extras = int(extras.get("byes", 0) or 0)
                    non_bowler_extras += int(extras.get("legbyes", 0) or 0)
                    non_bowler_extras += int(extras.get("penalty", 0) or 0)
                    bowler.bowling_conceded += total - non_bowler_extras
                    if not extras.get("wides") and not extras.get("noballs"):
                        bowler.bowling_legal_balls += 1
                    for wicket in delivery.get("wickets", []) or []:
                        if isinstance(wicket, dict) and wicket.get("kind") in BOWLER_CREDIT_WICKETS:
                            bowler.bowling_wickets += 1
    return performances, tuple(sorted(unresolved)), super_over_deliveries


def _parse_player_match(zip_member: str, payload_bytes: bytes) -> CricsheetPlayerMatch:
    payload = json.loads(payload_bytes.decode("utf-8"))
    info = payload.get("info")
    if not isinstance(info, dict):
        raise ValueError(f"{zip_member}: missing object info")
    event = info.get("event") or {}
    if event.get("name") != IPL_EVENT_NAME:
        raise ValueError(f"{zip_member}: refusing non-IPL event {event.get('name')!r}")
    dates = info.get("dates")
    if not isinstance(dates, list) or not dates or not isinstance(dates[0], str):
        raise ValueError(f"{zip_member}: info.dates must be a non-empty string array")
    match_date = date.fromisoformat(dates[0])
    season = match_date.year
    teams = _canonical_teams(info.get("teams"), zip_member=zip_member)
    raw_players = info.get("players")
    if not isinstance(raw_players, dict):
        raise ValueError(f"{zip_member}: info.players must be an object")
    raw_player_teams = tuple(canonicalize_team(name) or name for name in raw_players)
    if set(raw_player_teams) != set(teams):
        raise ValueError(
            f"{zip_member}: info.players keys do not match info.teams "
            f"(players={sorted(raw_player_teams)}, teams={sorted(teams)})"
        )
    registry = (info.get("registry") or {}).get("people") or {}
    if not isinstance(registry, dict):
        raise ValueError(f"{zip_member}: registry.people must be an object")

    players_by_team: dict[str, tuple[str, ...]] = {}
    player_names: dict[str, str] = {}
    player_list_sizes: dict[str, int] = {}
    unresolved_entries: list[str] = []
    for raw_team, raw_names in raw_players.items():
        team = canonicalize_team(raw_team) or raw_team
        if not isinstance(raw_names, list):
            raise ValueError(f"{zip_member}: players entry for {team} must be a list")
        ids: list[str] = []
        for name in raw_names:
            if not isinstance(name, str):
                unresolved_entries.append(str(name))
                continue
            player_id = registry.get(name)
            if player_id is None:
                unresolved_entries.append(name)
                continue
            ids.append(str(player_id))
            player_names[str(player_id)] = name
        players_by_team[team] = tuple(ids)
        player_list_sizes[team] = len(raw_names)

    performances, unresolved_delivery_names, super_over_deliveries = _extract_performances(payload, registry)
    outcome = info.get("outcome") or {}
    raw_winner = outcome.get("winner") or outcome.get("eliminator")
    winner = canonicalize_team(raw_winner) if isinstance(raw_winner, str) else None
    if winner not in teams:
        winner = None
    return CricsheetPlayerMatch(
        source_id=Path(zip_member).stem,
        zip_member=zip_member,
        payload_sha256=_sha256_bytes(payload_bytes),
        season=season,
        match_date=match_date,
        join_key=_event_join_key(season, event, zip_member=zip_member),
        teams=teams,
        players_by_team=players_by_team,
        player_names=player_names,
        player_list_sizes=player_list_sizes,
        winner=winner,
        performances=performances,
        unresolved_player_list_entry_names=tuple(sorted(unresolved_entries)),
        unresolved_delivery_names=unresolved_delivery_names,
        super_over_deliveries_excluded=super_over_deliveries,
    )


def load_cricsheet_player_dataset(
    zip_path: str | Path,
    *,
    expected_sha256: str | None = None,
) -> CricsheetPlayerDataset:
    """Load immutable Cricsheet player/match structure without network access."""

    path = Path(zip_path)
    validate_cricsheet_zip(path)
    digest = sha256_file(path)
    if expected_sha256 is not None and digest.lower() != expected_sha256.lower():
        raise ValueError(
            f"Cricsheet artifact sha256 mismatch: observed {digest}, expected {expected_sha256}"
        )
    matches: list[CricsheetPlayerMatch] = []
    with zipfile.ZipFile(path) as archive:
        for member in sorted(archive.namelist()):
            if not member.endswith(".json"):
                continue
            matches.append(_parse_player_match(member, archive.read(member)))
    if not matches:
        raise ValueError(f"{path}: no IPL match JSON files found")
    return CricsheetPlayerDataset(
        artifact=CricsheetArtifactMetadata(
            path=str(path),
            sha256=digest,
            bytes=path.stat().st_size,
        ),
        matches=tuple(sorted(matches, key=lambda item: (item.match_date, item.source_id))),
        match_count=len(matches),
        seasons=tuple(sorted({item.season for item in matches})),
        unresolved_player_list_entries=sum(
            sum(item.player_list_sizes.values()) - sum(len(ids) for ids in item.players_by_team.values())
            for item in matches
        ),
        unresolved_delivery_names=sum(len(item.unresolved_delivery_names) for item in matches),
        super_over_deliveries_excluded=sum(item.super_over_deliveries_excluded for item in matches),
    )


def _expected_frozen_key(match: CorpusMatch) -> tuple[str | None, list[str]]:
    match_id = match.summary.match_id
    round_name = match.summary.round or ""
    errors: list[str] = []
    if 1 <= match_id <= EXPECTED_2024_LEAGUE_MATCHES:
        league = re.fullmatch(r"(\d+)(?:st|nd|rd|th) Match", round_name.strip())
        if league is None:
            errors.append(f"frozen round {round_name!r} is not a numbered league-match label")
        elif int(league.group(1)) != match_id:
            errors.append(
                f"frozen round league number {league.group(1)} does not equal frozen match id {match_id}"
            )
        return f"ipl-2024-league-{match_id:02d}", errors
    playoff_key = PLAYOFF_KEY_BY_ROUND.get(round_name.strip().lower())
    if playoff_key is None:
        errors.append(f"frozen round {round_name!r} is not a recognized playoff stage")
        return None, errors
    expected_ids = {"qualifier-1": 71, "eliminator": 72, "qualifier-2": 73, "final": 74}
    if expected_ids[playoff_key] != match_id:
        errors.append(f"frozen playoff id {match_id} does not match structural stage {playoff_key}")
    return f"ipl-2024-playoff-{playoff_key}", errors


def validate_frozen_cricsheet_joins(
    corpus_matches: list[CorpusMatch],
    dataset: CricsheetPlayerDataset,
    *,
    season: int = 2024,
) -> FrozenCricsheetLinkage:
    """Join frozen 2024 ids only after strict structural, date, and team validation."""

    season_matches = [item for item in dataset.matches if item.season == season]
    by_key: dict[str, list[CricsheetPlayerMatch]] = {}
    for item in season_matches:
        by_key.setdefault(item.join_key, []).append(item)

    rows: list[JoinValidationRow] = []
    validated: dict[int, CricsheetPlayerMatch] = {}
    corpus_ids = {match.summary.match_id for match in corpus_matches}
    for match in sorted(corpus_matches, key=lambda item: item.summary.match_id):
        match_id = match.summary.match_id
        expected_key, errors = _expected_frozen_key(match)
        frozen_date = match.summary.date
        frozen_dt = parse_corpus_datetime(frozen_date)
        frozen_teams = tuple(
            sorted((canonicalize_team(match.summary.team_a.name) or match.summary.team_a.name,
                    canonicalize_team(match.summary.team_b.name) or match.summary.team_b.name))
        )
        if expected_key is None:
            rows.append(
                JoinValidationRow(
                    match_id=match_id,
                    expected_key="unavailable",
                    status="invalid_frozen_structure",
                    frozen_round=match.summary.round,
                    frozen_date=frozen_date,
                    frozen_teams=frozen_teams,
                    mismatch_reasons=tuple(errors),
                )
            )
            continue
        candidates = by_key.get(expected_key, [])
        record: CricsheetPlayerMatch | None = None
        if not candidates:
            errors.append("no Cricsheet match with the expected structural key")
        elif len(candidates) > 1:
            errors.append(f"duplicate Cricsheet matches for structural key ({len(candidates)})")
        else:
            record = candidates[0]
        if record is not None:
            if frozen_dt is None:
                errors.append("frozen starting_at timestamp is absent or unparsable")
            elif frozen_dt.date() != record.match_date:
                errors.append(
                    f"date mismatch frozen={frozen_dt.date().isoformat()} cricsheet={record.match_date.isoformat()}"
                )
            if set(frozen_teams) != set(record.teams):
                errors.append(
                    f"team-set mismatch frozen={sorted(frozen_teams)} cricsheet={sorted(record.teams)}"
                )
        status = "validated" if record is not None and not errors else (
            "missing_cricsheet" if record is None and not any("duplicate" in error for error in errors) else "mismatch"
        )
        row = JoinValidationRow(
            match_id=match_id,
            expected_key=expected_key,
            status=status,
            frozen_round=match.summary.round,
            frozen_date=frozen_date,
            frozen_teams=frozen_teams,
            cricsheet_key=record.join_key if record else None,
            cricsheet_source_id=record.source_id if record else None,
            zip_member=record.zip_member if record else None,
            payload_sha256=record.payload_sha256 if record else None,
            cricsheet_date=record.match_date.isoformat() if record else None,
            cricsheet_teams=record.teams if record else (),
            player_list_sizes=record.player_list_sizes if record else {},
            mismatch_reasons=tuple(errors),
        )
        rows.append(row)
        if status == "validated" and record is not None:
            validated[match_id] = record

    expected_keys = {
        *(f"ipl-{season}-league-{number:02d}" for number in range(1, EXPECTED_2024_LEAGUE_MATCHES + 1)),
        *(f"ipl-{season}-playoff-{key}" for key in EXPECTED_2024_PLAYOFF_KEYS),
    }
    missing_frozen_ids = sorted(set(range(1, 75)) - corpus_ids)
    absent_from_both = []
    missing_frozen_cricsheet_present = []
    for match_id in missing_frozen_ids:
        key = (
            f"ipl-{season}-league-{match_id:02d}"
            if match_id <= EXPECTED_2024_LEAGUE_MATCHES
            else f"ipl-{season}-playoff-{PLAYOFF_KEY_BY_ID[match_id]}"
        )
        if key in by_key:
            missing_frozen_cricsheet_present.append(match_id)
        else:
            absent_from_both.append(match_id)
    validated_keys = {row.expected_key for row in rows if row.status == "validated"}
    summary = {
        "frozen_matches": len(corpus_matches),
        "cricsheet_season_matches": len(season_matches),
        "validated_joins": len(validated),
        "mismatched_joins": sum(row.status == "mismatch" for row in rows),
        "missing_cricsheet_joins": sum(row.status == "missing_cricsheet" for row in rows),
        "invalid_frozen_structure": sum(row.status == "invalid_frozen_structure" for row in rows),
        "expected_structural_denominator": len(expected_keys),
        "missing_frozen_match_ids": missing_frozen_ids,
        "structural_matches_absent_from_both_frozen_and_cricsheet": absent_from_both,
        "missing_frozen_but_present_in_cricsheet": missing_frozen_cricsheet_present,
        "cricsheet_structural_keys_missing_after_validated_joins": sorted(expected_keys - validated_keys),
        "duplicate_cricsheet_structural_keys": sorted(key for key, items in by_key.items() if len(items) > 1),
        "validation_rule": (
            "exact structural league number or playoff stage, exact date, and exact canonical two-team set "
            "must all agree; failures remain unjoined"
        ),
    }
    return FrozenCricsheetLinkage(season=season, rows=tuple(rows), validated=validated, summary=summary)


def _terminal_times_by_source(
    corpus_matches: list[CorpusMatch],
    linkage: FrozenCricsheetLinkage,
) -> dict[str, datetime | None]:
    corpus_by_id = {match.summary.match_id: match for match in corpus_matches}
    return {
        record.source_id: terminal_ball_update_time(corpus_by_id[match_id])
        for match_id, record in linkage.validated.items()
        if match_id in corpus_by_id
    }


def _eligible_history(
    target: EvaluationMatch,
    records: tuple[CricsheetPlayerMatch, ...],
    terminal_by_source: dict[str, datetime | None],
    *,
    target_season: int,
) -> list[CricsheetPlayerMatch]:
    target_date = target.start_time.date()
    eligible: list[CricsheetPlayerMatch] = []
    for record in records:
        if record.season < target_season:
            if record.match_date < target_date:
                eligible.append(record)
            continue
        if record.season > target_season or record.match_date > target_date:
            continue
        terminal = terminal_by_source.get(record.source_id)
        if terminal is not None:
            if terminal < target.start_time:
                eligible.append(record)
        elif record.match_date < target_date:
            eligible.append(record)
    return eligible


def _aggregate_history(records: list[CricsheetPlayerMatch]) -> tuple[dict[str, _PlayerAccumulator], _PlayerAccumulator]:
    players: dict[str, _PlayerAccumulator] = {}
    league = _PlayerAccumulator()
    for record in records:
        for team, player_ids in record.players_by_team.items():
            won = record.winner == team
            for player_id in player_ids:
                accumulator = players.setdefault(player_id, _PlayerAccumulator())
                accumulator.add_involvement(won=won)
                league.add_involvement(won=won)
        for player_id, performance in record.performances.items():
            accumulator = players.setdefault(player_id, _PlayerAccumulator())
            accumulator.add_performance(performance)
            league.add_performance(performance)
    return players, league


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
    league_win_rate = league.wins / league.involvements if league.involvements else None
    win_rate = None
    if league_win_rate is not None:
        win_rate = (
            accumulator.wins + SHRINKAGE_INVOLVEMENTS * league_win_rate
        ) / (accumulator.involvements + SHRINKAGE_INVOLVEMENTS)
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


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _roster_features(
    player_ids: tuple[str, ...],
    players: dict[str, _PlayerAccumulator],
    league: _PlayerAccumulator,
) -> dict[str, float | None]:
    snapshots = [_player_metric_snapshot(players.get(player_id), league) for player_id in player_ids]
    involvement_coverage = (
        sum(1 for item in snapshots if int(item["involvements"] or 0) > 0) / len(snapshots)
        if snapshots else None
    )
    batting_coverage = (
        sum(1 for item in snapshots if int(item["batting_balls"] or 0) > 0) / len(snapshots)
        if snapshots else None
    )
    bowling_coverage = (
        sum(1 for item in snapshots if int(item["bowling_legal_balls"] or 0) > 0) / len(snapshots)
        if snapshots else None
    )
    return {
        "involvement_mean": _mean([float(item["involvements"] or 0) for item in snapshots]),
        "win_rate_mean": _mean([float(item["win_rate"]) for item in snapshots if item["win_rate"] is not None]),
        "batting_strike_rate_mean": _mean([
            float(item["batting_strike_rate_proxy"])
            for item in snapshots
            if item["batting_strike_rate_proxy"] is not None
        ]),
        "bowling_economy_mean": _mean([
            float(item["bowling_economy_proxy"])
            for item in snapshots
            if item["bowling_economy_proxy"] is not None
        ]),
        "involvement_coverage": involvement_coverage,
        "batting_coverage": batting_coverage,
        "bowling_coverage": bowling_coverage,
    }


def _diff_features(
    prefix: str,
    a: dict[str, float | None],
    b: dict[str, float | None],
) -> dict[str, float | bool | None]:
    def diff(name: str) -> float | None:
        left = a.get(name)
        right = b.get(name)
        return None if left is None or right is None else left - right

    involvement_a = a.get("involvement_mean")
    involvement_b = b.get("involvement_mean")
    batting_min = None
    if a.get("batting_coverage") is not None and b.get("batting_coverage") is not None:
        batting_min = min(float(a["batting_coverage"]), float(b["batting_coverage"]))
    bowling_min = None
    if a.get("bowling_coverage") is not None and b.get("bowling_coverage") is not None:
        bowling_min = min(float(a["bowling_coverage"]), float(b["bowling_coverage"]))
    involvement_min = None
    if a.get("involvement_coverage") is not None and b.get("involvement_coverage") is not None:
        involvement_min = min(float(a["involvement_coverage"]), float(b["involvement_coverage"]))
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
    }


def _latest_prior_roster(
    team: str,
    eligible: list[CricsheetPlayerMatch],
) -> CricsheetPlayerMatch | None:
    candidates = [record for record in eligible if team in record.players_by_team]
    if not candidates:
        return None
    return max(candidates, key=lambda record: (record.match_date, record.source_id))


def enrich_evaluation_matches_with_player_strength(
    evaluation_matches: list[EvaluationMatch],
    corpus_matches: list[CorpusMatch],
    dataset: CricsheetPlayerDataset,
    linkage: FrozenCricsheetLinkage,
) -> PlayerStrengthEnrichment:
    """Attach lagged causal and separated first-ball scenario player-strength features."""

    evaluation_by_id = {match.match_id: match for match in evaluation_matches}
    corpus_by_id = {match.summary.match_id: match for match in corpus_matches}
    if len(evaluation_by_id) != len(evaluation_matches) or len(corpus_by_id) != len(corpus_matches):
        raise ValueError("duplicate match ids in player-strength enrichment")
    if set(evaluation_by_id) != set(corpus_by_id):
        raise ValueError("evaluation/corpus match id mismatch in player-strength enrichment")

    terminal_by_source = _terminal_times_by_source(corpus_matches, linkage)
    enriched: list[EvaluationMatch] = []
    diagnostics: list[dict[str, Any]] = []
    for evaluation in evaluation_matches:
        eligible = _eligible_history(
            evaluation,
            dataset.matches,
            terminal_by_source,
            target_season=linkage.season,
        )
        players, league = _aggregate_history(eligible)
        team_a = canonicalize_team(evaluation.team_a) or evaluation.team_a
        team_b = canonicalize_team(evaluation.team_b) or evaluation.team_b
        lagged_a = _latest_prior_roster(team_a, eligible)
        lagged_b = _latest_prior_roster(team_b, eligible)
        target_record = linkage.validated.get(evaluation.match_id)
        features: dict[str, Any] = {}

        lagged_available = lagged_a is not None and lagged_b is not None
        lagged_diag: dict[str, Any] = {"available": lagged_available}
        if lagged_available:
            roster_a = _roster_features(lagged_a.players_by_team.get(team_a, ()), players, league)
            roster_b = _roster_features(lagged_b.players_by_team.get(team_b, ()), players, league)
            features.update(_diff_features("player_lagged", roster_a, roster_b))
            features["player_lagged_history_available"] = True
            lagged_diag.update(
                {
                    "team_a_source_id": lagged_a.source_id,
                    "team_a_source_date": lagged_a.match_date.isoformat(),
                    "team_b_source_id": lagged_b.source_id,
                    "team_b_source_date": lagged_b.match_date.isoformat(),
                    "team_a_roster_size": len(lagged_a.players_by_team.get(team_a, ())),
                    "team_b_roster_size": len(lagged_b.players_by_team.get(team_b, ())),
                }
            )
        else:
            features["player_lagged_history_available"] = False

        firstball_available = target_record is not None
        firstball_diag: dict[str, Any] = {"available": firstball_available}
        if target_record is not None:
            roster_a = _roster_features(target_record.players_by_team.get(team_a, ()), players, league)
            roster_b = _roster_features(target_record.players_by_team.get(team_b, ()), players, league)
            features.update(_diff_features("player_firstball", roster_a, roster_b))
            features["player_firstball_history_available"] = bool(
                target_record.players_by_team.get(team_a) and target_record.players_by_team.get(team_b)
            )
            firstball_diag.update(
                {
                    "source_id": target_record.source_id,
                    "source_date": target_record.match_date.isoformat(),
                    "team_a_roster_size": len(target_record.players_by_team.get(team_a, ())),
                    "team_b_roster_size": len(target_record.players_by_team.get(team_b, ())),
                    "players_field_interpretation": (
                        "official players list: starting eleven plus replacements; not validated as pure XI"
                    ),
                }
            )
        else:
            features["player_firstball_history_available"] = False

        enriched.append(
            evaluation.model_copy(update={"pregame_features": {**evaluation.pregame_features, **features}})
        )
        diagnostics.append(
            {
                "match_id": evaluation.match_id,
                "eligible_history_matches": len(eligible),
                "lagged": lagged_diag,
                "firstball_scenario": firstball_diag,
            }
        )

    lagged_available_ids = [
        item["match_id"] for item in diagnostics if item["lagged"].get("available")
    ]
    firstball_available_ids = [
        item["match_id"] for item in diagnostics if item["firstball_scenario"].get("available")
    ]
    firstball_sizes = [
        size
        for item in diagnostics
        for size in (
            item["firstball_scenario"].get("team_a_roster_size"),
            item["firstball_scenario"].get("team_b_roster_size"),
        )
        if size is not None
    ]
    missingness = {
        "matches": len(enriched),
        "validated_target_join_matches": len(linkage.validated),
        "lagged_feature_matches": len(lagged_available_ids),
        "lagged_feature_match_ids": lagged_available_ids,
        "firstball_scenario_feature_matches": len(firstball_available_ids),
        "firstball_scenario_feature_match_ids": firstball_available_ids,
        "firstball_players_list_size_min": min(firstball_sizes) if firstball_sizes else None,
        "firstball_players_list_size_max": max(firstball_sizes) if firstball_sizes else None,
        "eligible_history_matches_min": min(item["eligible_history_matches"] for item in diagnostics),
        "eligible_history_matches_max": max(item["eligible_history_matches"] for item in diagnostics),
        "artifact_sha256": dataset.artifact.sha256,
        "artifact_match_count": dataset.match_count,
        "artifact_seasons": list(dataset.seasons),
        "post_target_season_matches_excluded": [
            season for season in dataset.seasons if season > linkage.season
        ],
        "unresolved_player_list_entries": dataset.unresolved_player_list_entries,
        "unresolved_delivery_names": dataset.unresolved_delivery_names,
        "super_over_deliveries_excluded": dataset.super_over_deliveries_excluded,
        "players_field_interpretation": (
            "Cricsheet info.players officially involved players including replacements; not pure playing XI"
        ),
        "availability_rule": (
            "lagged uses only prior-match rosters; firstball scenario is restricted in models to intervals "
            "with visible cricket state but remains an unvalidated announcement-timing scenario"
        ),
    }
    return PlayerStrengthEnrichment(
        matches=enriched,
        missingness=missingness,
        match_diagnostics=tuple(diagnostics),
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if hasattr(value, "__dataclass_fields__"):
        return _jsonable(asdict(value))
    return value


def linkage_payload(
    linkage: FrozenCricsheetLinkage,
    dataset: CricsheetPlayerDataset,
    enrichment: PlayerStrengthEnrichment | None = None,
) -> dict[str, Any]:
    """Serializable provenance-aware join and player-feature coverage report."""

    return {
        "schema_version": "cricsheet-player-linkage/v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "artifact": _jsonable(dataset.artifact),
        "source_interpretation": {
            "players_field": (
                "Cricsheet info.players lists players officially involved in a match, including the starting "
                "eleven and replacements; it is not treated as a validated pure playing XI."
            ),
            "timing": (
                "Cricsheet supplies date-only match metadata and no XI announcement or player-list publication time."
            ),
            "delivery_clock": "No per-delivery wall-clock time is present or inferred.",
        },
        "validation": linkage.summary,
        "rows": _jsonable(list(linkage.rows)),
        "player_feature_coverage": _jsonable(enrichment.missingness) if enrichment else None,
        "player_feature_match_diagnostics": _jsonable(list(enrichment.match_diagnostics)) if enrichment else None,
    }


def linkage_markdown(payload: dict[str, Any]) -> str:
    validation = payload["validation"]
    coverage = payload.get("player_feature_coverage") or {}
    lines = [
        "# Cricsheet player-list linkage and coverage",
        "",
        f"Generated: {payload['generated_at']}",
        "",
        "## Source interpretation",
        "",
        f"- Players field: {payload['source_interpretation']['players_field']}",
        f"- Timing: {payload['source_interpretation']['timing']}",
        f"- Delivery clock: {payload['source_interpretation']['delivery_clock']}",
        "",
        "## Immutable artifact",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Source URL | `{payload['artifact']['source_url']}` |",
        f"| SHA-256 | `{payload['artifact']['sha256']}` |",
        f"| Bytes | {payload['artifact']['bytes']} |",
        "",
        "## Frozen 2024 structural join validation",
        "",
        "| Quantity | Count/value |",
        "|---|---:|",
        f"| Frozen matches | {validation['frozen_matches']} |",
        f"| Cricsheet 2024 matches | {validation['cricsheet_season_matches']} |",
        f"| Validated joins | {validation['validated_joins']} |",
        f"| Mismatched joins | {validation['mismatched_joins']} |",
        f"| Missing Cricsheet joins | {validation['missing_cricsheet_joins']} |",
        f"| Structural denominator | {validation['expected_structural_denominator']} |",
        (
            "| Frozen gaps absent from both sources | "
            f"{validation['structural_matches_absent_from_both_frozen_and_cricsheet']} |"
        ),
        f"| Frozen gaps present in Cricsheet | {validation['missing_frozen_but_present_in_cricsheet']} |",
        "",
        (
            "Validation rule: exact structural league number or playoff stage, exact date, and exact "
            "canonical two-team set must all agree. Failures remain unjoined."
        ),
        "",
        "## Player-feature coverage",
        "",
        "| Quantity | Count/value |",
        "|---|---:|",
        f"| Matches with causal lagged features | {coverage.get('lagged_feature_matches', 'NA')} |",
        f"| Matches with first-ball scenario features | {coverage.get('firstball_scenario_feature_matches', 'NA')} |",
        f"| Target joins validated | {coverage.get('validated_target_join_matches', 'NA')} |",
        (
            "| Official players-list size range | "
            f"{coverage.get('firstball_players_list_size_min', 'NA')}–"
            f"{coverage.get('firstball_players_list_size_max', 'NA')} |"
        ),
        (
            "| Eligible history matches per target | "
            f"{coverage.get('eligible_history_matches_min', 'NA')}–"
            f"{coverage.get('eligible_history_matches_max', 'NA')} |"
        ),
        f"| Post-2024 seasons present but excluded | {coverage.get('post_target_season_matches_excluded', 'NA')} |",
        "",
        (
            "Larger than eleven player-list sizes are expected because Cricsheet includes replacements; "
            "they are not interpreted as invalid and are not reclassified as pure XIs."
        ),
        "",
    ]
    mismatch_rows = [row for row in payload["rows"] if row["status"] != "validated"]
    lines.extend(["## Non-validated join rows", ""])
    if not mismatch_rows:
        lines.append("None. All frozen corpus rows that were present passed strict validation.")
    else:
        lines.extend(["| Match | Expected key | Status | Reasons |", "|---:|---|---|---|"])
        for row in mismatch_rows:
            lines.append(
                f"| {row['match_id']} | `{row['expected_key']}` | {row['status']} | "
                f"{'; '.join(row['mismatch_reasons'])} |"
            )
    lines.extend(
        [
            "",
            "## Limitations",
            "",
            (
                "- This report validates structural joins only; it does not validate XI announcement or "
                "replacement publication times."
            ),
            (
                "- The first-ball scenario is not proof that the complete official players list was public "
                "at the first ball."
            ),
            (
                "- Cricsheet's date-only metadata is conservative for cross-date history but cannot resolve "
                "same-day visibility without the frozen terminal-ball proxy."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def write_linkage_reports(
    linkage: FrozenCricsheetLinkage,
    dataset: CricsheetPlayerDataset,
    output_dir: str | Path,
    *,
    stem: str,
    enrichment: PlayerStrengthEnrichment | None = None,
) -> dict[str, str]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    payload = linkage_payload(linkage, dataset, enrichment)
    json_path = output / f"{stem}.json"
    markdown_path = output / f"{stem}.md"
    stored_json_path = write_artifact_text(
        json_path,
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
    )
    markdown_path.write_text(linkage_markdown(payload), encoding="utf-8")
    return {"json": str(stored_json_path), "markdown": str(markdown_path)}
