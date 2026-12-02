"""Offline tests for immutable denominator retrieval evidence and excerpt binding."""

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ipl_sentiment_trading.provenance.cricsheet import infer_structural_denominators
from ipl_sentiment_trading.provenance.denominator_validation import (
    EVIDENCE_MANIFEST_DISPLAY_PATH,
    ImmutableEvidenceStatus,
    StructuralValidationStatus,
    default_evidence_manifest_path,
    validate_cricsheet_denominators,
)
from ipl_sentiment_trading.provenance.evidence import (
    EvidenceAccessStatus,
    EvidenceExcerpt,
    EvidenceManifest,
    SourceRetrievalEvidence,
    dump_manifest_json,
    gzip_deterministic,
    load_evidence_manifest,
    sha256_bytes,
    verify_evidence_manifest,
    write_immutable_bytes,
)
from tests.test_denominator_validation import _inspection


def _write_mini_manifest(root: Path, *, quote: str = "70 league matches") -> Path:
    root.mkdir()
    response = b"<html><body>schedule</body></html>"
    text = f"prefix\n{quote}\nsuffix\n".encode()
    raw_hash = write_immutable_bytes(root / "raw/response.bin.gz", gzip_deterministic(response))
    text_sha256 = sha256_bytes(text)
    write_immutable_bytes(root / f"text/{text_sha256}.txt.gz", gzip_deterministic(text))
    start_byte = text.index(quote.encode())
    end_byte = start_byte + len(quote.encode())
    excerpt = EvidenceExcerpt(
        excerpt_id="league-count",
        claim_keys=("league-count:70",),
        quote=quote,
        quote_sha256=sha256_bytes(quote.encode()),
        text_artifact_path=f"text/{text_sha256}.txt.gz",
        text_sha256=text_sha256,
        start_byte=start_byte,
        end_byte=end_byte,
        extraction_method="test-text-v1",
    )
    source = SourceRetrievalEvidence(
        source_id="synthetic-source",
        publisher="synthetic",
        url="https://example.test/source",
        final_url="https://example.test/source",
        retrieved_at=datetime(2026, 12, 2, tzinfo=UTC),
        http_status=200,
        content_type="text/html",
        access_status=EvidenceAccessStatus.CAPTURED,
        request_count=1,
        response_bytes=len(response),
        response_sha256=sha256_bytes(response),
        raw_artifact_path="raw/response.bin.gz",
        raw_artifact_sha256=raw_hash,
        excerpts=(excerpt,),
    )
    manifest = EvidenceManifest(
        capture_id="synthetic",
        generated_at=datetime(2026, 12, 2, tzinfo=UTC),
        max_requests=1,
        request_count=1,
        request_count_note="synthetic offline fixture",
        sources=(source,),
    )
    path = root / "manifest.json"
    path.write_text(dump_manifest_json(manifest), encoding="utf-8")
    return path


def test_committed_manifest_is_offline_verified_and_bounded():
    path = default_evidence_manifest_path()
    manifest = load_evidence_manifest(path)
    assert path.as_posix().endswith(EVIDENCE_MANIFEST_DISPLAY_PATH)
    assert manifest.request_count == 46
    assert manifest.max_requests == 60
    results = verify_evidence_manifest(path)
    assert len(results) == 46
    assert sum(row.verified for row in results.values()) == 27
    assert sum(not row.verified for row in results.values()) == 19
    assert results["ipl2024-schedule-pdf"].verified
    assert "league-count:70" in results["ipl2024-schedule-pdf"].claim_keys
    assert "zero-ball:63" in results["ipl2024-match63-official"].claim_keys
    assert not results["espn-schedule-2024"].verified
    assert "HTTP 403" in results["espn-schedule-2024"].failure_reason


def test_hash_and_exact_excerpt_byte_binding_verify_offline(tmp_path: Path):
    path = _write_mini_manifest(tmp_path / "evidence")
    result = verify_evidence_manifest(path)["synthetic-source"]
    assert result.verified
    assert result.claim_keys == ("league-count:70",)
    assert result.verified_excerpt_ids == ("league-count",)


def test_tampered_quote_breaks_hash_binding_at_model_validation(tmp_path: Path):
    path = _write_mini_manifest(tmp_path / "evidence")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["sources"][0]["excerpts"][0]["quote"] = "71 league matches"
    with pytest.raises(ValueError, match="quote_sha256"):
        EvidenceManifest.model_validate(payload)


def test_tampered_text_artifact_breaks_offline_verification(tmp_path: Path):
    path = _write_mini_manifest(tmp_path / "evidence")
    payload = json.loads(path.read_text(encoding="utf-8"))
    excerpt = payload["sources"][0]["excerpts"][0]
    text_path = path.parent / excerpt["text_artifact_path"]
    text_path.write_bytes(gzip.compress(b"71 league matches\n", mtime=0))
    result = verify_evidence_manifest(path)["synthetic-source"]
    assert not result.verified
    assert any("extracted-text hash mismatch" in issue for issue in result.issues)


def test_immutable_writer_never_overwrites_different_bytes(tmp_path: Path):
    path = tmp_path / "artifact.bin"
    write_immutable_bytes(path, b"original")
    write_immutable_bytes(path, b"original")
    with pytest.raises(FileExistsError):
        write_immutable_bytes(path, b"changed")


def test_structurally_valid_shape_is_unvalidated_without_immutable_evidence():
    inspection = _inspection(((2022, 74, (), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    rows = validate_cricsheet_denominators(
        inspection,
        infer_structural_denominators(inspection),
        evidence_verification={},
    )
    assert rows[0].status is StructuralValidationStatus.UNVALIDATED
    assert rows[0].immutable_evidence_status is ImmutableEvidenceStatus.UNAVAILABLE
    assert "No immutable source-evidence manifest" in rows[0].evidence_issues[0]


def test_missing_zero_ball_evidence_blocks_corroboration():
    inspection = _inspection(((2017, 59, (29,), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    evidence = verify_evidence_manifest(default_evidence_manifest_path())
    del evidence["ipl2017-match29-official"]
    rows = validate_cricsheet_denominators(
        inspection,
        infer_structural_denominators(inspection),
        evidence_verification=evidence,
    )
    assert rows[0].status is StructuralValidationStatus.UNVALIDATED
    assert rows[0].immutable_evidence_status is ImmutableEvidenceStatus.INSUFFICIENT
    assert any("zero-ball matches: 29" in issue for issue in rows[0].evidence_issues)


def test_committed_official_evidence_corroborates_structure_without_extending_scope():
    inspection = _inspection(((2024, 71, (63, 66, 70), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    rows = validate_cricsheet_denominators(inspection, infer_structural_denominators(inspection))
    row = rows[0]
    assert row.status is StructuralValidationStatus.CORROBORATED
    assert row.immutable_evidence_status is ImmutableEvidenceStatus.VERIFIED
    assert row.evidence_manifest_path == EVIDENCE_MANIFEST_DISPLAY_PATH
    assert "ipl2024-match63-official" in row.evidence_verified_source_ids
    assert "espn-schedule-2024" in row.evidence_failed_source_ids
    assert any("HTTP 403" in limitation for limitation in row.evidence_limitations)
