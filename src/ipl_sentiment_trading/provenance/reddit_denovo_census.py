"""De novo IPL Reddit match-thread discovery prototype.

The discovery path deliberately starts from an independent fixture spine and
bounded subreddit/author listings. Benchmark thread IDs are not discovery
inputs; they are loaded only after coverage derivation as evaluation labels.
No comment endpoint is called and no comment body is ingested.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.provenance.cricsheet import CRICSHEET_IPL_JSON_URL, structural_match_key
from ipl_sentiment_trading.provenance.reddit_census import (
    ARCTIC_SHIFT_BASE_URL,
    POST_FIELDS,
    USER_AGENT,
    RequestBudget,
    RequestBudgetExhausted,
    _int_or_none,
    _timestamp_from_epoch,
    canonical_team_name,
    parse_match_thread_title,
    structural_denominator_for_season,
)
from ipl_sentiment_trading.provenance.schemas import (
    ArtifactRef,
    MatchCoverageDenominator,
    MissingnessReason,
    MissingnessRecord,
    ObservationFacet,
    ProvenanceModel,
    VerificationStatus,
    canonical_json_bytes,
    sha256_text,
)

DENOVO_SOURCE_ID = "arctic_shift.reddit_api.de_novo_discovery"
CRICSHEET_SPINE_SOURCE_ID = "cricsheet.ipl_json.fixture_spine"
TARGET_SEASONS = tuple(range(2016, 2027))
DISCOVERY_POST_LIMIT = 100
MAX_DISCOVERY_AUTHORS_PER_SEASON = 1


class DeNovoDiscoveryState(StrEnum):
    VALIDATED_THREAD_OBSERVED = "validated-thread-observed"
    UNVALIDATED_MATCH_THREAD_CANDIDATES = "unvalidated-match-thread-candidates"
    AMBIGUOUS_MATCH_THREAD_CANDIDATES = "ambiguous-match-thread-candidates"
    MISSING_NO_THREAD_OBSERVED = "missing-no-thread-observed"
    SCAN_FAILED = "scan-failed"
    PARTIAL_SCAN = "partial-scan"
    NOT_SCANNED = "not-scanned"


class ScanUnitStatus(StrEnum):
    COMPLETED = "completed"
    TRUNCATED_SPLIT = "truncated-split"
    TRUNCATED_TERMINAL = "truncated-terminal"
    FAILED = "failed"
    NOT_RUN_BUDGET = "not-run-budget"


class AssessmentStatus(StrEnum):
    VALIDATED = "validated"
    UNVALIDATED = "unvalidated"
    CONTRADICTED = "contradicted"


class FixtureSpineMatch(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    match_number: int | None = None
    stage: str | None = None
    fixture_date: date
    teams: tuple[str, ...]
    source_team_names: tuple[str, ...]
    zip_member: str
    spine_artifact_id: str
    spine_payload_sha256: str

    @model_validator(mode="after")
    def validate_shape(self) -> FixtureSpineMatch:
        if self.match_number is None and self.stage is None:
            raise ValueError("fixture spine row requires match_number or stage")
        if len(set(self.teams)) != 2:
            raise ValueError("fixture spine row requires exactly two distinct canonical teams")
        return self


class CapturedHttpProbe(ProvenanceModel):
    schema_version: int = 1
    probe_id: str
    purpose: str
    endpoint_kind: str
    season: int | None = None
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
    raw_artifact_path: str = ""
    raw_artifact_sha256: str = ""
    raw_artifact_byte_size: int | None = None
    artifact: ArtifactRef | None = None
    returned_payload_count: int = Field(default=0, ge=0)
    malformed_payload_count: int = Field(default=0, ge=0)
    requested_limit: int | None = None
    potential_truncation: bool = False


class ScanUnitRecord(ProvenanceModel):
    schema_version: int = 1
    scan_unit_id: str
    season: int
    author: str
    window_start: AwareDatetime
    window_end: AwareDatetime
    depth: int
    status: ScanUnitStatus
    probe_ids: tuple[str, ...] = ()
    parent_scan_unit_id: str | None = None
    returned_post_count: int = Field(default=0, ge=0)
    detail: str = ""

    @model_validator(mode="after")
    def validate_window(self) -> ScanUnitRecord:
        if self.window_end <= self.window_start:
            raise ValueError("scan window end must be after start")
        return self


class AuthorDiscoveryRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    opening_match_key: str
    opening_date: date
    probe_id: str | None = None
    exact_opening_candidate_ids: tuple[str, ...] = ()
    selected_author: str | None = None
    selected_candidate_id: str | None = None
    unselected_exact_candidate_ids: tuple[str, ...] = ()
    state: str
    rationale: str


class DeNovoThreadCandidate(ProvenanceModel):
    schema_version: int = 1
    candidate_id: str
    season: int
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
    discovery_probe_ids: tuple[str, ...]
    artifact_ids: tuple[str, ...]
    title_is_match_thread: bool
    parsed_match_number: int | None
    parsed_stage: str | None
    parsed_teams: tuple[str, ...]
    title_ipl_evidence: bool


class CandidateAssessment(ProvenanceModel):
    schema_version: int = 1
    assessment_id: str
    candidate_id: str
    thread_id: str
    season: int
    match_key: str
    status: AssessmentStatus
    evidence: tuple[str, ...]
    contradictions: tuple[str, ...]
    spine_payload_sha256: str
    derivation_id: str


class DeNovoCoverageRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    state: DeNovoDiscoveryState
    fixture_date: date | None = None
    teams: tuple[str, ...] = ()
    match_number: int | None = None
    stage: str | None = None
    selected_author: str | None = None
    scan_probe_ids: tuple[str, ...] = ()
    scan_unit_ids: tuple[str, ...] = ()
    scan_status_counts: dict[str, int] = Field(default_factory=dict)
    validated_thread_ids: tuple[str, ...] = ()
    validated_candidate_ids: tuple[str, ...] = ()
    ambiguous_thread_ids: tuple[str, ...] = ()
    unvalidated_thread_ids: tuple[str, ...] = ()
    contradictory_thread_ids: tuple[str, ...] = ()
    spine_payload_sha256: str = ""
    rationale: str
    missingness_id: str
    derivation_id: str


class BenchmarkComparisonRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    target_label: str
    benchmark_thread_id: str
    benchmark_thread_observed: bool
    benchmark_thread_validated: bool
    de_novo_state: DeNovoDiscoveryState
    validated_thread_ids: tuple[str, ...] = ()
    ambiguous_thread_ids: tuple[str, ...] = ()
    unvalidated_thread_ids: tuple[str, ...] = ()
    evaluation_input_artifact: str
    note: str


class DerivationLineageRecord(ProvenanceModel):
    schema_version: int = 1
    derivation_id: str
    derivation_name: str
    derivation_version: str
    derived_at: AwareDatetime
    output_type: str
    output_id: str
    input_probe_ids: tuple[str, ...] = ()
    input_candidate_ids: tuple[str, ...] = ()
    input_assessment_ids: tuple[str, ...] = ()
    input_spine_payload_sha256s: tuple[str, ...] = ()
    input_artifact_ids: tuple[str, ...] = ()
    notes: str = ""


class DeNovoCensusResult(ProvenanceModel):
    schema_version: int = 1
    generated_at: AwareDatetime
    seasons: tuple[int, ...]
    request_budget_maximum: int
    requests_attempted: int
    reddit_requests_attempted: int
    spine_requests_attempted: int
    denominators: tuple[MatchCoverageDenominator, ...]
    spine_artifact: ArtifactRef | None
    spine_matches: tuple[FixtureSpineMatch, ...]
    probes: tuple[CapturedHttpProbe, ...]
    scan_units: tuple[ScanUnitRecord, ...]
    author_discoveries: tuple[AuthorDiscoveryRecord, ...]
    candidates: tuple[DeNovoThreadCandidate, ...]
    assessments: tuple[CandidateAssessment, ...]
    coverage: tuple[DeNovoCoverageRecord, ...]
    missingness: tuple[MissingnessRecord, ...]
    benchmark_comparisons: tuple[BenchmarkComparisonRecord, ...]
    derivation_lineage: tuple[DerivationLineageRecord, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class StoredCompressedBody:
    artifact: ArtifactRef
    relative_path: str
    compressed_sha256: str
    compressed_byte_size: int


class CompressedArtifactStore:
    """Content-addressed immutable gzip store for exact response bytes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def store(
        self,
        *,
        body: bytes,
        source_id: str,
        uri: str,
        retrieved_at: datetime,
        media_type: str,
        artifact_id_prefix: str,
        notes: str,
    ) -> StoredCompressedBody:
        body_sha256 = hashlib.sha256(body).hexdigest()
        compressed = gzip.compress(body, compresslevel=9, mtime=0)
        compressed_sha256 = hashlib.sha256(compressed).hexdigest()
        suffix = ".json.gz" if "json" in media_type else ".bin.gz"
        relative = f"raw/{body_sha256}{suffix}"
        destination = self.root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            existing = destination.read_bytes()
            if hashlib.sha256(existing).hexdigest() != compressed_sha256:
                raise RuntimeError(f"immutable compressed artifact collision or mutation: {destination}")
            if hashlib.sha256(gzip.decompress(existing)).hexdigest() != body_sha256:
                raise RuntimeError(f"immutable compressed artifact content mismatch: {destination}")
        else:
            temporary = destination.with_name(destination.name + ".tmp")
            try:
                temporary.write_bytes(compressed)
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        artifact = ArtifactRef(
            artifact_id=f"{artifact_id_prefix}-{body_sha256[:16]}",
            source_id=source_id,
            uri=uri,
            sha256=body_sha256,
            byte_size=len(body),
            media_type=media_type or "application/octet-stream",
            retrieved_at=retrieved_at,
            retrieval_notes=(
                f"{notes} Exact response bytes are gzip-compressed at {relative}; "
                f"compressed-sha256={compressed_sha256}."
            ),
        )
        return StoredCompressedBody(
            artifact=artifact,
            relative_path=relative,
            compressed_sha256=compressed_sha256,
            compressed_byte_size=len(compressed),
        )


