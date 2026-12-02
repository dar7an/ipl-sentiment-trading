"""Offline tests for deterministic compressed research-artifact storage."""

from __future__ import annotations

import gzip
import json

import pytest

from ipl_sentiment_trading.artifact_store import (
    artifact_index_entry,
    artifact_payload_sha256,
    compress_artifact_in_place,
    compressed_path_for,
    deterministic_gzip,
    integrity_path_for,
    load_artifact_index,
    load_integrity_metadata,
    read_artifact_bytes,
    read_artifact_text,
    sha256_bytes,
    verify_artifact_index,
    verify_compressed_artifact,
    write_artifact_index,
    write_artifact_text,
)


def test_deterministic_gzip_is_byte_stable_zero_mtime_and_roundtrips():
    payload = (json.dumps({"b": list(range(100)), "a": "evidence"}) + "\n").encode()

    first = deterministic_gzip(payload)
    second = deterministic_gzip(payload)

    assert first == second
    assert first[:2] == b"\x1f\x8b"
    assert first[3] == 0
    assert first[4:8] == b"\x00\x00\x00\x00"
    assert gzip.decompress(first) == payload


def test_compressed_artifact_binds_uncompressed_hash_and_loads_both_paths(tmp_path):
    logical = tmp_path / "panel.json"
    payload = json.dumps({"rows": [{"x": index} for index in range(20)]}, indent=2) + "\n"

    stored = write_artifact_text(logical, payload, force_compress=True)

    assert stored == compressed_path_for(logical)
    assert stored.name == "panel.json.gz"
    assert not logical.exists()
    metadata = load_integrity_metadata(stored)
    assert metadata["uncompressed_sha256"] == sha256_bytes(payload.encode())
    assert metadata["uncompressed_size_bytes"] == len(payload.encode())
    assert metadata["compressed_sha256"] == sha256_bytes(stored.read_bytes())
    assert metadata["compressed_size_bytes"] == len(stored.read_bytes())
    assert metadata["gzip_mtime"] == 0
    assert metadata["roundtrip_verified"] is True
    assert read_artifact_text(logical) == payload
    assert read_artifact_text(stored) == payload
    assert artifact_payload_sha256(logical) == metadata["uncompressed_sha256"]
    assert verify_compressed_artifact(stored)["valid"] is True


def test_plain_small_artifact_remains_backward_compatible(tmp_path):
    logical = tmp_path / "small.json"
    payload = '{"ok": true}\n'

    stored = write_artifact_text(logical, payload)

    assert stored == logical
    assert logical.exists()
    assert not compressed_path_for(logical).exists()
    assert read_artifact_bytes(logical) == payload.encode()


def test_integrity_tampering_fails_closed(tmp_path):
    logical = tmp_path / "records.jsonl"
    write_artifact_text(logical, '{"row": 1}\n', force_compress=True)
    integrity_path = integrity_path_for(logical)
    metadata = json.loads(integrity_path.read_text(encoding="utf-8"))
    metadata["uncompressed_sha256"] = "0" * 64
    integrity_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    assert verify_compressed_artifact(logical)["valid"] is False
    with pytest.raises(ValueError, match="integrity failure"):
        read_artifact_text(logical)


def test_compress_in_place_preserves_exact_uncompressed_bytes(tmp_path):
    logical = tmp_path / "artifact.json"
    payload = json.dumps({"payload": "x" * 1024}, indent=2) + "\n"
    logical.write_text(payload, encoding="utf-8")
    before = payload.encode()

    stored = compress_artifact_in_place(logical, force_compress=True)

    assert stored == compressed_path_for(logical)
    assert not logical.exists()
    assert read_artifact_bytes(logical) == before
    assert verify_compressed_artifact(stored)["valid"] is True


def test_artifact_index_verifies_hash_bound_entries(tmp_path):
    logical = tmp_path / "indexed.json"
    payload = '{"indexed": true}\n'
    write_artifact_text(logical, payload, force_compress=True)
    index_path = tmp_path / "artifact-index.jsonl"

    write_artifact_index([logical], index_path, root=tmp_path)
    rows = [json.loads(line) for line in index_path.read_text(encoding="utf-8").splitlines()]

    assert rows == [artifact_index_entry(logical, root=tmp_path)]
    result = verify_artifact_index(index_path, root=tmp_path)
    assert result["valid"] is True
    assert result["entries"] == 1
    assert result["valid_entries"] == 1

    rows[0]["uncompressed_sha256"] = "0" * 64
    index_path.write_text(json.dumps(rows[0], sort_keys=True) + "\n", encoding="utf-8")
    tampered = verify_artifact_index(index_path, root=tmp_path)
    assert tampered["valid"] is False
    assert any("uncompressed_sha256" in error for error in tampered["errors"])


def test_cli_verify_artifact_index_command_is_explicit_and_offline(capsys):
    from argparse import Namespace
    from pathlib import Path

    from ipl_sentiment_trading.artifact_store import load_artifact_index
    from ipl_sentiment_trading.cli import _cmd_verify_artifact_index

    index = Path("docs/research/artifact-index.jsonl")
    assert _cmd_verify_artifact_index(Namespace(index=index)) == 0
    out = capsys.readouterr().out
    expected_entries = len(load_artifact_index(index))
    assert "valid=True" in out
    assert f"entries={expected_entries}" in out
    assert expected_entries >= 38
    assert "offline_only=True" in out


def test_zero_byte_compressed_payload_is_hash_bound(tmp_path):
    logical = tmp_path / "empty.jsonl"
    write_artifact_text(logical, "", force_compress=True)

    verification = verify_compressed_artifact(logical)

    assert verification["valid"] is True
    assert verification["uncompressed_sha256"] == sha256_bytes(b"")
    assert verification["uncompressed_size_bytes"] == 0
    assert read_artifact_bytes(logical) == b""
