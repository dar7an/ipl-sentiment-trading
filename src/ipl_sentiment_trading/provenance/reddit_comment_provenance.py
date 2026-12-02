"""Bounded, privacy-preserving Reddit comment-provenance pilot.

The pilot deliberately does not persist raw Reddit comment bodies, author values,
comment IDs, parent IDs, or immutable raw response bodies. Responses are parsed
transiently; the durable evidence layer contains exact request/response retrieval
metadata, response SHA-256 digests, schema/edit/deletion diagnostics, text hashes,
and ephemeral-key HMAC comment correlation tokens. This is a bounded provenance
pilot, not a crawler and not a license/deletion-compliance clearance.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import statistics
import time
import unicodedata
import urllib.parse
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx
from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import (
    read_artifact_text,
    verify_compressed_artifact,
    write_artifact_text,
)
from ipl_sentiment_trading.corpus.timeutil import parse_corpus_datetime
from ipl_sentiment_trading.provenance.reddit_census import (
    ARCTIC_SHIFT_BASE_URL,
    USER_AGENT,
    RequestBudget,
    RequestBudgetExhausted,
    _int_or_none,
    _timestamp_from_epoch,
)
from ipl_sentiment_trading.provenance.schemas import ProvenanceModel, canonical_json_bytes, sha256_text
from ipl_sentiment_trading.sentiment.lexicon import CRICKET_LEXICON, normalize_cricket_text

COMMENT_SOURCE_ID = "arctic_shift.reddit_api.targeted_comment_provenance"
PULLPUSH_SOURCE_ID = "pullpush.reddit_api.targeted_comment_provenance"
PULLPUSH_BASE_URL = "https://api.pullpush.io"
DEFAULT_THREAD_ID = "1bkyp43"
DEFAULT_PROBE_COUNT = 22
DEFAULT_WINDOW_SECONDS = 60
DEFAULT_STEP_SECONDS = 15 * 60
DEFAULT_COMMENT_LIMIT = 100
FROZEN_CORPUS_UTC_OFFSET = timedelta(hours=5, minutes=30)
PRIVACY_SCAN_FORBIDDEN_KEYS = {
    "author",
    "author_fullname",
    "body",
    "selftext",
    "comment",
    "comment_id",
    "parent_id",
}
DELETED_MARKERS = {"[deleted]", "[removed]"}


class ParentRelationship(StrEnum):
    TOP_LEVEL = "top-level"
    REPLY = "reply"
    UNKNOWN = "unknown"


class ComparisonStatus(StrEnum):
    NOT_IN_SUCCESSFUL_SAMPLE_WINDOW = "not-in-successful-sample-window"
    MATCHED_CLEAN_TOP_LEVEL = "matched-clean-top-level"
    MATCHED_EXCLUDED_TOP_LEVEL = "matched-excluded-top-level"
    MATCHED_REPLY_ONLY = "matched-reply-only"
    FROZEN_ONLY_IN_SUCCESSFUL_SAMPLE_WINDOW = "frozen-only-in-successful-sample-window"


class ValidatedThreadReference(ProvenanceModel):
    """Privacy-minimized thread-container metadata reused from the de novo census."""

    schema_version: int = 1
    season: int
    match_key: str
    thread_id: str
    created_utc: AwareDatetime
    coverage_state: str
    coverage_derivation_id: str
    candidate_id: str
    candidate_payload_sha256: str
    candidate_discovery_probe_ids: tuple[str, ...]
    spine_payload_sha256: str


class CommentRetrievalProbe(ProvenanceModel):
    """Retrieval metadata for one transiently processed comment response."""

    schema_version: int = 1
    probe_id: str
    purpose: str
    endpoint_kind: str = "arctic-shift-comments-search"
    source_id: str = COMMENT_SOURCE_ID
    season: int
    match_key: str
    thread_id: str
    window_start: AwareDatetime
    window_end: AwareDatetime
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
    returned_payload_count: int = Field(default=0, ge=0)
    malformed_payload_count: int = Field(default=0, ge=0)
    requested_limit: int = Field(gt=0)
    potential_truncation: bool = False
    retry_after: str = ""
    rate_limit_remaining: str = ""
    rate_limit_reset: str = ""
    raw_response_retention: str = "not-retained-privacy-and-deletion-minimization"

    @model_validator(mode="after")
    def validate_window(self) -> CommentRetrievalProbe:
        if self.window_end <= self.window_start:
            raise ValueError("comment probe window end must be after start")
        return self


class CommentProvenanceRecord(ProvenanceModel):
    """Privacy-minimized per-comment provenance derived transiently from a payload."""

    schema_version: int = 1
    record_id: str
    probe_id: str
    season: int
    match_key: str
    thread_id: str
    comment_keyed_hash: str = Field(min_length=64, max_length=64)
    comment_id_present: bool
    comment_identity_mode: str = "ephemeral-hmac-sha256-comment-id-key-not-retained"
    created_utc: AwareDatetime | None
    archive_retrieval_time: AwareDatetime | None
    archive_retrieval_time_field: str
    archive_retrieval_lag_seconds: int | None
    archive_second_retrieval_time: AwareDatetime | None
    archive_second_retrieval_lag_seconds: int | None
    schema_fields: tuple[str, ...]
    meta_schema_fields: tuple[str, ...]
    edit_indicator_present: bool
    edited_flag: bool
    deleted_or_removed_flag: bool
    body_deleted_marker: bool
    meta_deleted_or_removed_flag: bool
    score_as_of_archive_retrieval: int | None
    score_field: str
    score_interpretation: str = "mutable-retrieval-time-diagnostic-not-point-in-time-weight"
    text_sha256: str = Field(min_length=64, max_length=64)
    normalized_text_sha256: str = Field(min_length=64, max_length=64)
    text_length: int = Field(ge=0)
    normalized_text_length: int = Field(ge=0)
    vader_positive: float | None = None
    vader_neutral: float | None = None
    vader_negative: float | None = None
    vader_compound: float | None = None
    parent_relationship: ParentRelationship
    schema_flags: tuple[str, ...]
    exclusion_reasons: tuple[str, ...]
    quarantine_reasons: tuple[str, ...] = ()


class FrozenComparisonRow(ProvenanceModel):
    """Hash-only comparison row derived from the already-frozen corpus."""

    schema_version: int = 1
    frozen_row_index: int = Field(ge=0)
    chunk_name: str
    frozen_timestamp_naive: str
    derived_created_utc: AwareDatetime
    timestamp_interpretation: str = "frozen-naive-wall-time-plus-fixed-UTC-plus-05:30-offset"
    normalized_text_sha256: str = Field(min_length=64, max_length=64)
    in_successful_sample_window: bool
    comparison_status: ComparisonStatus
    archive_match_count_all: int = Field(ge=0)
    archive_match_count_top_level: int = Field(ge=0)
    archive_match_count_clean_top_level: int = Field(ge=0)


class OverlapGroup(ProvenanceModel):
    """One exact whole-second timestamp + normalized-text-hash overlap key."""

    schema_version: int = 1
    timestamp_utc: AwareDatetime
    normalized_text_sha256: str = Field(min_length=64, max_length=64)
    frozen_count: int = Field(ge=0)
    archive_count_all: int = Field(ge=0)
    archive_count_top_level: int = Field(ge=0)
    archive_count_clean_top_level: int = Field(ge=0)
    frozen_row_indexes: tuple[int, ...]
    archive_comment_keyed_hashes: tuple[str, ...]
    duplicate_or_ambiguous: bool


@dataclass(frozen=True)
class ProbeWindow:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class FrozenCommentReference:
    row_index: int
    chunk_name: str
    timestamp_naive_text: str
    created_utc: datetime
    normalized_text_sha256: str


@dataclass(frozen=True)
class PilotResult:
    generated_at: datetime
    thread: ValidatedThreadReference
    probes: tuple[CommentRetrievalProbe, ...]
    comments: tuple[CommentProvenanceRecord, ...]
    frozen_rows: tuple[FrozenComparisonRow, ...]
    overlap_groups: tuple[OverlapGroup, ...]
    summary: dict[str, Any]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_comment_text(text: str) -> str:
    """Conservative comparison normalization: Unicode NFKC plus whitespace folding."""

    return " ".join(unicodedata.normalize("NFKC", text).split())


def text_hashes(text: str) -> tuple[str, str, int, int]:
    normalized = normalize_comment_text(text)
    return (
        sha256_bytes(text.encode("utf-8")),
        sha256_bytes(normalized.encode("utf-8")),
        len(text),
        len(normalized),
    )


def comparison_key(created_utc: datetime, normalized_text_sha256: str) -> tuple[int, str]:
    """Exact whole-second comparison key; Reddit/frozen clocks are second-resolution."""

    return int(created_utc.timestamp()), normalized_text_sha256


class EphemeralCommentHasher:
    """HMAC comment identities with a process-local key that is never persisted."""

    def __init__(self, key: bytes | None = None) -> None:
        self._key = key or secrets.token_bytes(32)

    def comment_token(self, *, thread_id: str, comment_id: str | None, payload_sha256: str) -> str:
        if comment_id:
            subject = f"reddit-comment-id:v1:{thread_id}:{comment_id}"
            present = True
        else:
            subject = f"reddit-comment-payload-hash:v1:{thread_id}:{payload_sha256}"
            present = False
        token = hmac.new(self._key, subject.encode("utf-8"), hashlib.sha256).hexdigest()
        return token if present else f"{token}"


class TransientCommentHttpClient:
    """Budgeted HTTP client that returns parsed objects but never writes response bytes."""

    def __init__(
        self,
        *,
        client: httpx.Client,
        budget: RequestBudget,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = client
        self._budget = budget
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def requests_attempted(self) -> int:
        return self._budget.attempted

    @property
    def budget_maximum(self) -> int:
        return self._budget.maximum

    def get_comment_window(
        self,
        *,
        thread: ValidatedThreadReference,
        window: ProbeWindow,
        limit: int,
        purpose: str,
        base_url: str = ARCTIC_SHIFT_BASE_URL,
        endpoint_kind: str = "arctic-shift-comments-search",
        source_id: str = COMMENT_SOURCE_ID,
    ) -> tuple[CommentRetrievalProbe, tuple[dict[str, Any], ...]]:
        exact_url, params = build_comments_search_url(
            thread_id=thread.thread_id,
            after=window.start,
            before=window.end,
            limit=limit,
            base_url=base_url,
            endpoint_kind=endpoint_kind,
        )
        self._budget.consume()
        requested_at = self._clock()
        try:
            response = self._client.get(exact_url)
        except httpx.HTTPError as exc:
            probe = CommentRetrievalProbe(
                probe_id=sha256_text(("comment-probe", exact_url, requested_at.isoformat(), "transport-error")),
                purpose=purpose,
                endpoint_kind=endpoint_kind,
                source_id=source_id,
                season=thread.season,
                match_key=thread.match_key,
                thread_id=thread.thread_id,
                window_start=window.start,
                window_end=window.end,
                exact_url=exact_url,
                query_params=params,
                requested_at=requested_at,
                transport_error=f"{type(exc).__name__}: {exc}",
                requested_limit=limit,
            )
            return probe, ()

        body = response.content
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip()
        response_sha256 = sha256_bytes(body)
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
        ok = response.status_code == 200 and data_is_list and not api_error and not json_error
        probe = CommentRetrievalProbe(
            probe_id=sha256_text(("comment-probe", exact_url, requested_at.isoformat(), response_sha256)),
            purpose=purpose,
            endpoint_kind=endpoint_kind,
            source_id=source_id,
            season=thread.season,
            match_key=thread.match_key,
            thread_id=thread.thread_id,
            window_start=window.start,
            window_end=window.end,
            exact_url=exact_url,
            query_params=params,
            requested_at=requested_at,
            status_code=response.status_code,
            ok=ok,
            api_error=api_error,
            json_error=json_error,
            response_media_type=media_type,
            response_sha256=response_sha256,
            response_byte_size=len(body),
            returned_payload_count=returned_count,
            malformed_payload_count=malformed_count,
            requested_limit=limit,
            potential_truncation=returned_count == limit,
            retry_after=response.headers.get("retry-after", ""),
            rate_limit_remaining=response.headers.get("x-ratelimit-remaining", ""),
            rate_limit_reset=response.headers.get("x-ratelimit-reset", ""),
        )
        return probe, payload_objects


def build_comments_search_url(
    *,
    thread_id: str,
    after: datetime,
    before: datetime,
    limit: int,
    base_url: str = ARCTIC_SHIFT_BASE_URL,
    endpoint_kind: str = "arctic-shift-comments-search",
) -> tuple[str, dict[str, str]]:
    if not thread_id or not thread_id.strip():
        raise ValueError("thread_id is required")
    if not 1 <= limit <= 100:
        raise ValueError("bounded comment probes must use limit between 1 and 100")
    if after.tzinfo is None or before.tzinfo is None:
        raise ValueError("comment windows must be timezone-aware")
    if before <= after:
        raise ValueError("comment window end must be after start")
    if endpoint_kind == "arctic-shift-comments-search":
        params = {
            "link_id": thread_id,
            "after": after.strftime("%Y-%m-%d %H:%M:%S"),
            "before": before.strftime("%Y-%m-%d %H:%M:%S"),
            "limit": str(limit),
            "sort": "asc",
        }
        path = "/api/comments/search"
    elif endpoint_kind == "pullpush-comments-search":
        params = {
            "link_id": thread_id,
            "after": str(int(after.timestamp())),
            "before": str(int(before.timestamp())),
            "size": str(limit),
            "sort": "asc",
            "sort_type": "created_utc",
        }
        path = "/reddit/search/comment/"
    else:
        raise ValueError(f"unsupported comment endpoint kind: {endpoint_kind}")
    return f"{base_url.rstrip('/')}{path}?{urllib.parse.urlencode(params)}", params


def next_utc_minute(value: datetime) -> datetime:
    minute = value.replace(second=0, microsecond=0)
    if minute == value:
        return minute
    return minute + timedelta(minutes=1)


def build_probe_windows(
    *,
    first_start: datetime,
    count: int,
    window_seconds: int,
    step_seconds: int,
) -> tuple[ProbeWindow, ...]:
    if count <= 0:
        raise ValueError("probe count must be positive")
    if window_seconds <= 0 or step_seconds <= 0:
        raise ValueError("window and step seconds must be positive")
    if first_start.tzinfo is None:
        raise ValueError("first window start must be timezone-aware")
    return tuple(
        ProbeWindow(
            start=first_start + timedelta(seconds=index * step_seconds),
            end=first_start + timedelta(seconds=index * step_seconds + window_seconds),
        )
        for index in range(count)
    )


def load_validated_thread_reference(
    *,
    coverage_path: Path,
    candidates_path: Path,
    season: int,
    match_key: str,
    thread_id: str,
) -> ValidatedThreadReference:
    coverage_row: dict[str, Any] | None = None
    for line in read_artifact_text(coverage_path).splitlines():
        row = json.loads(line)
        if row.get("season") == season and row.get("match_key") == match_key:
            coverage_row = row
            break
    if coverage_row is None:
        raise ValueError(f"no de novo coverage row for {season} {match_key}")
    validated_ids = tuple(str(value) for value in coverage_row.get("validated_thread_ids", ()))
    if coverage_row.get("state") != "validated-thread-observed" or validated_ids != (thread_id,):
        raise ValueError(
            "target is not exactly one validated de novo thread container: "
            f"state={coverage_row.get('state')!r}, validated_thread_ids={validated_ids!r}"
        )

    candidate_row: dict[str, Any] | None = None
    for line in read_artifact_text(candidates_path).splitlines():
        row = json.loads(line)
        if row.get("thread_id") == thread_id and row.get("season") == season:
            candidate_row = row
            break
    if candidate_row is None:
        raise ValueError(f"validated thread {thread_id} is absent from de novo candidate artifact")
    created = candidate_row.get("created_utc")
    if not isinstance(created, str):
        raise ValueError("validated candidate lacks created_utc")
    created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    return ValidatedThreadReference(
        season=season,
        match_key=match_key,
        thread_id=thread_id,
        created_utc=created_dt,
        coverage_state=str(coverage_row["state"]),
        coverage_derivation_id=str(coverage_row["derivation_id"]),
        candidate_id=str(candidate_row["candidate_id"]),
        candidate_payload_sha256=str(candidate_row["payload_sha256"]),
        candidate_discovery_probe_ids=tuple(str(value) for value in candidate_row.get("discovery_probe_ids", ())),
        spine_payload_sha256=str(coverage_row.get("spine_payload_sha256") or ""),
    )


_VADER_ANALYZER = None


def _vader_analyzer():
    global _VADER_ANALYZER
    if _VADER_ANALYZER is None:
        from nltk.sentiment.vader import SentimentIntensityAnalyzer

        analyzer = SentimentIntensityAnalyzer()
        analyzer.lexicon.update(CRICKET_LEXICON)
        _VADER_ANALYZER = analyzer
    return _VADER_ANALYZER


def project_vader_polarity(text: str) -> dict[str, float]:
    """Project VADER+cricket-lexicon polarity without downloading anything."""

    scores = _vader_analyzer().polarity_scores(normalize_cricket_text(text))
    return {
        "positive": float(scores["pos"]),
        "neutral": float(scores["neu"]),
        "negative": float(scores["neg"]),
        "compound": float(scores["compound"]),
    }


def _edited_truthy(value: Any) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, int | float) and not isinstance(value, bool):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in {"", "0", "false", "none"}
    return bool(value)


def _meta_flags(meta: Any) -> tuple[tuple[str, ...], bool, bool]:
    if not isinstance(meta, dict):
        return (), False, False
    fields = tuple(sorted(str(key) for key in meta))
    edited = False
    deleted_or_removed = False
    for key, value in meta.items():
        normalized = str(key).lower()
        truthy = _edited_truthy(value)
        if truthy and "edit" in normalized:
            edited = True
        if truthy and ("delete" in normalized or "remove" in normalized):
            deleted_or_removed = True
    return fields, edited, deleted_or_removed


def derive_comment_record(
    *,
    payload: dict[str, Any],
    probe: CommentRetrievalProbe,
    thread: ValidatedThreadReference,
    hasher: EphemeralCommentHasher,
    vader_scorer: Callable[[str], dict[str, float]] | None,
) -> CommentProvenanceRecord:
    payload_sha256 = sha256_bytes(canonical_json_bytes(payload))
    raw_comment_id = payload.get("id")
    comment_id = str(raw_comment_id) if isinstance(raw_comment_id, str) and raw_comment_id else None
    keyed_hash = hasher.comment_token(thread_id=thread.thread_id, comment_id=comment_id, payload_sha256=payload_sha256)
    created = _timestamp_from_epoch(payload.get("created_utc"))
    retrieval_time: datetime | None = None
    retrieval_field = ""
    for field in ("retrieved_on", "retrieved_utc"):
        retrieval_time = _timestamp_from_epoch(payload.get(field))
        if retrieval_time is not None:
            retrieval_field = field
            break
    meta = payload.get("_meta")
    meta_fields, meta_edited, meta_deleted_removed = _meta_flags(meta)
    second_retrieval = None
    if isinstance(meta, dict):
        for field in ("retrieved_2nd_on", "retrieved_2nd_utc", "second_retrieved_on"):
            second_retrieval = _timestamp_from_epoch(meta.get(field))
            if second_retrieval is not None:
                break

    body_value = payload.get("body")
    body = body_value if isinstance(body_value, str) else ""
    raw_hash, normalized_hash, raw_length, normalized_length = text_hashes(body)
    compact_body = normalize_comment_text(body).lower()
    body_deleted_marker = compact_body in DELETED_MARKERS
    edit_present = "edited" in payload
    edited = _edited_truthy(payload.get("edited")) or meta_edited
    deleted_or_removed = body_deleted_marker or meta_deleted_removed

    score_field = ""
    score = None
    for field in ("score", "ups"):
        score = _int_or_none(payload.get(field))
        if score is not None:
            score_field = field
            break

    link_id = str(payload.get("link_id") or "")
    parent_id = str(payload.get("parent_id") or "")
    if link_id and parent_id:
        link_object_id = link_id.split("_", 1)[-1]
        parent_object_id = parent_id.split("_", 1)[-1]
        is_thread_parent = parent_id.startswith("t3_") and parent_object_id in {link_object_id, thread.thread_id}
        if parent_id == link_id or is_thread_parent:
            parent_relationship = ParentRelationship.TOP_LEVEL
        elif parent_id.startswith("t1_"):
            parent_relationship = ParentRelationship.REPLY
        else:
            parent_relationship = ParentRelationship.UNKNOWN
    else:
        parent_relationship = ParentRelationship.UNKNOWN

    schema_flags: list[str] = []
    if created is None:
        schema_flags.append("missing-created-utc")
    if retrieval_time is None:
        schema_flags.append("missing-archive-retrieval-time")
    else:
        schema_flags.append(f"retrieval-field-{retrieval_field}")
    if second_retrieval is None:
        schema_flags.append("missing-second-retrieval-time")
    else:
        schema_flags.append("second-retrieval-present")
    schema_flags.append("meta-present" if meta_fields else "meta-absent")
    if not edit_present:
        schema_flags.append("missing-edit-indicator")
    if score is None:
        schema_flags.append("missing-score")
    else:
        schema_flags.append(f"score-field-{score_field}")
    if not isinstance(body_value, str):
        schema_flags.append("missing-body")
    if comment_id is None:
        schema_flags.append("missing-comment-id")

    exclusion_reasons: list[str] = []
    if edited:
        exclusion_reasons.append("edited-indicator")
    if deleted_or_removed:
        exclusion_reasons.append("deleted-or-removed-marker")
    if created is None:
        exclusion_reasons.append("missing-created-utc")
    if not isinstance(body_value, str):
        exclusion_reasons.append("missing-body")
    quarantine_reasons: list[str] = []
    if retrieval_time is None:
        quarantine_reasons.append("missing-archive-retrieval-time")

    polarity = vader_scorer(body) if vader_scorer is not None and isinstance(body_value, str) else None
    retrieval_lag = int((retrieval_time - created).total_seconds()) if created and retrieval_time else None
    second_lag = int((second_retrieval - created).total_seconds()) if created and second_retrieval else None
    return CommentProvenanceRecord(
        record_id=sha256_text(("comment-provenance-record", keyed_hash, probe.probe_id, payload_sha256)),
        probe_id=probe.probe_id,
        season=thread.season,
        match_key=thread.match_key,
        thread_id=thread.thread_id,
        comment_keyed_hash=keyed_hash,
        comment_id_present=comment_id is not None,
        created_utc=created,
        archive_retrieval_time=retrieval_time,
        archive_retrieval_time_field=retrieval_field,
        archive_retrieval_lag_seconds=retrieval_lag,
        archive_second_retrieval_time=second_retrieval,
        archive_second_retrieval_lag_seconds=second_lag,
        schema_fields=tuple(sorted(str(key) for key in payload)),
        meta_schema_fields=meta_fields,
        edit_indicator_present=edit_present,
        edited_flag=edited,
        deleted_or_removed_flag=deleted_or_removed,
        body_deleted_marker=body_deleted_marker,
        meta_deleted_or_removed_flag=meta_deleted_removed,
        score_as_of_archive_retrieval=score,
        score_field=score_field,
        text_sha256=raw_hash,
        normalized_text_sha256=normalized_hash,
        text_length=raw_length,
        normalized_text_length=normalized_length,
        vader_positive=polarity["positive"] if polarity else None,
        vader_neutral=polarity["neutral"] if polarity else None,
        vader_negative=polarity["negative"] if polarity else None,
        vader_compound=polarity["compound"] if polarity else None,
        parent_relationship=parent_relationship,
        schema_flags=tuple(schema_flags),
        exclusion_reasons=tuple(exclusion_reasons),
        quarantine_reasons=tuple(quarantine_reasons),
    )


def frozen_wall_time_to_utc(value: str) -> datetime:
    parsed = parse_corpus_datetime(value)
    if parsed is None:
        raise ValueError("frozen comment timestamp is missing")
    fixed_offset = timezone(FROZEN_CORPUS_UTC_OFFSET)
    return parsed.replace(tzinfo=fixed_offset).astimezone(UTC)


def load_frozen_comment_references(frozen_path: Path) -> tuple[FrozenCommentReference, ...]:
    payload = json.loads(frozen_path.read_text(encoding="utf-8"))
    chunks = payload.get("chunks") if isinstance(payload, dict) else None
    if not isinstance(chunks, list):
        raise ValueError(f"frozen corpus file has no chunks list: {frozen_path}")
    rows: list[FrozenCommentReference] = []
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        comments = chunk.get("comments")
        if not isinstance(comments, list):
            continue
        for comment in comments:
            if not isinstance(comment, dict):
                continue
            stamp = comment.get("timestamp")
            text = comment.get("comment")
            if not isinstance(stamp, str) or not isinstance(text, str):
                continue
            rows.append(
                FrozenCommentReference(
                    row_index=len(rows),
                    chunk_name=str(chunk.get("name") or ""),
                    timestamp_naive_text=stamp,
                    created_utc=frozen_wall_time_to_utc(stamp),
                    normalized_text_sha256=sha256_bytes(normalize_comment_text(text).encode("utf-8")),
                )
            )
    if not rows:
        raise ValueError(f"no frozen comment references extracted from {frozen_path}")
    return tuple(rows)


def window_contains(windows: Sequence[ProbeWindow], value: datetime) -> bool:
    return any(window.start <= value < window.end for window in windows)


def is_clean(record: CommentProvenanceRecord) -> bool:
    return not record.exclusion_reasons


def compare_frozen_with_archive(
    *,
    frozen_references: tuple[FrozenCommentReference, ...],
    records: tuple[CommentProvenanceRecord, ...],
    successful_windows: tuple[ProbeWindow, ...],
) -> tuple[tuple[FrozenComparisonRow, ...], tuple[OverlapGroup, ...], dict[str, Any]]:
    frozen_by_key: dict[tuple[int, str], list[FrozenCommentReference]] = defaultdict(list)
    for row in frozen_references:
        frozen_by_key[comparison_key(row.created_utc, row.normalized_text_sha256)].append(row)

    archive_by_key: dict[tuple[int, str], list[CommentProvenanceRecord]] = defaultdict(list)
    archive_top_by_key: dict[tuple[int, str], list[CommentProvenanceRecord]] = defaultdict(list)
    archive_clean_top_by_key: dict[tuple[int, str], list[CommentProvenanceRecord]] = defaultdict(list)
    for record in records:
        if record.created_utc is None:
            continue
        key = comparison_key(record.created_utc, record.normalized_text_sha256)
        archive_by_key[key].append(record)
        if record.parent_relationship is ParentRelationship.TOP_LEVEL:
            archive_top_by_key[key].append(record)
            if is_clean(record):
                archive_clean_top_by_key[key].append(record)

    comparison_rows: list[FrozenComparisonRow] = []
    for row in frozen_references:
        key = comparison_key(row.created_utc, row.normalized_text_sha256)
        in_window = window_contains(successful_windows, row.created_utc)
        all_count = len(archive_by_key.get(key, ()))
        top_count = len(archive_top_by_key.get(key, ()))
        clean_top_count = len(archive_clean_top_by_key.get(key, ()))
        if not in_window:
            status = ComparisonStatus.NOT_IN_SUCCESSFUL_SAMPLE_WINDOW
        elif clean_top_count:
            status = ComparisonStatus.MATCHED_CLEAN_TOP_LEVEL
        elif top_count:
            status = ComparisonStatus.MATCHED_EXCLUDED_TOP_LEVEL
        elif all_count:
            status = ComparisonStatus.MATCHED_REPLY_ONLY
        else:
            status = ComparisonStatus.FROZEN_ONLY_IN_SUCCESSFUL_SAMPLE_WINDOW
        comparison_rows.append(
            FrozenComparisonRow(
                frozen_row_index=row.row_index,
                chunk_name=row.chunk_name,
                frozen_timestamp_naive=row.timestamp_naive_text,
                derived_created_utc=row.created_utc,
                normalized_text_sha256=row.normalized_text_sha256,
                in_successful_sample_window=in_window,
                comparison_status=status,
                archive_match_count_all=all_count,
                archive_match_count_top_level=top_count,
                archive_match_count_clean_top_level=clean_top_count,
            )
        )

    overlap_groups: list[OverlapGroup] = []
    for key in sorted(set(frozen_by_key) & set(archive_by_key)):
        frozen_rows = frozen_by_key[key]
        archive_rows = archive_by_key[key]
        top_rows = archive_top_by_key.get(key, [])
        clean_top_rows = archive_clean_top_by_key.get(key, [])
        timestamp, normalized_hash = key
        overlap_groups.append(
            OverlapGroup(
                timestamp_utc=datetime.fromtimestamp(timestamp, tz=UTC),
                normalized_text_sha256=normalized_hash,
                frozen_count=len(frozen_rows),
                archive_count_all=len(archive_rows),
                archive_count_top_level=len(top_rows),
                archive_count_clean_top_level=len(clean_top_rows),
                frozen_row_indexes=tuple(row.row_index for row in frozen_rows),
                archive_comment_keyed_hashes=tuple(record.comment_keyed_hash for record in archive_rows),
                duplicate_or_ambiguous=len(frozen_rows) != 1 or len(archive_rows) != 1,
            )
        )

    frozen_keys_naive_utc = {
        (
            int(
                parse_corpus_datetime(row.timestamp_naive_text)
                .replace(tzinfo=UTC)
                .timestamp()
            ),
            row.normalized_text_sha256,
        )
        for row in frozen_references
    }
    archive_keys = set(archive_by_key)
    top_archive_keys = set(archive_top_by_key)
    clean_top_archive_keys = set(archive_clean_top_by_key)
    in_window_rows = [row for row in comparison_rows if row.in_successful_sample_window]
    status_counts = Counter(row.comparison_status.value for row in comparison_rows)
    archive_key_set_all = archive_keys
    frozen_key_set = set(frozen_by_key)
    top_level_records = [record for record in records if record.parent_relationship is ParentRelationship.TOP_LEVEL]
    clean_top_records = [record for record in top_level_records if is_clean(record)]
    matching_clean_top_records = [
        record
        for key, key_records in archive_clean_top_by_key.items()
        if key in frozen_by_key
        for record in key_records
    ]
    stats = {
        "frozen_rows_total": len(frozen_references),
        "frozen_unique_timestamp_normalized_text_keys": len(frozen_by_key),
        "frozen_duplicate_keys": sum(1 for rows in frozen_by_key.values() if len(rows) > 1),
        "archive_rows_total": len(records),
        "archive_unique_timestamp_normalized_text_keys": len(archive_key_set_all),
        "archive_duplicate_keys": sum(1 for rows in archive_by_key.values() if len(rows) > 1),
        "overlap_keys_any_archive": len(set(frozen_by_key) & archive_key_set_all),
        "overlap_keys_top_level_archive": len(set(frozen_by_key) & top_archive_keys),
        "overlap_keys_clean_top_level_archive": len(set(frozen_by_key) & clean_top_archive_keys),
        "overlap_rows_clean_top_level_archive": len(matching_clean_top_records),
        "overlap_rows_clean_top_level_with_archive_retrieval_time": sum(
            record.archive_retrieval_time is not None for record in matching_clean_top_records
        ),
        "overlap_rows_clean_top_level_missing_archive_retrieval_time": sum(
            record.archive_retrieval_time is None for record in matching_clean_top_records
        ),
        "overlap_groups_with_duplicates_or_ambiguity": sum(row.duplicate_or_ambiguous for row in overlap_groups),
        "frozen_rows_in_successful_sample_windows": len(in_window_rows),
        "frozen_only_rows_in_successful_sample_windows": status_counts[
            ComparisonStatus.FROZEN_ONLY_IN_SUCCESSFUL_SAMPLE_WINDOW.value
        ],
        "frozen_rows_not_in_successful_sample_windows": status_counts[
            ComparisonStatus.NOT_IN_SUCCESSFUL_SAMPLE_WINDOW.value
        ],
        "frozen_status_counts": dict(sorted(status_counts.items())),
        "archive_only_rows_all": sum(
            1
            for record in records
            if record.created_utc is not None
            and comparison_key(record.created_utc, record.normalized_text_sha256) not in frozen_key_set
        ),
        "archive_only_rows_top_level": sum(
            1
            for record in top_level_records
            if record.created_utc is not None
            and comparison_key(record.created_utc, record.normalized_text_sha256) not in frozen_key_set
        ),
        "archive_only_rows_clean_top_level": sum(
            1
            for record in clean_top_records
            if record.created_utc is not None
            and comparison_key(record.created_utc, record.normalized_text_sha256) not in frozen_key_set
        ),
        "naive_wall_time_interpreted_as_utc_overlap_keys_control": len(frozen_keys_naive_utc & archive_key_set_all),
    }
    return tuple(comparison_rows), tuple(overlap_groups), stats


def numeric_distribution(values: Iterable[int | None]) -> dict[str, float | int | None]:
    observed = sorted(value for value in values if value is not None)
    if not observed:
        return {"count": 0, "min": None, "p25": None, "median": None, "p75": None, "max": None, "mean": None}

    def percentile(fraction: float) -> float:
        if len(observed) == 1:
            return float(observed[0])
        position = fraction * (len(observed) - 1)
        lower = int(position)
        upper = min(lower + 1, len(observed) - 1)
        weight = position - lower
        return float(observed[lower] * (1 - weight) + observed[upper] * weight)

    return {
        "count": len(observed),
        "min": observed[0],
        "p25": percentile(0.25),
        "median": float(statistics.median(observed)),
        "p75": percentile(0.75),
        "max": observed[-1],
        "mean": sum(observed) / len(observed),
    }


def summarize_records(
    *,
    records: tuple[CommentProvenanceRecord, ...],
    probes: tuple[CommentRetrievalProbe, ...],
) -> dict[str, Any]:
    exclusion_counts = Counter(reason for record in records for reason in record.exclusion_reasons)
    quarantine_counts = Counter(reason for record in records for reason in record.quarantine_reasons)
    schema_flag_counts = Counter(flag for record in records for flag in record.schema_flags)
    parent_counts = Counter(record.parent_relationship.value for record in records)
    keyed_hash_counts = Counter(record.comment_keyed_hash for record in records)
    return {
        "record_count": len(records),
        "top_level_count": parent_counts[ParentRelationship.TOP_LEVEL.value],
        "reply_count": parent_counts[ParentRelationship.REPLY.value],
        "unknown_parent_count": parent_counts[ParentRelationship.UNKNOWN.value],
        "clean_record_count": sum(is_clean(record) for record in records),
        "edited_count": sum(record.edited_flag for record in records),
        "deleted_or_removed_count": sum(record.deleted_or_removed_flag for record in records),
        "body_deleted_marker_count": sum(record.body_deleted_marker for record in records),
        "meta_deleted_or_removed_count": sum(record.meta_deleted_or_removed_flag for record in records),
        "exclusion_reason_counts": dict(sorted(exclusion_counts.items())),
        "quarantine_reason_counts": dict(sorted(quarantine_counts.items())),
        "schema_flag_counts": dict(sorted(schema_flag_counts.items())),
        "retrieval_lag_seconds_distribution": numeric_distribution(
            record.archive_retrieval_lag_seconds for record in records
        ),
        "second_retrieval_lag_seconds_distribution": numeric_distribution(
            record.archive_second_retrieval_lag_seconds for record in records
        ),
        "duplicate_keyed_comment_tokens": sum(count - 1 for count in keyed_hash_counts.values() if count > 1),
        "probe_status_counts": dict(sorted(Counter(str(probe.status_code) for probe in probes).items())),
        "failed_probe_count": sum(not probe.ok for probe in probes),
        "potential_truncated_probe_count": sum(probe.potential_truncation for probe in probes),
    }


def run_comment_provenance_pilot(
    *,
    thread: ValidatedThreadReference,
    windows: tuple[ProbeWindow, ...],
    client: TransientCommentHttpClient,
    frozen_path: Path,
    generated_at: datetime,
    comment_limit: int = DEFAULT_COMMENT_LIMIT,
    vader_scorer: Callable[[str], dict[str, float]] | None = None,
    hmac_key: bytes | None = None,
    request_spacing_seconds: float = 0.0,
    sleeper: Callable[[float], None] = time.sleep,
    prior_probes: tuple[CommentRetrievalProbe, ...] = (),
    prior_records: tuple[CommentProvenanceRecord, ...] = (),
    max_consecutive_failures: int | None = None,
    endpoint_kind: str = "arctic-shift-comments-search",
    source_id: str = COMMENT_SOURCE_ID,
    base_url: str = ARCTIC_SHIFT_BASE_URL,
) -> PilotResult:
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    if len(windows) + len(prior_probes) > client.budget_maximum:
        raise ValueError("planned plus prior probes exceed hard request budget even before failures")
    if max_consecutive_failures is not None and max_consecutive_failures <= 0:
        raise ValueError("max_consecutive_failures must be positive when set")
    hasher = EphemeralCommentHasher(hmac_key)
    probes: list[CommentRetrievalProbe] = list(prior_probes)
    records: list[CommentProvenanceRecord] = list(prior_records)
    consecutive_failures = 0
    for index, window in enumerate(windows, start=1):
        try:
            probe, payloads = client.get_comment_window(
                thread=thread,
                window=window,
                limit=comment_limit,
                purpose=f"targeted one-minute comment provenance slice {index}/{len(windows)}",
                endpoint_kind=endpoint_kind,
                source_id=source_id,
                base_url=base_url,
            )
        except RequestBudgetExhausted:
            break
        probes.append(probe)
        stop_for_consecutive_failures = False
        if not probe.ok:
            consecutive_failures += 1
            stop_for_consecutive_failures = (
                max_consecutive_failures is not None and consecutive_failures >= max_consecutive_failures
            )
        else:
            consecutive_failures = 0
            for payload in payloads:
                created = _timestamp_from_epoch(payload.get("created_utc"))
                if created is not None and not (window.start <= created < window.end):
                    continue
                records.append(
                    derive_comment_record(
                        payload=payload,
                        probe=probe,
                        thread=thread,
                        hasher=hasher,
                        vader_scorer=vader_scorer,
                    )
                )
        if request_spacing_seconds > 0 and index < len(windows) and not stop_for_consecutive_failures:
            sleeper(request_spacing_seconds)
        if stop_for_consecutive_failures:
            break

    successful_windows = tuple(
        ProbeWindow(start=probe.window_start, end=probe.window_end) for probe in probes if probe.ok
    )
    frozen_references = load_frozen_comment_references(frozen_path)
    frozen_rows, overlap_groups, comparison = compare_frozen_with_archive(
        frozen_references=frozen_references,
        records=tuple(records),
        successful_windows=successful_windows,
    )
    record_summary = summarize_records(records=tuple(records), probes=tuple(probes))
    limitations = [
        (
            "The pilot samples bounded slices of one validated thread; it is not thread-complete "
            "and establishes no season coverage denominator."
        ),
        "Mutable scores are retrieval/second-retrieval diagnostics only and are never point-in-time vote weights.",
        (
            "HMAC comment tokens are correlation tokens inside this artifact set only; the ephemeral key "
            "is not retained, so they are not joinable to future runs."
        ),
        (
            "Exact response SHA-256 values bind what was retrieved, but raw response bytes are intentionally "
            "not committed, so independent byte-level audit requires a fresh equivalent retrieval rather than "
            "a repository-local raw artifact."
        ),
        (
            "Archive endpoint window boundary inclusivity is not assumed; intended half-open UTC windows "
            "are used for comparison denominators."
        ),
        (
            "Frozen timestamps are naive wall times; the fixed UTC+05:30 interpretation is a documented "
            "comparison derivation, not new source metadata."
        ),
    ]
    if any(probe.status_code == 429 for probe in probes):
        limitations.append(
            "Arctic Shift returned HTTP 429 for the initial narrow-window probes; those failures are preserved "
            "and are access/liveness evidence, not comment-absence evidence."
        )
    if any(probe.source_id == PULLPUSH_SOURCE_ID for probe in probes):
        limitations.append(
            "PullPush fallback rows lack archive ingestion retrieval timestamps and second-retrieval/edit metadata; "
            "their exact text overlap is mirror-survival evidence, not high-quality archive capture provenance."
        )
    summary: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": generated_at.isoformat(),
        "source_ids": sorted({probe.source_id for probe in probes}),
        "season": thread.season,
        "match_key": thread.match_key,
        "thread_id": thread.thread_id,
        "thread_created_utc": thread.created_utc.isoformat(),
        "request_budget_maximum": client.budget_maximum,
        "requests_attempted": client.requests_attempted,
        "planned_probe_count": len(windows) + len(prior_probes),
        "newly_planned_probe_count": len(windows),
        "prior_probe_count": len(prior_probes),
        "completed_probe_count": len(probes),
        "successful_probe_count": len(successful_windows),
        "window_seconds": (
            int((windows[0].end - windows[0].start).total_seconds())
            if windows
            else int((probes[0].window_end - probes[0].window_start).total_seconds())
            if probes
            else 0
        ),
        "requested_comment_limit_per_probe": comment_limit,
        "privacy": {
            "raw_comment_bodies_committed": False,
            "author_identifiers_committed": False,
            "comment_ids_committed": False,
            "parent_comment_ids_committed": False,
            "raw_response_bodies_committed": False,
            "comment_identity_mode": "ephemeral-hmac-sha256-key-generated-in-process-and-not-retained",
            "response_retention_mode": "sha256-plus-retrieval-metadata-only",
        },
        "comparison_method": {
            "key": "exact whole-second UTC timestamp + NFKC/whitespace-folded normalized-text SHA-256",
            "frozen_timestamp_interpretation": (
                "frozen naive wall times are interpreted as fixed UTC+05:30 for comparison; "
                "the naive-as-UTC control is reported separately"
            ),
            "primary_archive_population": (
                "top-level comments because the frozen extraction path iterated top-level comments"
            ),
            "window_semantics": "intended half-open UTC windows; archive endpoint endpoint-inclusivity is not assumed",
            "clean_archive_population": (
                "not edited, not deleted/removed, body present, and created_utc present; missing archive "
                "retrieval metadata is a separate quarantine limitation rather than a text-match exclusion"
            ),
        },
        "records": record_summary,
        "comparison": comparison,
        "point_in_time_assessment": {
            "all_frozen_rows_can_be_treated_as_point_in_time_surviving_text": False,
            "sampled_exact_unedited_overlaps_are_surviving_archive_text": comparison[
                "overlap_keys_clean_top_level_archive"
            ]
            > 0,
            "sampled_overlaps_have_complete_archive_ingest_provenance": (
                comparison["overlap_rows_clean_top_level_archive"] > 0
                and comparison["overlap_rows_clean_top_level_missing_archive_retrieval_time"] == 0
            ),
            "sampled_overlaps_can_be_treated_as_point_in_time_original_text": (
                comparison["overlap_rows_clean_top_level_archive"] > 0
                and comparison["overlap_rows_clean_top_level_missing_archive_retrieval_time"] == 0
            ),
            "rationale": (
                "Exact hash overlap can evidence that specific frozen rows match surviving archive text. "
                "It cannot prove unmatched frozen rows were absent, cannot reconstruct pre-crawl deletions/edits, "
                "and this pilot intentionally samples bounded one-minute slices rather than the full thread. "
                "When archive ingest retrieval metadata is missing, overlap is mirror-survival evidence only, "
                "not proof that the frozen text is the original point-in-time text."
            ),
        },
        "limitations": limitations,
    }
    return PilotResult(
        generated_at=generated_at,
        thread=thread,
        probes=tuple(probes),
        comments=tuple(records),
        frozen_rows=frozen_rows,
        overlap_groups=overlap_groups,
        summary=summary,
    )


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _jsonl(rows: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n" for row in rows)


def write_pilot_outputs(result: PilotResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "thread": output_dir / "validated-thread-reference.json",
        "probes": output_dir / "http-probes.jsonl",
        "comments": output_dir / "comment-provenance-records.jsonl",
        "frozen_rows": output_dir / "frozen-comparison-rows.jsonl",
        "overlap_groups": output_dir / "overlap-groups.jsonl",
        "summary": output_dir / "summary.json",
    }
    write_artifact_text(
        paths["thread"],
        json.dumps(result.thread.model_dump(mode="json"), indent=2, sort_keys=True, default=_json_default) + "\n",
        force_compress=True,
    )
    write_artifact_text(
        paths["probes"], _jsonl(row.model_dump(mode="json") for row in result.probes), force_compress=True
    )
    write_artifact_text(
        paths["comments"], _jsonl(row.model_dump(mode="json") for row in result.comments), force_compress=True
    )
    write_artifact_text(
        paths["frozen_rows"], _jsonl(row.model_dump(mode="json") for row in result.frozen_rows), force_compress=True
    )
    write_artifact_text(
        paths["overlap_groups"],
        _jsonl(row.model_dump(mode="json") for row in result.overlap_groups),
        force_compress=True,
    )
    write_artifact_text(
        paths["summary"],
        json.dumps(result.summary, indent=2, sort_keys=True, default=_json_default) + "\n",
        force_compress=True,
    )
    return {key: Path(str(value) + ".gz") for key, value in paths.items()}


def scan_payload_for_forbidden_keys(value: Any, path: str = "$") -> list[str]:
    problems: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if key_text in PRIVACY_SCAN_FORBIDDEN_KEYS:
                problems.append(f"forbidden key {key_text!r} at {path}")
            problems.extend(scan_payload_for_forbidden_keys(child, f"{path}.{key_text}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            problems.extend(scan_payload_for_forbidden_keys(child, f"{path}[{index}]"))
    return problems


def validate_pilot_artifacts(output_dir: Path, artifact_paths: Iterable[Path]) -> dict[str, Any]:
    """Offline compressed-artifact and privacy-schema validation; never refetches."""

    results = []
    errors: list[str] = []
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
            errors.extend(f"{path.name}: {problem}" for problem in scan_payload_for_forbidden_keys(value))
    raw_dir = output_dir / "raw"
    if raw_dir.exists():
        errors.append("raw response directory exists despite no-raw-retention policy")
    validation = {
        "schema_version": 1,
        "artifact_count": len(results),
        "valid_compressed_artifacts": sum(1 for row in results if row["valid"]),
        "privacy_forbidden_key_scan": (
            "no forbidden keys" if not any("forbidden key" in e for e in errors) else "failed"
        ),
        "raw_response_retention_scan": "no raw directory" if not raw_dir.exists() else "failed",
        "offline_only": True,
        "valid": not errors,
        "errors": errors,
        "results": results,
    }
    write_artifact_text(
        output_dir / "artifact-validation.json",
        json.dumps(validation, indent=2, sort_keys=True) + "\n",
        force_compress=True,
    )
    return validation


def build_live_client(
    *,
    max_requests: int,
    timeout_seconds: float = 30.0,
) -> tuple[TransientCommentHttpClient, httpx.Client]:
    if max_requests <= 0:
        raise ValueError("max_requests must be positive")
    http_client = httpx.Client(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT},
    )
    return TransientCommentHttpClient(client=http_client, budget=RequestBudget(max_requests)), http_client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run bounded privacy-preserving Reddit comment provenance pilot")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--frozen-data", type=Path, default=Path("data/chunks/1.json"))
    parser.add_argument(
        "--coverage-artifact",
        type=Path,
        default=Path("docs/research/reddit-thread-census-denovo-2016-2026/coverage.jsonl"),
    )
    parser.add_argument(
        "--candidates-artifact",
        type=Path,
        default=Path("docs/research/reddit-thread-census-denovo-2016-2026/thread-candidates.jsonl"),
    )
    parser.add_argument("--season", type=int, default=2024)
    parser.add_argument("--match-key", default="ipl-2024-league-01")
    parser.add_argument("--thread-id", default=DEFAULT_THREAD_ID)
    parser.add_argument("--max-requests", type=int, default=25)
    parser.add_argument("--probe-count", type=int, default=DEFAULT_PROBE_COUNT)
    parser.add_argument("--window-seconds", type=int, default=DEFAULT_WINDOW_SECONDS)
    parser.add_argument("--step-seconds", type=int, default=DEFAULT_STEP_SECONDS)
    parser.add_argument("--comment-limit", type=int, default=DEFAULT_COMMENT_LIMIT)
    parser.add_argument("--request-spacing-seconds", type=float, default=5.0)
    parser.add_argument("--max-consecutive-failures", type=int, default=3)
    parser.add_argument(
        "--endpoint-kind",
        choices=("arctic-shift-comments-search", "pullpush-comments-search"),
        default="arctic-shift-comments-search",
    )
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--source-id", default=None)
    parser.add_argument("--no-vader", action="store_true")
    args = parser.parse_args(argv)
    thread = load_validated_thread_reference(
        coverage_path=args.coverage_artifact,
        candidates_path=args.candidates_artifact,
        season=args.season,
        match_key=args.match_key,
        thread_id=args.thread_id,
    )
    first_start = next_utc_minute(thread.created_utc)
    windows = build_probe_windows(
        first_start=first_start,
        count=args.probe_count,
        window_seconds=args.window_seconds,
        step_seconds=args.step_seconds,
    )
    endpoint_source_id = args.source_id or (
        PULLPUSH_SOURCE_ID if args.endpoint_kind == "pullpush-comments-search" else COMMENT_SOURCE_ID
    )
    endpoint_base_url = args.base_url or (
        PULLPUSH_BASE_URL if args.endpoint_kind == "pullpush-comments-search" else ARCTIC_SHIFT_BASE_URL
    )
    client, http_client = build_live_client(max_requests=args.max_requests)
    try:
        result = run_comment_provenance_pilot(
            thread=thread,
            windows=windows,
            client=client,
            frozen_path=args.frozen_data,
            generated_at=datetime.now(UTC),
            comment_limit=args.comment_limit,
            vader_scorer=None if args.no_vader else project_vader_polarity,
            request_spacing_seconds=args.request_spacing_seconds,
            max_consecutive_failures=args.max_consecutive_failures,
            endpoint_kind=args.endpoint_kind,
            source_id=endpoint_source_id,
            base_url=endpoint_base_url,
        )
    finally:
        http_client.close()
    paths = write_pilot_outputs(result, args.output_dir)
    validation = validate_pilot_artifacts(args.output_dir, paths.values())
    print(
        json.dumps(
            {
                "requests_attempted": result.summary["requests_attempted"],
                "records": result.summary["records"]["record_count"],
                "overlap_keys_clean_top_level_archive": result.summary["comparison"][
                    "overlap_keys_clean_top_level_archive"
                ],
                "artifact_validation_valid": validation["valid"],
                "summary": str(args.output_dir / "summary.json.gz"),
            },
            sort_keys=True,
        )
    )
    return 0 if validation["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
