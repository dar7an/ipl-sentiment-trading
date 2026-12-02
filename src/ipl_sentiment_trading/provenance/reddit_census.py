"""Arctic Shift/Reddit IPL match-thread coverage census prototype.

This module discovers candidate r/Cricket match threads in narrow time windows
and emits machine-readable coverage, missingness, and provenance records. It is
intentionally not a sentiment ingester: no comment bodies, comment authors,
votes, or derived sentiment are collected here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.parse
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, time
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx
from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.provenance.cricsheet import (
    CANONICAL_PLAYOFF_KEYS,
    EXPECTED_LEAGUE_MATCHES,
)
from ipl_sentiment_trading.provenance.schemas import (
    ArtifactRef,
    MatchCoverageDenominator,
    MissingnessReason,
    MissingnessRecord,
    ObservationFacet,
    ProvenanceModel,
    VerificationStatus,
    sha256_text,
)

ARCTIC_SHIFT_BASE_URL = "https://arctic-shift.photon-reddit.com"
ARCTIC_SHIFT_SOURCE_ID = "arctic_shift.reddit_api"
STRUCTURAL_DENOMINATOR_SOURCE_ID = "cricsheet.ipl_json.independent_structural_validation"
USER_AGENT = "ipl-sentiment-trading-provenance-pilot/0.1 (research; no bulk crawl)"
POST_FIELDS = (
    "id",
    "title",
    "created_utc",
    "subreddit",
    "author",
    "num_comments",
    "score",
    "url",
    "retrieved_on",
)
SELECTION_THRESHOLD = 70


class ThreadDiscoveryState(StrEnum):
    CANONICAL_THREAD_OBSERVED = "canonical-thread-observed"
    UNVALIDATED_MATCH_THREAD_CANDIDATES = "unvalidated-match-thread-candidates"
    NO_MATCH_THREAD_OBSERVED = "no-match-thread-observed"
    SCAN_FAILED = "scan-failed"
    NOT_SCANNED = "not-scanned"


class ThreadSelectionValidation(StrEnum):
    STRUCTURE_AND_TEAM_VALIDATED = "structure-and-team-validated"
    STRUCTURE_VALIDATED_TEAM_SPINE_MISSING = "structure-validated-team-spine-missing"
    TEAM_VALIDATION_INCOMPLETE = "team-validation-incomplete"
    NO_SELECTION = "no-selection"
    NOT_APPLICABLE = "not-applicable"


class ArcticShiftCensusError(RuntimeError):
    """Base error for census construction failures."""


class RequestBudgetExhausted(ArcticShiftCensusError):
    """Raised before a request that would exceed the explicit request budget."""


@dataclass
class RequestBudget:
    """Mutable request counter; the budget is a hard stop, never a retry loop."""

    maximum: int
    attempted: int = 0

    def consume(self) -> None:
        if self.attempted >= self.maximum:
            raise RequestBudgetExhausted(
                f"request budget exhausted: {self.attempted}/{self.maximum} requests already attempted"
            )
        self.attempted += 1


class PilotThreadTarget(ProvenanceModel):
    """A benchmark-backed opening/final target used to validate discovery logic.

    `benchmark_*` fields are evaluation labels copied from the source audit.
    They are not inputs to candidate scoring and must not be treated as proof
    that the same thread can be independently discovered for every match.
    """

    schema_version: int = 1
    season: int
    match_key: str
    target_label: str
    match_number: int | None = None
    stage: str | None = None
    teams: tuple[str, ...] = ()
    scan_after: AwareDatetime
    scan_before: AwareDatetime
    benchmark_thread_id: str
    benchmark_author: str
    benchmark_created_utc: AwareDatetime
    evidence_refs: tuple[str, ...] = ("docs/research/source_audits/2026-12-02-reddit-sentiment-provenance-audit.md",)

    @model_validator(mode="after")
    def validate_window_and_identity(self) -> PilotThreadTarget:
        if self.scan_before <= self.scan_after:
            raise ValueError("scan_before must be after scan_after")
        if self.match_number is None and self.stage is None:
            raise ValueError("a target requires a match_number or stage")
        return self


class ArcticShiftProbe(ProvenanceModel):
    """Provenance for one HTTP probe, including exact endpoint and body hash."""

    schema_version: int = 1
    probe_id: str
    purpose: str
    season: int | None = None
    match_key: str | None = None
    method: str = "GET"
    exact_url: str
    query_params: dict[str, str]
    requested_at: AwareDatetime
    status_code: int | None = None
    ok: bool = False
    transport_error: str = ""
    api_error: str = ""
    json_error: str = ""
    response_media_type: str = ""
    response_sha256: str = ""
    response_byte_size: int | None = None
    rate_limit_reset: str = ""
    rate_limit_reset_at: str = ""
    artifact: ArtifactRef | None = None
    malformed_payload_count: int = Field(default=0, ge=0)
    returned_payload_count: int = Field(default=0, ge=0)


class ThreadCandidate(ProvenanceModel):
    """Derived metadata for one post returned by a thread-discovery scan."""

    schema_version: int = 1
    candidate_id: str
    probe_id: str
    artifact_id: str | None
    season: int
    match_key: str
    thread_id: str
    title: str
    author: str
    subreddit: str
    created_utc: AwareDatetime | None
    retrieval_time: AwareDatetime | None
    retrieval_time_field: str
    archive_retrieval_lag_seconds: int | None
    num_comments: int | None
    score_as_of_archive_retrieval: int | None
    url: str
    payload_sha256: str
    payload_fields: tuple[str, ...]
    title_is_match_thread: bool
    parsed_match_number: int | None
    parsed_stage: str | None
    parsed_teams: tuple[str, ...]
    target_team_match_count: int | None
    match_score: int
    score_components: dict[str, int]
    contradictions: tuple[str, ...]
    rejection_reasons: tuple[str, ...]
    selected: bool = False
    selection_rank: int | None = None
    benchmark_thread_id: str
    benchmark_match: bool | None


class ThreadCoverageRecord(ProvenanceModel):
    """One machine-readable coverage row for a structural denominator match."""

    schema_version: int = 1
    season: int
    match_key: str
    target_label: str | None = None
    state: ThreadDiscoveryState
    scan_window_start: AwareDatetime | None = None
    scan_window_end: AwareDatetime | None = None
    probe_ids: tuple[str, ...] = ()
    canonical_thread_id: str | None = None
    canonical_candidate_id: str | None = None
    selection_validation: ThreadSelectionValidation = ThreadSelectionValidation.NOT_APPLICABLE
    alternate_thread_ids: tuple[str, ...] = ()
    observed_match_thread_ids: tuple[str, ...] = ()
    unvalidated_thread_ids: tuple[str, ...] = ()
    returned_post_count: int = Field(default=0, ge=0)
    malformed_post_count: int = Field(default=0, ge=0)
    benchmark_thread_id: str | None = None
    benchmark_observed: bool | None = None
    benchmark_rediscovered: bool | None = None
    rationale: str
    missingness_ids: tuple[str, ...] = ()


class RedditThreadCensusResult(ProvenanceModel):
    """Complete census output; all rows are explicit and machine-readable."""

    schema_version: int = 1
    generated_at: AwareDatetime
    seasons: tuple[int, ...]
    request_budget_maximum: int
    requests_attempted: int
    api_reachable: bool | None
    denominators: tuple[MatchCoverageDenominator, ...]
    targets: tuple[PilotThreadTarget, ...]
    probes: tuple[ArcticShiftProbe, ...]
    candidates: tuple[ThreadCandidate, ...]
    coverage: tuple[ThreadCoverageRecord, ...]
    missingness: tuple[MissingnessRecord, ...]
    limitations: tuple[str, ...]


def _utc_datetime(date_iso: str, hhmm: str) -> datetime:
    hour, minute = (int(part) for part in hhmm.split(":"))
    return datetime.combine(datetime.fromisoformat(date_iso).date(), time(hour, minute), tzinfo=UTC)


def _target(
    *,
    season: int,
    label: str,
    date_iso: str,
    window_start: str,
    window_end: str,
    thread_id: str,
    author: str,
    created_utc: str,
) -> PilotThreadTarget:
    match_number = 1 if label == "opening" else None
    stage = "final" if label == "final" else None
    match_key = f"ipl-{season}-league-01" if label == "opening" else f"ipl-{season}-playoff-final"
    return PilotThreadTarget(
        season=season,
        match_key=match_key,
        target_label=label,
        match_number=match_number,
        stage=stage,
        scan_after=_utc_datetime(date_iso, window_start),
        scan_before=_utc_datetime(date_iso, window_end),
        benchmark_thread_id=thread_id,
        benchmark_author=author,
        benchmark_created_utc=datetime.fromisoformat(created_utc.replace("Z", "+00:00")),
    )


# Benchmark targets transcribed from the Reddit provenance audit table. The
# windows are deliberate scan parameters, not independently verified scheduled
# start times. They are intentionally narrow and season-specific.
AUDIT_OPENING_FINAL_TARGETS: tuple[PilotThreadTarget, ...] = (
    _target(
        season=2016,
        label="opening",
        date_iso="2016-04-09",
        window_start="12:00",
        window_end="14:45",
        thread_id="4e1916",
        author="rCricketBot",
        created_utc="2016-04-09T13:30:31Z",
    ),
    _target(
        season=2016,
        label="final",
        date_iso="2016-05-29",
        window_start="12:00",
        window_end="14:45",
        thread_id="4lkfmh",
        author="rCricketBot",
        created_utc="2016-05-29T13:30:43Z",
    ),
    _target(
        season=2017,
        label="opening",
        date_iso="2017-04-05",
        window_start="12:00",
        window_end="14:45",
        thread_id="63liq6",
        author="ViratKolhi",
        created_utc="2017-04-05T13:30:28Z",
    ),
    _target(
        season=2017,
        label="final",
        date_iso="2017-05-21",
        window_start="12:00",
        window_end="14:45",
        thread_id="6cgj2c",
        author="CricinfoBot",
        created_utc="2017-05-21T13:30:04Z",
    ),
    _target(
        season=2018,
        label="opening",
        date_iso="2018-04-07",
        window_start="11:30",
        window_end="14:45",
        thread_id="8ai1pm",
        author="CricinfoBot",
        created_utc="2018-04-07T13:32:00Z",
    ),
    _target(
        season=2018,
        label="final",
        date_iso="2018-05-27",
        window_start="11:30",
        window_end="14:45",
        thread_id="8mhggt",
        author="CricinfoBot",
        created_utc="2018-05-27T12:31:32Z",
    ),
    _target(
        season=2019,
        label="opening",
        date_iso="2019-03-23",
        window_start="12:00",
        window_end="14:45",
        thread_id="b4je4k",
        author="CricketMatchBot",
        created_utc="2019-03-23T13:52:50Z",
    ),
    _target(
        season=2019,
        label="final",
        date_iso="2019-05-12",
        window_start="12:00",
        window_end="14:45",
        thread_id="bnp3x5",
        author="CricketMatchBot",
        created_utc="2019-05-12T13:45:56Z",
    ),
    _target(
        season=2020,
        label="opening",
        date_iso="2020-09-19",
        window_start="11:00",
        window_end="14:10",
        thread_id="ivrdtv",
        author="CricketMatchBot",
        created_utc="2020-09-19T12:08:05Z",
    ),
    _target(
        season=2020,
        label="final",
        date_iso="2020-11-10",
        window_start="11:00",
        window_end="14:10",
        thread_id="jrjwwl",
        author="CricketMatchBot",
        created_utc="2020-11-10T12:13:02Z",
    ),
    _target(
        season=2021,
        label="opening",
        date_iso="2021-04-09",
        window_start="11:30",
        window_end="14:10",
        thread_id="mng5mo",
        author="CricketMatchBot",
        created_utc="2021-04-09T12:30:35Z",
    ),
    _target(
        season=2021,
        label="final",
        date_iso="2021-10-15",
        window_start="11:30",
        window_end="14:10",
        thread_id="q8on8c",
        author="CricketMatchBot",
        created_utc="2021-10-15T13:38:53Z",
    ),
    _target(
        season=2022,
        label="opening",
        date_iso="2022-03-26",
        window_start="11:30",
        window_end="14:10",
        thread_id="tonm2n",
        author="CricketMatchBot",
        created_utc="2022-03-26T12:36:39Z",
    ),
    _target(
        season=2022,
        label="final",
        date_iso="2022-05-29",
        window_start="11:30",
        window_end="14:10",
        thread_id="v0bbgg",
        author="CricketMatchBot",
        created_utc="2022-05-29T13:34:48Z",
    ),
    _target(
        season=2023,
        label="opening",
        date_iso="2023-03-31",
        window_start="11:30",
        window_end="14:10",
        thread_id="127lb8q",
        author="CricketMatchBot",
        created_utc="2023-03-31T13:21:17Z",
    ),
    _target(
        season=2023,
        label="final",
        date_iso="2023-05-28",
        window_start="11:30",
        window_end="14:10",
        thread_id="13tzpyq",
        author="CricketMatchBot",
        created_utc="2023-05-28T12:51:03Z",
    ),
    _target(
        season=2024,
        label="opening",
        date_iso="2024-03-22",
        window_start="11:30",
        window_end="14:10",
        thread_id="1bkyp43",
        author="CricketMatchBot",
        created_utc="2024-03-22T13:02:06Z",
    ),
    _target(
        season=2024,
        label="final",
        date_iso="2024-05-26",
        window_start="11:30",
        window_end="14:10",
        thread_id="1d10tre",
        author="CricketMatchBot",
        created_utc="2024-05-26T12:59:21Z",
    ),
    _target(
        season=2025,
        label="opening",
        date_iso="2025-03-22",
        window_start="11:30",
        window_end="14:10",
        thread_id="1jh7dqs",
        author="cricket-match",
        created_utc="2025-03-22T12:30:55Z",
    ),
    _target(
        season=2025,
        label="final",
        date_iso="2025-06-03",
        window_start="11:30",
        window_end="14:10",
        thread_id="1l2anes",
        author="cricket-match",
        created_utc="2025-06-03T12:30:54Z",
    ),
    _target(
        season=2026,
        label="opening",
        date_iso="2026-03-28",
        window_start="11:30",
        window_end="14:10",
        thread_id="1s5z2g9",
        author="cricket-match",
        created_utc="2026-03-28T12:30:29Z",
    ),
    _target(
        season=2026,
        label="final",
        date_iso="2026-05-31",
        window_start="11:30",
        window_end="14:10",
        thread_id="1tsu256",
        author="cricket-match",
        created_utc="2026-05-31T12:30:30Z",
    ),
)


def structural_denominator_for_season(season: int) -> MatchCoverageDenominator:
    """Use the corroborated Cricsheet structural key shape for coverage rows."""
    expected_league_count = EXPECTED_LEAGUE_MATCHES.get(season)
    if expected_league_count is None:
        raise ValueError(f"no structural denominator rule registered for IPL season {season}")
    keys = tuple(f"ipl-{season}-league-{number:02d}" for number in range(1, expected_league_count + 1))
    keys += tuple(f"ipl-{season}-playoff-{key}" for key in CANONICAL_PLAYOFF_KEYS)
    return MatchCoverageDenominator(
        season=season,
        expected_match_count=len(keys),
        match_keys=keys,
        denominator_source_id=STRUCTURAL_DENOMINATOR_SOURCE_ID,
        verification_status=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
        notes=(
            "Season cardinality and playoff shape are corroborated by the independent structural "
            "denominator validation in this repository; keys remain prototype Cricsheet-style "
            "structural join keys, not official persistent IPL identifiers. Dates, teams, and "
            "scheduled start instants are not supplied by this denominator alone."
        ),
    )


def targets_for_seasons(
    seasons: Iterable[int],
    *,
    labels: tuple[str, ...] = ("opening", "final"),
) -> tuple[PilotThreadTarget, ...]:
    wanted_seasons = set(seasons)
    wanted_labels = set(labels)
    return tuple(
        target
        for target in AUDIT_OPENING_FINAL_TARGETS
        if target.season in wanted_seasons and target.target_label in wanted_labels
    )


class ArcticShiftClient:
    """Small injectable HTTP client with exact-URL provenance and a hard budget."""

    def __init__(
        self,
        *,
        client: httpx.Client,
        budget: RequestBudget,
        base_url: str = ARCTIC_SHIFT_BASE_URL,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = client
        self._budget = budget
        self._base_url = base_url.rstrip("/")
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def requests_attempted(self) -> int:
        return self._budget.attempted

    def probe_posts_search(
        self,
        *,
        after: datetime,
        before: datetime,
        purpose: str,
        season: int | None = None,
        match_key: str | None = None,
        subreddit: str = "Cricket",
        limit: int = 100,
    ) -> tuple[ArcticShiftProbe, tuple[dict[str, Any], ...]]:
        if not 1 <= limit <= 100:
            raise ValueError("targeted post scans must use limit between 1 and 100")
        params = {
            "subreddit": subreddit,
            "after": after.strftime("%Y-%m-%d %H:%M:%S"),
            "before": before.strftime("%Y-%m-%d %H:%M:%S"),
            "limit": str(limit),
            "sort": "asc",
            "fields": ",".join(POST_FIELDS),
        }
        exact_url = f"{self._base_url}/api/posts/search?{urllib.parse.urlencode(params)}"
        self._budget.consume()
        requested_at = self._clock()
        try:
            response = self._client.get(exact_url)
        except httpx.HTTPError as exc:
            probe = ArcticShiftProbe(
                probe_id=sha256_text(("arctic-probe", exact_url, requested_at.isoformat(), "transport-error")),
                purpose=purpose,
                season=season,
                match_key=match_key,
                exact_url=exact_url,
                query_params=params,
                requested_at=requested_at,
                transport_error=f"{type(exc).__name__}: {exc}",
            )
            return probe, ()

        body = response.content
        body_sha256 = hashlib.sha256(body).hexdigest()
        byte_size = len(body)
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip()
        artifact = ArtifactRef(
            artifact_id=f"arctic-response-{body_sha256[:16]}",
            source_id=ARCTIC_SHIFT_SOURCE_ID,
            uri=exact_url,
            sha256=body_sha256,
            byte_size=byte_size,
            media_type=media_type or "application/octet-stream",
            retrieved_at=requested_at,
            retrieval_notes=(
                f"HTTP {response.status_code}; response body hash is preserved, but the ephemeral "
                "response body is not persisted by the census writer"
            ),
        )
        payload: Any = None
        json_error = ""
        try:
            payload = response.json()
        except json.JSONDecodeError as exc:
            json_error = str(exc)
        api_error = ""
        returned_count = 0
        malformed_count = 0
        data_is_list = False
        payload_objects: tuple[dict[str, Any], ...] = ()
        if isinstance(payload, dict):
            error_value = payload.get("error")
            api_error = "" if error_value is None else str(error_value)
            data = payload.get("data")
            data_is_list = isinstance(data, list)
            if data_is_list:
                returned_count = len(data)
                malformed_count = sum(not isinstance(item, dict) for item in data)
                payload_objects = tuple(item for item in data if isinstance(item, dict))
        ok = response.status_code == 200 and data_is_list and not api_error and not json_error
        probe = ArcticShiftProbe(
            probe_id=sha256_text(("arctic-probe", exact_url, requested_at.isoformat(), body_sha256)),
            purpose=purpose,
            season=season,
            match_key=match_key,
            exact_url=exact_url,
            query_params=params,
            requested_at=requested_at,
            status_code=response.status_code,
            ok=ok,
            api_error=api_error,
            json_error=json_error,
            response_media_type=media_type,
            response_sha256=body_sha256,
            response_byte_size=byte_size,
            rate_limit_reset=response.headers.get("X-RateLimit-Reset", ""),
            rate_limit_reset_at=response.headers.get("X-RateLimit-Reset-At", ""),
            artifact=artifact,
            malformed_payload_count=malformed_count,
            returned_payload_count=returned_count,
        )
        return probe, payload_objects


def response_payload_objects(payload: Any) -> tuple[dict[str, Any], ...]:
    """Return object rows from an Arctic response without inventing missing rows."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return ()
    return tuple(item for item in payload["data"] if isinstance(item, dict))


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value.lower())).strip()


