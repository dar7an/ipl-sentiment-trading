"""Prompt/response freezing for reproducible decision experiments.

A manifest freezes exact prompts before a live experiment. Response records are
append-only, reference the manifest arm, and store both the complete payload
and hashes so later analysis can distinguish "the same frozen call" from a
quietly edited prompt.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ipl_sentiment_trading.artifact_store import (
    artifact_exists,
    compressed_path_for,
    read_artifact_text,
    write_artifact_text,
)
from ipl_sentiment_trading.jev.types import DecideFn, DecideResult, Question
from ipl_sentiment_trading.research.provenance import (
    ProviderMetadata,
    metadata_from_decide,
    redact_secret_fields,
    with_response_model,
)


def canonical_json(value: Any) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_text(canonical_json(value))


def questions_payload(questions: dict[str, Question]) -> dict[str, dict[str, Any]]:
    payload = {}
    for key, question in sorted(questions.items()):
        row = question.model_dump(mode="json")
        if question.type == "choice":
            row["criteria"] = [
                {"key": option, "meaning": meaning}
                for option, meaning in question.criteria.items()
            ]
        payload[key] = row
    return payload


def prompt_payload(requested_model: str, state: str, questions: dict[str, Question]) -> dict[str, Any]:
    return {
        "model": requested_model,
        "state": state,
        "questions": questions_payload(questions),
    }


def prompt_hash(requested_model: str, state: str, questions: dict[str, Question]) -> str:
    return sha256_json(prompt_payload(requested_model, state, questions))


def response_hash(result: DecideResult) -> str:
    return sha256_json(result)


def write_manifest(
    path: str | Path,
    *,
    experiment_id: str,
    requested_model: str,
    prompts: dict[str, tuple[str, dict[str, Question]]],
    metadata: dict[str, Any] | None = None,
    arm_metadata: dict[str, dict[str, Any]] | None = None,
) -> str:
    """Write a create-once frozen prompt manifest and return its hash.

    `prompts` maps arm name -> (state, questions). Optional per-arm metadata
    can freeze audit labels such as expected canary answers and option order;
    it is part of the manifest hash but intentionally not part of the provider
    prompt hash. Raising on an existing file is intentional: a frozen manifest
    must not be silently revised in place.
    """
    target = Path(path)
    if artifact_exists(target):
        raise FileExistsError(f"Frozen manifest already exists: {target}")
    arms = []
    for name, (state, questions) in sorted(prompts.items()):
        arm = {
            "name": name,
            "state": state,
            "questions": questions_payload(questions),
            "prompt_sha256": prompt_hash(requested_model, state, questions),
        }
        if arm_metadata and name in arm_metadata:
            arm["metadata"] = arm_metadata[name]
        arms.append(arm)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "created_at": datetime.now(UTC).isoformat(),
        "requested_model": requested_model,
        "metadata": metadata or {},
        "arms": arms,
    }
    manifest["manifest_sha256"] = compute_manifest_hash(manifest)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_artifact_text(target, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return manifest["manifest_sha256"]


def load_manifest(path: str | Path) -> dict[str, Any]:
    return json.loads(read_artifact_text(path))


def compute_manifest_hash(manifest: dict[str, Any]) -> str:
    """Hash the immutable manifest content, excluding the stored hash field itself."""
    payload = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    return sha256_json(payload)


def verify_manifest(manifest: dict[str, Any]) -> bool:
    return manifest.get("manifest_sha256") == compute_manifest_hash(manifest)


def manifest_arm(manifest: dict[str, Any], arm_name: str) -> dict[str, Any]:
    for arm in manifest.get("arms", []):
        if arm.get("name") == arm_name:
            return arm
    raise KeyError(f"Unknown frozen prompt arm: {arm_name}")


def compute_record_hash(record: dict[str, Any]) -> str:
    """Hash the immutable record content, excluding the stored hash field itself."""
    payload = {key: value for key, value in record.items() if key != "record_sha256"}
    return sha256_json(payload)


def verify_frozen_record(record: dict[str, Any]) -> bool:
    """Verify internal request, response, raw-response, and record integrity hashes."""
    if record.get("record_sha256") != compute_record_hash(record):
        return False
    if record.get("prompt_sha256") != sha256_json(record.get("request")):
        return False
    if record.get("response_sha256") != sha256_json(record.get("response")):
        return False
    if "raw_response_sha256" in record:
        return record.get("raw_response_sha256") == sha256_json(record.get("raw_response"))
    return True


def load_response_records(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    if not artifact_exists(source):
        return []
    records = []
    resolved_text = read_artifact_text(source)
    for line_no, line in enumerate(resolved_text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Corrupt frozen response record at {source}:{line_no}") from exc
    return records


def append_frozen_response(
    path: str | Path,
    *,
    manifest_path: str | Path,
    arm_name: str,
    requested_model: str,
    state: str,
    questions: dict[str, Question],
    result: DecideResult,
    provider: ProviderMetadata,
    raw_response: Any | None = None,
    cache_hit: bool | None = None,
) -> str:
    """Append one frozen response and return its record hash.

    ``raw_response`` is optional because injected/offline deciders and cache hits
    may not have transport-boundary JSON. When present, secret-looking fields
    must already have been redacted by the client boundary; they are redacted
    again here before persistence as a fail-safe.
    """
    manifest = load_manifest(manifest_path)
    if not verify_manifest(manifest):
        raise ValueError(f"Frozen manifest failed integrity verification: {manifest_path}")
    arm = manifest_arm(manifest, arm_name)
    p_hash = prompt_hash(requested_model, state, questions)
    if p_hash != arm.get("prompt_sha256"):
        raise ValueError(f"Prompt hash mismatch for frozen arm {arm_name!r}")
    existing = load_response_records(path)
    replicate_index = sum(
        1 for row in existing if row.get("arm_name") == arm_name and row.get("prompt_sha256") == p_hash
    )
    provider = with_response_model(provider, result)
    safe_raw_response = redact_secret_fields(raw_response) if raw_response is not None else None
    record: dict[str, Any] = {
        "schema_version": 1,
        "recorded_at": datetime.now(UTC).isoformat(),
        "manifest_sha256": manifest.get("manifest_sha256", ""),
        "arm_name": arm_name,
        "replicate_index": replicate_index,
        "prompt_sha256": p_hash,
        "response_sha256": response_hash(result),
        "cache_hit": cache_hit,
        "provider": provider.model_dump(mode="json"),
        "request": prompt_payload(requested_model, state, questions),
        "response": result.model_dump(mode="json"),
    }
    if safe_raw_response is not None:
        record["raw_response"] = safe_raw_response
        record["raw_response_sha256"] = sha256_json(safe_raw_response)
    record["record_sha256"] = sha256_json(record)
    target = Path(path)
    if compressed_path_for(target).exists():
        raise ValueError(f"Frozen compressed responses are sealed and cannot be appended: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
    return record["record_sha256"]


def _decide_with_optional_raw(
    inner: DecideFn,
    state: str,
    questions: dict[str, Question],
) -> tuple[DecideResult, Any | None, bool | None]:
    owner = getattr(inner, "__self__", None)
    for candidate in (owner, inner):
        method = getattr(candidate, "decide_with_raw", None)
        if callable(method):
            call = method(state, questions)
            return call.result, call.raw_response, call.cache_hit
    return inner(state, questions), None, None


class FreezingDecide:
    """Wrap a DecideFn and freeze every response against a pre-registered arm."""

    def __init__(
        self,
        inner: DecideFn,
        *,
        responses_path: str | Path,
        manifest_path: str | Path,
        arm_name: str,
        requested_model: str,
        provider: ProviderMetadata | None = None,
    ) -> None:
        self.inner = inner
        self.responses_path = Path(responses_path)
        self.manifest_path = Path(manifest_path)
        self.arm_name = arm_name
        self.requested_model = requested_model
        self.provider = provider or metadata_from_decide(inner)

    def validate_prompt(self, state: str, questions: dict[str, Question]) -> None:
        if self.provider.requested_model and self.provider.requested_model != self.requested_model:
            raise ValueError(
                f"Wrapped provider requests {self.provider.requested_model!r}, "
                f"not frozen model {self.requested_model!r}"
            )
        manifest = load_manifest(self.manifest_path)
        if not verify_manifest(manifest):
            raise ValueError(f"Frozen manifest failed integrity verification: {self.manifest_path}")
        arm = manifest_arm(manifest, self.arm_name)
        if prompt_hash(self.requested_model, state, questions) != arm.get("prompt_sha256"):
            raise ValueError(f"Prompt hash mismatch for frozen arm {self.arm_name!r}")

    def __call__(self, state: str, questions: dict[str, Question]) -> DecideResult:
        self.validate_prompt(state, questions)
        result, raw_response, cache_hit = _decide_with_optional_raw(self.inner, state, questions)
        append_frozen_response(
            self.responses_path,
            manifest_path=self.manifest_path,
            arm_name=self.arm_name,
            requested_model=self.requested_model,
            state=state,
            questions=questions,
            result=result,
            provider=self.provider,
            raw_response=raw_response,
            cache_hit=cache_hit,
        )
        return result


class FrozenReplayDecide:
    """Offline DecideFn backed by frozen response records; never calls a provider."""

    def __init__(
        self,
        responses_path: str | Path,
        *,
        requested_model: str,
        arm_name: str | None = None,
        manifest_path: str | Path | None = None,
        expected_manifest_sha256: str | None = None,
        replicate_index: int = 0,
    ) -> None:
        if manifest_path is None and expected_manifest_sha256 is None:
            raise ValueError("Frozen replay requires a manifest path or externally anchored manifest hash")
        expected_hash = expected_manifest_sha256
        if manifest_path is not None:
            manifest = load_manifest(manifest_path)
            if not verify_manifest(manifest):
                raise ValueError("Frozen replay manifest failed integrity verification")
            expected_hash = manifest.get("manifest_sha256", "")
        self.records = load_response_records(responses_path)
        self.requested_model = requested_model
        self.arm_name = arm_name
        self.replicate_index = replicate_index
        self._by_prompt: dict[str, DecideResult] = {}
        for record in self.records:
            if arm_name is not None and record.get("arm_name") != arm_name:
                continue
            if record.get("replicate_index") != replicate_index:
                continue
            if record.get("manifest_sha256") != expected_hash:
                raise ValueError("Frozen response is not bound to the expected manifest hash")
            if not verify_frozen_record(record):
                raise ValueError("Frozen response record failed integrity verification")
            key = str(record.get("prompt_sha256", ""))
            if key in self._by_prompt:
                raise ValueError(f"Duplicate frozen response for prompt hash {key} and replicate {replicate_index}")
            self._by_prompt[key] = DecideResult.model_validate(record["response"])

    def __call__(self, state: str, questions: dict[str, Question]) -> DecideResult:
        key = prompt_hash(self.requested_model, state, questions)
        try:
            return self._by_prompt[key]
        except KeyError as exc:
            raise KeyError("No frozen response exists for this exact prompt") from exc
