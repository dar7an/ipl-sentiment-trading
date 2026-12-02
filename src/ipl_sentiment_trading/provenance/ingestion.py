"""Immutable artifact storage helpers for provenance-carrying ingestion."""

from __future__ import annotations

import hashlib
import shutil
from datetime import datetime
from pathlib import Path

from ipl_sentiment_trading.provenance.schemas import ArtifactRef


class ArtifactStoreError(RuntimeError):
    """Raised when an immutable artifact cannot be stored or verified."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_aware_datetime(value: datetime, *, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value


def store_immutable_artifact(
    *,
    source_path: Path,
    store_dir: Path,
    source_id: str,
    source_uri: str,
    retrieved_at: datetime,
    media_type: str,
    artifact_id_prefix: str,
    retrieval_notes: str = "",
) -> ArtifactRef:
    """Copy bytes into a content-addressed immutable store without mutation.

    Existing content is never overwritten. If the content-addressed path already
    exists, its hash must be identical to the input artifact.
    """
    require_aware_datetime(retrieved_at, field_name="retrieved_at")
    if not source_path.is_file():
        raise ArtifactStoreError(f"artifact does not exist or is not a file: {source_path}")
    sha256 = sha256_file(source_path)
    byte_size = source_path.stat().st_size
    suffix = source_path.suffix or ".bin"
    store_dir.mkdir(parents=True, exist_ok=True)
    destination = store_dir / f"{sha256}{suffix}"
    if destination.exists():
        if sha256_file(destination) != sha256:
            raise ArtifactStoreError(f"immutable artifact path hash collision: {destination}")
    else:
        temporary = destination.with_name(destination.name + ".tmp")
        try:
            shutil.copyfile(source_path, temporary)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    return ArtifactRef(
        artifact_id=f"{artifact_id_prefix}-{sha256[:16]}",
        source_id=source_id,
        uri=source_uri,
        sha256=sha256,
        byte_size=byte_size,
        media_type=media_type,
        retrieved_at=retrieved_at,
        retrieval_notes=retrieval_notes,
    )