TEAM_ALIASES: dict[str, tuple[str, ...]] = {
    "Chennai Super Kings": ("chennai super kings", "csk"),
    "Royal Challengers Bengaluru": (
        "royal challengers bengaluru",
        "royal challengers bangalore",
        "rcb",
    ),
    "Mumbai Indians": ("mumbai indians", "mi"),
    "Kolkata Knight Riders": ("kolkata knight riders", "kkr"),
    "Sunrisers Hyderabad": ("sunrisers hyderabad", "srh"),
    "Delhi Capitals": ("delhi capitals", "delhi daredevils", "dc", "dd"),
    "Punjab Kings": ("punjab kings", "kings xi punjab", "kxip", "pbks"),
    "Rajasthan Royals": ("rajasthan royals", "rr"),
    "Rising Pune Supergiant": (
        "rising pune supergiant",
        "rising pune supergiants",
        "rps",
    ),
    "Gujarat Lions": ("gujarat lions", "gl"),
    "Gujarat Titans": ("gujarat titans", "gt"),
    "Lucknow Super Giants": ("lucknow super giants", "lsg"),
    "Deccan Chargers": ("deccan chargers",),
    "Pune Warriors India": ("pune warriors india", "pune warriors", "pwi"),
    "Kochi Tuskers Kerala": ("kochi tuskers kerala", "ktk"),
}

