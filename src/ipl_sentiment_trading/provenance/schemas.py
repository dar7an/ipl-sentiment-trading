"""Provenance-first contracts for multi-season research data.

These models separate three things that are easy to conflate in sports and
social-media datasets: when something happened, when a mutable value was
measured, and when the surrounding artifact was retrieved. They are contracts,
not empirical data.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class VerificationStatus(StrEnum):
    VERIFIED_DOCUMENTATION = "verified-documentation"
    VERIFIED_SOURCE_INSPECTION = "verified-source-inspection"
    INFERENCE = "inference"
    UNKNOWN = "unknown"


class SourceKind(StrEnum):
    CRICKET_STRUCTURE = "cricket-structure"
    MARKET_ODDS = "market-odds"
    SOCIAL_SENTIMENT = "social-sentiment"
    REFERENCE = "reference"


class AccessCost(StrEnum):
    FREE_PUBLIC = "free-public"
    FREE_ACCOUNT_OR_PACKAGE = "free-account-or-package"
    PAID = "paid"
    UNKNOWN = "unknown"


class TimestampSemantics(StrEnum):
    UTC_INSTANT = "utc-instant"
    DATE_ONLY = "date-only"
    NAIVE_LOCAL = "naive-local"
    SOURCE_UPDATE_INSTANT = "source-update-instant"
    RETRIEVAL_INSTANT = "retrieval-instant"
    UNSPECIFIED = "unspecified"
    NOT_PRESENT = "not-present"


class MeasurementTimeRole(StrEnum):
    EVENT_TIME = "event-time"
    SOURCE_UPDATE_TIME = "source-update-time"
    RETRIEVAL_TIME = "retrieval-time"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not-applicable"


class Mutability(StrEnum):
    IMMUTABLE = "immutable"
    MUTABLE = "mutable"
    UNKNOWN = "unknown"


class DeletionSemantics(StrEnum):
    DELETION_VISIBLE = "deletion-visible"
    DELETION_UNKNOWN = "deletion-unknown"
    NOT_APPLICABLE = "not-applicable"
    UNKNOWN = "unknown"


class ObservationFacet(StrEnum):
    CRICKET_STRUCTURE = "cricket.structure"
    BALL_BY_BALL = "cricket.ball_by_ball"
    MARKET_ODDS = "market.odds"
    SENTIMENT_TEXT = "sentiment.text"
    SENTIMENT_SCORE = "sentiment.score"


class QuarantineReason(StrEnum):
    RETROSPECTIVE_MEASUREMENT = "retrospective-measurement"
    MISSING_EVENT_TIME = "missing-event-time"
    AMBIGUOUS_TIMESTAMP = "ambiguous-timestamp"
    LICENSE_AMBIGUITY = "license-ambiguity"
    DELETION_OR_EDIT_UNKNOWN = "deletion-or-edit-unknown"
    SOURCE_UNRESOLVED = "source-unresolved"
    SEMANTIC_MISMATCH = "semantic-mismatch"
    OUTSIDE_POINT_IN_TIME_WINDOW = "outside-point-in-time-window"
    MANUAL_REVIEW = "manual-review"


class MissingnessReason(StrEnum):
    SOURCE_COVERAGE_NOT_STARTED = "source-coverage-not-started"
    SOURCE_ACCESS_PAID = "source-access-paid"
    SOURCE_ACCESS_RESTRICTED = "source-access-restricted"
    SOURCE_NOT_FOUND = "source-not-found"
    LICENSED_REMOVAL = "licensed-removal"
    NOT_COLLECTED = "not-collected"
    DENOMINATOR_UNKNOWN = "denominator-unknown"
    RETRIEVAL_UNVERIFIED = "retrieval-unverified"
    SOURCE_IDENTITY_UNVALIDATED = "source-identity-unvalidated"
    UNEXPLAINED_ABSENCE = "unexplained-absence"


class CoverageState(StrEnum):
    OBSERVED = "observed"
    QUARANTINED_ONLY = "quarantined-only"
    MISSING = "missing"


def canonical_json_bytes(payload: Any) -> bytes:
    """Serialize JSON-compatible data deterministically for lineage hashes."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_text(parts: tuple[str, ...] | list[str]) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def payload_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


class ProvenanceModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceManifest(ProvenanceModel):
    """A source as it is understood before ingestion, not a promise of coverage."""

    schema_version: int = 1
    source_id: str
    publisher: str
    kind: SourceKind
    locator: str
    access_cost: AccessCost
    retrieval_mechanism: str
    license_or_terms: str
    event_time_semantics: TimestampSemantics
    retrieval_time_semantics: TimestampSemantics
    verification_status: VerificationStatus
    last_checked_at: AwareDatetime
    coverage_claim: str = ""
    known_limitations: tuple[str, ...] = ()
    retention_constraints: tuple[str, ...] = ()


class ArtifactRef(ProvenanceModel):
    """Immutable retrieval artifact containing one or more raw observations."""

    artifact_id: str
    source_id: str
    uri: str
    sha256: str
    byte_size: int = Field(ge=0)
    media_type: str
    retrieved_at: AwareDatetime
    retrieval_notes: str = ""


class TemporalProvenance(ProvenanceModel):
    """Time metadata for an observation or one field inside it."""

    event_time: AwareDatetime | None = None
    event_time_semantics: TimestampSemantics = TimestampSemantics.UNSPECIFIED
    retrieval_time: AwareDatetime | None = None
    retrieval_time_semantics: TimestampSemantics = TimestampSemantics.RETRIEVAL_INSTANT

    @model_validator(mode="after")
    def event_semantics_match_presence(self) -> TemporalProvenance:
        if self.event_time is None and self.event_time_semantics in {
            TimestampSemantics.UTC_INSTANT,
            TimestampSemantics.SOURCE_UPDATE_INSTANT,
        }:
            raise ValueError("instant event semantics require an aware event_time")
        if self.event_time is not None and self.event_time_semantics in {
            TimestampSemantics.NOT_PRESENT,
            TimestampSemantics.DATE_ONLY,
        }:
            raise ValueError("event_time cannot be populated for date-only/not-present semantics")
        return self


class FieldProvenance(ProvenanceModel):
    """How one payload field should be interpreted for point-in-time research."""

    facet: ObservationFacet
    field_path: str
    timestamp_semantics: TimestampSemantics
    measurement_time_role: MeasurementTimeRole
    mutability: Mutability = Mutability.UNKNOWN
    deletion_semantics: DeletionSemantics = DeletionSemantics.UNKNOWN
    notes: str = ""


class RawObservation(ProvenanceModel):
    """One immutable observation extracted verbatim from an immutable artifact.

    `payload` is source data and must not be normalized in place. Derivations
    belong in `DerivedRecord` objects that point back to this observation.
    """

    schema_version: int = 1
    observation_id: str
    source_id: str
    artifact: ArtifactRef
    season: int
    match_key: str
    facets: tuple[ObservationFacet, ...]
    temporal: TemporalProvenance
    payload: dict[str, Any]
    field_provenance: tuple[FieldProvenance, ...] = ()
    payload_sha256: str = ""

    @model_validator(mode="after")
    def complete_integrity_fields(self) -> RawObservation:
        if not self.facets:
            raise ValueError("at least one observation facet is required")
        if len(set(self.facets)) != len(self.facets):
            raise ValueError("observation facets must be unique")
        object.__setattr__(self, "payload_sha256", self.payload_sha256 or payload_hash(self.payload))
        if self.temporal.retrieval_time is None:
            object.__setattr__(
                self.temporal,
                "retrieval_time",
                self.artifact.retrieved_at,
            )
        return self


class QuarantineDecision(ProvenanceModel):
    """An auditable exclusion or restriction decision.

    Quarantine never edits the raw observation. Consumers must treat an active
    decision for a facet as making that facet ineligible for point-in-time use.
    """

    schema_version: int = 1
    decision_id: str
    target_observation_id: str
    target_facet: ObservationFacet | None = None
    target_field_path: str | None = None
    reason: QuarantineReason
    rationale: str
    decided_at: AwareDatetime
    decided_by: str = "provenance-policy"
    active: bool = True
    evidence: dict[str, Any] = Field(default_factory=dict)


