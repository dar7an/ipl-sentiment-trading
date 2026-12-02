"""Author-era-informed IPL Reddit thread-container census.

This module is deliberately not de novo discovery. It uses documented author-era
priors to choose canonical r/Cricket author scans, then validates every candidate
against an independent immutable Cricsheet fixture spine. Benchmark thread IDs
and prior de novo coverage rows are evaluation labels loaded only after coverage
has been derived. No comment endpoint is called and no comment body is ingested.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import time
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import (
    read_artifact_text,
    verify_compressed_artifact,
    write_artifact_text,
)
from ipl_sentiment_trading.provenance.reddit_census import (
    ARCTIC_SHIFT_BASE_URL,
    POST_FIELDS,
    USER_AGENT,
    RequestBudget,
    RequestBudgetExhausted,
    _int_or_none,
    _timestamp_from_epoch,
    parse_match_thread_title,
    structural_denominator_for_season,
)
from ipl_sentiment_trading.provenance.reddit_denovo_census import (
    AssessmentStatus,
    CapturedHttpClient,
    CapturedHttpProbe,
    CompressedArtifactStore,
    DeNovoDiscoveryState,
    DeNovoThreadCandidate,
    FixtureSpineMatch,
    assess_candidate_against_fixture,
    extract_fixture_spine,
    fixture_stage,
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

AUTHOR_ERA_SOURCE_ID = "arctic_shift.reddit_api.author_era_informed_census"
CRICSHEET_SPINE_SOURCE_ID = "cricsheet.ipl_json.fixture_spine"
TARGET_SEASONS = tuple(range(2016, 2027))
POST_SCAN_LIMIT = 100
AUTHOR_ERA_AUDIT_PATH = "docs/research/source_audits/2026-12-02-reddit-sentiment-provenance-audit.md"
DEFAULT_SPINE_RAW_ARTIFACT = Path(
    "docs/research/reddit-thread-census-denovo-2016-2026/raw/"
    "46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495.bin.gz"
)
DEFAULT_SPINE_PROBE_ARTIFACT = Path(
    "docs/research/reddit-thread-census-denovo-2016-2026/http-probes.jsonl.gz"
)
DEFAULT_BENCHMARK_TARGETS = Path(
    "docs/research/reddit-thread-census-all-season-benchmarks/reddit-thread-census-targets.json"
)
DEFAULT_DENOVO_COVERAGE = Path("docs/research/reddit-thread-census-denovo-2016-2026/coverage.jsonl.gz")

# Documented author eras. These are scan priors only; they never validate a thread.
ERA_AUTHORS: dict[int, tuple[str, ...]] = {
    2016: ("rCricketBot",),
    2017: ("CricinfoBot",),
    2018: ("CricinfoBot",),
    2019: ("CricketMatchBot",),
    2020: ("CricketMatchBot",),
    2021: ("CricketMatchBot",),
    2022: ("CricketMatchBot",),
    2023: ("CricketMatchBot",),
    2024: ("CricketMatchBot",),
    2025: ("cricket-match",),
    2026: ("cricket-match",),
}
MIXED_MANUAL_AUTHOR_SEASONS = {2017}


class AuthorEraScanUnitStatus(StrEnum):
    COMPLETED = "completed"
    TRUNCATED_SPLIT = "truncated-split"
    TRUNCATED_TERMINAL = "truncated-terminal"
    FAILED_SPLIT = "failed-split"
    FAILED_TERMINAL = "failed-terminal"
    NOT_RUN_BUDGET = "not-run-budget"


class AuthorEraScanKind(StrEnum):
    ERA_AUTHOR_SEASON = "era-author-season"
    MIXED_OPENING_SUBREDDIT = "mixed-opening-subreddit"
    OBSERVED_MANUAL_AUTHOR_SEASON = "observed-manual-author-season"
    SUPPLEMENTAL_AUTHOR_SEASON = "supplemental-author-season"
    UNRESOLVED_SUBREDDIT_DAYTIME = "unresolved-subreddit-daytime"
    SUPPLEMENTAL_UNRESOLVED_SUBREDDIT_DAYTIME = "supplemental-unresolved-subreddit-daytime"


class AuthorEraScanUnitRecord(ProvenanceModel):
    schema_version: int = 1
    scan_unit_id: str
    season: int
    scan_kind: AuthorEraScanKind
    author: str | None = None
    window_start: AwareDatetime
    window_end: AwareDatetime
    depth: int
    status: AuthorEraScanUnitStatus
    probe_ids: tuple[str, ...] = ()
    parent_scan_unit_id: str | None = None
    supersedes_scan_unit_ids: tuple[str, ...] = ()
    returned_post_count: int = Field(default=0, ge=0)
    detail: str = ""

    @model_validator(mode="after")
    def validate_window(self) -> AuthorEraScanUnitRecord:
        if self.window_end <= self.window_start:
            raise ValueError("scan window end must be after start")
        return self


class AuthorEraPlanRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    era_authors: tuple[str, ...]
    mixed_manual_authorship: bool
    opening_subreddit_scan_used: bool
    observed_manual_authors_scanned: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = (AUTHOR_ERA_AUDIT_PATH,)
    rationale: str


class AuthorEraThreadCandidate(ProvenanceModel):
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
    scan_unit_ids: tuple[str, ...]
    title_is_match_thread: bool
    parsed_match_number: int | None
    parsed_stage: str | None
    parsed_teams: tuple[str, ...]
    title_ipl_evidence: bool


class AuthorEraCandidateAssessment(ProvenanceModel):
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


class AuthorEraCoverageRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    state: DeNovoDiscoveryState
    fixture_date: date | None = None
    teams: tuple[str, ...] = ()
    match_number: int | None = None
    stage: str | None = None
    era_authors: tuple[str, ...] = ()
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


class AuthorEraBenchmarkComparisonRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    target_label: str
    benchmark_thread_id: str
    benchmark_thread_observed: bool
    benchmark_thread_validated: bool
    author_era_state: DeNovoDiscoveryState
    validated_thread_ids: tuple[str, ...] = ()
    ambiguous_thread_ids: tuple[str, ...] = ()
    unvalidated_thread_ids: tuple[str, ...] = ()
    evaluation_input_artifact: str
    note: str


class DeNovoCoverageComparisonRecord(ProvenanceModel):
    schema_version: int = 1
    season: int
    match_key: str
    author_era_state: DeNovoDiscoveryState
    de_novo_state: str
    author_era_validated_thread_ids: tuple[str, ...] = ()
    de_novo_validated_thread_ids: tuple[str, ...] = ()
    validated_thread_id_intersection: tuple[str, ...] = ()
    both_validated_rows: bool
    author_era_only_validated_row: bool
    de_novo_only_validated_row: bool
    evaluation_input_artifact: str
    note: str


class AuthorEraDerivationLineageRecord(ProvenanceModel):
    schema_version: int = 1
    derivation_id: str
    derivation_name: str
    derivation_version: str
    derived_at: AwareDatetime
    output_type: str
    output_id: str
    input_probe_ids: tuple[str, ...] = ()
    input_scan_unit_ids: tuple[str, ...] = ()
    input_candidate_ids: tuple[str, ...] = ()
    input_assessment_ids: tuple[str, ...] = ()
    input_spine_payload_sha256s: tuple[str, ...] = ()
    input_artifact_ids: tuple[str, ...] = ()
    notes: str = ""


class AuthorEraCensusResult(ProvenanceModel):
    schema_version: int = 1
    generated_at: AwareDatetime
    seasons: tuple[int, ...]
    request_budget_maximum: int
    targeted_http_requests_attempted: int
    reddit_post_requests_attempted: int
    spine_requests_attempted: int
    denominators: tuple[MatchCoverageDenominator, ...]
    spine_artifact: ArtifactRef | None
    spine_matches: tuple[FixtureSpineMatch, ...]
    probes: tuple[CapturedHttpProbe, ...]
    scan_units: tuple[AuthorEraScanUnitRecord, ...]
    author_era_plans: tuple[AuthorEraPlanRecord, ...]
    candidates: tuple[AuthorEraThreadCandidate, ...]
    assessments: tuple[AuthorEraCandidateAssessment, ...]
    coverage: tuple[AuthorEraCoverageRecord, ...]
    missingness: tuple[MissingnessRecord, ...]
    benchmark_comparisons: tuple[AuthorEraBenchmarkComparisonRecord, ...]
    denovo_comparisons: tuple[DeNovoCoverageComparisonRecord, ...]
    derivation_lineage: tuple[AuthorEraDerivationLineageRecord, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class ScanSpec:
    season: int
    scan_kind: AuthorEraScanKind
    author: str | None
    start: datetime
    end: datetime


class PacedCapturedHttpClient(CapturedHttpClient):
    """Captured client with optional minimum spacing between transport attempts."""

    def __init__(self, *args: Any, min_interval_seconds: float = 0.0, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._min_interval_seconds = min_interval_seconds
        self._last_transport_monotonic: float | None = None

    def get(self, **kwargs: Any) -> tuple[CapturedHttpProbe, tuple[dict[str, Any], ...], bytes | None]:
        if self._min_interval_seconds > 0 and self._last_transport_monotonic is not None:
            elapsed = time.monotonic() - self._last_transport_monotonic
            if elapsed < self._min_interval_seconds:
                time.sleep(self._min_interval_seconds - elapsed)
        self._last_transport_monotonic = time.monotonic()
        return super().get(**kwargs)


def _utc_day(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time(), tzinfo=UTC)


def build_author_era_posts_search_url(
    *,
    after: datetime,
    before: datetime,
    subreddit: str = "Cricket",
    author: str | None = None,
    limit: int = POST_SCAN_LIMIT,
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


def probe_author_era_posts_window(
    client: CapturedHttpClient,
    *,
    season: int,
    after: datetime,
    before: datetime,
    purpose: str,
    author: str | None = None,
) -> tuple[CapturedHttpProbe, tuple[dict[str, Any], ...]]:
    exact_url, params = build_author_era_posts_search_url(after=after, before=before, author=author)
    probe, payload_objects, _ = client.get(
        exact_url=exact_url,
        query_params=params,
        purpose=purpose,
        endpoint_kind="reddit-posts-search",
        season=season,
        source_id=AUTHOR_ERA_SOURCE_ID,
        artifact_id_prefix="reddit-author-era-response",
        expect_json_data=True,
        requested_limit=POST_SCAN_LIMIT,
    )
    return probe, payload_objects


def scan_unit_id_for(
    *,
    season: int,
    scan_kind: AuthorEraScanKind,
    author: str | None,
    start: datetime,
    end: datetime,
    depth: int,
) -> str:
    return sha256_text(
        (
            "author-era-scan-unit",
            str(season),
            scan_kind.value,
            author or "<subreddit>",
            start.isoformat(),
            end.isoformat(),
            str(depth),
        )
    )


def scan_posts_windows(
    *,
    client: CapturedHttpClient,
    spec: ScanSpec,
) -> tuple[list[AuthorEraScanUnitRecord], list[CapturedHttpProbe], list[tuple[dict[str, Any], str, str]]]:
    scan_units: list[AuthorEraScanUnitRecord] = []
    probes: list[CapturedHttpProbe] = []
    occurrences: list[tuple[dict[str, Any], str, str]] = []

    def scan_window(start: datetime, end: datetime, depth: int, parent_id: str | None) -> AuthorEraScanUnitRecord:
        scan_unit_id = scan_unit_id_for(
            season=spec.season,
            scan_kind=spec.scan_kind,
            author=spec.author,
            start=start,
            end=end,
            depth=depth,
        )
        try:
            probe, payload_objects = probe_author_era_posts_window(
                client,
                season=spec.season,
                after=start,
                before=end,
                author=spec.author,
                purpose=(
                    f"author-era {spec.scan_kind.value} metadata-only post scan"
                    + (f" for u/{spec.author}" if spec.author else " for r/Cricket")
                ),
            )
        except RequestBudgetExhausted:
            unit = AuthorEraScanUnitRecord(
                scan_unit_id=scan_unit_id,
                season=spec.season,
                scan_kind=spec.scan_kind,
                author=spec.author,
                window_start=start,
                window_end=end,
                depth=depth,
                status=AuthorEraScanUnitStatus.NOT_RUN_BUDGET,
                parent_scan_unit_id=parent_id,
                detail="request budget exhausted before this scan unit reached transport",
            )
            scan_units.append(unit)
            return unit

        probes.append(probe)
        for payload in payload_objects:
            occurrences.append((payload, probe.probe_id, scan_unit_id))

        timeout_failure = probe.status_code == 422 and "timeout" in probe.api_error.lower()
        should_split = probe.potential_truncation or (timeout_failure and depth < 1)
        if should_split and end - start > timedelta(days=1):
            midpoint = start + (end - start) / 2
            status = (
                AuthorEraScanUnitStatus.TRUNCATED_SPLIT
                if probe.potential_truncation
                else AuthorEraScanUnitStatus.FAILED_SPLIT
            )
            detail = (
                "response equaled the explicit limit, so the window was split conservatively"
                if probe.potential_truncation
                else "HTTP 422 timeout body was retained and the window was split narrower once"
            )
            unit = AuthorEraScanUnitRecord(
                scan_unit_id=scan_unit_id,
                season=spec.season,
                scan_kind=spec.scan_kind,
                author=spec.author,
                window_start=start,
                window_end=end,
                depth=depth,
                status=status,
                probe_ids=(probe.probe_id,),
                parent_scan_unit_id=parent_id,
                returned_post_count=probe.returned_payload_count,
                detail=detail,
            )
            scan_units.append(unit)
            scan_window(start, midpoint, depth + 1, scan_unit_id)
            scan_window(midpoint, end, depth + 1, scan_unit_id)
            return unit

        if probe.potential_truncation:
            status = AuthorEraScanUnitStatus.TRUNCATED_TERMINAL
            detail = "window of one day or less still equaled the explicit limit; negative coverage remains unresolved"
        elif probe.ok:
            status = AuthorEraScanUnitStatus.COMPLETED
            detail = "bounded scan completed below the explicit response limit"
        else:
            status = AuthorEraScanUnitStatus.FAILED_TERMINAL
            detail = (
                f"HTTP status={probe.status_code}; api_error={probe.api_error or 'none'}; "
                f"transport_error={probe.transport_error or 'none'}; json_error={probe.json_error or 'none'}"
            )
        unit = AuthorEraScanUnitRecord(
            scan_unit_id=scan_unit_id,
            season=spec.season,
            scan_kind=spec.scan_kind,
            author=spec.author,
            window_start=start,
            window_end=end,
            depth=depth,
            status=status,
            probe_ids=(probe.probe_id,),
            parent_scan_unit_id=parent_id,
            returned_post_count=probe.returned_payload_count,
            detail=detail,
        )
        scan_units.append(unit)
        return unit

    scan_window(spec.start, spec.end, 0, None)
    return scan_units, probes, occurrences


def month_clamped_windows_for_fixture_dates(
    dates: Iterable[date],
    *,
    max_chunk_days: int,
) -> tuple[tuple[datetime, datetime], ...]:
    if max_chunk_days <= 0:
        raise ValueError("max_chunk_days must be positive")
    by_month: dict[tuple[int, int], list[date]] = defaultdict(list)
    for day in dates:
        by_month[(day.year, day.month)].append(day)
    windows: list[tuple[datetime, datetime]] = []
    for _, month_dates in sorted(by_month.items()):
        start = _utc_day(min(month_dates))
        end = _utc_day(max(month_dates)) + timedelta(days=1)
        chunk = timedelta(days=max_chunk_days)
        cursor = start
        while cursor < end:
            chunk_end = min(cursor + chunk, end)
            windows.append((cursor, chunk_end))
            cursor = chunk_end
    return tuple(windows)


def scan_chunk_days_for_author(author: str) -> int:
    if author == "cricket-match":
        return 7
    if author == "CricketMatchBot":
        return 15
    return 32


def analyze_author_era_payload_candidate(
    *,
    payload: dict[str, Any],
    season: int,
    probe_ids: tuple[str, ...],
    artifact_ids: tuple[str, ...],
    scan_unit_ids: tuple[str, ...],
) -> AuthorEraThreadCandidate:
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
    candidate_id = sha256_text(
        ("author-era-thread-candidate", str(season), thread_id or payload_hash[:16], payload_hash)
    )
    normalized_title = title.lower()
    return AuthorEraThreadCandidate(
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
        scan_unit_ids=scan_unit_ids,
        title_is_match_thread=is_match_thread,
        parsed_match_number=parsed_number,
        parsed_stage=parsed_stage,
        parsed_teams=parsed_teams,
        title_ipl_evidence="ipl" in normalized_title or "indian premier league" in normalized_title,
    )


def convert_assessment(assessment: Any) -> AuthorEraCandidateAssessment:
    return AuthorEraCandidateAssessment(
        assessment_id=assessment.assessment_id.replace("denovo", "author-era", 1)
        if assessment.assessment_id.startswith("denovo")
        else assessment.assessment_id,
        candidate_id=assessment.candidate_id,
        thread_id=assessment.thread_id,
        season=assessment.season,
        match_key=assessment.match_key,
        status=assessment.status,
        evidence=assessment.evidence,
        contradictions=assessment.contradictions,
        spine_payload_sha256=assessment.spine_payload_sha256,
        derivation_id=assessment.derivation_id,
    )


def assess_author_era_candidate(
    *,
    candidate: AuthorEraThreadCandidate,
    fixture: FixtureSpineMatch,
    derived_at: datetime,
) -> AuthorEraCandidateAssessment | None:
    # The validator intentionally shared with the de novo prototype: exact UTC
    # calendar date plus complete canonical team pair, with structural contradictions retained.
    proxy_candidate = DeNovoThreadCandidate(
        candidate_id=candidate.candidate_id,
        season=candidate.season,
        thread_id=candidate.thread_id,
        title=candidate.title,
        author=candidate.author,
        subreddit=candidate.subreddit,
        created_utc=candidate.created_utc,
        retrieval_time=candidate.retrieval_time,
        retrieval_time_field=candidate.retrieval_time_field,
        archive_retrieval_lag_seconds=candidate.archive_retrieval_lag_seconds,
        num_comments=candidate.num_comments,
        score_as_of_archive_retrieval=candidate.score_as_of_archive_retrieval,
        url=candidate.url,
        payload_sha256=candidate.payload_sha256,
        payload_fields=candidate.payload_fields,
        discovery_probe_ids=candidate.discovery_probe_ids,
        artifact_ids=candidate.artifact_ids,
        title_is_match_thread=candidate.title_is_match_thread,
        parsed_match_number=candidate.parsed_match_number,
        parsed_stage=candidate.parsed_stage,
        parsed_teams=candidate.parsed_teams,
        title_ipl_evidence=candidate.title_ipl_evidence,
    )
    assessment = assess_candidate_against_fixture(candidate=proxy_candidate, fixture=fixture, derived_at=derived_at)
    if assessment is None:
        return None
    converted = convert_assessment(assessment)
    return converted.model_copy(
        update={
            "assessment_id": sha256_text(
                ("author-era-assessment", candidate.candidate_id, fixture.match_key, fixture.spine_payload_sha256)
            ),
            "derivation_id": sha256_text(
                ("author-era-assessment-derivation", candidate.candidate_id, fixture.match_key, derived_at.isoformat())
            ),
        }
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
        missingness_id=sha256_text(("author-era-missingness", str(season), match_key, reason.value)),
        season=season,
        match_key=match_key,
        facet=ObservationFacet.SENTIMENT_TEXT,
        reason=reason,
        confidence=confidence,
        detail=detail,
        source_id=AUTHOR_ERA_SOURCE_ID,
        observed_at=generated_at,
    )


def _lineage(
    *,
    output_type: str,
    output_id: str,
    generated_at: datetime,
    probe_ids: Iterable[str] = (),
    scan_unit_ids: Iterable[str] = (),
    candidate_ids: Iterable[str] = (),
    assessment_ids: Iterable[str] = (),
    spine_hashes: Iterable[str] = (),
    artifact_ids: Iterable[str] = (),
    notes: str = "",
) -> AuthorEraDerivationLineageRecord:
    probe_tuple = tuple(sorted(set(probe_ids)))
    scan_unit_tuple = tuple(sorted(set(scan_unit_ids)))
    candidate_tuple = tuple(sorted(set(candidate_ids)))
    assessment_tuple = tuple(sorted(set(assessment_ids)))
    spine_tuple = tuple(sorted(set(spine_hashes)))
    artifact_tuple = tuple(sorted(set(artifact_ids)))
    derivation_id = sha256_text(
        (
            "author-era-lineage",
            output_type,
            output_id,
            ",".join(probe_tuple),
            ",".join(scan_unit_tuple),
            ",".join(candidate_tuple),
            ",".join(assessment_tuple),
            ",".join(spine_tuple),
        )
    )
    return AuthorEraDerivationLineageRecord(
        derivation_id=derivation_id,
        derivation_name="reddit-author-era-thread-container-census",
        derivation_version="author-era-1",
        derived_at=generated_at,
        output_type=output_type,
        output_id=output_id,
        input_probe_ids=probe_tuple,
        input_scan_unit_ids=scan_unit_tuple,
        input_candidate_ids=candidate_tuple,
        input_assessment_ids=assessment_tuple,
        input_spine_payload_sha256s=spine_tuple,
        input_artifact_ids=artifact_tuple,
        notes=notes,
    )


def register_reused_spine_zip(
    *,
    zip_bytes: bytes,
    source_artifact: ArtifactRef,
    store: CompressedArtifactStore,
) -> tuple[CapturedHttpProbe, bytes]:
    if not zipfile.is_zipfile(BytesIO(zip_bytes)):
        raise ValueError("reused fixture-spine bytes are not a readable zip archive")
    stored = store.store(
        body=zip_bytes,
        source_id=source_artifact.source_id,
        uri=source_artifact.uri,
        retrieved_at=source_artifact.retrieved_at,
        media_type=source_artifact.media_type,
        artifact_id_prefix="cricsheet-spine-reused-response",
        notes=(
            "Immutable reuse of the previously captured browser-mediated Cricsheet zip; "
            "no fresh HTTP retrieval was invented or performed for this census."
        ),
    )
    body_sha256 = hashlib.sha256(zip_bytes).hexdigest()
    probe = CapturedHttpProbe(
        probe_id=sha256_text(("author-era-reused-spine", source_artifact.artifact_id, body_sha256)),
        purpose="registration of immutable reused independent fixture-spine artifact",
        endpoint_kind="cricsheet-immutable-artifact-reuse",
        exact_url=source_artifact.uri,
        query_params={},
        requested_at=source_artifact.retrieved_at,
        ok=True,
        response_media_type=source_artifact.media_type,
        response_sha256=body_sha256,
        response_byte_size=len(zip_bytes),
        raw_artifact_path=stored.relative_path,
        raw_artifact_sha256=stored.compressed_sha256,
        raw_artifact_byte_size=stored.compressed_byte_size,
        artifact=stored.artifact,
    )
    return probe, zip_bytes


def load_reused_spine_from_denovo(
    *,
    raw_artifact_path: Path,
    probe_artifact_path: Path,
    store: CompressedArtifactStore,
) -> tuple[CapturedHttpProbe, bytes]:
    zip_bytes = gzip.decompress(raw_artifact_path.read_bytes())
    body_sha256 = hashlib.sha256(zip_bytes).hexdigest()
    rows = [json.loads(line) for line in read_artifact_text(probe_artifact_path).splitlines() if line.strip()]
    artifact_payload: dict[str, Any] | None = None
    for row in rows:
        artifact = row.get("artifact")
        if isinstance(artifact, dict) and artifact.get("sha256") == body_sha256:
            artifact_payload = artifact
            break
    if artifact_payload is None:
        raise ValueError("no prior probe artifact metadata matches the reused fixture-spine bytes")
    source_artifact = ArtifactRef.model_validate(artifact_payload)
    return register_reused_spine_zip(zip_bytes=zip_bytes, source_artifact=source_artifact, store=store)


def opening_window_for_fixture(fixture: FixtureSpineMatch) -> tuple[datetime, datetime]:
    # Cricsheet supplies a UTC calendar date but no scheduled-start instant. This
    # broad IPL daytime scan is a census parameter, not benchmark-thread timing.
    start = _utc_day(fixture.fixture_date) + timedelta(hours=10)
    return start, start + timedelta(hours=5)


def exact_opening_authors(
    *,
    fixture: FixtureSpineMatch,
    payloads: Iterable[dict[str, Any]],
    season: int,
) -> tuple[str, ...]:
    fixture_teams = set(fixture.teams)
    authors: set[str] = set()
    for payload in payloads:
        candidate = analyze_author_era_payload_candidate(
            payload=payload,
            season=season,
            probe_ids=(),
            artifact_ids=(),
            scan_unit_ids=(),
        )
        if (
            candidate.title_is_match_thread
            and candidate.created_utc is not None
            and candidate.created_utc.date() == fixture.fixture_date
            and set(candidate.parsed_teams) == fixture_teams
            and candidate.author
        ):
            authors.add(candidate.author)
    return tuple(sorted(authors))


def scan_order_for_seasons(seasons: tuple[int, ...]) -> tuple[int, ...]:
    def priority(season: int) -> tuple[int, int]:
        denominator = structural_denominator_for_season(season)
        return (-denominator.expected_match_count, -season)

    return tuple(sorted(seasons, key=priority))



def load_author_era_scan_state(
    output_dir: Path,
) -> tuple[
    tuple[CapturedHttpProbe, ...],
    tuple[AuthorEraScanUnitRecord, ...],
    tuple[AuthorEraPlanRecord, ...],
    tuple[tuple[dict[str, Any], str, str, int], ...],
]:
    """Load immutable prior scan inputs for a bounded supplemental pass.

    This reloads derived scan-unit/probe indexes plus immutable raw response bodies
    locally. It performs no network access and does not trust benchmark labels as
    scan evidence.
    """
    probes = tuple(
        CapturedHttpProbe.model_validate(json.loads(line))
        for line in read_artifact_text(output_dir / "http-probes.jsonl").splitlines()
        if line.strip()
    )
    scan_units = tuple(
        AuthorEraScanUnitRecord.model_validate(json.loads(line))
        for line in read_artifact_text(output_dir / "scan-units.jsonl").splitlines()
        if line.strip()
    )
    plans = tuple(
        AuthorEraPlanRecord.model_validate(json.loads(line))
        for line in read_artifact_text(output_dir / "author-era-plans.jsonl").splitlines()
        if line.strip()
    )
    scan_unit_by_probe = {
        probe_id: unit.scan_unit_id
        for unit in scan_units
        for probe_id in unit.probe_ids
    }
    occurrences: list[tuple[dict[str, Any], str, str, int]] = []
    for probe in probes:
        if probe.endpoint_kind != "reddit-posts-search" or not probe.ok or not probe.raw_artifact_path:
            continue
        scan_unit_id = scan_unit_by_probe.get(probe.probe_id)
        if scan_unit_id is None or probe.season is None:
            continue
        with gzip.open(output_dir / probe.raw_artifact_path, "rt", encoding="utf-8") as handle:
            body = json.load(handle)
        for payload in body.get("data", []):
            if isinstance(payload, dict):
                occurrences.append((payload, probe.probe_id, scan_unit_id, probe.season))
    reddit_probes = tuple(probe for probe in probes if probe.endpoint_kind == "reddit-posts-search")
    return reddit_probes, scan_units, plans, tuple(occurrences)



def unresolved_row_subreddit_specs(
    coverage_rows: Iterable[dict[str, Any]],
) -> tuple[tuple[ScanSpec, tuple[str, ...]], ...]:
    """Target broad daytime r/Cricket scans at unresolved dated rows.

    These are supplemental completeness probes, not season-wide de novo discovery:
    row selection comes from already-derived missing/unvalidated coverage states and
    fixture-spine dates, never benchmark thread IDs.
    """
    specs: list[tuple[ScanSpec, tuple[str, ...]]] = []
    seen: set[tuple[int, str]] = set()
    for row in coverage_rows:
        if row.get("state") not in {
            DeNovoDiscoveryState.MISSING_NO_THREAD_OBSERVED.value,
            DeNovoDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES.value,
        }:
            continue
        fixture_date_text = row.get("fixture_date")
        season = row.get("season")
        if not fixture_date_text or not isinstance(season, int):
            continue
        key = (season, fixture_date_text)
        if key in seen:
            continue
        seen.add(key)
        fixture_date = date.fromisoformat(fixture_date_text)
        start = _utc_day(fixture_date) + timedelta(hours=10)
        specs.append(
            (
                ScanSpec(
                    season=season,
                    scan_kind=AuthorEraScanKind.UNRESOLVED_SUBREDDIT_DAYTIME,
                    author=None,
                    start=start,
                    end=start + timedelta(hours=5),
                ),
                (),
            )
        )
    return tuple(specs)

def supplemental_specs_for_failed_terminal_units(
    scan_units: Iterable[AuthorEraScanUnitRecord],
) -> tuple[tuple[ScanSpec, tuple[str, ...]], ...]:
    unit_tuple = tuple(scan_units)
    already_superseded = {
        superseded_id for unit in unit_tuple for superseded_id in unit.supersedes_scan_unit_ids
    }
    specs: list[tuple[ScanSpec, tuple[str, ...]]] = []
    for unit in unit_tuple:
        if unit.status != AuthorEraScanUnitStatus.FAILED_TERMINAL or unit.scan_unit_id in already_superseded:
            continue
        scan_kind = (
            AuthorEraScanKind.SUPPLEMENTAL_UNRESOLVED_SUBREDDIT_DAYTIME
            if unit.scan_kind is AuthorEraScanKind.UNRESOLVED_SUBREDDIT_DAYTIME
            else AuthorEraScanKind.SUPPLEMENTAL_AUTHOR_SEASON
        )
        specs.append(
            (
                ScanSpec(
                    season=unit.season,
                    scan_kind=scan_kind,
                    author=unit.author,
                    start=unit.window_start,
                    end=unit.window_end,
                ),
                (unit.scan_unit_id,),
            )
        )
    return tuple(specs)

def run_author_era_census(
    *,
    seasons: tuple[int, ...] | list[int],
    client: CapturedHttpClient,
    generated_at: datetime,
    spine_probe: CapturedHttpProbe,
    spine_zip_bytes: bytes,
    benchmark_targets_path: Path | None = None,
    denovo_coverage_path: Path | None = None,
    initial_probes: tuple[CapturedHttpProbe, ...] = (),
    initial_scan_units: tuple[AuthorEraScanUnitRecord, ...] = (),
    initial_author_era_plans: tuple[AuthorEraPlanRecord, ...] = (),
    initial_payload_occurrences: Iterable[tuple[dict[str, Any], str, str, int]] = (),
    supplemental_scan_specs: Iterable[tuple[ScanSpec, tuple[str, ...]]] = (),
    perform_initial_scans: bool = True,
) -> AuthorEraCensusResult:
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    if spine_probe.artifact is None:
        raise ValueError("spine probe requires an immutable artifact reference")
    season_tuple = tuple(sorted(set(seasons)))
    denominators = tuple(structural_denominator_for_season(season) for season in season_tuple)
    spine_matches = extract_fixture_spine(
        zip_bytes=spine_zip_bytes,
        artifact=spine_probe.artifact,
        seasons=season_tuple,
    )
    spine_by_key = {(row.season, row.match_key): row for row in spine_matches}
    spine_by_season: dict[int, list[FixtureSpineMatch]] = defaultdict(list)
    for row in spine_matches:
        spine_by_season[row.season].append(row)

    probes: list[CapturedHttpProbe] = [spine_probe, *initial_probes]
    scan_units: list[AuthorEraScanUnitRecord] = list(initial_scan_units)
    author_era_plans: list[AuthorEraPlanRecord] = list(initial_author_era_plans)
    lineage: list[AuthorEraDerivationLineageRecord] = []
    payload_occurrences: dict[str, dict[str, Any]] = {}
    payload_probe_ids: dict[str, set[str]] = defaultdict(set)
    payload_artifact_ids: dict[str, set[str]] = defaultdict(set)
    payload_scan_unit_ids: dict[str, set[str]] = defaultdict(set)
    payload_seasons: dict[str, int] = {}
    reddit_probe_count = 0

    probe_by_id: dict[str, CapturedHttpProbe] = {spine_probe.probe_id: spine_probe}
    for probe in initial_probes:
        probe_by_id[probe.probe_id] = probe
    for payload, probe_id, scan_unit_id, season in initial_payload_occurrences:
        payload_hash = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
        payload_occurrences[payload_hash] = payload
        payload_probe_ids[payload_hash].add(probe_id)
        probe = probe_by_id[probe_id]
        if probe.artifact:
            payload_artifact_ids[payload_hash].add(probe.artifact.artifact_id)
        payload_scan_unit_ids[payload_hash].add(scan_unit_id)
        payload_seasons[payload_hash] = season

    def remember_payloads(
        occurrences: Iterable[tuple[dict[str, Any], str, str]],
        *,
        season: int,
        probe_lookup: dict[str, CapturedHttpProbe],
    ) -> None:
        for payload, probe_id, scan_unit_id in occurrences:
            payload_hash = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
            payload_occurrences[payload_hash] = payload
            payload_probe_ids[payload_hash].add(probe_id)
            probe = probe_lookup[probe_id]
            if probe.artifact:
                payload_artifact_ids[payload_hash].add(probe.artifact.artifact_id)
            payload_scan_unit_ids[payload_hash].add(scan_unit_id)
            payload_seasons[payload_hash] = season

    if perform_initial_scans:
        for season in scan_order_for_seasons(season_tuple):
            season_rows = sorted(spine_by_season.get(season, []), key=lambda row: (row.fixture_date, row.match_key))
            era_authors = ERA_AUTHORS.get(season, ())
            observed_manual_authors: tuple[str, ...] = ()
            opening_scan_used = False
            if not season_rows:
                author_era_plans.append(
                    AuthorEraPlanRecord(
                        season=season,
                        era_authors=era_authors,
                        mixed_manual_authorship=season in MIXED_MANUAL_AUTHOR_SEASONS,
                        opening_subreddit_scan_used=False,
                        rationale="No fixture-spine rows existed for this season; no scan units were invented.",
                    )
                )
                continue

            specs: list[ScanSpec] = []
            for author in era_authors:
                windows = month_clamped_windows_for_fixture_dates(
                    (row.fixture_date for row in season_rows),
                    max_chunk_days=scan_chunk_days_for_author(author),
                )
                specs.extend(
                    ScanSpec(
                        season=season,
                        scan_kind=AuthorEraScanKind.ERA_AUTHOR_SEASON,
                        author=author,
                        start=start,
                        end=end,
                    )
                    for start, end in windows
                )

            opening = next((row for row in season_rows if row.match_number == 1), season_rows[0])
            if season in MIXED_MANUAL_AUTHOR_SEASONS:
                opening_start, opening_end = opening_window_for_fixture(opening)
                opening_spec = ScanSpec(
                    season=season,
                    scan_kind=AuthorEraScanKind.MIXED_OPENING_SUBREDDIT,
                    author=None,
                    start=opening_start,
                    end=opening_end,
                )
                opening_scan_used = True
                # Scan the opening window before author windows so observed manual authors can expand the plan.
                opening_units, opening_probes, opening_occurrences = scan_posts_windows(
                    client=client, spec=opening_spec
                )
                scan_units.extend(opening_units)
                probes.extend(opening_probes)
                reddit_probe_count += len(opening_probes)
                for probe in opening_probes:
                    probe_by_id[probe.probe_id] = probe
                remember_payloads(opening_occurrences, season=season, probe_lookup=probe_by_id)
                manual_authors = tuple(
                    author
                    for author in exact_opening_authors(
                        fixture=opening,
                        payloads=(payload for payload, _, _ in opening_occurrences),
                        season=season,
                    )
                    if author not in era_authors
                )[:2]
                observed_manual_authors = manual_authors
                season_end = max(row.fixture_date for row in season_rows) + timedelta(days=1)
                for author in manual_authors:
                    specs.insert(
                        0,
                        ScanSpec(
                            season=season,
                            scan_kind=AuthorEraScanKind.OBSERVED_MANUAL_AUTHOR_SEASON,
                            author=author,
                            start=_utc_day(opening.fixture_date),
                            end=_utc_day(season_end),
                        ),
                    )

            for spec in specs:
                units, unit_probes, occurrences = scan_posts_windows(client=client, spec=spec)
                scan_units.extend(units)
                probes.extend(unit_probes)
                reddit_probe_count += len(unit_probes)
                for probe in unit_probes:
                    probe_by_id[probe.probe_id] = probe
                remember_payloads(occurrences, season=season, probe_lookup=probe_by_id)

            author_era_plans.append(
                AuthorEraPlanRecord(
                    season=season,
                    era_authors=era_authors,
                    mixed_manual_authorship=season in MIXED_MANUAL_AUTHOR_SEASONS,
                    opening_subreddit_scan_used=opening_scan_used,
                    observed_manual_authors_scanned=observed_manual_authors,
                    rationale=(
                        "Documented author eras were scan priors only. Canonical-author scans used season-month "
                        "windows sized by observed bot verbosity; 2017 additionally used one opening daytime "
                        "subreddit scan because authorship is documented as mixed manual/CricinfoBot. "
                        "No benchmark thread ID was used in scan planning."
                    ),
                )
            )

    for spec, superseded_ids in supplemental_scan_specs:
        units, unit_probes, occurrences = scan_posts_windows(client=client, spec=spec)
        units = [
            unit.model_copy(update={"supersedes_scan_unit_ids": tuple(sorted(set(superseded_ids)))})
            for unit in units
        ]
        scan_units.extend(units)
        probes.extend(unit_probes)
        reddit_probe_count += len(unit_probes)
        for probe in unit_probes:
            probe_by_id[probe.probe_id] = probe
        remember_payloads(occurrences, season=spec.season, probe_lookup=probe_by_id)

    candidates: list[AuthorEraThreadCandidate] = []
    for payload_hash, payload in sorted(payload_occurrences.items()):
        season = payload_seasons[payload_hash]
        candidate = analyze_author_era_payload_candidate(
            payload=payload,
            season=season,
            probe_ids=tuple(sorted(payload_probe_ids[payload_hash])),
            artifact_ids=tuple(sorted(payload_artifact_ids[payload_hash])),
            scan_unit_ids=tuple(sorted(payload_scan_unit_ids[payload_hash])),
        )
        if candidate.title_is_match_thread:
            candidates.append(candidate)
    candidates_tuple = tuple(
        sorted(
            candidates,
            key=lambda row: (row.season, row.created_utc or datetime.max.replace(tzinfo=UTC), row.thread_id),
        )
    )

    assessments: list[AuthorEraCandidateAssessment] = []
    for candidate in candidates_tuple:
        for fixture in spine_by_season.get(candidate.season, []):
            assessment = assess_author_era_candidate(candidate=candidate, fixture=fixture, derived_at=generated_at)
            if assessment is not None:
                assessments.append(assessment)
                lineage.append(
                    _lineage(
                        output_type="candidate-assessment",
                        output_id=assessment.assessment_id,
                        generated_at=generated_at,
                        probe_ids=candidate.discovery_probe_ids,
                        scan_unit_ids=candidate.scan_unit_ids,
                        candidate_ids=(candidate.candidate_id,),
                        assessment_ids=(assessment.assessment_id,),
                        spine_hashes=(fixture.spine_payload_sha256,),
                        artifact_ids=candidate.artifact_ids,
                        notes=(
                            "candidate title/date parsed conservatively and compared with one independent "
                            "fixture-spine row; exact UTC date and complete canonical team pair required"
                        ),
                    )
                )
    assessments_tuple = tuple(assessments)
    assessments_by_key: dict[tuple[int, str], list[AuthorEraCandidateAssessment]] = defaultdict(list)
    candidate_by_id = {candidate.candidate_id: candidate for candidate in candidates_tuple}
    for assessment in assessments_tuple:
        assessments_by_key[(assessment.season, assessment.match_key)].append(assessment)

    scan_units_by_season: dict[int, list[AuthorEraScanUnitRecord]] = defaultdict(list)
    parent_unit_ids = {unit.parent_scan_unit_id for unit in scan_units if unit.parent_scan_unit_id}
    superseded_unit_ids = {
        superseded_id for unit in scan_units for superseded_id in unit.supersedes_scan_unit_ids
    }
    for unit in scan_units:
        scan_units_by_season[unit.season].append(unit)

    coverage: list[AuthorEraCoverageRecord] = []
    missingness: list[MissingnessRecord] = []
    era_by_season = {plan.season: plan.era_authors for plan in author_era_plans}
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
                fixture_day_start = _utc_day(fixture.fixture_date)
                fixture_day_end = fixture_day_start + timedelta(days=1)
                overlapping_units = [
                    unit
                    for unit in scan_units_by_season.get(denominator.season, [])
                    if unit.window_start < fixture_day_end and unit.window_end > fixture_day_start
                ]
                leaf_units = [
                    unit
                    for unit in overlapping_units
                    if unit.scan_unit_id not in parent_unit_ids and unit.scan_unit_id not in superseded_unit_ids
                ]
            else:
                leaf_units = []
            scan_status_counts = dict(sorted(Counter(unit.status.value for unit in leaf_units).items()))
            scan_probe_ids = tuple(sorted({probe_id for unit in leaf_units for probe_id in unit.probe_ids}))
            scan_unit_ids = tuple(sorted(unit.scan_unit_id for unit in leaf_units))
            era_authors = era_by_season.get(denominator.season, ())

            if fixture is None:
                state = DeNovoDiscoveryState.NOT_SCANNED
                reason = MissingnessReason.SOURCE_COVERAGE_NOT_STARTED
                detail = (
                    "No independent fixture-spine row existed for this denominator key; "
                    "no scan inference was made."
                )
                rationale = "structural denominator key lacked a corresponding immutable fixture-spine row"
                confidence = VerificationStatus.UNKNOWN
            elif len(validated_thread_ids) > 1:
                state = DeNovoDiscoveryState.AMBIGUOUS_MATCH_THREAD_CANDIDATES
                reason = MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
                detail = (
                    "Multiple distinct thread containers validated against the same date/team/structure spine. "
                    "The census preserves the ambiguity instead of silently choosing a canonical thread."
                )
                rationale = "multiple validated thread identities for one fixture"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif len(validated_thread_ids) == 1:
                state = DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
                reason = MissingnessReason.NOT_COLLECTED
                detail = (
                    "A thread container validated against independent exact UTC date and complete canonical "
                    "team-pair constraints without structural contradiction. Comment ingestion is outside scope."
                )
                rationale = "exactly one candidate validated by fixture date and complete team spine"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif unvalidated_thread_ids:
                state = DeNovoDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
                reason = MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
                detail = (
                    "One or more candidates shared partial fixture evidence but failed complete conservative "
                    "validation; they are retained without inventing thread identity."
                )
                rationale = "partial candidate evidence did not satisfy date/team/structural validation"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif leaf_units and all(unit.status is AuthorEraScanUnitStatus.COMPLETED for unit in leaf_units):
                state = DeNovoDiscoveryState.MISSING_NO_THREAD_OBSERVED
                reason = MissingnessReason.SOURCE_NOT_FOUND
                detail = (
                    "No validated or partial thread candidate was observed in completed bounded author-era "
                    "probes covering this fixture date. This is missingness inside the explicit scan design, "
                    "not proof that no public Reddit thread existed."
                )
                rationale = "completed bounded scan observed no candidate for this fixture"
                confidence = VerificationStatus.VERIFIED_SOURCE_INSPECTION
            elif leaf_units:
                state = DeNovoDiscoveryState.PARTIAL_SCAN
                reason = MissingnessReason.RETRIEVAL_UNVERIFIED
                detail = (
                    "At least one scan unit covering this fixture failed, hit a terminal truncation boundary, "
                    "or was not run; negative coverage is unresolved."
                )
                rationale = "scan coverage for this fixture was incomplete"
                confidence = VerificationStatus.UNKNOWN
            elif era_authors:
                state = DeNovoDiscoveryState.SCAN_FAILED
                reason = MissingnessReason.RETRIEVAL_UNVERIFIED
                detail = "No scan unit covered this fixture; retrieval coverage is unresolved."
                rationale = "author-era scan did not produce usable coverage for fixture window"
                confidence = VerificationStatus.UNKNOWN
            else:
                state = DeNovoDiscoveryState.NOT_SCANNED
                reason = MissingnessReason.SOURCE_COVERAGE_NOT_STARTED
                detail = "No author-era scan was started for this fixture."
                rationale = "season scan not started"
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
                scan_unit_ids=scan_unit_ids,
                candidate_ids=related_candidates,
                assessment_ids=related_assessments,
                spine_hashes=(fixture.spine_payload_sha256,) if fixture else (),
                artifact_ids=artifact_ids,
                notes=(
                    "coverage state derived from candidate assessments, immutable fixture spine, "
                    "and author-era scan-unit completion status"
                ),
            )
            lineage.append(derivation)
            missingness.append(missing)
            coverage.append(
                AuthorEraCoverageRecord(
                    season=denominator.season,
                    match_key=match_key,
                    state=state,
                    fixture_date=fixture.fixture_date if fixture else None,
                    teams=fixture.teams if fixture else (),
                    match_number=fixture.match_number if fixture else None,
                    stage=fixture_stage(fixture) if fixture else None,
                    era_authors=era_authors,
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

    benchmark_comparisons: list[AuthorEraBenchmarkComparisonRecord] = []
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
            benchmark_comparisons.append(
                AuthorEraBenchmarkComparisonRecord(
                    season=row.season,
                    match_key=row.match_key,
                    target_label=str(target["target_label"]),
                    benchmark_thread_id=benchmark_id,
                    benchmark_thread_observed=benchmark_id in observed_thread_ids,
                    benchmark_thread_validated=benchmark_id in validated_ids,
                    author_era_state=row.state,
                    validated_thread_ids=row.validated_thread_ids,
                    ambiguous_thread_ids=row.ambiguous_thread_ids,
                    unvalidated_thread_ids=row.unvalidated_thread_ids,
                    evaluation_input_artifact=str(benchmark_targets_path),
                    note=(
                        "Evaluation-only comparison. The benchmark ID was loaded after coverage derivation and "
                        "was not used in scan planning, author selection, parsing, or validation."
                    ),
                )
            )

    denovo_comparisons: list[DeNovoCoverageComparisonRecord] = []
    if denovo_coverage_path is not None and denovo_coverage_path.exists():
        denovo_rows = [
            json.loads(line) for line in read_artifact_text(denovo_coverage_path).splitlines() if line.strip()
        ]
        denovo_by_key = {(int(row["season"]), str(row["match_key"])): row for row in denovo_rows}
        for row in coverage:
            prior = denovo_by_key.get((row.season, row.match_key))
            if prior is None:
                continue
            prior_validated = tuple(sorted(prior.get("validated_thread_ids") or ()))
            current_validated = row.validated_thread_ids
            intersection = tuple(sorted(set(prior_validated) & set(current_validated)))
            prior_row_validated = prior.get("state") == DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED.value
            current_row_validated = row.state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
            denovo_comparisons.append(
                DeNovoCoverageComparisonRecord(
                    season=row.season,
                    match_key=row.match_key,
                    author_era_state=row.state,
                    de_novo_state=str(prior.get("state") or ""),
                    author_era_validated_thread_ids=current_validated,
                    de_novo_validated_thread_ids=prior_validated,
                    validated_thread_id_intersection=intersection,
                    both_validated_rows=prior_row_validated and current_row_validated,
                    author_era_only_validated_row=current_row_validated and not prior_row_validated,
                    de_novo_only_validated_row=prior_row_validated and not current_row_validated,
                    evaluation_input_artifact=str(denovo_coverage_path),
                    note=(
                        "Evaluation-only comparison with the existing de novo census. The prior rows were "
                        "loaded after author-era coverage derivation and were not scan-planning evidence."
                    ),
                )
            )

    limitations = (
        (
            "This is author-era-informed discovery, not de novo discovery; documented author eras are scan "
            "priors and no de novo independence is claimed."
        ),
        (
            "Canonical-author scanning does not exhaustively scan arbitrary manual or duplicate authors; 2017 "
            "receives one opening subreddit scan plus observed-manual-author expansion. Supplemental "
            "unresolved-row daytime r/Cricket scans are targeted completeness probes, not exhaustive "
            "manual-author discovery, so unobserved manual authorship remains outside the scan design."
        ),
        (
            "Negative rows mean no candidate was observed inside the explicit scan design; they do not prove "
            "absence from Reddit, r/Cricket, alternate authors, deleted/private content, or other subreddits."
        ),
        (
            "Fixture dates are Cricsheet date-only values. Validation is exact at UTC calendar-date "
            "granularity, not official scheduled-start-instant granularity."
        ),
        (
            "Thread num_comments and score are mutable archive-time diagnostics, not point-in-time "
            "measurements or validation evidence."
        ),
        (
            "Arctic Shift inherits heterogeneous historical Reddit/Pushshift retention and has no "
            "completeness guarantee; retrieval-time metadata is heterogeneous or absent."
        ),
        (
            "No comment endpoints were called, no comment bodies were ingested, and no sentiment observations "
            "were created."
        ),
        (
            "Benchmark thread IDs and prior de novo coverage rows are evaluation labels loaded after coverage "
            "derivation; neither was an input to scan planning, author selection, parsing, or validation."
        ),
        (
            "Reddit user-content licensing, deletion compliance, private/quarantined content, and "
            "retrospective-edit constraints remain unresolved."
        ),
    )
    reddit_probe_count = sum(1 for probe in probes if probe.endpoint_kind == "reddit-posts-search")
    return AuthorEraCensusResult(
        generated_at=generated_at,
        seasons=season_tuple,
        request_budget_maximum=client.budget_maximum,
        targeted_http_requests_attempted=client.requests_attempted,
        reddit_post_requests_attempted=reddit_probe_count,
        spine_requests_attempted=0,
        denominators=denominators,
        spine_artifact=spine_probe.artifact,
        spine_matches=tuple(spine_matches),
        probes=tuple(probes),
        scan_units=tuple(scan_units),
        author_era_plans=tuple(author_era_plans),
        candidates=candidates_tuple,
        assessments=assessments_tuple,
        coverage=tuple(coverage),
        missingness=tuple(missingness),
        benchmark_comparisons=tuple(benchmark_comparisons),
        denovo_comparisons=tuple(denovo_comparisons),
        derivation_lineage=tuple(lineage),
        limitations=limitations,
    )


def summary_payload(result: AuthorEraCensusResult) -> dict[str, Any]:
    state_counts = Counter(row.state.value for row in result.coverage)
    comparison = result.benchmark_comparisons
    denovo = result.denovo_comparisons
    return {
        "schema_version": 1,
        "generated_at": result.generated_at.isoformat(),
        "seasons": list(result.seasons),
        "author_era_informed": True,
        "de_novo_independence_claimed": False,
        "request_budget_maximum": result.request_budget_maximum,
        "targeted_http_requests_attempted": result.targeted_http_requests_attempted,
        "reddit_post_requests_attempted": result.reddit_post_requests_attempted,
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
        "era_authors": {str(row.season): list(row.era_authors) for row in result.author_era_plans},
        "observed_manual_authors": {
            str(row.season): list(row.observed_manual_authors_scanned)
            for row in result.author_era_plans
            if row.observed_manual_authors_scanned
        },
        "benchmark_evaluation": {
            "rows": len(comparison),
            "benchmark_observed": sum(row.benchmark_thread_observed for row in comparison),
            "benchmark_validated": sum(row.benchmark_thread_validated for row in comparison),
            "note": "Benchmark IDs are post-hoc evaluation labels only, not discovery inputs.",
        },
        "de_novo_comparison": {
            "rows": len(denovo),
            "prior_de_novo_validated_rows": sum(
                row.de_novo_state == DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED.value for row in denovo
            ),
            "author_era_validated_rows": sum(
                row.author_era_state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED for row in denovo
            ),
            "both_validated_rows": sum(row.both_validated_rows for row in denovo),
            "author_era_only_validated_rows": sum(row.author_era_only_validated_row for row in denovo),
            "de_novo_only_validated_rows": sum(row.de_novo_only_validated_row for row in denovo),
            "validated_thread_id_intersection_rows": sum(bool(row.validated_thread_id_intersection) for row in denovo),
            "note": "Coverage comparison only; author-era scan used author priors and is not de novo independent.",
        },
        "limitations": list(result.limitations),
    }


def _json_default(value: Any) -> str:
    if isinstance(value, datetime | date):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> Path:
    text = "".join(json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n" for row in rows)
    return write_artifact_text(path, text)


def write_author_era_outputs(result: AuthorEraCensusResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "spine": output_dir / "fixture-spine.jsonl",
        "probes": output_dir / "http-probes.jsonl",
        "scan_units": output_dir / "scan-units.jsonl",
        "author_era_plans": output_dir / "author-era-plans.jsonl",
        "candidates": output_dir / "thread-candidates.jsonl",
        "assessments": output_dir / "candidate-assessments.jsonl",
        "coverage": output_dir / "coverage.jsonl",
        "missingness": output_dir / "missingness.jsonl",
        "benchmark_comparison": output_dir / "benchmark-comparison.jsonl",
        "denovo_comparison": output_dir / "denovo-comparison.jsonl",
        "derivation_lineage": output_dir / "derivation-lineage.jsonl",
        "denominators": output_dir / "denominators.json",
        "summary": output_dir / "summary.json",
    }
    paths["spine"] = _write_jsonl(paths["spine"], [row.model_dump(mode="json") for row in result.spine_matches])
    paths["probes"] = _write_jsonl(paths["probes"], [row.model_dump(mode="json") for row in result.probes])
    paths["scan_units"] = _write_jsonl(paths["scan_units"], [row.model_dump(mode="json") for row in result.scan_units])
    paths["author_era_plans"] = _write_jsonl(
        paths["author_era_plans"], [row.model_dump(mode="json") for row in result.author_era_plans]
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
    paths["denovo_comparison"] = _write_jsonl(
        paths["denovo_comparison"], [row.model_dump(mode="json") for row in result.denovo_comparisons]
    )
    paths["derivation_lineage"] = _write_jsonl(
        paths["derivation_lineage"], [row.model_dump(mode="json") for row in result.derivation_lineage]
    )
    paths["denominators"] = write_artifact_text(
        paths["denominators"], json.dumps([row.model_dump(mode="json") for row in result.denominators], indent=2) + "\n"
    )
    paths["summary"] = write_artifact_text(
        paths["summary"], json.dumps(summary_payload(result), indent=2, default=_json_default) + "\n"
    )
    return paths


def validate_author_era_artifacts(result: AuthorEraCensusResult, output_dir: Path) -> dict[str, Any]:
    raw_dir = output_dir / "raw"
    raw_files = sorted(path for path in raw_dir.iterdir() if path.is_file()) if raw_dir.exists() else []
    referenced = {probe.raw_artifact_path for probe in result.probes if probe.raw_artifact_path}
    failures: list[str] = []
    checked = 0
    for probe in result.probes:
        if not probe.raw_artifact_path:
            continue
        checked += 1
        path = output_dir / probe.raw_artifact_path
        try:
            compressed = path.read_bytes()
            raw = gzip.decompress(compressed)
            if hashlib.sha256(compressed).hexdigest() != probe.raw_artifact_sha256:
                failures.append(f"{probe.probe_id}: compressed hash mismatch")
            if hashlib.sha256(raw).hexdigest() != probe.response_sha256:
                failures.append(f"{probe.probe_id}: uncompressed hash mismatch")
            if len(raw) != probe.response_byte_size:
                failures.append(f"{probe.probe_id}: uncompressed byte-size mismatch")
        except (OSError, ValueError) as exc:
            failures.append(f"{probe.probe_id}: {exc}")
    compressed_verifications = [
        (path, verify_compressed_artifact(path)) for path in sorted(output_dir.glob("*.gz"))
    ]
    benchmark_ids: set[str] = set()
    for row in result.benchmark_comparisons:
        if row.benchmark_thread_id:
            benchmark_ids.add(row.benchmark_thread_id)
    discovery_urls = [
        probe.exact_url
        for probe in result.probes
        if probe.endpoint_kind == "reddit-posts-search"
    ]
    violations = sorted(
        f"{benchmark_id} in {url}"
        for benchmark_id in benchmark_ids
        for url in discovery_urls
        if benchmark_id in url
    )
    return {
        "schema_version": 1,
        "artifact_directory": output_dir.as_posix(),
        "raw_file_count": len(raw_files),
        "referenced_unique_raw_artifact_count": len(referenced),
        "orphaned_raw_artifacts": sorted(
            path.relative_to(output_dir).as_posix()
            for path in raw_files
            if path.relative_to(output_dir).as_posix() not in referenced
        ),
        "probe_hash_checks": {"checked": checked, "failed": len(failures), "failures": failures},
        "benchmark_ids_in_discovery_urls": {
            "benchmark_id_count": len(benchmark_ids),
            "violations": violations,
        },
        "derived_compressed_artifact_checks": {
            "checked": len(compressed_verifications),
            "failed": sum(not verification["valid"] for _, verification in compressed_verifications),
            "files": [path.name for path, _ in compressed_verifications],
            "failures": [
                f"{path.name}: {error}"
                for path, verification in compressed_verifications
                for error in verification["errors"]
            ],
        },
        "notes": [
            "Hash checks verify gzip round-trip integrity for every raw artifact referenced by retained probe records.",
            (
                "Benchmark-ID URL independence is checked only against post-hoc evaluation labels; "
                "no benchmark ID is a scan input."
            ),
        ],
    }


def write_author_era_validation(result: AuthorEraCensusResult, output_dir: Path) -> Path:
    return write_artifact_text(
        output_dir / "artifact-validation.json",
        json.dumps(validate_author_era_artifacts(result, output_dir), indent=2, sort_keys=True) + "\n",
    )


def build_live_client(
    *,
    max_requests: int,
    store: CompressedArtifactStore,
    timeout_seconds: float = 30.0,
    min_interval_seconds: float = 1.1,
) -> tuple[CapturedHttpClient, httpx.Client]:
    if max_requests <= 0:
        raise ValueError("max_requests must be positive")
    http_client = httpx.Client(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT},
    )
    return (
        PacedCapturedHttpClient(
            client=http_client,
            budget=RequestBudget(max_requests),
            store=store,
            min_interval_seconds=min_interval_seconds,
        ),
        http_client,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run author-era-informed IPL Reddit thread-container census")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seasons", default=",".join(str(year) for year in TARGET_SEASONS))
    parser.add_argument("--max-requests", type=int, default=100)
    parser.add_argument("--benchmark-targets", type=Path, default=DEFAULT_BENCHMARK_TARGETS)
    parser.add_argument("--denovo-coverage", type=Path, default=DEFAULT_DENOVO_COVERAGE)
    parser.add_argument("--spine-raw-artifact", type=Path, default=DEFAULT_SPINE_RAW_ARTIFACT)
    parser.add_argument("--spine-probe-artifact", type=Path, default=DEFAULT_SPINE_PROBE_ARTIFACT)
    parser.add_argument("--min-request-interval-seconds", type=float, default=1.1)
    parser.add_argument("--supplement-existing", action="store_true")
    parser.add_argument("--rederive-existing", action="store_true")
    parser.add_argument("--include-unresolved-row-scans", action="store_true")
    args = parser.parse_args(argv)
    if args.supplement_existing and args.rederive_existing:
        parser.error("--supplement-existing and --rederive-existing are mutually exclusive")
    seasons = tuple(int(part.strip()) for part in args.seasons.split(",") if part.strip())
    store = CompressedArtifactStore(args.output_dir)
    spine_probe, zip_bytes = load_reused_spine_from_denovo(
        raw_artifact_path=args.spine_raw_artifact,
        probe_artifact_path=args.spine_probe_artifact,
        store=store,
    )
    initial_probes: tuple[CapturedHttpProbe, ...] = ()
    initial_scan_units: tuple[AuthorEraScanUnitRecord, ...] = ()
    initial_author_era_plans: tuple[AuthorEraPlanRecord, ...] = ()
    initial_payload_occurrences: tuple[tuple[dict[str, Any], str, str, int], ...] = ()
    supplemental_scan_specs: tuple[tuple[ScanSpec, tuple[str, ...]], ...] = ()
    perform_initial_scans = not (args.supplement_existing or args.rederive_existing)
    client, http_client = build_live_client(
        max_requests=args.max_requests,
        store=store,
        min_interval_seconds=args.min_request_interval_seconds,
    )
    if args.supplement_existing or args.rederive_existing:
        (
            initial_probes,
            initial_scan_units,
            initial_author_era_plans,
            initial_payload_occurrences,
        ) = load_author_era_scan_state(args.output_dir)
        if args.supplement_existing:
            supplemental_scan_specs = supplemental_specs_for_failed_terminal_units(initial_scan_units)
        if args.supplement_existing and args.include_unresolved_row_scans:
            coverage_rows = tuple(
                json.loads(line)
                for line in read_artifact_text(args.output_dir / "coverage.jsonl").splitlines()
                if line.strip()
            )
            supplemental_scan_specs += unresolved_row_subreddit_specs(coverage_rows)
        client.seed_requests_attempted(len(initial_probes))
    try:
        result = run_author_era_census(
            seasons=seasons,
            client=client,
            generated_at=datetime.now(UTC),
            spine_probe=spine_probe,
            spine_zip_bytes=zip_bytes,
            benchmark_targets_path=args.benchmark_targets,
            denovo_coverage_path=args.denovo_coverage,
            initial_probes=initial_probes,
            initial_scan_units=initial_scan_units,
            initial_author_era_plans=initial_author_era_plans,
            initial_payload_occurrences=initial_payload_occurrences,
            supplemental_scan_specs=supplemental_scan_specs,
            perform_initial_scans=perform_initial_scans,
        )
    finally:
        http_client.close()
    paths = write_author_era_outputs(result, args.output_dir)
    validation_path = write_author_era_validation(result, args.output_dir)
    print(
        json.dumps(
            {
                "targeted_http_requests_attempted": result.targeted_http_requests_attempted,
                "summary": str(paths["summary"]),
                "artifact_validation": str(validation_path),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