_ALIAS_TO_CANONICAL = {alias: canonical for canonical, aliases in TEAM_ALIASES.items() for alias in aliases}


def canonical_team_name(value: str) -> str:
    normalized = normalize_text(value)
    return _ALIAS_TO_CANONICAL.get(normalized, value.strip())


def parse_match_thread_title(title: str) -> tuple[bool, int | None, str | None, tuple[str, ...]]:
    """Parse structural facts from a thread title; absence remains explicit."""
    normalized = normalize_text(title)
    is_match_thread = normalized.startswith("match thread ")
    match_number: int | None = None
    ordinal = re.search(r"\b(\d+)(?:st|nd|rd|th) match\b", normalized)
    if ordinal:
        match_number = int(ordinal.group(1))
    else:
        numbered = re.search(r"\bmatch\s+(\d+)\b", normalized)
        if numbered:
            match_number = int(numbered.group(1))

    stage: str | None = None
    if re.search(r"\belimination final\b|\beliminator\b", normalized):
        stage = "eliminator"
    elif re.search(r"\bqualifier 1\b|\bqualifier one\b", normalized):
        stage = "qualifier-1"
    elif re.search(r"\bqualifier 2\b|\bqualifier two\b", normalized):
        stage = "qualifier-2"
    elif re.search(r"\bfinal\b", normalized):
        stage = "final"

    teams: list[str] = []
    if " vs " in normalized or re.search(r"\bv\s", normalized):
        alias_matches: list[tuple[int, int, str]] = []
        for alias, canonical in _ALIAS_TO_CANONICAL.items():
            pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
            for match in re.finditer(pattern, normalized):
                alias_matches.append((match.start(), -len(alias), canonical))
        for _, _, canonical in sorted(alias_matches):
            if canonical not in teams:
                teams.append(canonical)
    return is_match_thread, match_number, stage, tuple(teams)