class MissingnessRecord(ProvenanceModel):
    """Explicit absence metadata; never a substitute observation."""

    schema_version: int = 1
    missingness_id: str
    season: int
    match_key: str
    facet: ObservationFacet
    reason: MissingnessReason
    confidence: VerificationStatus
    detail: str
    source_id: str | None = None
    observed_at: AwareDatetime | None = None


class MatchCoverageDenominator(ProvenanceModel):
    """What 'complete season coverage' means before counting observations."""

    schema_version: int = 1
    season: int
    expected_match_count: int = Field(gt=0)
    match_keys: tuple[str, ...] = ()
    denominator_source_id: str
    verification_status: VerificationStatus
    notes: str = ""

    @model_validator(mode="after")
    def keys_match_count(self) -> MatchCoverageDenominator:
        if self.match_keys and len(set(self.match_keys)) != self.expected_match_count:
            raise ValueError("unique match_keys must equal expected_match_count")
        return self


class DerivedRecord(ProvenanceModel):
    """A reproducible transformation with explicit inputs and no hidden state."""

    schema_version: int = 1
    derived_record_id: str
    derivation_name: str
    derivation_version: str
    derived_at: AwareDatetime
    input_observation_ids: tuple[str, ...] = ()
    input_quarantine_decision_ids: tuple[str, ...] = ()
    input_missingness_ids: tuple[str, ...] = ()
    output_schema: str
    payload: dict[str, Any]
    payload_sha256: str = ""

    @model_validator(mode="after")
    def complete_payload_hash(self) -> DerivedRecord:
        object.__setattr__(self, "payload_sha256", self.payload_sha256 or payload_hash(self.payload))
        return self


def automatic_quarantine_decisions(
    observations: tuple[RawObservation, ...] | list[RawObservation],
    *,
    decided_at: datetime,
) -> tuple[QuarantineDecision, ...]:
    """Apply conservative point-in-time rules encoded in field provenance.

    The policy is intentionally narrow: mutable values measured only at
    retrieval/source-update time are not point-in-time measurements, and fields
    without usable event-time semantics cannot support time-ordered replay.
    """
    decisions: list[QuarantineDecision] = []
    for observation in observations:
        fields = observation.field_provenance or tuple(
            FieldProvenance(
                facet=facet,
                field_path=facet.value,
                timestamp_semantics=observation.temporal.event_time_semantics,
                measurement_time_role=MeasurementTimeRole.UNKNOWN,
            )
            for facet in observation.facets
        )
        for field in fields:
            reasons: list[tuple[QuarantineReason, str]] = []
            if field.timestamp_semantics in {
                TimestampSemantics.NOT_PRESENT,
                TimestampSemantics.UNSPECIFIED,
            }:
                reasons.append(
                    (
                        QuarantineReason.MISSING_EVENT_TIME,
                        "field has no usable event-time semantics",
                    )
                )
            elif field.timestamp_semantics in {
                TimestampSemantics.NAIVE_LOCAL,
                TimestampSemantics.DATE_ONLY,
            }:
                reasons.append(
                    (
                        QuarantineReason.AMBIGUOUS_TIMESTAMP,
                        "field timestamp is insufficiently precise or zone-aware for ordered replay",
                    )
                )
            if (
                field.mutability is Mutability.MUTABLE
                and field.measurement_time_role
                in {MeasurementTimeRole.RETRIEVAL_TIME, MeasurementTimeRole.SOURCE_UPDATE_TIME}
            ):
                reasons.append(
                    (
                        QuarantineReason.RETROSPECTIVE_MEASUREMENT,
                        "mutable field value was measured after the event rather than at the event",
                    )
                )
            for reason, rationale in reasons:
                decision_id = sha256_text(
                    (
                        "quarantine",
                        observation.observation_id,
                        field.facet.value,
                        field.field_path,
                        reason.value,
                    )
                )
                decisions.append(
                    QuarantineDecision(
                        decision_id=decision_id,
                        target_observation_id=observation.observation_id,
                        target_facet=field.facet,
                        target_field_path=field.field_path,
                        reason=reason,
                        rationale=rationale,
                        decided_at=decided_at,
                        evidence={
                            "measurement_time_role": field.measurement_time_role.value,
                            "mutability": field.mutability.value,
                            "timestamp_semantics": field.timestamp_semantics.value,
                        },
                    )
                )
    return tuple(decisions)
