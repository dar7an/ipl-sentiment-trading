"""Season-wide bounded Reddit comment-provenance sampling pilot.

This module asks a narrow provenance question across IPL seasons 2016-2026:
can an already validated match-thread container return archived comments whose
schema, edit/deletion indicators, retrieval times, and retrieval lags are good
enough for causal point-in-time research? It is not a crawler, not sentiment
ingestion, and not a completeness or licensing clearance.

The privacy boundary is strict: response bodies are parsed transiently and raw
comment bodies, author values, comment IDs, parent IDs, permalinks, and raw
response bytes are never written. Durable artifacts contain exact request
metadata, status/response hashes, schema keys, counts, timestamps, lag fields,
text lengths/hashes, optional offline VADER diagnostics, parent categories, and
ephemeral-HMAC correlation tokens whose key is never persisted.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx
from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import (
    artifact_payload_sha256,
    compressed_path_for,
    load_artifact_index,
    read_artifact_text,
    verify_compressed_artifact,
    write_artifact_index,
    write_artifact_text,
)
from ipl_sentiment_trading.provenance.reddit_census import (
    ARCTIC_SHIFT_BASE_URL,
    USER_AGENT,
    RequestBudget,
    RequestBudgetExhausted,
)
from ipl_sentiment_trading.provenance.reddit_comment_provenance import (
    CommentProvenanceRecord,
    CommentRetrievalProbe,
    EphemeralCommentHasher,
    ParentRelationship,
    ProbeWindow,
    TransientCommentHttpClient,
    ValidatedThreadReference,
    build_comments_search_url,
    derive_comment_record,
    numeric_distribution,
    project_vader_polarity,
    sha256_bytes,
)
from ipl_sentiment_trading.provenance.schemas import ProvenanceModel

ERA_COMMENT_SOURCE_ID = "arctic_shift.reddit_api.season_era_comment_provenance_pilot"
DEFAULT_CENSUS_DIR = Path("docs/research/reddit-thread-census-author-era-2016-2026")
DEFAULT_OUTPUT_DIR = Path("docs/research/reddit-comment-era-provenance-pilot-2016-2026")
DEFAULT_REPORT_PATH = Path("docs/research/2026-12-02-reddit-comment-era-provenance-pilot.md")
DEFAULT_INDEX_PATH = Path("docs/research/artifact-index.jsonl")
PILOT_SEASONS = tuple(range(2016, 2027))
TARGET_ROLES = ("opening", "final")
WINDOW_START_OFFSET_SECONDS = 60 * 60
WINDOW_END_OFFSET_SECONDS = 180 * 60
FIXED_COMMENT_LIMIT = 10
HARD_REQUEST_CAP = 30
MIN_REQUEST_SPACING_SECONDS = 10.0
INITIAL_BACKOFF_SECONDS = 20.0
BACKOFF_MULTIPLIER = 2.0
MAX_BACKOFF_SECONDS = 120.0
MAX_ATTEMPTS_PER_TARGET = 3
MAX_CONSECUTIVE_FAILED_REQUESTS = 3

FORBIDDEN_ARTIFACT_KEYS = {
    "author",
    "author_fullname",
    "body",
    "selftext",
    "comment",
    "comment_id",
    "parent_id",
    "permalink",
    "id",
}


class TargetRole(StrEnum):
    OPENING = "opening"
    FINAL = "final"


class SelectionStatus(StrEnum):
    SELECTED = "selected-validated-thread-observed"
    EXCLUDED = "excluded-no-unambiguous-validated-thread"


class TargetFinalStatus(StrEnum):
    SUCCESS_WITH_PAYLOAD = "successful-response-with-comment-payloads"
    SUCCESS_ZERO_PAYLOAD = "successful-response-zero-comment-payloads-in-fixed-window"
    ENDPOINT_FAILURE = "endpoint-or-response-failure-no-comment-population"
    NOT_REQUESTED = "not-requested-explicit-missingness"
    EXCLUDED = "excluded-before-retrieval"


class InputArtifactReference(ProvenanceModel):
    schema_version: int = 1
    logical_path: str
    compressed_path: str
    uncompressed_sha256: str = Field(min_length=64, max_length=64)
    uncompressed_size_bytes: int = Field(ge=0)


class EraTargetSelectionRow(ProvenanceModel):
    """Denominator-preserving evidence for one opening/final target slot."""

    schema_version: int = 1
    target_slot_id: str
    season: int
    role: TargetRole
    selection_status: SelectionStatus
    match_key: str
    fixture_date: str
    teams: tuple[str, ...]
    denominator_expected_match_count: int = Field(gt=0)
    denominator_key_present: bool
    spine_row_count: int = Field(ge=0)
    spine_payload_sha256: str
    coverage_row_count: int = Field(ge=0)
    coverage_state: str
    coverage_derivation_id: str
    coverage_missingness_id: str
    coverage_rationale: str
    validated_thread_ids: tuple[str, ...]
    validated_candidate_ids: tuple[str, ...]
    unvalidated_thread_ids: tuple[str, ...]
    ambiguous_thread_ids: tuple[str, ...]
    contradictory_thread_ids: tuple[str, ...]
    candidate_row_count: int = Field(ge=0)
    candidate_id: str
    candidate_payload_sha256: str
    candidate_discovery_probe_ids: tuple[str, ...]
    thread_id: str
    thread_created_utc: AwareDatetime | None
    exclusion_reasons: tuple[str, ...]

    @model_validator(mode="after")
    def validate_selection_consistency(self) -> EraTargetSelectionRow:
        if self.selection_status is SelectionStatus.SELECTED and self.exclusion_reasons:
            raise ValueError("selected target slots cannot have exclusion reasons")
        if self.selection_status is SelectionStatus.EXCLUDED and not self.exclusion_reasons:
            raise ValueError("excluded target slots require explicit exclusion reasons")
        return self


class EraValidatedTarget(ProvenanceModel):
    """Privacy-minimized validated thread container selected for one fixed window."""

    schema_version: int = 1
    target_slot_id: str
    season: int
    role: TargetRole
    match_key: str
    fixture_date: str
    thread_id: str
    thread_created_utc: AwareDatetime
    window_start: AwareDatetime
    window_end: AwareDatetime
    window_semantics: str = "half-open [window_start, window_end) in UTC"
    window_start_offset_seconds: int = WINDOW_START_OFFSET_SECONDS
    window_end_offset_seconds: int = WINDOW_END_OFFSET_SECONDS
    coverage_derivation_id: str
    candidate_id: str
    candidate_payload_sha256: str
    candidate_discovery_probe_ids: tuple[str, ...]
    spine_payload_sha256: str

    @model_validator(mode="after")
    def validate_fixed_window(self) -> EraValidatedTarget:
        expected_start = self.thread_created_utc + timedelta(seconds=self.window_start_offset_seconds)
        expected_end = self.thread_created_utc + timedelta(seconds=self.window_end_offset_seconds)
        if self.window_start != expected_start or self.window_end != expected_end:
            raise ValueError("target window must be exactly [created+60m, created+180m)")
        if self.window_end <= self.window_start:
            raise ValueError("target window end must be after start")
        return self


class EraCommentProbe(CommentRetrievalProbe):
    """Comment-retrieval metadata plus machine-readable pacing/retry accounting."""

    schema_version: int = 1
    target_slot_id: str
    role: TargetRole
    request_sequence: int = Field(gt=0)
    attempt_number: int = Field(gt=0)
    is_retry: bool
    retry_of_probe_id: str = ""
    retry_reason: str = ""
    backoff_seconds_required: float = Field(default=0.0, ge=0.0)
    backoff_sleep_seconds_before_request: float = Field(default=0.0, ge=0.0)
    seconds_since_failed_attempt_start: float | None = Field(default=None, ge=0.0)
    pacing_sleep_seconds_before_request: float = Field(default=0.0, ge=0.0)
    seconds_since_prior_request_start: float | None = Field(default=None, ge=0.0)
    request_completed_at: AwareDatetime | None = None
    outcome_category: str


class EraTargetOutcome(ProvenanceModel):
    """Final per-target outcome separating absence from endpoint unavailability."""

    schema_version: int = 1
    target_slot_id: str
    season: int
    role: TargetRole
    match_key: str
    thread_id: str
    final_status: TargetFinalStatus
    request_count: int = Field(ge=0)
    successful_probe_count: int = Field(ge=0)
    failed_probe_count: int = Field(ge=0)
    returned_payload_count: int = Field(ge=0)
    derived_record_count: int = Field(ge=0)
    successful_probe_id: str
    failure_category: str
    missingness_category: str
    explicit_missingness: str
    endpoint_unavailable: bool
    fixed_window_absence_observed: bool


@dataclass(frozen=True)
class BackoffPolicy:
    minimum_spacing_seconds: float = MIN_REQUEST_SPACING_SECONDS
    initial_backoff_seconds: float = INITIAL_BACKOFF_SECONDS
    multiplier: float = BACKOFF_MULTIPLIER
    maximum_backoff_seconds: float = MAX_BACKOFF_SECONDS
    max_attempts_per_target: int = MAX_ATTEMPTS_PER_TARGET
    max_consecutive_failed_requests: int = MAX_CONSECUTIVE_FAILED_REQUESTS

    def __post_init__(self) -> None:
        if self.minimum_spacing_seconds <= 0:
            raise ValueError("minimum request spacing must be positive")
        if self.initial_backoff_seconds < self.minimum_spacing_seconds:
            raise ValueError("initial backoff must be at least the minimum spacing")
        if self.multiplier < 1:
            raise ValueError("backoff multiplier must be at least 1")
        if self.maximum_backoff_seconds < self.initial_backoff_seconds:
            raise ValueError("maximum backoff must be at least the initial backoff")
        if self.max_attempts_per_target <= 0:
            raise ValueError("max attempts per target must be positive")
        if self.max_consecutive_failed_requests <= 0:
            raise ValueError("consecutive failure circuit threshold must be positive")

    def backoff_after_attempt(self, failed_attempt_number: int) -> float:
        if failed_attempt_number <= 0:
            raise ValueError("failed attempt number must be positive")
        delay = self.initial_backoff_seconds * (self.multiplier ** (failed_attempt_number - 1))
        return min(delay, self.maximum_backoff_seconds)


@dataclass(frozen=True)
class RetryPlan:
    target: EraValidatedTarget
    next_attempt_number: int
    earliest_monotonic: float
    backoff_seconds_required: float
    retry_of_probe_id: str
    retry_reason: str
    failed_request_monotonic: float


@dataclass(frozen=True)
class EraPilotResult:
    generated_at: datetime
    input_manifest: tuple[InputArtifactReference, ...]
    selection_rows: tuple[EraTargetSelectionRow, ...]
    targets: tuple[EraValidatedTarget, ...]
    probes: tuple[EraCommentProbe, ...]
    records: tuple[CommentProvenanceRecord, ...]
    outcomes: tuple[EraTargetOutcome, ...]
    season_summaries: tuple[dict[str, Any], ...]
    summary: dict[str, Any]


class RequestPacer:
    """Start-to-start pacing with injectable time for offline tests."""

    def __init__(
        self,
        *,
        policy: BackoffPolicy,
        monotonic: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.policy = policy
        self.monotonic = monotonic
        self.sleeper = sleeper
        self._last_request_start: float | None = None

    def before_request(self, *, earliest_monotonic: float | None = None) -> tuple[float, float, float | None, float]:
        """Sleep as required and return (backoff sleep, pacing sleep, spacing, start)."""

        now = self.monotonic()
        backoff_sleep = 0.0
        if earliest_monotonic is not None and now < earliest_monotonic:
            backoff_sleep = earliest_monotonic - now
            self.sleeper(backoff_sleep)
            now = self.monotonic()
        pacing_sleep = 0.0
        if self._last_request_start is not None:
            elapsed = now - self._last_request_start
            remaining = self.policy.minimum_spacing_seconds - elapsed
            if remaining > 0:
                pacing_sleep = remaining
                self.sleeper(pacing_sleep)
                now = self.monotonic()
        spacing = None if self._last_request_start is None else now - self._last_request_start
        self._last_request_start = now
        return backoff_sleep, pacing_sleep, spacing, now


def load_jsonl_artifact(path: Path) -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(line) for line in read_artifact_text(path).splitlines() if line.strip())


def load_json_artifact(path: Path) -> Any:
    return json.loads(read_artifact_text(path))


def input_artifact_reference(path: Path, *, repo_root: Path) -> InputArtifactReference:
    resolved = compressed_path_for(path)
    uncompressed = read_artifact_text(path).encode("utf-8")
    return InputArtifactReference(
        logical_path=path.as_posix(),
        compressed_path=resolved.as_posix(),
        uncompressed_sha256=sha256_bytes(uncompressed),
        uncompressed_size_bytes=len(uncompressed),
    )


def parse_aware_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def fixed_comment_window(created_utc: datetime) -> ProbeWindow:
    if created_utc.tzinfo is None or created_utc.utcoffset() is None:
        raise ValueError("thread creation time must be timezone-aware")
    return ProbeWindow(
        start=created_utc + timedelta(seconds=WINDOW_START_OFFSET_SECONDS),
        end=created_utc + timedelta(seconds=WINDOW_END_OFFSET_SECONDS),
    )


def _strings(values: Any) -> tuple[str, ...]:
    if not isinstance(values, list | tuple):
        return ()
    return tuple(str(value) for value in values)


def select_era_targets(
    *,
    coverage_path: Path,
    candidates_path: Path,
    spine_path: Path,
    denominators_path: Path,
    seasons: Sequence[int] = PILOT_SEASONS,
) -> tuple[tuple[EraTargetSelectionRow, ...], tuple[EraValidatedTarget, ...]]:
    """Select opening/final targets only from unambiguous validated census rows.

    Benchmark thread IDs and benchmark artifacts are not inputs. The target-slot
    denominator is exactly two role slots per requested season; every excluded
    slot remains as a row with the coverage state and candidate/thread evidence
    that prevented selection.
    """

    coverage_rows = load_jsonl_artifact(coverage_path)
    candidate_rows = load_jsonl_artifact(candidates_path)
    spine_rows = load_jsonl_artifact(spine_path)
    denominator_rows = load_json_artifact(denominators_path)
    if not isinstance(denominator_rows, list):
        raise ValueError("denominators artifact must be a JSON list")
    denominators = {int(row["season"]): row for row in denominator_rows if isinstance(row, dict) and "season" in row}

    selection_rows: list[EraTargetSelectionRow] = []
    selected_targets: list[EraValidatedTarget] = []
    for season in seasons:
        denominator = denominators.get(season)
        if denominator is None:
            raise ValueError(f"season {season} missing from structural denominator artifact")
        denominator_keys = set(_strings(denominator.get("match_keys", ())))
        expected_count = int(denominator.get("expected_match_count") or 0)
        season_spine = [row for row in spine_rows if row.get("season") == season]
        for role in TARGET_ROLES:
            if role == TargetRole.OPENING.value:
                role_spine = [row for row in season_spine if row.get("match_number") == 1]
            else:
                role_spine = [row for row in season_spine if row.get("stage") == "final"]
            spine = role_spine[0] if len(role_spine) == 1 else {}
            match_key = str(spine.get("match_key") or "")
            fixture_date = str(spine.get("fixture_date") or "")
            teams = _strings(spine.get("teams", ()))
            spine_hash = str(spine.get("spine_payload_sha256") or "")
            coverage_matches = [
                row for row in coverage_rows if row.get("season") == season and row.get("match_key") == match_key
            ]
            coverage = coverage_matches[0] if len(coverage_matches) == 1 else {}
            validated_thread_ids = _strings(coverage.get("validated_thread_ids", ()))
            validated_candidate_ids = _strings(coverage.get("validated_candidate_ids", ()))
            unvalidated_thread_ids = _strings(coverage.get("unvalidated_thread_ids", ()))
            ambiguous_thread_ids = _strings(coverage.get("ambiguous_thread_ids", ()))
            contradictory_thread_ids = _strings(coverage.get("contradictory_thread_ids", ()))
            candidate_matches: list[dict[str, Any]] = []
            if len(validated_thread_ids) == 1:
                candidate_matches = [
                    row
                    for row in candidate_rows
                    if row.get("season") == season and row.get("thread_id") == validated_thread_ids[0]
                ]
            candidate = candidate_matches[0] if len(candidate_matches) == 1 else {}
            created_utc = parse_aware_datetime(candidate.get("created_utc"))

            exclusion_reasons: list[str] = []
            if len(role_spine) != 1:
                exclusion_reasons.append("fixture-spine-role-row-not-unique")
            if not match_key or match_key not in denominator_keys:
                exclusion_reasons.append("match-key-absent-from-structural-denominator")
            if len(coverage_matches) != 1:
                exclusion_reasons.append("coverage-row-not-unique")
            if coverage.get("state") != "validated-thread-observed":
                exclusion_reasons.append("coverage-state-not-validated-thread-observed")
            if len(validated_thread_ids) != 1:
                exclusion_reasons.append("validated-thread-identity-not-exactly-one")
            if len(validated_candidate_ids) != 1:
                exclusion_reasons.append("validated-candidate-identity-not-exactly-one")
            if ambiguous_thread_ids or contradictory_thread_ids:
                exclusion_reasons.append("ambiguous-or-contradictory-thread-ids-present")
            if (
                spine_hash
                and coverage.get("spine_payload_sha256")
                and spine_hash != coverage.get("spine_payload_sha256")
            ):
                exclusion_reasons.append("spine-payload-hash-mismatch")
            if len(candidate_matches) != 1:
                exclusion_reasons.append("validated-candidate-row-not-unique")
            elif len(validated_candidate_ids) == 1 and candidate.get("candidate_id") != validated_candidate_ids[0]:
                exclusion_reasons.append("validated-candidate-id-mismatch")
            if created_utc is None:
                exclusion_reasons.append("validated-thread-created-utc-missing-or-invalid")

            target_slot_id = f"ipl-{season}-{role}"
            status = SelectionStatus.EXCLUDED if exclusion_reasons else SelectionStatus.SELECTED
            row = EraTargetSelectionRow(
                target_slot_id=target_slot_id,
                season=season,
                role=TargetRole(role),
                selection_status=status,
                match_key=match_key,
                fixture_date=fixture_date,
                teams=teams,
                denominator_expected_match_count=expected_count,
                denominator_key_present=bool(match_key and match_key in denominator_keys),
                spine_row_count=len(role_spine),
                spine_payload_sha256=spine_hash,
                coverage_row_count=len(coverage_matches),
                coverage_state=str(coverage.get("state") or ""),
                coverage_derivation_id=str(coverage.get("derivation_id") or ""),
                coverage_missingness_id=str(coverage.get("missingness_id") or ""),
                coverage_rationale=str(coverage.get("rationale") or ""),
                validated_thread_ids=validated_thread_ids,
                validated_candidate_ids=validated_candidate_ids,
                unvalidated_thread_ids=unvalidated_thread_ids,
                ambiguous_thread_ids=ambiguous_thread_ids,
                contradictory_thread_ids=contradictory_thread_ids,
                candidate_row_count=len(candidate_matches),
                candidate_id=str(candidate.get("candidate_id") or ""),
                candidate_payload_sha256=str(candidate.get("payload_sha256") or ""),
                candidate_discovery_probe_ids=_strings(candidate.get("discovery_probe_ids", ())),
                thread_id=validated_thread_ids[0] if len(validated_thread_ids) == 1 else "",
                thread_created_utc=created_utc,
                exclusion_reasons=tuple(exclusion_reasons),
            )
            selection_rows.append(row)
            if row.selection_status is SelectionStatus.SELECTED and created_utc is not None:
                window = fixed_comment_window(created_utc)
                selected_targets.append(
                    EraValidatedTarget(
                        target_slot_id=target_slot_id,
                        season=season,
                        role=TargetRole(role),
                        match_key=match_key,
                        fixture_date=fixture_date,
                        thread_id=validated_thread_ids[0],
                        thread_created_utc=created_utc,
                        window_start=window.start,
                        window_end=window.end,
                        coverage_derivation_id=row.coverage_derivation_id,
                        candidate_id=row.candidate_id,
                        candidate_payload_sha256=row.candidate_payload_sha256,
                        candidate_discovery_probe_ids=row.candidate_discovery_probe_ids,
                        spine_payload_sha256=row.spine_payload_sha256,
                    )
                )
    return tuple(selection_rows), tuple(selected_targets)


def target_thread_reference(target: EraValidatedTarget) -> ValidatedThreadReference:
    return ValidatedThreadReference(
        season=target.season,
        match_key=target.match_key,
        thread_id=target.thread_id,
        created_utc=target.thread_created_utc,
        coverage_state="validated-thread-observed",
        coverage_derivation_id=target.coverage_derivation_id,
        candidate_id=target.candidate_id,
        candidate_payload_sha256=target.candidate_payload_sha256,
        candidate_discovery_probe_ids=target.candidate_discovery_probe_ids,
        spine_payload_sha256=target.spine_payload_sha256,
    )


def classify_probe_outcome(probe: CommentRetrievalProbe) -> str:
    if probe.ok:
        return "success-with-payloads" if probe.returned_payload_count else "success-zero-payloads"
    if probe.transport_error:
        if "Timeout" in probe.transport_error or "timed out" in probe.transport_error.lower():
            return "transport-timeout"
        return "transport-error"
    if probe.status_code == 429:
        return "http-429-rate-limited"
    if probe.status_code == 422 and "timeout" in probe.api_error.lower():
        return "api-timeout"
    if probe.status_code is not None and 500 <= probe.status_code < 600:
        return "http-server-error"
    if probe.json_error:
        return "json-decode-error"
    if probe.api_error:
        return "api-error"
    if probe.status_code is not None:
        return "http-non-success-status"
    return "unknown-response-failure"


def is_retryable_outcome(outcome_category: str) -> bool:
    return outcome_category in {"http-429-rate-limited", "api-timeout", "transport-timeout"}


def build_exact_window_url(target: EraValidatedTarget) -> tuple[str, dict[str, str]]:
    return build_comments_search_url(
        thread_id=target.thread_id,
        after=target.window_start,
        before=target.window_end,
        limit=FIXED_COMMENT_LIMIT,
        base_url=ARCTIC_SHIFT_BASE_URL,
        endpoint_kind="arctic-shift-comments-search",
    )


def _target_missingness(
    target: EraValidatedTarget,
    *,
    status: TargetFinalStatus,
    failure_category: str,
    missingness_category: str,
    explicit: str,
    request_count: int = 0,
) -> EraTargetOutcome:
    return EraTargetOutcome(
        target_slot_id=target.target_slot_id,
        season=target.season,
        role=target.role,
        match_key=target.match_key,
        thread_id=target.thread_id,
        final_status=status,
        request_count=request_count,
        successful_probe_count=0,
        failed_probe_count=request_count,
        returned_payload_count=0,
        derived_record_count=0,
        successful_probe_id="",
        failure_category=failure_category,
        missingness_category=missingness_category,
        explicit_missingness=explicit,
        endpoint_unavailable=status is TargetFinalStatus.ENDPOINT_FAILURE,
        fixed_window_absence_observed=False,
    )


def run_era_comment_pilot(
    *,
    targets: tuple[EraValidatedTarget, ...],
    client: TransientCommentHttpClient,
    generated_at: datetime,
    selection_rows: tuple[EraTargetSelectionRow, ...],
    input_manifest: tuple[InputArtifactReference, ...],
    comment_limit: int = FIXED_COMMENT_LIMIT,
    vader_scorer: Callable[[str], dict[str, float]] | None = project_vader_polarity,
    hmac_key: bytes | None = None,
    policy: BackoffPolicy | None = None,
    monotonic: Callable[[], float] = time.monotonic,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] | None = None,
) -> EraPilotResult:
    """Run the bounded pilot, or record explicit missingness when stopping early."""

    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    if comment_limit != FIXED_COMMENT_LIMIT:
        raise ValueError("the cross-era design fixes comment limit at 10")
    pacer = RequestPacer(policy=policy or BackoffPolicy(), monotonic=monotonic, sleeper=sleeper)
    hasher = EphemeralCommentHasher(hmac_key)
    probes: list[EraCommentProbe] = []
    probes_by_target: dict[str, list[EraCommentProbe]] = defaultdict(list)
    retry_plans: dict[str, RetryPlan] = {}
    retirement_reasons: dict[str, str] = {}
    records_by_probe: dict[str, list[CommentProvenanceRecord]] = defaultdict(list)
    consecutive_failed_requests = 0
    circuit_open_reason = ""
    budget_exhausted = False
    request_sequence = 0

    def attempt_target(
        target: EraValidatedTarget,
        *,
        attempt_number: int,
        retry_plan: RetryPlan | None,
    ) -> EraCommentProbe | None:
        nonlocal consecutive_failed_requests, budget_exhausted, request_sequence
        if client.requests_attempted >= client.budget_maximum:
            budget_exhausted = True
            return None
        earliest = retry_plan.earliest_monotonic if retry_plan else None
        backoff_sleep, pacing_sleep, spacing, request_start_monotonic = pacer.before_request(
            earliest_monotonic=earliest
        )
        window = ProbeWindow(start=target.window_start, end=target.window_end)
        try:
            base_probe, payloads = client.get_comment_window(
                thread=target_thread_reference(target),
                window=window,
                limit=comment_limit,
                purpose=(
                    f"fixed half-open +60m/+180m season-era provenance window "
                    f"for {target.target_slot_id}, attempt {attempt_number}"
                ),
                endpoint_kind="arctic-shift-comments-search",
                source_id=ERA_COMMENT_SOURCE_ID,
                base_url=ARCTIC_SHIFT_BASE_URL,
            )
        except RequestBudgetExhausted:
            budget_exhausted = True
            return None
        request_sequence += 1
        outcome = classify_probe_outcome(base_probe)
        completed_clock = (clock or (lambda: datetime.now(UTC)))()
        probe = EraCommentProbe(
            **base_probe.model_dump(),
            target_slot_id=target.target_slot_id,
            role=target.role,
            request_sequence=request_sequence,
            attempt_number=attempt_number,
            is_retry=retry_plan is not None,
            retry_of_probe_id=retry_plan.retry_of_probe_id if retry_plan else "",
            retry_reason=retry_plan.retry_reason if retry_plan else "",
            backoff_seconds_required=retry_plan.backoff_seconds_required if retry_plan else 0.0,
            backoff_sleep_seconds_before_request=backoff_sleep,
            seconds_since_failed_attempt_start=(
                request_start_monotonic - retry_plan.failed_request_monotonic if retry_plan else None
            ),
            pacing_sleep_seconds_before_request=pacing_sleep,
            seconds_since_prior_request_start=spacing,
            request_completed_at=completed_clock,
            outcome_category=outcome,
        )
        probes.append(probe)
        probes_by_target[target.target_slot_id].append(probe)
        if probe.ok:
            consecutive_failed_requests = 0
            retry_plans.pop(target.target_slot_id, None)
            retirement_reasons.pop(target.target_slot_id, None)
            for payload in payloads:
                created = None
                try:
                    created_value = payload.get("created_utc")
                    if isinstance(created_value, int | float) and not isinstance(created_value, bool):
                        created = datetime.fromtimestamp(created_value, tz=UTC)
                    elif isinstance(created_value, str):
                        created = datetime.fromtimestamp(float(created_value), tz=UTC)
                except (ValueError, OSError, OverflowError):
                    created = None
                if created is not None and not (window.start <= created < window.end):
                    continue
                record = derive_comment_record(
                    payload=payload,
                    probe=base_probe,
                    thread=target_thread_reference(target),
                    hasher=hasher,
                    vader_scorer=vader_scorer,
                )
                records_by_probe[probe.probe_id].append(record)
        else:
            consecutive_failed_requests += 1
            if is_retryable_outcome(outcome):
                if attempt_number < policy.max_attempts_per_target:
                    required_backoff = policy.backoff_after_attempt(attempt_number)
                    retry_plans[target.target_slot_id] = RetryPlan(
                        target=target,
                        next_attempt_number=attempt_number + 1,
                        earliest_monotonic=monotonic() + required_backoff,
                        backoff_seconds_required=required_backoff,
                        retry_of_probe_id=probe.probe_id,
                        retry_reason=outcome,
                        failed_request_monotonic=request_start_monotonic,
                    )
                else:
                    retirement_reasons[target.target_slot_id] = "retry-attempts-exhausted"
            else:
                retry_plans.pop(target.target_slot_id, None)
                retirement_reasons[target.target_slot_id] = "non-retryable-response-failure"
        return probe

    # First pass: exactly one planned request per selected target. Retries are
    # deferred so intermittent failures cannot consume the hard cap before the
    # cross-season denominator has had its planned chance.
    for target in targets:
        if consecutive_failed_requests >= policy.max_consecutive_failed_requests:
            circuit_open_reason = "consecutive-failure-circuit-open-during-initial-pass"
            continue
        if client.requests_attempted >= client.budget_maximum:
            budget_exhausted = True
            continue
        attempt_target(target, attempt_number=1, retry_plan=None)

    # Retry only retryable 429/timeout failures, after exponential backoff.
    # The loop intentionally stops entirely if persistent failures trip the
    # circuit or the session-level hard cap is exhausted.
    while retry_plans and not budget_exhausted and consecutive_failed_requests < policy.max_consecutive_failed_requests:
        if client.requests_attempted >= client.budget_maximum:
            budget_exhausted = True
            break
        slot, plan = sorted(
            retry_plans.items(),
            key=lambda item: (item[1].earliest_monotonic, item[1].target.target_slot_id),
        )[0]
        if plan.next_attempt_number > policy.max_attempts_per_target:
            retry_plans.pop(slot, None)
            retirement_reasons[slot] = "retry-attempts-exhausted"
            continue
        probe = attempt_target(plan.target, attempt_number=plan.next_attempt_number, retry_plan=plan)
        if probe is None:
            break
        if slot in retry_plans and retry_plans[slot].retry_of_probe_id == plan.retry_of_probe_id and probe.ok:
            retry_plans.pop(slot, None)
        elif slot in retry_plans and retry_plans[slot].retry_of_probe_id == probe.probe_id:
            # A newer retry plan replaced the old one; keep it for the next round.
            continue
        elif probe.ok or not is_retryable_outcome(probe.outcome_category):
            retry_plans.pop(slot, None)
        elif probe.attempt_number >= policy.max_attempts_per_target:
            retry_plans.pop(slot, None)
            retirement_reasons[slot] = "retry-attempts-exhausted"

    if consecutive_failed_requests >= policy.max_consecutive_failed_requests and not circuit_open_reason:
        circuit_open_reason = "consecutive-failure-circuit-open"

    # Build final target outcomes. Endpoint/transport failure is never called
    # absence; zero payloads are absence only inside the fixed window and only
    # after a successful endpoint response.
    outcomes: list[EraTargetOutcome] = []
    all_records: list[CommentProvenanceRecord] = []
    for target in targets:
        target_probes = probes_by_target.get(target.target_slot_id, [])
        target_records = [record for probe in target_probes for record in records_by_probe.get(probe.probe_id, [])]
        all_records.extend(target_records)
        successful = [probe for probe in target_probes if probe.ok]
        if successful:
            success_probe = successful[-1]
            status = (
                TargetFinalStatus.SUCCESS_WITH_PAYLOAD
                if success_probe.returned_payload_count
                else TargetFinalStatus.SUCCESS_ZERO_PAYLOAD
            )
            outcomes.append(
                EraTargetOutcome(
                    target_slot_id=target.target_slot_id,
                    season=target.season,
                    role=target.role,
                    match_key=target.match_key,
                    thread_id=target.thread_id,
                    final_status=status,
                    request_count=len(target_probes),
                    successful_probe_count=len(successful),
                    failed_probe_count=len(target_probes) - len(successful),
                    returned_payload_count=success_probe.returned_payload_count,
                    derived_record_count=len(target_records),
                    successful_probe_id=success_probe.probe_id,
                    failure_category="",
                    missingness_category="",
                    explicit_missingness="",
                    endpoint_unavailable=False,
                    fixed_window_absence_observed=success_probe.returned_payload_count == 0,
                )
            )
            continue
        if not target_probes:
            category = (
                "not-requested-budget-exhausted"
                if budget_exhausted
                else "not-requested-consecutive-failure-circuit"
                if circuit_open_reason
                else "not-requested-runner-stopped"
            )
            outcomes.append(
                _target_missingness(
                    target,
                    status=TargetFinalStatus.NOT_REQUESTED,
                    failure_category="not-requested",
                    missingness_category=category,
                    explicit="target had no HTTP request because the bounded runner stopped before reaching it",
                )
            )
            continue
        last = target_probes[-1]
        retry_not_run = target.target_slot_id in retry_plans
        reason = retirement_reasons.get(target.target_slot_id, "")
        if retry_not_run:
            missingness = (
                "retry-not-run-budget-exhausted"
                if budget_exhausted
                else "retry-not-run-consecutive-failure-circuit"
                if circuit_open_reason
                else "retry-not-run-runner-stopped"
            )
        elif reason:
            missingness = reason
        else:
            missingness = "request-failed-no-successful-response"
        outcomes.append(
            _target_missingness(
                target,
                status=TargetFinalStatus.ENDPOINT_FAILURE,
                failure_category=last.outcome_category,
                missingness_category=missingness,
                explicit=(
                    "endpoint/response failure is explicit missingness and is not evidence that the fixed "
                    "window lacked comments"
                ),
                request_count=len(target_probes),
            )
        )

    # Excluded selection rows are denominator evidence, not retrieval targets.
    for selection in selection_rows:
        if selection.selection_status is SelectionStatus.EXCLUDED:
            outcomes.append(
                EraTargetOutcome(
                    target_slot_id=selection.target_slot_id,
                    season=selection.season,
                    role=selection.role,
                    match_key=selection.match_key,
                    thread_id=selection.thread_id,
                    final_status=TargetFinalStatus.EXCLUDED,
                    request_count=0,
                    successful_probe_count=0,
                    failed_probe_count=0,
                    returned_payload_count=0,
                    derived_record_count=0,
                    successful_probe_id="",
                    failure_category="no-unambiguous-validated-thread-container",
                    missingness_category="excluded-before-retrieval",
                    explicit_missingness=";".join(selection.exclusion_reasons),
                    endpoint_unavailable=False,
                    fixed_window_absence_observed=False,
                )
            )

    records_tuple = tuple(all_records)
    probes_tuple = tuple(probes)
    outcomes_tuple = tuple(outcomes)
    season_summaries = summarize_by_season(records=records_tuple, probes=probes_tuple, outcomes=outcomes_tuple)
    summary = build_era_summary(
        generated_at=generated_at,
        input_manifest=input_manifest,
        selection_rows=selection_rows,
        targets=targets,
        probes=probes_tuple,
        records=records_tuple,
        outcomes=outcomes_tuple,
        season_summaries=season_summaries,
        budget_exhausted=budget_exhausted,
        circuit_open_reason=circuit_open_reason,
        policy=policy,
    )
    return EraPilotResult(
        generated_at=generated_at,
        input_manifest=input_manifest,
        selection_rows=selection_rows,
        targets=targets,
        probes=probes_tuple,
        records=records_tuple,
        outcomes=outcomes_tuple,
        season_summaries=season_summaries,
        summary=summary,
    )


def _counter_dict(counter: Counter[str]) -> dict[str, int]:
    return dict(sorted((str(key), int(value)) for key, value in counter.items()))


def summarize_population(
    *,
    records: Sequence[CommentProvenanceRecord],
    probes: Sequence[EraCommentProbe],
    outcomes: Sequence[EraTargetOutcome],
) -> dict[str, Any]:
    status_counts = Counter(str(probe.status_code) for probe in probes)
    outcome_counts = Counter(probe.outcome_category for probe in probes)
    schema_counts = Counter(field for record in records for field in record.schema_fields)
    meta_schema_counts = Counter(field for record in records for field in record.meta_schema_fields)
    parent_counts = Counter(record.parent_relationship.value for record in records)
    retrieval_field_counts = Counter(record.archive_retrieval_time_field or "missing" for record in records)
    target_status_counts = Counter(outcome.final_status.value for outcome in outcomes)
    failure_category_counts = Counter(outcome.failure_category for outcome in outcomes if outcome.failure_category)
    missingness_counts = Counter(outcome.missingness_category for outcome in outcomes if outcome.missingness_category)
    return {
        "target_count": len(outcomes),
        "request_count": len(probes),
        "successful_request_count": sum(probe.ok for probe in probes),
        "failed_request_count": sum(not probe.ok for probe in probes),
        "http_status_distribution": _counter_dict(status_counts),
        "request_outcome_distribution": _counter_dict(outcome_counts),
        "target_status_distribution": _counter_dict(target_status_counts),
        "failure_category_distribution": _counter_dict(failure_category_counts),
        "missingness_distribution": _counter_dict(missingness_counts),
        "returned_payload_count": sum(probe.returned_payload_count for probe in probes if probe.ok),
        "derived_record_count": len(records),
        "schema_field_frequency": [
            {"field_name": field, "count": count} for field, count in sorted(schema_counts.items())
        ],
        "meta_schema_field_frequency": [
            {"field_name": field, "count": count} for field, count in sorted(meta_schema_counts.items())
        ],
        "top_level_count": parent_counts[ParentRelationship.TOP_LEVEL.value],
        "reply_count": parent_counts[ParentRelationship.REPLY.value],
        "unknown_parent_count": parent_counts[ParentRelationship.UNKNOWN.value],
        "top_level_fraction": parent_counts[ParentRelationship.TOP_LEVEL.value] / len(records) if records else None,
        "reply_fraction": parent_counts[ParentRelationship.REPLY.value] / len(records) if records else None,
        "edited_count": sum(record.edited_flag for record in records),
        "edited_fraction": sum(record.edited_flag for record in records) / len(records) if records else None,
        "deleted_or_removed_count": sum(record.deleted_or_removed_flag for record in records),
        "deleted_or_removed_fraction": (
            sum(record.deleted_or_removed_flag for record in records) / len(records) if records else None
        ),
        "edit_indicator_present_count": sum(record.edit_indicator_present for record in records),
        "retrieval_time_available_count": sum(record.archive_retrieval_time is not None for record in records),
        "retrieval_time_available_fraction": (
            sum(record.archive_retrieval_time is not None for record in records) / len(records) if records else None
        ),
        "retrieval_time_field_distribution": _counter_dict(retrieval_field_counts),
        "retrieval_lag_seconds_distribution": numeric_distribution(
            record.archive_retrieval_lag_seconds for record in records
        ),
        "second_retrieval_time_available_count": sum(
            record.archive_second_retrieval_time is not None for record in records
        ),
        "second_retrieval_time_available_fraction": (
            sum(record.archive_second_retrieval_time is not None for record in records) / len(records)
            if records
            else None
        ),
        "second_retrieval_lag_seconds_distribution": numeric_distribution(
            record.archive_second_retrieval_lag_seconds for record in records
        ),
        "vader_compound_distribution": numeric_distribution(record.vader_compound for record in records),
        "endpoint_unavailable_target_count": sum(outcome.endpoint_unavailable for outcome in outcomes),
        "fixed_window_absence_target_count": sum(outcome.fixed_window_absence_observed for outcome in outcomes),
    }


def summarize_by_season(
    *,
    records: tuple[CommentProvenanceRecord, ...],
    probes: tuple[EraCommentProbe, ...],
    outcomes: tuple[EraTargetOutcome, ...],
) -> tuple[dict[str, Any], ...]:
    rows = []
    for season in PILOT_SEASONS:
        season_records = [record for record in records if record.season == season]
        season_probes = [probe for probe in probes if probe.season == season]
        season_outcomes = [outcome for outcome in outcomes if outcome.season == season]
        population = summarize_population(records=season_records, probes=season_probes, outcomes=season_outcomes)
        rows.append({"schema_version": 1, "season": season, **population})
    return tuple(rows)


def build_era_summary(
    *,
    generated_at: datetime,
    input_manifest: tuple[InputArtifactReference, ...],
    selection_rows: tuple[EraTargetSelectionRow, ...],
    targets: tuple[EraValidatedTarget, ...],
    probes: tuple[EraCommentProbe, ...],
    records: tuple[CommentProvenanceRecord, ...],
    outcomes: tuple[EraTargetOutcome, ...],
    season_summaries: tuple[dict[str, Any], ...],
    budget_exhausted: bool,
    circuit_open_reason: str,
    policy: BackoffPolicy,
) -> dict[str, Any]:
    overall = summarize_population(records=records, probes=probes, outcomes=outcomes)
    selected_count = sum(row.selection_status is SelectionStatus.SELECTED for row in selection_rows)
    excluded_count = sum(row.selection_status is SelectionStatus.EXCLUDED for row in selection_rows)
    spacing_values = [
        probe.seconds_since_prior_request_start
        for probe in probes
        if probe.seconds_since_prior_request_start is not None
    ]
    retry_count = sum(probe.is_retry for probe in probes)
    causal_verdict = {
        "adequate_for_causal_point_in_time_research_across_2016_2026": False,
        "recommendation": (
            "Do not use this archive sample as causal point-in-time sentiment evidence across the full "
            "2016-2026 IPL panel. Treat any returned comments as bounded surviving-text provenance "
            "diagnostics until thread completeness, deletion/edit compliance, and retrieval-lag "
            "heterogeneity are independently resolved."
        ),
        "reasons": [
            (
                "The pilot is limited to at most the first 10 ascending comments in one fixed two-hour "
                "window per selected thread; it is not complete or representative thread ingestion."
            ),
            (
                "Two of 22 opening/final denominator slots may be excluded before retrieval when census "
                "state is not exactly validated-thread-observed; excluded slots are explicit missingness "
                "and cannot be patched."
            ),
            (
                "Pre-2024 retrieval-time metadata is historically heterogeneous and often has very long "
                "crawl lags, so early deletions/edits are not recoverable."
            ),
            "Mutable scores remain retrieval-time or second-retrieval diagnostics, never point-in-time weights.",
            (
                "Endpoint failures and zero-payload successes are distinct: transport/HTTP/schema "
                "failures never establish absence of comments."
            ),
        ],
    }
    return {
        "schema_version": 1,
        "generated_at": generated_at.isoformat(),
        "source_ids": sorted({probe.source_id for probe in probes}),
        "endpoint_kind": "arctic-shift-comments-search",
        "endpoint_url_path": "/api/comments/search",
        "seasons": list(PILOT_SEASONS),
        "target_slot_denominator": len(selection_rows),
        "selected_target_count": selected_count,
        "excluded_target_count": excluded_count,
        "target_count_if_all_22_slots_validated": 22,
        "fixed_window": {
            "start_offset_seconds_after_thread_creation": WINDOW_START_OFFSET_SECONDS,
            "end_offset_seconds_after_thread_creation": WINDOW_END_OFFSET_SECONDS,
            "semantics": "half-open [start,end) in UTC; endpoint inclusivity is not assumed",
            "limit": FIXED_COMMENT_LIMIT,
            "sort": "asc",
            "representativeness": "first ascending bounded sample only; not complete or representative",
        },
        "request_accounting": {
            "hard_cap": HARD_REQUEST_CAP,
            "requests_attempted": len(probes),
            "planned_primary_requests": len(targets),
            "retry_requests": retry_count,
            "exploratory_probe_requests": 0,
            "budget_exhausted": budget_exhausted,
            "circuit_open_reason": circuit_open_reason,
            "minimum_spacing_seconds_policy": policy.minimum_spacing_seconds,
            "observed_min_seconds_between_request_starts": min(spacing_values) if spacing_values else None,
            "observed_median_seconds_between_request_starts": numeric_distribution(spacing_values)["median"],
            "backoff_policy": {
                "initial_seconds": policy.initial_backoff_seconds,
                "multiplier": policy.multiplier,
                "maximum_seconds": policy.maximum_backoff_seconds,
                "max_attempts_per_target": policy.max_attempts_per_target,
                "max_consecutive_failed_requests": policy.max_consecutive_failed_requests,
            },
        },
        "input_artifacts": [row.model_dump(mode="json") for row in input_manifest],
        "overall": overall,
        "seasons_summary": list(season_summaries),
        "privacy": {
            "raw_comment_bodies_committed": False,
            "comment_author_names_or_ids_committed": False,
            "comment_ids_committed": False,
            "parent_comment_ids_committed": False,
            "comment_permalinks_committed": False,
            "raw_response_bodies_committed": False,
            "hmac_key_committed": False,
            "comment_identity_mode": "ephemeral-hmac-sha256-key-generated-in-process-and-not-retained",
            "schema_field_names_are_metadata_not_content_values": True,
        },
        "endpoint_unavailability_vs_absence": {
            "endpoint_unavailable_target_count": overall["endpoint_unavailable_target_count"],
            "fixed_window_zero_payload_target_count": overall["fixed_window_absence_target_count"],
            "interpretation": (
                "Only a successful HTTP 200 response with a valid empty data list is treated as zero observed "
                "payloads inside the fixed window. HTTP 429, timeouts, transport errors, malformed JSON, API "
                "errors, and non-success statuses are endpoint/retrieval missingness, not comment absence."
            ),
        },
        "causal_provenance_assessment": causal_verdict,
        "negative_results": build_negative_results(outcomes=outcomes, probes=probes),
        "limitations": [
            (
                "The fixed window and limit=10 design supports cross-era provenance comparison only; it "
                "does not estimate thread-complete sentiment or volume."
            ),
            "Exactly-at-limit responses are potentially truncated and are never treated as complete windows.",
            (
                "Archive endpoint window boundary inclusivity is not assumed; intended half-open UTC "
                "windows are enforced during transient derivation."
            ),
            (
                "Response SHA-256 values are integrity evidence for what was retrieved, but raw response "
                "bytes are intentionally not committed, so independent byte-level audit requires a fresh "
                "equivalent retrieval."
            ),
            "HMAC tokens are valid only inside this artifact set because the ephemeral key is not retained.",
            (
                "The pilot does not resolve Reddit licensing, deletion-compliance, "
                "private/quarantined-content, or user-content retention constraints."
            ),
            (
                "Opening/final targets are thread-container samples, not season-wide comment coverage; no "
                "central scientific finding is overturned by this bounded probe."
            ),
        ],
    }


def build_negative_results(
    *,
    outcomes: tuple[EraTargetOutcome, ...],
    probes: tuple[EraCommentProbe, ...],
) -> list[str]:
    negative: list[str] = []
    excluded = [outcome for outcome in outcomes if outcome.final_status is TargetFinalStatus.EXCLUDED]
    if excluded:
        negative.append(
            "Excluded before retrieval: "
            + ", ".join(f"{outcome.target_slot_id} ({outcome.explicit_missingness})" for outcome in excluded)
        )
    endpoint_failures = [outcome for outcome in outcomes if outcome.final_status is TargetFinalStatus.ENDPOINT_FAILURE]
    if endpoint_failures:
        negative.append(
            "Endpoint/response failures preserved as missingness: "
            + ", ".join(f"{outcome.target_slot_id} ({outcome.failure_category})" for outcome in endpoint_failures)
        )
    not_requested = [outcome for outcome in outcomes if outcome.final_status is TargetFinalStatus.NOT_REQUESTED]
    if not_requested:
        negative.append(
            "Targets not requested because the bounded runner stopped: "
            + ", ".join(outcome.target_slot_id for outcome in not_requested)
        )
    statuses = Counter(probe.status_code for probe in probes)
    if statuses.get(429):
        negative.append(f"HTTP 429 rate limiting occurred on {statuses[429]} request(s); this is not comment absence.")
    timeout_count = sum(probe.outcome_category in {"api-timeout", "transport-timeout"} for probe in probes)
    if timeout_count:
        negative.append(f"Timeout-like failures occurred on {timeout_count} request(s); this is not comment absence.")
    if not negative:
        negative.append("No excluded, failed, or unrequested target slots occurred inside this bounded run.")
    return negative


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _jsonl(rows: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n" for row in rows)


def write_json_artifact(path: Path, payload: Any) -> Path:
    return write_artifact_text(
        path,
        json.dumps(payload, indent=2, sort_keys=True, default=_json_default) + "\n",
        force_compress=True,
    )


def write_jsonl_artifact(path: Path, rows: Iterable[dict[str, Any]]) -> Path:
    return write_artifact_text(path, _jsonl(rows), force_compress=True)


def write_era_pilot_outputs(result: EraPilotResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    logical_paths = {
        "input_manifest": output_dir / "input-artifact-manifest.json",
        "target_selection": output_dir / "target-selection.jsonl",
        "validated_targets": output_dir / "validated-targets.jsonl",
        "request_ledger": output_dir / "http-request-ledger.jsonl",
        "comment_records": output_dir / "comment-provenance-records.jsonl",
        "target_outcomes": output_dir / "target-outcomes.jsonl",
        "season_summaries": output_dir / "season-summaries.jsonl",
        "summary": output_dir / "summary.json",
    }
    write_json_artifact(logical_paths["input_manifest"], [row.model_dump(mode="json") for row in result.input_manifest])
    write_jsonl_artifact(
        logical_paths["target_selection"], (row.model_dump(mode="json") for row in result.selection_rows)
    )
    write_jsonl_artifact(logical_paths["validated_targets"], (row.model_dump(mode="json") for row in result.targets))
    write_jsonl_artifact(logical_paths["request_ledger"], (row.model_dump(mode="json") for row in result.probes))
    write_jsonl_artifact(logical_paths["comment_records"], (row.model_dump(mode="json") for row in result.records))
    write_jsonl_artifact(logical_paths["target_outcomes"], (row.model_dump(mode="json") for row in result.outcomes))
    write_jsonl_artifact(logical_paths["season_summaries"], result.season_summaries)
    write_json_artifact(logical_paths["summary"], result.summary)
    return {key: Path(str(path) + ".gz") for key, path in logical_paths.items()}


def scan_payload_for_forbidden_content(value: Any, path: str = "$") -> list[str]:
    """Fail closed on durable keys that would indicate raw/identity retention."""

    problems: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if key_text in FORBIDDEN_ARTIFACT_KEYS:
                problems.append(f"forbidden key {key_text!r} at {path}")
            problems.extend(scan_payload_for_forbidden_content(child, f"{path}.{key_text}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            problems.extend(scan_payload_for_forbidden_content(child, f"{path}[{index}]"))
    return problems


def validate_era_pilot_artifacts(
    output_dir: Path,
    artifact_paths: Iterable[Path],
    *,
    repo_root: Path,
) -> dict[str, Any]:
    """Offline artifact integrity/privacy/input-hash validation; never refetches."""

    results = []
    errors: list[str] = []
    artifact_paths = tuple(artifact_paths)
    for path in artifact_paths:
        verification = verify_compressed_artifact(path)
        results.append(verification)
        errors.extend(f"{path.name}: {error}" for error in verification["errors"])
        try:
            payload_text = read_artifact_text(path)
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name}: cannot read compressed artifact: {exc}")
            continue
        try:
            if path.name.endswith(".jsonl.gz"):
                values = [json.loads(line) for line in payload_text.splitlines() if line.strip()]
            else:
                values = [json.loads(payload_text)]
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: JSON decode failure: {exc}")
            continue
        for value in values:
            errors.extend(f"{path.name}: {problem}" for problem in scan_payload_for_forbidden_content(value))

    raw_dir = output_dir / "raw"
    if raw_dir.exists():
        errors.append("raw response directory exists despite no-raw-retention policy")
    stray_plain = sorted(path.name for path in output_dir.glob("*.json") if not path.name.endswith(".integrity.json"))
    if stray_plain:
        errors.append(f"plain immutable JSON artifacts unexpectedly present: {', '.join(stray_plain)}")

    input_hash_errors: list[str] = []
    manifest_path = output_dir / "input-artifact-manifest.json.gz"
    if manifest_path.exists():
        try:
            manifest = json.loads(read_artifact_text(manifest_path))
            for row in manifest:
                logical = repo_root / row["logical_path"]
                actual = artifact_payload_sha256(logical)
                if actual != row["uncompressed_sha256"]:
                    input_hash_errors.append(f"{row['logical_path']}: uncompressed hash mismatch")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            input_hash_errors.append(f"input manifest validation failed: {exc}")
    errors.extend(input_hash_errors)
    validation = {
        "schema_version": 1,
        "artifact_count": len(results),
        "valid_compressed_artifacts": sum(1 for row in results if row["valid"]),
        "privacy_forbidden_key_scan": "no forbidden keys"
        if not any("forbidden key" in e for e in errors)
        else "failed",
        "raw_response_retention_scan": "no raw directory" if not raw_dir.exists() else "failed",
        "input_artifact_hash_scan": "all exact uncompressed hashes match" if not input_hash_errors else "failed",
        "offline_only": True,
        "valid": not errors,
        "errors": errors,
        "results": results,
    }
    write_json_artifact(output_dir / "artifact-validation.json", validation)
    return validation


def refresh_artifact_index(paths: Iterable[Path], *, repo_root: Path, index_path: Path = DEFAULT_INDEX_PATH) -> None:
    """Update the repository artifact index through the existing artifact-store mechanism."""

    index_path = index_path if index_path.is_absolute() else repo_root / index_path
    existing = [repo_root / row["path"] for row in load_artifact_index(index_path)] if index_path.exists() else []
    by_logical: dict[str, Path] = {}
    for path in [*existing, *paths]:
        compressed_input = compressed_path_for(path)
        compressed = (compressed_input if compressed_input.is_absolute() else repo_root / compressed_input).resolve()
        logical = compressed.with_name(compressed.name[:-3])
        by_logical[logical.as_posix()] = compressed
    write_artifact_index(by_logical.values(), index_path, root=repo_root)


def render_markdown_report(result: EraPilotResult, validation: dict[str, Any]) -> str:
    summary = result.summary
    request_accounting = summary["request_accounting"]
    overall = summary["overall"]
    verdict = summary["causal_provenance_assessment"]
    lines = [
        "# Season-wide Reddit comment-era provenance pilot: 2016-2026",
        "",
        "**Date:** 2026-12-02  ",
        (
            "**Scope:** opening-match and playoff-final validated thread containers from the "
            "author-era census; bounded Arctic Shift `/api/comments/search` probes only. This is not "
            "sentiment ingestion, not a crawler, and not a licensing/deletion-compliance clearance."
        ),
        "",
        "## Conservative verdict",
        "",
        (
            "**Archived comments are not adequate for causal point-in-time sentiment research across the full "
            "2016-2026 IPL panel.** " + verdict["recommendation"]
        ),
        "",
        (
            "This pilot does **not** change the central scientific findings. At most it sharpens "
            "comment-provenance evidence; it does not establish complete thread coverage, original "
            "point-in-time text, deletion/edit completeness, usable point-in-time scores, or "
            "rights-compliant ingestion."
        ),
        "",
        "## Exact denominator and thread selection",
        "",
        "| Measure | Count |",
        "|---|---:|",
        f"| Opening/final target slots across 11 seasons | {summary['target_slot_denominator']} |",
        f"| Selected validated targets | {summary['selected_target_count']} |",
        f"| Excluded target slots | {summary['excluded_target_count']} |",
        f"| Hypothetical count if every slot validated | {summary['target_count_if_all_22_slots_validated']} |",
        "",
        (
            "No benchmark IDs were inputs and no missing row was manually patched. Target slots "
            "required exactly one fixture-spine role row, exactly one coverage row in state "
            "`validated-thread-observed`, exactly one validated thread/candidate identity, matching "
            "spine/candidate hashes, and a valid thread creation timestamp."
        ),
        "",
        "| Slot | State | Evidence |",
        "|---|---|---|",
    ]
    for row in result.selection_rows:
        evidence = (
            f"thread `{row.thread_id}`, candidate `{row.candidate_id[:12]}…`"
            if row.selection_status is SelectionStatus.SELECTED
            else "; ".join(row.exclusion_reasons)
        )
        lines.append(f"| {row.target_slot_id} | {row.selection_status.value} | {evidence} |")
    lines.extend(
        [
            "",
            "## Request accounting",
            "",
            "| Measure | Value |",
            "|---|---:|",
            f"| Hard cap | {request_accounting['hard_cap']} |",
            f"| Planned primary requests | {request_accounting['planned_primary_requests']} |",
            f"| Requests attempted | {request_accounting['requests_attempted']} |",
            f"| Retry requests | {request_accounting['retry_requests']} |",
            f"| Exploratory probe requests | {request_accounting['exploratory_probe_requests']} |",
            f"| Minimum spacing policy, seconds | {request_accounting['minimum_spacing_seconds_policy']} |",
            (
                f"| Observed minimum start spacing, seconds | "
                f"{request_accounting['observed_min_seconds_between_request_starts']} |"
            ),
            f"| Budget exhausted | {request_accounting['budget_exhausted']} |",
            f"| Circuit open | {request_accounting['circuit_open_reason'] or 'no'} |",
            "",
            (
                "Pacing was real time-based spacing after success and failure. Retryable HTTP 429/timeout "
                "outcomes were deferred behind exponential backoff; persistent failure or hard-cap "
                "exhaustion stopped the runner and left explicit missingness. No PullPush or bulk "
                "fallback was mixed into the endpoint population."
            ),
            "",
            "## Exact request URLs and status evidence",
            "",
            "| Seq | Target | Attempt | Status | Outcome | Payloads | Exact URL |",
            "|---:|---|---:|---:|---|---:|---|",
        ]
    )
    for probe in result.probes:
        lines.append(
            "| {seq} | {slot} | {attempt} | {status} | {outcome} | {payloads} | `{url}` |".format(
                seq=probe.request_sequence,
                slot=probe.target_slot_id,
                attempt=probe.attempt_number,
                status=probe.status_code if probe.status_code is not None else "transport-error",
                outcome=probe.outcome_category,
                payloads=probe.returned_payload_count,
                url=probe.exact_url,
            )
        )
    lines.extend(
        [
            "",
            (
                "Machine-readable response SHA-256 values, byte sizes, media types, API/transport/JSON "
                "errors, rate-limit headers, retry lineage, and pacing sleeps are preserved in "
                "`http-request-ledger.jsonl.gz`."
            ),
            "",
            "## Overall results",
            "",
            "| Measure | Count |",
            "|---|---:|",
            f"| Successful requests | {overall['successful_request_count']} |",
            f"| Failed requests | {overall['failed_request_count']} |",
            f"| Returned payload objects | {overall['returned_payload_count']} |",
            f"| Derived privacy-minimized comment records | {overall['derived_record_count']} |",
            f"| Top-level records | {overall['top_level_count']} |",
            f"| Reply records | {overall['reply_count']} |",
            f"| Unknown-parent records | {overall['unknown_parent_count']} |",
            f"| Edited records | {overall['edited_count']} |",
            f"| Deleted/removed records | {overall['deleted_or_removed_count']} |",
            f"| Records with retrieval time | {overall['retrieval_time_available_count']} |",
            f"| Records with second retrieval time | {overall['second_retrieval_time_available_count']} |",
            f"| Targets endpoint-unavailable | {overall['endpoint_unavailable_target_count']} |",
            f"| Targets with successful zero-payload fixed windows | {overall['fixed_window_absence_target_count']} |",
            "",
            "### HTTP status distribution",
            "",
            "| Status | Requests |",
            "|---|---:|",
        ]
    )
    for status, count in overall["http_status_distribution"].items():
        lines.append(f"| {status} | {count} |")
    lines.extend(
        [
            "",
            "### Season retrieval summaries",
            "",
            (
                "| Season | Requests | Successes | Payloads | Records | Retrieval times | Second "
                "retrievals | Retrieval-lag median seconds |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in result.season_summaries:
        lag = row["retrieval_lag_seconds_distribution"]
        lines.append(
            f"| {row['season']} | {row['request_count']} | {row['successful_request_count']} | "
            f"{row['returned_payload_count']} | {row['derived_record_count']} | "
            f"{row['retrieval_time_available_count']} | "
            f"{row['second_retrieval_time_available_count']} | {lag['median']} |"
        )
    lines.extend(["", "## Negative results and explicit missingness", ""])
    for item in summary["negative_results"]:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            (
                "Endpoint unavailability and absence are deliberately distinguished. A successful HTTP "
                "200 with an empty valid data list is the only zero-payload-in-window observation; HTTP "
                "429, timeouts, transport errors, malformed JSON, API errors, and non-success statuses "
                "are retrieval missingness."
            ),
            "",
            "## Privacy and integrity validation",
            "",
            (
                f"Offline validation valid: **{validation['valid']}**. Compressed artifacts valid: "
                f"{validation['valid_compressed_artifacts']}/{validation['artifact_count']}; privacy scan: "
                f"{validation['privacy_forbidden_key_scan']}; raw scan: "
                f"{validation['raw_response_retention_scan']}; input hash scan: "
                f"{validation['input_artifact_hash_scan']}."
            ),
            "",
            (
                "No raw comment bodies, author names/IDs, comment IDs, parent IDs, permalinks, raw "
                "response bodies, or HMAC keys are committed. Schema field names such as `body` or "
                "`author` may occur only as values inside schema-frequency metadata because they describe "
                "payload shape; they are not author/content values."
            ),
            "",
            "## Limitations",
            "",
        ]
    )
    for limitation in summary["limitations"]:
        lines.append(f"- {limitation}")
    lines.extend(
        [
            "",
            "## Machine artifacts",
            "",
            (
                "Immutable deterministic-gzip artifacts are under "
                "`docs/research/reddit-comment-era-provenance-pilot-2016-2026/` and indexed in "
                "`docs/research/artifact-index.jsonl`:"
            ),
            "",
            (
                "- `input-artifact-manifest.json.gz` — exact compressed-input logical paths, uncompressed "
                "SHA-256 values, and sizes"
            ),
            "- `target-selection.jsonl.gz` — all 22 denominator slots, including excluded-row evidence",
            "- `validated-targets.jsonl.gz` — privacy-minimized selected thread containers and fixed half-open windows",
            (
                "- `http-request-ledger.jsonl.gz` — exact URLs/queries, statuses, errors, response "
                "hashes/sizes/counts, retry lineage, and pacing evidence"
            ),
            (
                "- `comment-provenance-records.jsonl.gz` — privacy-minimized per-comment "
                "schema/edit/deletion/retrieval/lag/length/hash/VADER/parent-category records"
            ),
            "- `target-outcomes.jsonl.gz` — final per-target success/failure/missingness categories",
            (
                "- `season-summaries.jsonl.gz` — season-level schema, payload, composition, "
                "deletion/edit, retrieval, and lag summaries"
            ),
            (
                "- `summary.json.gz` — overall summary, request accounting, causal assessment, negative "
                "results, and limitations"
            ),
            "- `artifact-validation.json.gz` — offline integrity/privacy/input-hash validation",
        ]
    )
    return "\n".join(lines) + "\n"


def build_live_client(
    *, max_requests: int = HARD_REQUEST_CAP, timeout_seconds: float = 30.0
) -> tuple[TransientCommentHttpClient, httpx.Client]:
    if max_requests <= 0 or max_requests > HARD_REQUEST_CAP:
        raise ValueError(f"max_requests must be in 1..{HARD_REQUEST_CAP}")
    http_client = httpx.Client(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT},
    )
    return TransientCommentHttpClient(client=http_client, budget=RequestBudget(max_requests)), http_client


def load_inputs_and_select(
    *, census_dir: Path, repo_root: Path
) -> tuple[tuple[InputArtifactReference, ...], tuple[EraTargetSelectionRow, ...], tuple[EraValidatedTarget, ...]]:
    coverage = census_dir / "coverage.jsonl"
    candidates = census_dir / "thread-candidates.jsonl"
    spine = census_dir / "fixture-spine.jsonl"
    denominators = census_dir / "denominators.json"
    manifest = tuple(
        input_artifact_reference(path, repo_root=repo_root) for path in (coverage, candidates, spine, denominators)
    )
    selection_rows, targets = select_era_targets(
        coverage_path=coverage,
        candidates_path=candidates,
        spine_path=spine,
        denominators_path=denominators,
    )
    return manifest, selection_rows, targets


def run_live_pilot(
    *,
    census_dir: Path = DEFAULT_CENSUS_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
    repo_root: Path = Path("."),
    update_index: bool = True,
) -> dict[str, Any]:
    manifest, selection_rows, targets = load_inputs_and_select(census_dir=census_dir, repo_root=repo_root)
    client, http_client = build_live_client(max_requests=HARD_REQUEST_CAP)
    try:
        result = run_era_comment_pilot(
            targets=targets,
            client=client,
            generated_at=datetime.now(UTC),
            selection_rows=selection_rows,
            input_manifest=manifest,
            vader_scorer=project_vader_polarity,
        )
    finally:
        http_client.close()
    paths = write_era_pilot_outputs(result, output_dir)
    validation = validate_era_pilot_artifacts(output_dir, paths.values(), repo_root=repo_root)
    validation_path = output_dir / "artifact-validation.json.gz"
    if update_index:
        refresh_artifact_index([*paths.values(), validation_path], repo_root=repo_root)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_markdown_report(result, validation), encoding="utf-8")
    return {
        "result": result,
        "paths": {**paths, "artifact_validation": validation_path, "report": report_path},
        "validation": validation,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run bounded season-era Reddit comment provenance pilot")
    parser.add_argument("--census-dir", type=Path, default=DEFAULT_CENSUS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-path", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--no-index-update", action="store_true")
    args = parser.parse_args(argv)
    outcome = run_live_pilot(
        census_dir=args.census_dir,
        output_dir=args.output_dir,
        report_path=args.report_path,
        repo_root=Path("."),
        update_index=not args.no_index_update,
    )
    result = outcome["result"]
    print(
        json.dumps(
            {
                "target_slots": result.summary["target_slot_denominator"],
                "selected_targets": result.summary["selected_target_count"],
                "excluded_targets": result.summary["excluded_target_count"],
                "requests_attempted": result.summary["request_accounting"]["requests_attempted"],
                "successful_requests": result.summary["overall"]["successful_request_count"],
                "records": result.summary["overall"]["derived_record_count"],
                "artifact_validation_valid": outcome["validation"]["valid"],
            },
            sort_keys=True,
        )
    )
    return 0 if outcome["validation"]["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