def _timestamp_from_epoch(value: Any) -> datetime | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, tz=UTC)
    if isinstance(value, str):
        try:
            return datetime.fromtimestamp(float(value), tz=UTC)
        except ValueError:
            return None
    return None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def analyze_thread_candidate(
    *,
    payload: dict[str, Any],
    target: PilotThreadTarget,
    probe: ArcticShiftProbe,
) -> ThreadCandidate:
    """Score one returned post without mutating or completing missing fields."""
    thread_id = str(payload.get("id") or "")
    title = str(payload.get("title") or "")
    author = str(payload.get("author") or "")
    subreddit = str(payload.get("subreddit") or "")
    url = str(payload.get("url") or "")
    created = _timestamp_from_epoch(payload.get("created_utc"))
    retrieval_field = ""
    retrieval_time: datetime | None = None
    for field in ("retrieved_on", "retrieved_utc"):
        retrieval_time = _timestamp_from_epoch(payload.get(field))
        if retrieval_time is not None:
            retrieval_field = field
            break
    lag_seconds: int | None = None
    if created is not None and retrieval_time is not None:
        lag_seconds = int((retrieval_time - created).total_seconds())

    is_match_thread, parsed_number, parsed_stage, parsed_teams = parse_match_thread_title(title)
    target_teams = tuple(canonical_team_name(team) for team in target.teams)
    team_match_count: int | None = None
    if target_teams:
        team_match_count = sum(team in parsed_teams for team in target_teams)

    score_components: dict[str, int] = {}
    contradictions: list[str] = []
    rejection_reasons: list[str] = []
    if is_match_thread:
        score_components["match-thread-title"] = 20
    else:
        rejection_reasons.append("title-not-match-thread")
    if created is not None and target.scan_after <= created <= target.scan_before:
        score_components["created-inside-scan-window"] = 10
    elif created is None:
        contradictions.append("missing-created-utc")
    else:
        contradictions.append("created-outside-scan-window")

    if target.match_number is not None:
        if parsed_number == target.match_number:
            score_components["exact-match-number"] = 50
        elif parsed_number is not None:
            contradictions.append("different-match-number")
        else:
            rejection_reasons.append("match-number-not-parsed")
    if target.stage is not None:
        if parsed_stage == target.stage:
            score_components["exact-stage"] = 50
        elif parsed_stage is not None:
            contradictions.append("different-stage")
        else:
            rejection_reasons.append("stage-not-parsed")

    if target_teams:
        if team_match_count == len(target_teams):
            score_components["complete-team-pair"] = 20
        elif team_match_count == 1:
            score_components["one-team-only"] = 5
            rejection_reasons.append("incomplete-team-pair")
        elif parsed_teams:
            contradictions.append("team-pair-mismatch")
        else:
            rejection_reasons.append("teams-not-parsed")

    if subreddit.lower() == "cricket":
        score_components["main-cricket-subreddit"] = 5
    else:
        contradictions.append("wrong-subreddit")
    if "/r/cricket/comments/" in url.lower():
        score_components["reddit-thread-url"] = 5

    if not thread_id:
        contradictions.append("missing-thread-id")
    if not title:
        contradictions.append("missing-title")

    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    candidate_id = sha256_text(("thread-candidate", target.match_key, thread_id or payload_hash[:12], probe.probe_id))
    benchmark_match = None
    if thread_id:
        benchmark_match = thread_id == target.benchmark_thread_id
    return ThreadCandidate(
        candidate_id=candidate_id,
        probe_id=probe.probe_id,
        artifact_id=probe.artifact.artifact_id if probe.artifact else None,
        season=target.season,
        match_key=target.match_key,
        thread_id=thread_id,
        title=title,
        author=author,
        subreddit=subreddit,
        created_utc=created,
        retrieval_time=retrieval_time,
        retrieval_time_field=retrieval_field,
        archive_retrieval_lag_seconds=lag_seconds,
        num_comments=_int_or_none(payload.get("num_comments")),
        score_as_of_archive_retrieval=_int_or_none(payload.get("score")),
        url=url,
        payload_sha256=payload_hash,
        payload_fields=tuple(sorted(payload)),
        title_is_match_thread=is_match_thread,
        parsed_match_number=parsed_number,
        parsed_stage=parsed_stage,
        parsed_teams=parsed_teams,
        target_team_match_count=team_match_count,
        match_score=sum(score_components.values()),
        score_components=score_components,
        contradictions=tuple(sorted(set(contradictions))),
        rejection_reasons=tuple(sorted(set(rejection_reasons))),
        benchmark_thread_id=target.benchmark_thread_id,
        benchmark_match=benchmark_match,
    )


