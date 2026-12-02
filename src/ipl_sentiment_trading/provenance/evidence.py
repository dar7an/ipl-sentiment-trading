"""Immutable retrieval-evidence verification for bounded public-source excerpts.

The verifier is deliberately offline: it never refetches a URL. It checks that
an immutable compressed raw response decompresses to the pinned response hash
and that every quoted excerpt is the exact byte slice recorded in the pinned
extracted-text artifact. A verified excerpt proves retrieval/excerpt binding;
it does not automate the semantic interpretation of the quoted passage.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, Field, model_validator

from ipl_sentiment_trading.artifact_store import read_artifact_text
from ipl_sentiment_trading.provenance.schemas import ProvenanceModel, payload_hash


class EvidenceAccessStatus(StrEnum):
    CAPTURED = "captured"
    HTTP_ERROR = "http-error"
    REQUEST_ERROR = "request-error"


class EvidenceExcerpt(ProvenanceModel):
    """One exact quote bound to a byte range in an immutable extracted-text artifact."""

    excerpt_id: str
    claim_keys: tuple[str, ...]
    quote: str
    quote_sha256: str = Field(min_length=64, max_length=64)
    text_artifact_path: str
    text_sha256: str = Field(min_length=64, max_length=64)
    start_byte: int = Field(ge=0)
    end_byte: int = Field(gt=0)
    extraction_method: str
    support_note: str = ""

    @model_validator(mode="after")
    def consistent_range_and_claims(self) -> EvidenceExcerpt:
        if self.end_byte <= self.start_byte:
            raise ValueError("excerpt end_byte must be after start_byte")
        if not self.claim_keys:
            raise ValueError("an evidence excerpt must carry at least one claim key")
        if hashlib.sha256(self.quote.encode("utf-8")).hexdigest() != self.quote_sha256:
            raise ValueError("quote_sha256 does not match quote")
        return self


class SourceRetrievalEvidence(ProvenanceModel):
    """Immutable retrieval metadata and excerpts for one public source."""

    source_id: str
    publisher: str
    url: str
    final_url: str
    retrieved_at: AwareDatetime
    http_status: int | None
    content_type: str
    access_status: EvidenceAccessStatus
    request_count: int = Field(ge=0)
    response_bytes: int = Field(ge=0)
    response_sha256: str = Field(min_length=64, max_length=64)
    raw_artifact_path: str
    raw_artifact_sha256: str = Field(min_length=64, max_length=64)
    raw_artifact_encoding: str = "gzip"
    retrieval_error: str = ""
    failure_reason: str = ""
    excerpts: tuple[EvidenceExcerpt, ...] = ()


class EvidenceManifest(ProvenanceModel):
    """A bounded, immutable collection of source-evidence retrieval artifacts."""

    schema_version: int = 1
    capture_id: str
    generated_at: AwareDatetime
    max_requests: int = Field(gt=0)
    request_count: int = Field(ge=0)
    request_count_note: str
    sources: tuple[SourceRetrievalEvidence, ...]
    sources_payload_sha256: str = ""

    @model_validator(mode="after")
    def complete_integrity_hash(self) -> EvidenceManifest:
        if self.request_count > self.max_requests:
            raise ValueError("evidence capture exceeded its bounded request budget")
        declared = sum(source.request_count for source in self.sources)
        if declared != self.request_count:
            raise ValueError("request_count must equal the sum of per-source request counts")
        payload = [source.model_dump(mode="json") for source in self.sources]
        expected = payload_hash({"sources": payload})
        if self.sources_payload_sha256 and self.sources_payload_sha256 != expected:
            raise ValueError("sources_payload_sha256 does not match source records")
        object.__setattr__(self, "sources_payload_sha256", expected)
        return self


class VerifiedSourceEvidence(ProvenanceModel):
    """Offline verification outcome for one source; failure is explicit, not silent."""

    source_id: str
    verified: bool
    access_status: EvidenceAccessStatus
    claim_keys: tuple[str, ...] = ()
    verified_excerpt_ids: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    failure_reason: str = ""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_immutable_bytes(path: Path, data: bytes) -> str:
    """Write bytes once and return their SHA-256; existing content is never overwritten."""
    if path.exists():
        existing = sha256_file(path)
        if existing != sha256_bytes(data):
            raise FileExistsError(f"immutable artifact already exists with different bytes: {path}")
        return existing
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return sha256_bytes(data)


def gzip_deterministic(data: bytes) -> bytes:
    return gzip.compress(data, compresslevel=9, mtime=0)


def read_evidence_bytes(path: Path, *, encoding: str) -> bytes:
    compressed = path.read_bytes()
    if encoding == "identity":
        return compressed
    if encoding == "gzip":
        return gzip.decompress(compressed)
    raise ValueError(f"unsupported evidence artifact encoding: {encoding}")


def load_evidence_manifest(path: Path) -> EvidenceManifest:
    return EvidenceManifest.model_validate(json.loads(read_artifact_text(path)))


def verify_evidence_manifest(manifest_path: Path) -> dict[str, VerifiedSourceEvidence]:
    """Offline-verify raw response hashes and exact excerpt byte bindings."""
    manifest = load_evidence_manifest(manifest_path)
    root = manifest_path.parent
    results: dict[str, VerifiedSourceEvidence] = {}
    for source in manifest.sources:
        issues: list[str] = []
        raw_path = root / source.raw_artifact_path
        if not raw_path.is_file():
            issues.append(f"missing raw artifact: {source.raw_artifact_path}")
        else:
            if sha256_file(raw_path) != source.raw_artifact_sha256:
                issues.append("compressed raw artifact hash mismatch")
            try:
                response = read_evidence_bytes(raw_path, encoding=source.raw_artifact_encoding)
            except (OSError, ValueError) as exc:
                issues.append(f"raw artifact cannot be decoded: {exc}")
            else:
                if len(response) != source.response_bytes:
                    issues.append("decoded response byte size mismatch")
                if sha256_bytes(response) != source.response_sha256:
                    issues.append("decoded response sha256 mismatch")

        verified_excerpt_ids: list[str] = []
        claim_keys: set[str] = set()
        text_cache: dict[str, bytes] = {}
        for excerpt in source.excerpts:
            excerpt_issues_before = len(issues)
            text_path = root / excerpt.text_artifact_path
            if excerpt.text_artifact_path not in text_cache:
                if not text_path.is_file():
                    issues.append(f"missing extracted-text artifact: {excerpt.text_artifact_path}")
                    text_cache[excerpt.text_artifact_path] = b""
                else:
                    try:
                        text_cache[excerpt.text_artifact_path] = gzip.decompress(text_path.read_bytes())
                    except OSError as exc:
                        issues.append(f"extracted-text artifact cannot be decoded: {exc}")
                        text_cache[excerpt.text_artifact_path] = b""
            text_bytes = text_cache[excerpt.text_artifact_path]
            if text_bytes:
                if sha256_bytes(text_bytes) != excerpt.text_sha256:
                    issues.append(f"extracted-text hash mismatch for {excerpt.excerpt_id}")
                elif text_bytes[excerpt.start_byte : excerpt.end_byte] != excerpt.quote.encode("utf-8"):
                    issues.append(f"excerpt byte range does not reproduce exact quote for {excerpt.excerpt_id}")
            if len(issues) == excerpt_issues_before:
                verified_excerpt_ids.append(excerpt.excerpt_id)
                claim_keys.update(excerpt.claim_keys)

        access_ok = source.access_status is EvidenceAccessStatus.CAPTURED and source.http_status == 200
        verified = access_ok and bool(verified_excerpt_ids) and not issues
        if not verified and not source.failure_reason and not access_ok:
            issues.append("access failed without an honest failure reason")
        results[source.source_id] = VerifiedSourceEvidence(
            source_id=source.source_id,
            verified=verified,
            access_status=source.access_status,
            claim_keys=tuple(sorted(claim_keys)),
            verified_excerpt_ids=tuple(verified_excerpt_ids),
            issues=tuple(issues),
            failure_reason=source.failure_reason,
        )
    return results


def manifest_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def dump_manifest_json(manifest: EvidenceManifest) -> str:
    payload: Any = manifest.model_dump(mode="json")
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
