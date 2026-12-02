"""Deterministic compressed storage for derived JSON research artifacts.

The logical artifact identity remains its uncompressed ``.json``/``.jsonl``
payload. Large derived payloads may be stored as ``<logical>.gz`` with a
sidecar integrity file that binds the gzip bytes to the exact uncompressed
SHA-256 and byte length. Readers accept either the logical or compressed path.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

COMPRESSIBLE_SUFFIXES = {".json", ".jsonl"}
DEFAULT_COMPRESSION_THRESHOLD_BYTES = 16 * 1024
GZIP_SUFFIX = ".gz"
INTEGRITY_SUFFIX = ".integrity.json"
COMPRESSED_ARTIFACT_SCHEMA = "compressed-json-artifact/v1"
ARTIFACT_INDEX_SCHEMA = "research-artifact-index/v1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deterministic_gzip(data: bytes) -> bytes:
    """Return gzip bytes with zero mtime and no embedded original filename."""

    buffer = io.BytesIO()
    with gzip.GzipFile(
        filename="",
        mode="wb",
        fileobj=buffer,
        compresslevel=9,
        mtime=0,
    ) as handle:
        handle.write(data)
    return buffer.getvalue()


def compressed_path_for(path: str | Path) -> Path:
    source = Path(path)
    if source.name.endswith(GZIP_SUFFIX):
        return source
    return source.with_name(source.name + GZIP_SUFFIX)


def logical_path_for(path: str | Path) -> Path:
    source = Path(path)
    if source.name.endswith(GZIP_SUFFIX):
        return source.with_name(source.name[: -len(GZIP_SUFFIX)])
    return source


def integrity_path_for(path: str | Path) -> Path:
    compressed = compressed_path_for(path)
    return compressed.with_name(compressed.name + INTEGRITY_SUFFIX)


def is_compressible_artifact_path(path: str | Path) -> bool:
    return logical_path_for(path).suffix in COMPRESSIBLE_SUFFIXES


def resolve_artifact_path(path: str | Path) -> Path:
    """Resolve a logical or compressed artifact path to existing storage.

    Plain storage wins when both forms exist so a caller that explicitly
    materialized the logical uncompressed file observes those exact bytes.
    """

    source = Path(path)
    if source.exists():
        return source
    if source.name.endswith(GZIP_SUFFIX):
        plain = logical_path_for(source)
        if plain.exists():
            return plain
    else:
        compressed = compressed_path_for(source)
        if compressed.exists():
            return compressed
    return source


def artifact_exists(path: str | Path) -> bool:
    return resolve_artifact_path(path).exists()


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _metadata_payload(
    *,
    logical_path: Path,
    compressed_path: Path,
    uncompressed: bytes,
    compressed: bytes,
) -> dict[str, Any]:
    return {
        "schema_version": COMPRESSED_ARTIFACT_SCHEMA,
        "compression": "gzip",
        "gzip_mtime": 0,
        "payload_format": logical_path.suffix.removeprefix("."),
        "logical_file": logical_path.name,
        "compressed_file": compressed_path.name,
        "uncompressed_sha256": sha256_bytes(uncompressed),
        "uncompressed_size_bytes": len(uncompressed),
        "compressed_sha256": sha256_bytes(compressed),
        "compressed_size_bytes": len(compressed),
        "roundtrip_verified": gzip.decompress(compressed) == uncompressed,
    }


def _metadata_bytes(metadata: dict[str, Any]) -> bytes:
    return (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_integrity_metadata(
    *,
    logical_path: Path,
    compressed_path: Path,
    uncompressed: bytes,
    compressed: bytes,
) -> dict[str, Any]:
    metadata = _metadata_payload(
        logical_path=logical_path,
        compressed_path=compressed_path,
        uncompressed=uncompressed,
        compressed=compressed,
    )
    if not metadata["roundtrip_verified"]:
        raise ValueError(f"compressed artifact roundtrip failed before write: {compressed_path}")
    _atomic_write_bytes(integrity_path_for(compressed_path), _metadata_bytes(metadata))
    return metadata


def load_integrity_metadata(path: str | Path) -> dict[str, Any]:
    integrity_path = integrity_path_for(path)
    return json.loads(integrity_path.read_text(encoding="utf-8"))


def validate_metadata_against_payload(
    metadata: dict[str, Any],
    *,
    uncompressed: bytes,
    compressed: bytes,
) -> list[str]:
    errors: list[str] = []
    expected = {
        "schema_version": COMPRESSED_ARTIFACT_SCHEMA,
        "compression": "gzip",
        "gzip_mtime": 0,
        "uncompressed_sha256": sha256_bytes(uncompressed),
        "uncompressed_size_bytes": len(uncompressed),
        "compressed_sha256": sha256_bytes(compressed),
        "compressed_size_bytes": len(compressed),
        "roundtrip_verified": True,
    }
    for key, value in expected.items():
        if metadata.get(key) != value:
            errors.append(f"integrity metadata {key} mismatch")
    return errors


def read_artifact_bytes(path: str | Path, *, verify_metadata: bool = True) -> bytes:
    """Read exact uncompressed payload bytes from plain or gzip storage."""

    source = Path(path)
    resolved = resolve_artifact_path(source)
    if not resolved.exists():
        raise FileNotFoundError(f"artifact not found as plain or compressed storage: {source}")
    stored = resolved.read_bytes()
    if not resolved.name.endswith(GZIP_SUFFIX):
        return stored
    try:
        payload = gzip.decompress(stored)
    except OSError as exc:
        raise ValueError(f"compressed artifact cannot be decoded: {resolved}") from exc
    integrity_path = integrity_path_for(resolved)
    if verify_metadata and integrity_path.exists():
        metadata = json.loads(integrity_path.read_text(encoding="utf-8"))
        errors = validate_metadata_against_payload(metadata, uncompressed=payload, compressed=stored)
        if errors:
            raise ValueError(f"compressed artifact integrity failure at {resolved}: {', '.join(errors)}")
    return payload


def read_artifact_text(path: str | Path, *, verify_metadata: bool = True) -> str:
    return read_artifact_bytes(path, verify_metadata=verify_metadata).decode("utf-8")


def artifact_payload_sha256(path: str | Path) -> str:
    return sha256_bytes(read_artifact_bytes(path))


def write_artifact_bytes(
    path: str | Path,
    data: bytes,
    *,
    compression_threshold: int = DEFAULT_COMPRESSION_THRESHOLD_BYTES,
    force_compress: bool = False,
) -> Path:
    """Write a JSON/JSONL artifact, using deterministic gzip for large payloads.

    The return value is the actual storage path. For compressed payloads the
    logical plain file is removed only after the gzip member and sidecar have
    been written and the exact byte-for-byte roundtrip has been verified.
    """

    logical = logical_path_for(path)
    compressed_path = compressed_path_for(logical)
    should_compress = is_compressible_artifact_path(logical) and (
        force_compress or len(data) >= compression_threshold
    )
    if not should_compress:
        _atomic_write_bytes(logical, data)
        compressed_path.unlink(missing_ok=True)
        integrity_path_for(logical).unlink(missing_ok=True)
        return logical

    compressed = deterministic_gzip(data)
    if gzip.decompress(compressed) != data:
        raise ValueError(f"compressed artifact roundtrip failed before write: {compressed_path}")
    _atomic_write_bytes(compressed_path, compressed)
    _write_integrity_metadata(
        logical_path=logical,
        compressed_path=compressed_path,
        uncompressed=data,
        compressed=compressed,
    )
    logical.unlink(missing_ok=True)
    return compressed_path


def write_artifact_text(
    path: str | Path,
    text: str,
    *,
    compression_threshold: int = DEFAULT_COMPRESSION_THRESHOLD_BYTES,
    force_compress: bool = False,
) -> Path:
    return write_artifact_bytes(
        path,
        text.encode("utf-8"),
        compression_threshold=compression_threshold,
        force_compress=force_compress,
    )


def compress_artifact_in_place(
    path: str | Path,
    *,
    compression_threshold: int = DEFAULT_COMPRESSION_THRESHOLD_BYTES,
    force_compress: bool = False,
) -> Path:
    """Compress an existing logical artifact after proving exact roundtrip."""

    logical = logical_path_for(path)
    compressed = compressed_path_for(logical)
    if compressed.exists():
        read_artifact_bytes(compressed)
        return compressed
    if not logical.exists():
        raise FileNotFoundError(f"cannot compress missing artifact: {logical}")
    if not is_compressible_artifact_path(logical):
        return logical
    payload = logical.read_bytes()
    if not force_compress and len(payload) < compression_threshold:
        return logical
    return write_artifact_bytes(logical, payload, force_compress=True)


def verify_compressed_artifact(path: str | Path) -> dict[str, Any]:
    """Offline-verify one compressed artifact and its sidecar hash binding."""

    compressed_path = compressed_path_for(path)
    logical = logical_path_for(path)
    errors: list[str] = []
    compressed = b""
    uncompressed = b""
    decoded = False
    metadata: dict[str, Any] = {}
    if not compressed_path.is_file():
        errors.append("compressed artifact is missing")
    else:
        compressed = compressed_path.read_bytes()
        if len(compressed) < 10 or compressed[:2] != b"\x1f\x8b":
            errors.append("artifact is not gzip data")
        else:
            if compressed[4:8] != b"\x00\x00\x00\x00":
                errors.append("gzip mtime is not zero")
            try:
                uncompressed = gzip.decompress(compressed)
                decoded = True
            except OSError as exc:
                errors.append(f"gzip decode failed: {exc}")
    integrity_path = integrity_path_for(compressed_path)
    if not integrity_path.is_file():
        errors.append("integrity sidecar is missing")
    else:
        try:
            metadata = json.loads(integrity_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"integrity sidecar cannot be decoded: {exc}")
    if compressed and decoded and metadata:
        errors.extend(
            validate_metadata_against_payload(metadata, uncompressed=uncompressed, compressed=compressed)
        )
        if metadata.get("logical_file") != logical.name:
            errors.append("integrity metadata logical_file mismatch")
        if metadata.get("compressed_file") != compressed_path.name:
            errors.append("integrity metadata compressed_file mismatch")
    return {
        "path": str(compressed_path),
        "logical_path": str(logical),
        "integrity_path": str(integrity_path),
        "valid": not errors,
        "errors": errors,
        "uncompressed_sha256": sha256_bytes(uncompressed) if decoded else "",
        "uncompressed_size_bytes": len(uncompressed),
        "compressed_sha256": sha256_bytes(compressed) if compressed else "",
        "compressed_size_bytes": len(compressed),
    }


def artifact_index_entry(path: str | Path, *, root: str | Path) -> dict[str, Any]:
    """Build one compact JSONL index entry for a verified compressed artifact."""

    root_path = Path(root).resolve()
    verification = verify_compressed_artifact(path)
    if not verification["valid"]:
        raise ValueError(f"cannot index invalid compressed artifact: {path}: {verification['errors']}")
    compressed_path = compressed_path_for(path).resolve()
    logical = logical_path_for(path).resolve()
    integrity = integrity_path_for(path).resolve()
    return {
        "schema_version": ARTIFACT_INDEX_SCHEMA,
        "path_root": "repository",
        "path": compressed_path.relative_to(root_path).as_posix(),
        "logical_path": logical.relative_to(root_path).as_posix(),
        "integrity_path": integrity.relative_to(root_path).as_posix(),
        "compression": "gzip",
        "gzip_mtime": 0,
        "payload_format": logical.suffix.removeprefix("."),
        "uncompressed_sha256": verification["uncompressed_sha256"],
        "uncompressed_size_bytes": verification["uncompressed_size_bytes"],
        "compressed_sha256": verification["compressed_sha256"],
        "compressed_size_bytes": verification["compressed_size_bytes"],
    }


def write_artifact_index(
    paths: Iterable[str | Path],
    index_path: str | Path,
    *,
    root: str | Path,
) -> Path:
    entries = [artifact_index_entry(path, root=root) for path in paths]
    entries.sort(key=lambda row: row["logical_path"])
    payload = "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in entries)
    target = Path(index_path)
    _atomic_write_bytes(target, payload.encode("utf-8"))
    return target


def load_artifact_index(index_path: str | Path) -> list[dict[str, Any]]:
    rows = []
    for line_no, line in enumerate(Path(index_path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"corrupt artifact index at {index_path}:{line_no}") from exc
    return rows


def verify_artifact_index(index_path: str | Path, *, root: str | Path) -> dict[str, Any]:
    """Offline-verify every entry in a compact compressed-artifact index."""

    root_path = Path(root)
    rows = load_artifact_index(index_path)
    results = []
    errors: list[str] = []
    seen: set[str] = set()
    for row in rows:
        logical = str(row.get("logical_path", ""))
        compressed = str(row.get("path", ""))
        if row.get("schema_version") != ARTIFACT_INDEX_SCHEMA:
            errors.append(f"{logical}: unsupported index schema")
        if row.get("path_root") != "repository":
            errors.append(f"{logical}: unsupported path root")
        if logical in seen:
            errors.append(f"{logical}: duplicate index entry")
        seen.add(logical)
        if not compressed or compressed_path_for(logical).as_posix() != compressed:
            entry_errors = ["index compressed path is not logical_path plus .gz"]
        else:
            entry_errors = []
        verification = verify_compressed_artifact(root_path / compressed)
        entry_errors.extend(verification["errors"])
        for key in (
            "uncompressed_sha256",
            "uncompressed_size_bytes",
            "compressed_sha256",
            "compressed_size_bytes",
        ):
            if row.get(key) != verification[key]:
                entry_errors.append(f"index {key} mismatch")
        if row.get("integrity_path") != integrity_path_for(root_path / compressed).relative_to(root_path).as_posix():
            entry_errors.append("index integrity_path mismatch")
        if row.get("compression") != "gzip" or row.get("gzip_mtime") != 0:
            entry_errors.append("index compression metadata mismatch")
        errors.extend(f"{logical}: {error}" for error in entry_errors)
        results.append({"logical_path": logical, "path": compressed, "valid": not entry_errors, "errors": entry_errors})
    return {
        "schema_version": 1,
        "index_path": str(index_path),
        "entries": len(rows),
        "valid_entries": sum(1 for row in results if row["valid"]),
        "valid": not errors and len(rows) == len(results),
        "errors": errors,
        "results": results,
        "offline_only": True,
    }