def select_canonical_candidates(
    candidates: tuple[ThreadCandidate, ...] | list[ThreadCandidate],
    *,
    suppress_selection: bool = False,
) -> tuple[ThreadCandidate, ...]:
    """Apply deterministic selection unless unresolved schema heterogeneity suppresses it."""

    def sort_key(candidate: ThreadCandidate) -> tuple[int, int, float, str]:
        num_comments = candidate.num_comments if candidate.num_comments is not None else -1
        created_ts = candidate.created_utc.timestamp() if candidate.created_utc is not None else float("inf")
        return (-candidate.match_score, -num_comments, created_ts, candidate.thread_id)

    eligible = sorted(
        (
            candidate
            for candidate in candidates
            if candidate.title_is_match_thread
            and not candidate.contradictions
            and candidate.match_score >= SELECTION_THRESHOLD
        ),
        key=sort_key,
    )
    if suppress_selection:
        eligible = []
    selected_id = eligible[0].candidate_id if eligible else None
    ranks = {candidate.candidate_id: index + 1 for index, candidate in enumerate(eligible)}
    return tuple(
        candidate.model_copy(
            update={
                "selected": candidate.candidate_id == selected_id,
                "selection_rank": ranks.get(candidate.candidate_id),
            }
        )
        for candidate in candidates
    )