class CapturedHttpClient:
    """Budgeted HTTP capture client; every HTTP response body is immutable."""

    def __init__(
        self,
        *,
        client: httpx.Client,
        budget: RequestBudget,
        store: CompressedArtifactStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = client
        self._budget = budget
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def requests_attempted(self) -> int:
        return self._budget.attempted

    @property
    def budget_maximum(self) -> int:
        return self._budget.maximum

    def seed_requests_attempted(self, count: int) -> None:
        if count < 0 or count > self._budget.maximum:
            raise ValueError("seeded request count must be within the request budget")
        self._budget.attempted = count

    def get(
        self,
        *,
        exact_url: str,
        query_params: dict[str, str],
        purpose: str,
        endpoint_kind: str,
        season: int | None = None,
        source_id: str,
        artifact_id_prefix: str,
        expect_json_data: bool = False,
        requested_limit: int | None = None,
    ) -> tuple[CapturedHttpProbe, tuple[dict[str, Any], ...], bytes | None]:
        self._budget.consume()
        requested_at = self._clock()
        try:
            response = self._client.get(exact_url)
        except httpx.HTTPError as exc:
            probe = CapturedHttpProbe(
                probe_id=sha256_text(("captured-probe", exact_url, requested_at.isoformat(), "transport-error")),
                purpose=purpose,
                endpoint_kind=endpoint_kind,
                season=season,
                exact_url=exact_url,
                query_params=query_params,
                requested_at=requested_at,
                transport_error=f"{type(exc).__name__}: {exc}",
                requested_limit=requested_limit,
            )
            return probe, (), None

        body = response.content
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip()
        body_sha256 = hashlib.sha256(body).hexdigest()
        stored = self._store.store(
            body=body,
            source_id=source_id,
            uri=exact_url,
            retrieved_at=requested_at,
            media_type=media_type or "application/octet-stream",
            artifact_id_prefix=artifact_id_prefix,
            notes=f"HTTP {response.status_code} captured for {purpose}.",
        )
        payload: Any = None
        json_error = ""
        if "json" in media_type or body[:1] in {b"{", b"["}:
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                json_error = str(exc)
        api_error = ""
        payload_objects: tuple[dict[str, Any], ...] = ()
        returned_count = 0
        malformed_count = 0
        data_is_list = False
        if isinstance(payload, dict):
            error_value = payload.get("error")
            api_error = "" if error_value is None else str(error_value)
            data = payload.get("data")
            data_is_list = isinstance(data, list)
            if data_is_list:
                returned_count = len(data)
                malformed_count = sum(not isinstance(item, dict) for item in data)
                payload_objects = tuple(item for item in data if isinstance(item, dict))
        if expect_json_data:
            ok = response.status_code == 200 and data_is_list and not api_error and not json_error
        else:
            ok = response.status_code == 200 and bool(body)
        probe = CapturedHttpProbe(
            probe_id=sha256_text(("captured-probe", exact_url, requested_at.isoformat(), body_sha256)),
            purpose=purpose,
            endpoint_kind=endpoint_kind,
            season=season,
            exact_url=exact_url,
            query_params=query_params,
            requested_at=requested_at,
            status_code=response.status_code,
            ok=ok,
            api_error=api_error,
            json_error=json_error,
            response_media_type=media_type,
            response_sha256=body_sha256,
            response_byte_size=len(body),
            raw_artifact_path=stored.relative_path,
            raw_artifact_sha256=stored.compressed_sha256,
            raw_artifact_byte_size=stored.compressed_byte_size,
            artifact=stored.artifact,
            returned_payload_count=returned_count,
            malformed_payload_count=malformed_count,
            requested_limit=requested_limit,
            potential_truncation=bool(expect_json_data and requested_limit and returned_count == requested_limit),
        )
        return probe, payload_objects, body


def _dt(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def build_posts_search_url(
    *,
    after: datetime,
    before: datetime,
    subreddit: str = "Cricket",
    author: str | None = None,
    limit: int = DISCOVERY_POST_LIMIT,
    base_url: str = ARCTIC_SHIFT_BASE_URL,
) -> tuple[str, dict[str, str]]:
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
    if author:
        params["author"] = author
    exact_url = f"{base_url.rstrip('/')}/api/posts/search?{urllib.parse.urlencode(params)}"
    return exact_url, params


def probe_posts_window(
    client: CapturedHttpClient,
    *,
    season: int,
    after: datetime,
    before: datetime,
    purpose: str,
    author: str | None = None,
) -> tuple[CapturedHttpProbe, tuple[dict[str, Any], ...]]:
    exact_url, params = build_posts_search_url(after=after, before=before, author=author)
    probe, payload_objects, _ = client.get(
        exact_url=exact_url,
        query_params=params,
        purpose=purpose,
        endpoint_kind="reddit-posts-search",
        season=season,
        source_id=DENOVO_SOURCE_ID,
        artifact_id_prefix="reddit-denovo-response",
        expect_json_data=True,
        requested_limit=DISCOVERY_POST_LIMIT,
    )
    return probe, payload_objects


def extract_fixture_spine(
    *,
    zip_bytes: bytes,
    artifact: ArtifactRef,
    seasons: Iterable[int] = TARGET_SEASONS,
) -> tuple[FixtureSpineMatch, ...]:
    """Extract date/team structural spine rows verbatim from immutable Cricsheet bytes."""
    wanted = set(seasons)
    rows: list[FixtureSpineMatch] = []
    with zipfile.ZipFile(BytesIO(zip_bytes)) as archive:
        for member in sorted(name for name in archive.namelist() if name.endswith(".json")):
            raw = archive.read(member)
            payload = json.loads(raw)
            info = payload.get("info") if isinstance(payload, dict) else None
            if not isinstance(info, dict):
                continue
            event = info.get("event") if isinstance(info.get("event"), dict) else {}
            if event.get("name") != "Indian Premier League":
                continue
            dates = info.get("dates")
            if not isinstance(dates, list) or not dates:
                continue
            fixture_date = date.fromisoformat(str(dates[0]))
            season = fixture_date.year
            if season not in wanted:
                continue
            match_key = structural_match_key(season, event)
            match_number = event.get("match_number") if isinstance(event.get("match_number"), int) else None
            stage = match_key.split("-playoff-", 1)[1] if "-playoff-" in match_key else None
            source_names = tuple(str(team) for team in info.get("teams", ()) if isinstance(team, str))
            teams = tuple(sorted({canonical_team_name(team) for team in source_names}))
            rows.append(
                FixtureSpineMatch(
                    season=season,
                    match_key=match_key,
                    match_number=match_number,
                    stage=stage,
                    fixture_date=fixture_date,
                    teams=teams,
                    source_team_names=source_names,
                    zip_member=member,
                    spine_artifact_id=artifact.artifact_id,
                    spine_payload_sha256=hashlib.sha256(raw).hexdigest(),
                )
            )
    if not rows:
        raise ValueError("no target-season IPL fixture spine rows extracted; refusing to invent a spine")
    return tuple(sorted(rows, key=lambda row: (row.season, row.fixture_date, row.match_key)))


def playoff_stage_from_key(match_key: str) -> str | None:
    if "-playoff-" not in match_key:
        return None
    return match_key.split("-playoff-", 1)[1]


def fixture_stage(row: FixtureSpineMatch) -> str | None:
    return playoff_stage_from_key(row.match_key)


def analyze_payload_candidate(
    *,
    payload: dict[str, Any],
    season: int,
    probe_ids: tuple[str, ...],
    artifact_ids: tuple[str, ...],
) -> DeNovoThreadCandidate:
    thread_id = str(payload.get("id") or "")
    title = str(payload.get("title") or "")
    created = _timestamp_from_epoch(payload.get("created_utc"))
    retrieval_time: datetime | None = None
    retrieval_field = ""
    for field in ("retrieved_on", "retrieved_utc"):
        retrieval_time = _timestamp_from_epoch(payload.get(field))
        if retrieval_time is not None:
            retrieval_field = field
            break
    lag_seconds = None
    if created is not None and retrieval_time is not None:
        lag_seconds = int((retrieval_time - created).total_seconds())
    is_match_thread, parsed_number, parsed_stage, parsed_teams = parse_match_thread_title(title)
    payload_hash = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
    candidate_id = sha256_text(("denovo-thread-candidate", str(season), thread_id or payload_hash[:16], payload_hash))
    normalized_title = title.lower()
    return DeNovoThreadCandidate(
        candidate_id=candidate_id,
        season=season,
        thread_id=thread_id,
        title=title,
        author=str(payload.get("author") or ""),
        subreddit=str(payload.get("subreddit") or ""),
        created_utc=created,
        retrieval_time=retrieval_time,
        retrieval_time_field=retrieval_field,
        archive_retrieval_lag_seconds=lag_seconds,
        num_comments=_int_or_none(payload.get("num_comments")),
        score_as_of_archive_retrieval=_int_or_none(payload.get("score")),
        url=str(payload.get("url") or ""),
        payload_sha256=payload_hash,
        payload_fields=tuple(sorted(payload)),
        discovery_probe_ids=probe_ids,
        artifact_ids=artifact_ids,
        title_is_match_thread=is_match_thread,
        parsed_match_number=parsed_number,
        parsed_stage=parsed_stage,
        parsed_teams=parsed_teams,
        title_ipl_evidence="ipl" in normalized_title or "indian premier league" in normalized_title,
    )


def assess_candidate_against_fixture(
    *,
    candidate: DeNovoThreadCandidate,
    fixture: FixtureSpineMatch,
    derived_at: datetime,
) -> CandidateAssessment | None:
    if candidate.season != fixture.season or not candidate.title_is_match_thread:
        return None
    evidence: list[str] = []
    contradictions: list[str] = []
    if candidate.created_utc is None:
        contradictions.append("missing-created-utc")
    elif candidate.created_utc.date() == fixture.fixture_date:
        evidence.append("exact-fixture-date")
    else:
        contradictions.append("created-date-mismatch")

    candidate_teams = set(candidate.parsed_teams)
    fixture_teams = set(fixture.teams)
    if len(candidate_teams) >= 2:
        if candidate_teams == fixture_teams:
            evidence.append("exact-team-pair")
        elif candidate_teams & fixture_teams:
            contradictions.append("team-pair-incomplete-or-mismatched")
        else:
            contradictions.append("team-pair-mismatch")
    elif len(candidate_teams) == 1:
        if candidate_teams & fixture_teams:
            contradictions.append("only-one-fixture-team-parsed")
        else:
            contradictions.append("team-pair-mismatch")
    else:
        contradictions.append("teams-not-parsed")

    stage = fixture_stage(fixture)
    structural_exact = False
    if fixture.match_number is not None:
        if candidate.parsed_match_number == fixture.match_number:
            evidence.append("exact-match-number")
            structural_exact = True
        elif candidate.parsed_match_number is not None:
            contradictions.append("match-number-mismatch")
        if candidate.parsed_stage is not None:
            contradictions.append("playoff-stage-in-league-title")
    if stage is not None:
        if candidate.parsed_stage == stage:
            evidence.append("exact-playoff-stage")
            structural_exact = True
        elif candidate.parsed_stage is not None:
            contradictions.append("playoff-stage-mismatch")
        if candidate.parsed_match_number is not None:
            contradictions.append("league-number-in-playoff-title")

    # Association requires fixture-specific evidence. Exact calendar date alone is far too weak
    # because many unrelated match threads are created on the same day.
    team_overlap = bool(candidate_teams & fixture_teams)
    exact_date = "exact-fixture-date" in evidence
    exact_teams = "exact-team-pair" in evidence
    relevant = exact_teams or (exact_date and (team_overlap or structural_exact))
    if not relevant:
        return None
    if (
        "exact-fixture-date" in evidence
        and "exact-team-pair" in evidence
        and not any(
            item in contradictions
            for item in (
                "match-number-mismatch",
                "playoff-stage-mismatch",
                "playoff-stage-in-league-title",
                "league-number-in-playoff-title",
            )
        )
    ):
        status = AssessmentStatus.VALIDATED
    elif evidence:
        status = AssessmentStatus.UNVALIDATED
    else:
        status = AssessmentStatus.CONTRADICTED
    assessment_id = sha256_text(
        ("denovo-assessment", candidate.candidate_id, fixture.match_key, fixture.spine_payload_sha256)
    )
    derivation_id = _lineage_derivation_id(
        output_type="candidate-assessment",
        output_id=assessment_id,
        probe_ids=candidate.discovery_probe_ids,
        candidate_ids=(candidate.candidate_id,),
        assessment_ids=(assessment_id,),
        spine_hashes=(fixture.spine_payload_sha256,),
    )
    return CandidateAssessment(
        assessment_id=assessment_id,
        candidate_id=candidate.candidate_id,
        thread_id=candidate.thread_id,
        season=candidate.season,
        match_key=fixture.match_key,
        status=status,
        evidence=tuple(sorted(set(evidence))),
        contradictions=tuple(sorted(set(contradictions))),
        spine_payload_sha256=fixture.spine_payload_sha256,
        derivation_id=derivation_id,
    )


def month_windows_for_fixture_dates(dates: Iterable[date]) -> tuple[tuple[datetime, datetime], ...]:
    months = sorted({(day.year, day.month) for day in dates})
    windows = []
    for year, month in months:
        start = datetime(year, month, 1, tzinfo=UTC)
        end = datetime(year + 1, 1, 1, tzinfo=UTC) if month == 12 else datetime(year, month + 1, 1, tzinfo=UTC)
        windows.append((start, end))
    return tuple(windows)


def scan_author_windows(
    *,
    client: CapturedHttpClient,
    season: int,
    author: str,
    windows: tuple[tuple[datetime, datetime], ...],
) -> tuple[list[ScanUnitRecord], list[CapturedHttpProbe], list[tuple[dict[str, Any], str]]]:
    scan_units: list[ScanUnitRecord] = []
    probes: list[CapturedHttpProbe] = []
    occurrences: list[tuple[dict[str, Any], str]] = []

    def scan_window(start: datetime, end: datetime, depth: int, parent_id: str | None) -> ScanUnitRecord:
        scan_unit_id = sha256_text(("scan-unit", str(season), author, start.isoformat(), end.isoformat(), str(depth)))
        try:
            probe, payload_objects = probe_posts_window(
                client,
                season=season,
                after=start,
                before=end,
                author=author,
                purpose=f"de novo author-scoped season listing for u/{author}",
            )
        except RequestBudgetExhausted:
            unit = ScanUnitRecord(
                scan_unit_id=scan_unit_id,
                season=season,
                author=author,
                window_start=start,
                window_end=end,
                depth=depth,
                status=ScanUnitStatus.NOT_RUN_BUDGET,
                parent_scan_unit_id=parent_id,
                detail="request budget exhausted before this scan unit reached transport",
            )
            scan_units.append(unit)
            return unit
        probes.append(probe)
        for payload in payload_objects:
            occurrences.append((payload, probe.probe_id))
        if not probe.ok:
            unit = ScanUnitRecord(
                scan_unit_id=scan_unit_id,
                season=season,
                author=author,
                window_start=start,
                window_end=end,
                depth=depth,
                status=ScanUnitStatus.FAILED,
                probe_ids=(probe.probe_id,),
                parent_scan_unit_id=parent_id,
                returned_post_count=probe.returned_payload_count,
                detail=(
                    f"HTTP status={probe.status_code}; api_error={probe.api_error or 'none'}; "
                    f"transport_error={probe.transport_error or 'none'}; json_error={probe.json_error or 'none'}"
                ),
            )
            scan_units.append(unit)
            return unit
        if probe.potential_truncation and end - start > timedelta(days=1):
            midpoint = start + (end - start) / 2
            unit = ScanUnitRecord(
                scan_unit_id=scan_unit_id,
                season=season,
                author=author,
                window_start=start,
                window_end=end,
                depth=depth,
                status=ScanUnitStatus.TRUNCATED_SPLIT,
                probe_ids=(probe.probe_id,),
                parent_scan_unit_id=parent_id,
                returned_post_count=probe.returned_payload_count,
                detail="response equaled the explicit limit, so child windows were scanned conservatively",
            )
            scan_units.append(unit)
            scan_window(start, midpoint, depth + 1, scan_unit_id)
            scan_window(midpoint, end, depth + 1, scan_unit_id)
            return unit
        status = ScanUnitStatus.TRUNCATED_TERMINAL if probe.potential_truncation else ScanUnitStatus.COMPLETED
        unit = ScanUnitRecord(
            scan_unit_id=scan_unit_id,
            season=season,
            author=author,
            window_start=start,
            window_end=end,
            depth=depth,
            status=status,
            probe_ids=(probe.probe_id,),
            parent_scan_unit_id=parent_id,
            returned_post_count=probe.returned_payload_count,
            detail=(
                "one-day window still equaled the explicit limit; negative coverage remains unresolved"
                if probe.potential_truncation
                else "bounded scan completed below the explicit response limit"
            ),
        )
        scan_units.append(unit)
        return unit

    for start, end in windows:
        scan_window(start, end, 0, None)
    return scan_units, probes, occurrences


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
        missingness_id=sha256_text(("denovo-missingness", str(season), match_key, reason.value)),
        season=season,
        match_key=match_key,
        facet=ObservationFacet.SENTIMENT_TEXT,
        reason=reason,
        confidence=confidence,
        detail=detail,
        source_id=DENOVO_SOURCE_ID,
        observed_at=generated_at,
    )


def _lineage_derivation_id(
    *,
    output_type: str,
    output_id: str,
    probe_ids: Iterable[str] = (),
    candidate_ids: Iterable[str] = (),
    assessment_ids: Iterable[str] = (),
    spine_hashes: Iterable[str] = (),
) -> str:
    probe_tuple = tuple(sorted(set(probe_ids)))
    candidate_tuple = tuple(sorted(set(candidate_ids)))
    assessment_tuple = tuple(sorted(set(assessment_ids)))
    spine_tuple = tuple(sorted(set(spine_hashes)))
    return sha256_text(
        (
            "denovo-lineage",
            output_type,
            output_id,
            ",".join(probe_tuple),
            ",".join(candidate_tuple),
            ",".join(assessment_tuple),
            ",".join(spine_tuple),
        )
    )


def _lineage(
    *,
    output_type: str,
    output_id: str,
    generated_at: datetime,
    probe_ids: Iterable[str] = (),
    candidate_ids: Iterable[str] = (),
    assessment_ids: Iterable[str] = (),
    spine_hashes: Iterable[str] = (),
    artifact_ids: Iterable[str] = (),
    notes: str = "",
) -> DerivationLineageRecord:
    probe_tuple = tuple(sorted(set(probe_ids)))
    candidate_tuple = tuple(sorted(set(candidate_ids)))
    assessment_tuple = tuple(sorted(set(assessment_ids)))
    spine_tuple = tuple(sorted(set(spine_hashes)))
    artifact_tuple = tuple(sorted(set(artifact_ids)))
    derivation_id = _lineage_derivation_id(
        output_type=output_type,
        output_id=output_id,
        probe_ids=probe_tuple,
        candidate_ids=candidate_tuple,
        assessment_ids=assessment_tuple,
        spine_hashes=spine_tuple,
    )
    return DerivationLineageRecord(
        derivation_id=derivation_id,
        derivation_name="reddit-de-novo-thread-discovery",
        derivation_version="prototype-1",
        derived_at=generated_at,
        output_type=output_type,
        output_id=output_id,
        input_probe_ids=probe_tuple,
        input_candidate_ids=candidate_tuple,
        input_assessment_ids=assessment_tuple,
        input_spine_payload_sha256s=spine_tuple,
        input_artifact_ids=artifact_tuple,
        notes=notes,
    )


def choose_opening_author(
    *,
    season: int,
    fixture: FixtureSpineMatch,
    candidates: tuple[DeNovoThreadCandidate, ...],
    probe: CapturedHttpProbe | None,
) -> AuthorDiscoveryRecord:
    exact: list[DeNovoThreadCandidate] = []
    fixture_teams = set(fixture.teams)
    for candidate in candidates:
        if (
            candidate.title_is_match_thread
            and candidate.created_utc is not None
            and candidate.created_utc.date() == fixture.fixture_date
            and set(candidate.parsed_teams) == fixture_teams
        ):
            exact.append(candidate)
    exact.sort(
        key=lambda candidate: (
            -(candidate.num_comments if candidate.num_comments is not None else -1),
            candidate.created_utc.timestamp() if candidate.created_utc is not None else float("inf"),
            candidate.thread_id,
        )
    )
    if not exact:
        return AuthorDiscoveryRecord(
            season=season,
            opening_match_key=fixture.match_key,
            opening_date=fixture.fixture_date,
            probe_id=probe.probe_id if probe else None,
            state="opening-author-not-discovered",
            rationale=(
                "No returned opening-day r/Cricket match-thread title exactly paired the independent spine's "
                "two teams on the fixture date. No author season scan was invented."
            ),
        )
    selected = exact[0]
    return AuthorDiscoveryRecord(
        season=season,
        opening_match_key=fixture.match_key,
        opening_date=fixture.fixture_date,
        probe_id=probe.probe_id if probe else None,
        exact_opening_candidate_ids=tuple(candidate.candidate_id for candidate in exact),
        selected_author=selected.author or None,
        selected_candidate_id=selected.candidate_id,
        unselected_exact_candidate_ids=tuple(candidate.candidate_id for candidate in exact[1:]),
        state="opening-author-discovered" if selected.author else "opening-author-empty",
        rationale=(
            "Selected the author of the exact date/team opening-thread candidate with the largest archive-time "
            "num_comments, then creation time and thread ID as deterministic tie-breakers. This mutable count "
            "is a discovery heuristic only, not validation evidence or a point-in-time measurement."
        ),
    )


def probe_for_existing_spine_zip(
    *,
    path: Path,
    store: CompressedArtifactStore,
    purpose: str,
) -> tuple[CapturedHttpProbe, bytes]:
    """Register a browser-downloaded zip without inventing unobserved HTTP metadata."""
    body = path.read_bytes()
    if not zipfile.is_zipfile(BytesIO(body)):
        raise ValueError(f"spine fallback is not a readable zip archive: {path}")
    retrieved_at = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    body_sha256 = hashlib.sha256(body).hexdigest()
    stored = store.store(
        body=body,
        source_id=CRICSHEET_SPINE_SOURCE_ID,
        uri=CRICSHEET_IPL_JSON_URL,
        retrieved_at=retrieved_at,
        media_type="application/zip",
        artifact_id_prefix="cricsheet-spine-browser-response",
        notes=(
            "Browser-mediated file download after the source's access verification. The HTTP status and "
            "challenge subrequests were not exposed to this harness; file mtime is the retrieval completion time."
        ),
    )
    probe = CapturedHttpProbe(
        probe_id=sha256_text(("browser-spine-probe", CRICSHEET_IPL_JSON_URL, retrieved_at.isoformat(), body_sha256)),
        purpose=purpose,
        endpoint_kind="cricsheet-browser-zip-download",
        exact_url=CRICSHEET_IPL_JSON_URL,
        query_params={},
        requested_at=retrieved_at,
        ok=True,
        response_media_type="application/zip",
        response_sha256=body_sha256,
        response_byte_size=len(body),
        raw_artifact_path=stored.relative_path,
        raw_artifact_sha256=stored.compressed_sha256,
        raw_artifact_byte_size=stored.compressed_byte_size,
        artifact=stored.artifact,
    )
    return probe, body


def run_denovo_census(
    *,
    seasons: tuple[int, ...] | list[int],
    client: CapturedHttpClient,
    generated_at: datetime,
    benchmark_targets_path: Path | None = None,
    spine_fallback_zip_path: Path | None = None,
) -> DeNovoCensusResult:
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    season_tuple = tuple(sorted(set(seasons)))
    denominators = tuple(structural_denominator_for_season(season) for season in season_tuple)
    probes: list[CapturedHttpProbe] = []
    scan_units: list[ScanUnitRecord] = []
    author_discoveries: list[AuthorDiscoveryRecord] = []
    lineage: list[DerivationLineageRecord] = []
    payload_occurrences: dict[str, dict[str, Any]] = {}
    payload_probe_ids: dict[str, set[str]] = defaultdict(set)
    payload_artifact_ids: dict[str, set[str]] = defaultdict(set)
    payload_seasons: dict[str, int] = {}

    spine_probe, _, zip_body = client.get(
        exact_url=CRICSHEET_IPL_JSON_URL,
        query_params={},
        purpose="immutable independent fixture-spine download",
        endpoint_kind="cricsheet-zip-download",
        source_id=CRICSHEET_SPINE_SOURCE_ID,
        artifact_id_prefix="cricsheet-spine-response",
    )
    probes.append(spine_probe)
    spine_artifact = spine_probe.artifact
    external_spine_retrievals = 0
    scripted_spine_valid = bool(
        spine_probe.ok and zip_body is not None and zipfile.is_zipfile(BytesIO(zip_body)) and spine_artifact is not None
    )
    if not scripted_spine_valid and spine_fallback_zip_path is not None:
        browser_probe, browser_zip_body = probe_for_existing_spine_zip(
            path=spine_fallback_zip_path,
            store=client._store,
            purpose="browser-mediated independent fixture-spine download fallback",
        )
        probes.append(browser_probe)
        zip_body = browser_zip_body
        spine_artifact = browser_probe.artifact
        external_spine_retrievals = 1
    if zip_body is None or spine_artifact is None or not zipfile.is_zipfile(BytesIO(zip_body)):
        raise RuntimeError(
            "Cricsheet fixture-spine capture did not yield a valid zip; refusing to fabricate team/date validation. "
            f"HTTP status={spine_probe.status_code}; transport_error={spine_probe.transport_error or 'none'}"
        )
    spine_matches = extract_fixture_spine(zip_bytes=zip_body, artifact=spine_artifact, seasons=season_tuple)
    spine_by_key = {(row.season, row.match_key): row for row in spine_matches}
    spine_by_season: dict[int, list[FixtureSpineMatch]] = defaultdict(list)
    for row in spine_matches:
        spine_by_season[row.season].append(row)

    reddit_probe_count = 0
    for season in season_tuple:
        season_rows = sorted(spine_by_season.get(season, []), key=lambda row: (row.fixture_date, row.match_key))
        if not season_rows:
            continue
        opening = next((row for row in season_rows if row.match_number == 1), season_rows[0])
        opening_start = _dt(opening.fixture_date)
        opening_end = opening_start + timedelta(days=1)
        try:
            opening_probe, opening_payloads = probe_posts_window(
                client,
                season=season,
                after=opening_start,
                before=opening_end,
                purpose="de novo opening-day r/Cricket listing",
            )
        except RequestBudgetExhausted:
            opening_probe = None
            opening_payloads = ()
        if opening_probe is not None:
            probes.append(opening_probe)
            reddit_probe_count += 1
            for payload in opening_payloads:
                payload_hash = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
                payload_occurrences[payload_hash] = payload
                payload_probe_ids[payload_hash].add(opening_probe.probe_id)
                if opening_probe.artifact:
                    payload_artifact_ids[payload_hash].add(opening_probe.artifact.artifact_id)
                payload_seasons[payload_hash] = season
        opening_candidates = tuple(
            analyze_payload_candidate(
                payload=payload,
                season=season,
                probe_ids=tuple(sorted(payload_probe_ids[hashlib.sha256(canonical_json_bytes(payload)).hexdigest()])),
                artifact_ids=tuple(
                    sorted(payload_artifact_ids[hashlib.sha256(canonical_json_bytes(payload)).hexdigest()])
                ),
            )
            for payload in opening_payloads
        )
        discovery = choose_opening_author(
            season=season,
            fixture=opening,
            candidates=opening_candidates,
            probe=opening_probe,
        )
        author_discoveries.append(discovery)
        if not discovery.selected_author:
            continue
        windows = month_windows_for_fixture_dates(row.fixture_date for row in season_rows)
        units, author_probes, occurrences = scan_author_windows(
            client=client,
            season=season,
            author=discovery.selected_author,
            windows=windows,
        )
        scan_units.extend(units)
        probes.extend(author_probes)
        reddit_probe_count += len(author_probes)
        for payload, probe_id in occurrences:
            payload_hash = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
            payload_occurrences[payload_hash] = payload
            payload_probe_ids[payload_hash].add(probe_id)
            probe = next(item for item in author_probes if item.probe_id == probe_id)
            if probe.artifact:
                payload_artifact_ids[payload_hash].add(probe.artifact.artifact_id)
            payload_seasons[payload_hash] = season

    candidates: list[DeNovoThreadCandidate] = []
    for payload_hash, payload in sorted(payload_occurrences.items()):
        season = payload_seasons[payload_hash]
        candidate = analyze_payload_candidate(
            payload=payload,
            season=season,
            probe_ids=tuple(sorted(payload_probe_ids[payload_hash])),
            artifact_ids=tuple(sorted(payload_artifact_ids[payload_hash])),
        )
        if candidate.title_is_match_thread:
            candidates.append(candidate)
    candidates_tuple = tuple(
        sorted(
            candidates, key=lambda row: (row.season, row.created_utc or datetime.max.replace(tzinfo=UTC), row.thread_id)
        )
    )

    assessments: list[CandidateAssessment] = []
    for candidate in candidates_tuple:
        for fixture in spine_by_season.get(candidate.season, []):
            assessment = assess_candidate_against_fixture(candidate=candidate, fixture=fixture, derived_at=generated_at)
            if assessment is not None:
                assessments.append(assessment)
                lineage.append(
                    _lineage(
                        output_type="candidate-assessment",
                        output_id=assessment.assessment_id,
                        generated_at=generated_at,
                        probe_ids=candidate.discovery_probe_ids,
                        candidate_ids=(candidate.candidate_id,),
                        assessment_ids=(assessment.assessment_id,),
                        spine_hashes=(fixture.spine_payload_sha256,),
                        artifact_ids=candidate.artifact_ids,
                        notes=(
                            "candidate title/date parsed conservatively and compared with one "
                            "independent fixture-spine row"
                        ),
                    )
                )
    assessments_tuple = tuple(assessments)
    assessments_by_key: dict[tuple[int, str], list[CandidateAssessment]] = defaultdict(list)
    candidate_by_id = {candidate.candidate_id: candidate for candidate in candidates_tuple}
    for assessment in assessments_tuple:
        assessments_by_key[(assessment.season, assessment.match_key)].append(assessment)

    coverage: list[DeNovoCoverageRecord] = []
    missingness: list[MissingnessRecord] = []
    scan_units_by_season: dict[int, list[ScanUnitRecord]] = defaultdict(list)
    for unit in scan_units:
        scan_units_by_season[unit.season].append(unit)

    for denominator in denominators:
        for match_key in denominator.match_keys:
            fixture = spine_by_key.get((denominator.season, match_key))
            key_assessments = assessments_by_key.get((denominator.season, match_key), [])
            validated = sorted(
                (assessment for assessment in key_assessments if assessment.status is AssessmentStatus.VALIDATED),
                key=lambda row: row.thread_id,
            )
            unvalidated = sorted(
                (assessment for assessment in key_assessments if assessment.status is AssessmentStatus.UNVALIDATED),
                key=lambda row: row.thread_id,
            )
            contradicted = sorted(
                (assessment for assessment in key_assessments if assessment.status is AssessmentStatus.CONTRADICTED),
                key=lambda row: row.thread_id,
            )
            validated_thread_ids = tuple(sorted({row.thread_id for row in validated if row.thread_id}))
            unvalidated_thread_ids = tuple(sorted({row.thread_id for row in unvalidated if row.thread_id}))
            contradictory_thread_ids = tuple(sorted({row.thread_id for row in contradicted if row.thread_id}))
            if fixture is not None:
                fixture_day_start = _dt(fixture.fixture_date)
                fixture_day_end = fixture_day_start + timedelta(days=1)
                relevant_units = [
                    unit
                    for unit in scan_units_by_season.get(denominator.season, [])
                    if unit.window_start < fixture_day_end and unit.window_end > fixture_day_start and unit.depth >= 0
                ]
                leaf_units = [unit for unit in relevant_units if unit.status is not ScanUnitStatus.TRUNCATED_SPLIT]
            else:
                leaf_units = []
            scan_status_counts = dict(sorted(Counter(unit.status.value for unit in leaf_units).items()))
            scan_probe_ids = tuple(sorted({probe_id for unit in leaf_units for probe_id in unit.probe_ids}))
            scan_unit_ids = tuple(unit.scan_unit_id for unit in leaf_units)
            selected_author = next(
                (row.selected_author for row in author_discoveries if row.season == denominator.season), None
            )

            if fixture is None:
                state = DeNovoDiscoveryState.NOT_SCANNED
                reason = MissingnessReason.SOURCE_COVERAGE_NOT_STARTED
                detail = (
                    "No independent fixture-spine row existed for this denominator key, so no scan inference was made."
                )
                rationale = "structural denominator key lacked a corresponding immutable fixture-spine row"
                confidence = VerificationStatus.UNKNOWN
            elif len(validated_thread_ids) > 1:
                state = DeNovoDiscoveryState.AMBIGUOUS_MATCH_THREAD_CANDIDATES
                reason = MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
                detail = (
                    "Multiple distinct thread containers independently validated against the same "
                    "date/team/structure spine. "
                    "The prototype preserves the ambiguity instead of silently choosing a canonical thread."
                )
                rationale = "multiple validated thread identities for one fixture"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif len(validated_thread_ids) == 1:
                state = DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
                reason = MissingnessReason.NOT_COLLECTED
                detail = (
                    "A thread container validated against independent date, team-pair, and structural constraints. "
                    "Comment ingestion remains outside scope; no comment or sentiment observation is implied."
                )
                rationale = (
                    "exactly one candidate validated by fixture date and complete team spine, "
                    "with structural consistency"
                )
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif unvalidated_thread_ids:
                state = DeNovoDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
                reason = MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
                detail = (
                    "One or more candidates shared partial fixture evidence but failed complete "
                    "conservative validation; "
                    "they are retained without inventing thread identity."
                )
                rationale = "partial candidate evidence did not satisfy date/team/structural validation"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif leaf_units and all(unit.status is ScanUnitStatus.COMPLETED for unit in leaf_units):
                state = DeNovoDiscoveryState.MISSING_NO_THREAD_OBSERVED
                reason = MissingnessReason.SOURCE_NOT_FOUND
                detail = (
                    "No validated or partial thread candidate was observed in the completed bounded "
                    "author-scoped probes covering this fixture date. This is missingness inside the "
                    "explicit scan design, not proof that no public thread existed."
                )
                rationale = "completed bounded scan observed no candidate for this fixture"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif leaf_units:
                state = DeNovoDiscoveryState.PARTIAL_SCAN
                reason = MissingnessReason.RETRIEVAL_UNVERIFIED
                detail = (
                    "At least one scan unit covering this fixture failed, hit a terminal truncation "
                    "boundary, or was not run; "
                    "negative coverage is unresolved."
                )
                rationale = "scan coverage for this fixture was incomplete"
                confidence = VerificationStatus.UNKNOWN
            elif selected_author:
                state = DeNovoDiscoveryState.SCAN_FAILED
                reason = MissingnessReason.RETRIEVAL_UNVERIFIED
                detail = "No completed author-scoped scan unit covered this fixture; retrieval coverage is unresolved."
                rationale = "author scan did not produce usable coverage for fixture window"
                confidence = VerificationStatus.UNKNOWN
            else:
                state = DeNovoDiscoveryState.NOT_SCANNED
                reason = MissingnessReason.SOURCE_COVERAGE_NOT_STARTED
                detail = (
                    "No opening author was discovered from the bounded opening-day listing, so season "
                    "author scans were not started. This is unstarted source coverage, not evidence of absence."
                )
                rationale = "season scan not started because author discovery failed"
                confidence = VerificationStatus.UNKNOWN

            missing = _missingness(
                season=denominator.season,
                match_key=match_key,
                reason=reason,
                detail=detail,
                generated_at=generated_at,
                confidence=confidence,
            )
            related_assessments = tuple(row.assessment_id for row in validated + unvalidated + contradicted)
            related_candidates = tuple(row.candidate_id for row in validated + unvalidated + contradicted)
            artifact_ids = tuple(
                sorted(
                    {
                        artifact_id
                        for row in validated + unvalidated + contradicted
                        if row.candidate_id in candidate_by_id
                        for artifact_id in candidate_by_id[row.candidate_id].artifact_ids
                    }
                )
            )
            derivation = _lineage(
                output_type="coverage-record",
                output_id=f"{denominator.season}:{match_key}",
                generated_at=generated_at,
                probe_ids=scan_probe_ids,
                candidate_ids=related_candidates,
                assessment_ids=related_assessments,
                spine_hashes=(fixture.spine_payload_sha256,) if fixture else (),
                artifact_ids=artifact_ids,
                notes=(
                    "coverage state derived from candidate assessments, immutable fixture spine, "
                    "and scan-unit completion status"
                ),
            )
            lineage.append(derivation)
            missingness.append(missing)
            coverage.append(
                DeNovoCoverageRecord(
                    season=denominator.season,
                    match_key=match_key,
                    state=state,
                    fixture_date=fixture.fixture_date if fixture else None,
                    teams=fixture.teams if fixture else (),
                    match_number=fixture.match_number if fixture else None,
                    stage=fixture_stage(fixture) if fixture else None,
                    selected_author=selected_author,
                    scan_probe_ids=scan_probe_ids,
                    scan_unit_ids=scan_unit_ids,
                    scan_status_counts=scan_status_counts,
                    validated_thread_ids=validated_thread_ids,
                    validated_candidate_ids=tuple(row.candidate_id for row in validated),
                    ambiguous_thread_ids=validated_thread_ids if len(validated_thread_ids) > 1 else (),
                    unvalidated_thread_ids=unvalidated_thread_ids,
                    contradictory_thread_ids=contradictory_thread_ids,
                    spine_payload_sha256=fixture.spine_payload_sha256 if fixture else "",
                    rationale=rationale,
                    missingness_id=missing.missingness_id,
                    derivation_id=derivation.derivation_id,
                )
            )

    comparisons: list[BenchmarkComparisonRecord] = []
    if benchmark_targets_path is not None and benchmark_targets_path.exists():
        benchmark_payload = json.loads(benchmark_targets_path.read_text(encoding="utf-8"))
        coverage_by_key = {(row.season, row.match_key): row for row in coverage}
        observed_thread_ids = {candidate.thread_id for candidate in candidates_tuple if candidate.thread_id}
        validated_ids = {
            assessment.thread_id for assessment in assessments_tuple if assessment.status is AssessmentStatus.VALIDATED
        }
        for target in benchmark_payload:
            key = (int(target["season"]), str(target["match_key"]))
            row = coverage_by_key.get(key)
            if row is None:
                continue
            benchmark_id = str(target["benchmark_thread_id"])
            comparisons.append(
                BenchmarkComparisonRecord(
                    season=row.season,
                    match_key=row.match_key,
                    target_label=str(target["target_label"]),
                    benchmark_thread_id=benchmark_id,
                    benchmark_thread_observed=benchmark_id in observed_thread_ids,
                    benchmark_thread_validated=benchmark_id in validated_ids,
                    de_novo_state=row.state,
                    validated_thread_ids=row.validated_thread_ids,
                    ambiguous_thread_ids=row.ambiguous_thread_ids,
                    unvalidated_thread_ids=row.unvalidated_thread_ids,
                    evaluation_input_artifact=str(benchmark_targets_path),
                    note=(
                        "Evaluation-only comparison. The benchmark ID was not used in scan planning, author selection, "
                        "candidate parsing, or fixture validation."
                    ),
                )
            )

    limitations = (
        (
            "Discovery is bounded and author-scoped: opening-day listings derive one author per "
            "season, then only that author's month windows are scanned."
        ),
        (
            "Negative rows mean no candidate was observed inside the explicit scan design; they do "
            "not prove absence from Reddit, r/Cricket, alternate authors, deleted/private content, "
            "or other subreddits."
        ),
        (
            "Fixture dates are Cricsheet date-only values. Exact thread creation instants are "
            "validated only at UTC calendar-date granularity, not against official scheduled start instants."
        ),
        (
            "Thread num_comments and score are mutable archive-time diagnostics used only as an "
            "opening-author discovery heuristic, never as validation evidence or point-in-time measurements."
        ),
        (
            "Arctic Shift inherits heterogeneous historical Reddit/Pushshift retention and has no "
            "completeness guarantee; retrieval-time metadata is absent in later rows."
        ),
        (
            "No comment endpoints were called, no comment bodies were ingested, and no sentiment "
            "observations were created."
        ),
        (
            "Benchmark thread IDs are evaluation labels loaded after coverage derivation; they are "
            "not inputs to scan planning, author selection, parsing, or validation."
        ),
    )
    return DeNovoCensusResult(
        generated_at=generated_at,
        seasons=season_tuple,
        request_budget_maximum=client.budget_maximum,
        requests_attempted=client.requests_attempted + external_spine_retrievals,
        reddit_requests_attempted=reddit_probe_count,
        spine_requests_attempted=1 + external_spine_retrievals,
        denominators=denominators,
        spine_artifact=spine_artifact,
        spine_matches=tuple(spine_matches),
        probes=tuple(probes),
        scan_units=tuple(scan_units),
        author_discoveries=tuple(author_discoveries),
        candidates=candidates_tuple,
        assessments=assessments_tuple,
        coverage=tuple(coverage),
        missingness=tuple(missingness),
        benchmark_comparisons=tuple(comparisons),
        derivation_lineage=tuple(lineage),
        limitations=limitations,
    )


def summary_payload(result: DeNovoCensusResult) -> dict[str, Any]:
    state_counts = Counter(row.state.value for row in result.coverage)
    comparison = result.benchmark_comparisons
    return {
        "schema_version": 1,
        "generated_at": result.generated_at.isoformat(),
        "seasons": list(result.seasons),
        "request_budget_maximum": result.request_budget_maximum,
        "requests_attempted": result.requests_attempted,
        "reddit_requests_attempted": result.reddit_requests_attempted,
        "spine_requests_attempted": result.spine_requests_attempted,
        "denominator_match_count": sum(row.expected_match_count for row in result.denominators),
        "fixture_spine_rows": len(result.spine_matches),
        "probe_count": len(result.probes),
        "scan_unit_count": len(result.scan_units),
        "candidate_count": len(result.candidates),
        "assessment_count": len(result.assessments),
        "coverage_rows": len(result.coverage),
        "coverage_state_counts": dict(sorted(state_counts.items())),
        "season_state_counts": {
            str(season): dict(
                sorted(Counter(row.state.value for row in result.coverage if row.season == season).items())
            )
            for season in result.seasons
        },
        "authors": {str(row.season): row.selected_author for row in result.author_discoveries},
        "benchmark_evaluation": {
            "rows": len(comparison),
            "benchmark_observed": sum(row.benchmark_thread_observed for row in comparison),
            "benchmark_validated": sum(row.benchmark_thread_validated for row in comparison),
            "prior_benchmark_conditioned_rediscovered": 13,
            "prior_benchmark_conditioned_rows": 22,
            "comparison_caution": (
                "Counts answer different questions. Prior 13/22 used benchmark IDs/windows as scan targets; "
                "this de novo count evaluates independent discovery afterward and is not a "
                "like-for-like completeness claim."
            ),
        },
        "limitations": list(result.limitations),
    }


def _json_default(value: Any) -> str:
    if isinstance(value, datetime | date):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> Path:
    text = "".join(
        json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n"
        for row in rows
    )
    return write_artifact_text(path, text)


def write_denovo_outputs(result: DeNovoCensusResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "spine": output_dir / "fixture-spine.jsonl",
        "probes": output_dir / "http-probes.jsonl",
        "scan_units": output_dir / "scan-units.jsonl",
        "author_discovery": output_dir / "author-discovery.jsonl",
        "candidates": output_dir / "thread-candidates.jsonl",
        "assessments": output_dir / "candidate-assessments.jsonl",
        "coverage": output_dir / "coverage.jsonl",
        "missingness": output_dir / "missingness.jsonl",
        "benchmark_comparison": output_dir / "benchmark-comparison.jsonl",
        "derivation_lineage": output_dir / "derivation-lineage.jsonl",
        "denominators": output_dir / "denominators.json",
        "summary": output_dir / "summary.json",
    }
    paths["spine"] = _write_jsonl(paths["spine"], [row.model_dump(mode="json") for row in result.spine_matches])
    paths["probes"] = _write_jsonl(paths["probes"], [row.model_dump(mode="json") for row in result.probes])
    paths["scan_units"] = _write_jsonl(paths["scan_units"], [row.model_dump(mode="json") for row in result.scan_units])
    paths["author_discovery"] = _write_jsonl(
        paths["author_discovery"], [row.model_dump(mode="json") for row in result.author_discoveries]
    )
    paths["candidates"] = _write_jsonl(paths["candidates"], [row.model_dump(mode="json") for row in result.candidates])
    paths["assessments"] = _write_jsonl(
        paths["assessments"], [row.model_dump(mode="json") for row in result.assessments]
    )
    paths["coverage"] = _write_jsonl(paths["coverage"], [row.model_dump(mode="json") for row in result.coverage])
    paths["missingness"] = _write_jsonl(
        paths["missingness"], [row.model_dump(mode="json") for row in result.missingness]
    )
    paths["benchmark_comparison"] = _write_jsonl(
        paths["benchmark_comparison"], [row.model_dump(mode="json") for row in result.benchmark_comparisons]
    )
    paths["derivation_lineage"] = _write_jsonl(
        paths["derivation_lineage"], [row.model_dump(mode="json") for row in result.derivation_lineage]
    )
    paths["denominators"] = write_artifact_text(
        paths["denominators"],
        json.dumps([row.model_dump(mode="json") for row in result.denominators], indent=2) + "\n",
    )
    paths["summary"] = write_artifact_text(
        paths["summary"],
        json.dumps(summary_payload(result), indent=2, default=_json_default) + "\n",
    )
    return paths


def build_live_client(
    *, max_requests: int, store: CompressedArtifactStore, timeout_seconds: float = 30.0
) -> tuple[CapturedHttpClient, httpx.Client]:
    if max_requests <= 0:
        raise ValueError("max_requests must be positive")
    http_client = httpx.Client(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT},
    )
    return CapturedHttpClient(client=http_client, budget=RequestBudget(max_requests), store=store), http_client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run bounded de novo IPL Reddit thread discovery")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seasons", default=",".join(str(year) for year in TARGET_SEASONS))
    parser.add_argument("--max-requests", type=int, default=60)
    parser.add_argument(
        "--benchmark-targets",
        type=Path,
        default=Path("docs/research/reddit-thread-census-all-season-benchmarks/reddit-thread-census-targets.json"),
    )
    parser.add_argument("--spine-fallback-zip", type=Path, default=None)
    args = parser.parse_args(argv)
    seasons = tuple(int(part.strip()) for part in args.seasons.split(",") if part.strip())
    store = CompressedArtifactStore(args.output_dir)
    client, http_client = build_live_client(max_requests=args.max_requests, store=store)
    try:
        result = run_denovo_census(
            seasons=seasons,
            client=client,
            generated_at=datetime.now(UTC),
            benchmark_targets_path=args.benchmark_targets,
            spine_fallback_zip_path=args.spine_fallback_zip,
        )
    finally:
        http_client.close()
    paths = write_denovo_outputs(result, args.output_dir)
    print(
        json.dumps({"requests_attempted": result.requests_attempted, "summary": str(paths["summary"])}, sort_keys=True)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