def _missingness(
    *,
    season: int,
    match_key: str,
    reason: MissingnessReason,
    detail: str,
    generated_at: datetime,
    confidence: VerificationStatus = VerificationStatus.VERIFIED_SOURCE_INSPECTION,
) -> MissingnessRecord:
    return MissingnessRecord(
        missingness_id=sha256_text(("reddit-thread-census-missingness", str(season), match_key, reason.value)),
        season=season,
        match_key=match_key,
        facet=ObservationFacet.SENTIMENT_TEXT,
        reason=reason,
        confidence=confidence,
        detail=detail,
        source_id=ARCTIC_SHIFT_SOURCE_ID,
        observed_at=generated_at,
    )


def _scan_target_with_payload(
    *,
    target: PilotThreadTarget,
    probe: ArcticShiftProbe,
    payload_objects: tuple[dict[str, Any], ...],
    generated_at: datetime,
) -> tuple[ThreadCoverageRecord, tuple[ThreadCandidate, ...], MissingnessRecord]:
    analyzed = tuple(
        candidate
        for candidate in (
            analyze_thread_candidate(payload=payload, target=target, probe=probe) for payload in payload_objects
        )
        if candidate.title_is_match_thread
    )
    legacy_schema_candidates = tuple(
        candidate
        for candidate in analyzed
        if not candidate.contradictions
        and candidate.match_score < SELECTION_THRESHOLD
        and any(team in TEAM_ALIASES for team in candidate.parsed_teams)
    )
    suppress_selection = bool(legacy_schema_candidates and not target.teams)
    candidates = select_canonical_candidates(analyzed, suppress_selection=suppress_selection)
    selected = next((candidate for candidate in candidates if candidate.selected), None)
    observed_match_thread_ids = tuple(
        candidate.thread_id for candidate in candidates if candidate.title_is_match_thread and candidate.thread_id
    )
    alternates = tuple(
        candidate.thread_id
        for candidate in candidates
        if candidate.selection_rank is not None and not candidate.selected and candidate.thread_id
    )
    unvalidated = tuple(
        candidate.thread_id
        for candidate in candidates
        if not candidate.selected
        and not candidate.contradictions
        and candidate.thread_id
        and any(team in TEAM_ALIASES for team in candidate.parsed_teams)
    )
    benchmark_observed = any(candidate.thread_id == target.benchmark_thread_id for candidate in candidates)
    if selected is None:
        if unvalidated:
            detail = (
                "One or more r/Cricket Match Thread candidates with IPL-team title evidence were observed, "
                "but none passed structural match-number/stage validation and the pilot target lacks an "
                "independently verified team-pair/start-instant spine. These candidates are preserved without "
                "inventing a canonical thread identity."
            )
            reason = MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
            state = ThreadDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
            rationale = "plausible legacy/heterogeneous-title candidates require fixture-spine or manual validation"
        else:
            detail = (
                "No eligible r/Cricket Match Thread candidate was observed in this narrow Arctic Shift "
                "scan window. This records absence in the scanned archive response only; it does not prove "
                "that no public thread ever existed."
            )
            reason = MissingnessReason.SOURCE_NOT_FOUND
            state = ThreadDiscoveryState.NO_MATCH_THREAD_OBSERVED
            rationale = "probe succeeded but no plausible candidate passed structural title/time validation"
        missing = _missingness(
            season=target.season,
            match_key=target.match_key,
            reason=reason,
            detail=detail,
            generated_at=generated_at,
        )
        coverage = ThreadCoverageRecord(
            season=target.season,
            match_key=target.match_key,
            target_label=target.target_label,
            state=state,
            scan_window_start=target.scan_after,
            scan_window_end=target.scan_before,
            probe_ids=(probe.probe_id,),
            observed_match_thread_ids=observed_match_thread_ids,
            unvalidated_thread_ids=unvalidated,
            returned_post_count=probe.returned_payload_count,
            malformed_post_count=probe.malformed_payload_count,
            benchmark_thread_id=target.benchmark_thread_id,
            benchmark_observed=benchmark_observed,
            benchmark_rediscovered=False,
            rationale=rationale,
            missingness_ids=(missing.missingness_id,),
            selection_validation=ThreadSelectionValidation.NO_SELECTION,
        )
        return coverage, candidates, missing

    if not target.teams:
        selection_validation = ThreadSelectionValidation.STRUCTURE_VALIDATED_TEAM_SPINE_MISSING
    elif selected.target_team_match_count == len(target.teams):
        selection_validation = ThreadSelectionValidation.STRUCTURE_AND_TEAM_VALIDATED
    else:
        selection_validation = ThreadSelectionValidation.TEAM_VALIDATION_INCOMPLETE

    detail = (
        "A candidate canonical thread container was observed, but comment ingestion is outside this "
        "prototype's scope. No comment text, comment denominator, vote time series, or sentiment "
        "observation is implied by thread discovery."
    )
    missing = _missingness(
        season=target.season,
        match_key=target.match_key,
        reason=MissingnessReason.NOT_COLLECTED,
        detail=detail,
        generated_at=generated_at,
    )
    coverage = ThreadCoverageRecord(
        season=target.season,
        match_key=target.match_key,
        target_label=target.target_label,
        state=ThreadDiscoveryState.CANONICAL_THREAD_OBSERVED,
        scan_window_start=target.scan_after,
        scan_window_end=target.scan_before,
        probe_ids=(probe.probe_id,),
        canonical_thread_id=selected.thread_id,
        canonical_candidate_id=selected.candidate_id,
        selection_validation=selection_validation,
        alternate_thread_ids=alternates,
        observed_match_thread_ids=observed_match_thread_ids,
        unvalidated_thread_ids=unvalidated,
        returned_post_count=probe.returned_payload_count,
        malformed_post_count=probe.malformed_payload_count,
        benchmark_thread_id=target.benchmark_thread_id,
        benchmark_observed=benchmark_observed,
        benchmark_rediscovered=selected.thread_id == target.benchmark_thread_id,
        rationale=(
            "highest-scoring eligible Match Thread selected by structural title/time match, "
            "then deterministic evidence-volume and creation-time tie-breakers"
        ),
        missingness_ids=(missing.missingness_id,),
    )
    return coverage, candidates, missing


def run_thread_census(
    *,
    targets: tuple[PilotThreadTarget, ...] | list[PilotThreadTarget],
    seasons: tuple[int, ...] | list[int],
    client: ArcticShiftClient,
    generated_at: datetime,
) -> RedditThreadCensusResult:
    """Run a targeted census and expand unscanned denominator rows explicitly."""
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    target_tuple = tuple(targets)
    if not target_tuple:
        raise ValueError("at least one pilot target is required")
    season_tuple = tuple(sorted(set(seasons)))
    denominators = tuple(structural_denominator_for_season(season) for season in season_tuple)
    denominator_keys = {
        (denominator.season, match_key) for denominator in denominators for match_key in denominator.match_keys
    }
    for target in target_tuple:
        if (target.season, target.match_key) not in denominator_keys:
            raise ValueError(f"target outside structural denominator: {target.season} {target.match_key}")

    probes: list[ArcticShiftProbe] = []
    candidates: list[ThreadCandidate] = []
    target_coverage: dict[tuple[int, str], ThreadCoverageRecord] = {}
    missingness: list[MissingnessRecord] = []

    for target in target_tuple:
        probe, payload_objects = client.probe_posts_search(
            after=target.scan_after,
            before=target.scan_before,
            purpose=f"{target.target_label} thread discovery",
            season=target.season,
            match_key=target.match_key,
        )
        probes.append(probe)
        if not probe.ok:
            detail = (
                "Narrow thread-discovery probe did not return a usable Arctic Shift data list; "
                "this is a retrieval limitation, not evidence that no thread exists. "
                f"HTTP status={probe.status_code}; api_error={probe.api_error or 'none'}; "
                f"transport_error={probe.transport_error or 'none'}; json_error={probe.json_error or 'none'}."
            )
            missing = _missingness(
                season=target.season,
                match_key=target.match_key,
                reason=MissingnessReason.RETRIEVAL_UNVERIFIED,
                detail=detail,
                generated_at=generated_at,
                confidence=VerificationStatus.UNKNOWN,
            )
            missingness.append(missing)
            target_coverage[(target.season, target.match_key)] = ThreadCoverageRecord(
                season=target.season,
                match_key=target.match_key,
                target_label=target.target_label,
                state=ThreadDiscoveryState.SCAN_FAILED,
                scan_window_start=target.scan_after,
                scan_window_end=target.scan_before,
                probe_ids=(probe.probe_id,),
                benchmark_thread_id=target.benchmark_thread_id,
                benchmark_rediscovered=None,
                rationale="scan failed or returned an API error; no thread inference was made",
                missingness_ids=(missing.missingness_id,),
            )
            continue
        coverage, target_candidates, missing = _scan_target_with_payload(
            target=target,
            probe=probe,
            payload_objects=tuple(payload_objects),
            generated_at=generated_at,
        )
        candidates.extend(target_candidates)
        missingness.append(missing)
        target_coverage[(target.season, target.match_key)] = coverage

    all_coverage: list[ThreadCoverageRecord] = []
    all_missingness: list[MissingnessRecord] = []
    target_keys = set(target_coverage)
    for denominator in denominators:
        for match_key in denominator.match_keys:
            key = (denominator.season, match_key)
            if key in target_keys:
                coverage = target_coverage[key]
                all_coverage.append(coverage)
                all_missingness.extend(
                    record for record in missingness if record.missingness_id in coverage.missingness_ids
                )
                continue
            detail = (
                "No Arctic Shift scan was executed for this structural denominator entry in the pilot. "
                "Coverage was deliberately restricted to opening and final benchmark targets; this is "
                "unstarted source coverage, not evidence that a thread is absent."
            )
            missing = _missingness(
                season=denominator.season,
                match_key=match_key,
                reason=MissingnessReason.SOURCE_COVERAGE_NOT_STARTED,
                detail=detail,
                generated_at=generated_at,
            )
            all_missingness.append(missing)
            all_coverage.append(
                ThreadCoverageRecord(
                    season=denominator.season,
                    match_key=match_key,
                    state=ThreadDiscoveryState.NOT_SCANNED,
                    rationale="outside the deliberately small opening/final pilot target set",
                    missingness_ids=(missing.missingness_id,),
                )
            )

    successful_probe_count = sum(probe.ok for probe in probes)
    api_reachable: bool | None = None
    if probes:
        api_reachable = successful_probe_count > 0
    limitations = (
        "This pilot discovers thread containers only; it does not ingest comment bodies or construct sentiment.",
        (
            "No full fixture spine with independently verified teams/start instants is bundled; "
            "benchmark windows are scan parameters copied or derived from audit evidence."
        ),
        (
            "Thread num_comments and score are mutable archive-time diagnostics, never denominator "
            "or point-in-time vote measurements."
        ),
        (
            "Candidate discovery is limited to r/Cricket public posts visible to Arctic Shift in "
            "narrow windows; alternate communities and deleted/private content are outside coverage."
        ),
        (
            "Arctic Shift inherits pre-2023-03 data from Pushshift and has no completeness guarantee; "
            "late retrieval creates survivorship/edit blind spots."
        ),
        (
            "Reddit user-content licensing and deletion obligations are unresolved for long-term "
            "corpus retention; this output stores post metadata and response hashes, not raw response bodies."
        ),
    )
    return RedditThreadCensusResult(
        generated_at=generated_at,
        seasons=season_tuple,
        request_budget_maximum=client._budget.maximum,
        requests_attempted=client.requests_attempted,
        api_reachable=api_reachable,
        denominators=denominators,
        targets=target_tuple,
        probes=tuple(probes),
        candidates=tuple(candidates),
        coverage=tuple(all_coverage),
        missingness=tuple(all_missingness),
        limitations=limitations,
    )


def census_summary_payload(result: RedditThreadCensusResult) -> dict[str, Any]:
    state_counts = Counter(record.state.value for record in result.coverage)
    target_rows = [record for record in result.coverage if record.target_label is not None]
    retrieval_fields = Counter(candidate.retrieval_time_field or "missing" for candidate in result.candidates)
    benchmark_rows = [record for record in target_rows if record.benchmark_thread_id]
    return {
        "schema_version": 1,
        "generated_at": result.generated_at.isoformat(),
        "seasons": list(result.seasons),
        "requests_attempted": result.requests_attempted,
        "request_budget_maximum": result.request_budget_maximum,
        "api_reachable": result.api_reachable,
        "denominator_match_count": sum(denominator.expected_match_count for denominator in result.denominators),
        "target_count": len(result.targets),
        "probe_count": len(result.probes),
        "candidate_count": len(result.candidates),
        "coverage_rows": len(result.coverage),
        "missingness_rows": len(result.missingness),
        "coverage_state_counts": dict(sorted(state_counts.items())),
        "target_state_counts": dict(sorted(Counter(record.state.value for record in target_rows).items())),
        "benchmarks": {
            "rows": len(benchmark_rows),
            "rediscovered": sum(record.benchmark_rediscovered is True for record in benchmark_rows),
            "not_rediscovered": sum(record.benchmark_rediscovered is False for record in benchmark_rows),
            "unresolved": sum(record.benchmark_rediscovered is None for record in benchmark_rows),
        },
        "retrieval_time_field_counts": dict(sorted(retrieval_fields.items())),
        "probe_status_counts": dict(sorted(Counter(str(probe.status_code) for probe in result.probes).items())),
        "limitations": list(result.limitations),
    }


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> Path:
    text = "".join(
        json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n"
        for row in rows
    )
    return write_artifact_text(path, text)


def write_census_outputs(result: RedditThreadCensusResult, output_dir: Path) -> dict[str, Path]:
    """Write machine-readable census artifacts without raw response bodies."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "targets": output_dir / "reddit-thread-census-targets.json",
        "probes": output_dir / "reddit-thread-census-probes.jsonl",
        "candidates": output_dir / "reddit-thread-candidates.jsonl",
        "coverage": output_dir / "reddit-thread-coverage.jsonl",
        "missingness": output_dir / "reddit-thread-missingness.jsonl",
        "denominators": output_dir / "reddit-thread-denominators.json",
        "summary": output_dir / "reddit-thread-census-summary.json",
    }
    paths["targets"] = write_artifact_text(
        paths["targets"],
        json.dumps([target.model_dump(mode="json") for target in result.targets], indent=2) + "\n",
    )
    paths["probes"] = _write_jsonl(paths["probes"], [probe.model_dump(mode="json") for probe in result.probes])
    paths["candidates"] = _write_jsonl(
        paths["candidates"], [candidate.model_dump(mode="json") for candidate in result.candidates]
    )
    paths["coverage"] = _write_jsonl(paths["coverage"], [record.model_dump(mode="json") for record in result.coverage])
    paths["missingness"] = _write_jsonl(
        paths["missingness"], [record.model_dump(mode="json") for record in result.missingness]
    )
    paths["denominators"] = write_artifact_text(
        paths["denominators"],
        json.dumps([denominator.model_dump(mode="json") for denominator in result.denominators], indent=2) + "\n",
    )
    paths["summary"] = write_artifact_text(
        paths["summary"],
        json.dumps(census_summary_payload(result), indent=2, default=_json_default) + "\n",
    )
    return paths


def build_live_client(*, max_requests: int, timeout_seconds: float = 30.0) -> tuple[ArcticShiftClient, httpx.Client]:
    """Construct a live client; tests inject MockTransport instead."""
    if max_requests <= 0:
        raise ValueError("max_requests must be positive")
    budget = RequestBudget(maximum=max_requests)
    http_client = httpx.Client(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT},
    )
    client = ArcticShiftClient(client=http_client, budget=budget)
    return client, http_client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the small Arctic Shift IPL thread-census pilot")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seasons", default="2016,2021,2024")
    parser.add_argument("--labels", default="opening,final")
    parser.add_argument("--max-requests", type=int, default=60)
    args = parser.parse_args(argv)

    seasons = tuple(int(part.strip()) for part in args.seasons.split(",") if part.strip())
    labels = tuple(part.strip() for part in args.labels.split(",") if part.strip())
    targets = targets_for_seasons(seasons, labels=labels)
    client, http_client = build_live_client(max_requests=args.max_requests)
    try:
        result = run_thread_census(
            targets=targets,
            seasons=seasons,
            client=client,
            generated_at=datetime.now(UTC),
        )
    finally:
        http_client.close()
    paths = write_census_outputs(result, args.output_dir)
    print(
        json.dumps(
            {
                "requests_attempted": result.requests_attempted,
                "api_reachable": result.api_reachable,
                "summary": str(paths["summary"]),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
