from __future__ import annotations

import json

import httpx
import pytest

from ipl_sentiment_trading.jev.cache import MemoryCache
from ipl_sentiment_trading.jev.client import DecideClient
from ipl_sentiment_trading.jev.types import ChoiceQ, DecideResult, NoulA, NoulQ
from ipl_sentiment_trading.research.freezing import (
    FreezingDecide,
    FrozenReplayDecide,
    load_response_records,
    write_manifest,
)
from ipl_sentiment_trading.research.provenance import (
    ProviderMetadata,
    metadata_from_decide,
    sanitize_endpoint,
    with_response_model,
)


def _questions():
    return {"edge_is_real": NoulQ(instructions="Is the stated edge real?")}


def _fake_decide():
    calls = []

    def decide(state, questions):
        calls.append((state, questions))
        return DecideResult(
            model="fake-jev-0",
            answers={"edge_is_real": NoulA(type="noul", noul=0.73)},
            usage={"input_tokens": 11, "output_tokens": 1},
        )

    decide.calls = calls
    return decide


def test_manifest_freezes_exact_prompt_and_response_for_offline_replay(tmp_path):
    state = "Frozen experiment state: crowd confidence appears genuine."
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    manifest_hash = write_manifest(
        manifest_path,
        experiment_id="contamination-pilot",
        requested_model="jev-test",
        prompts={"baseline": (state, questions)},
        metadata={"purpose": "offline fixture"},
    )
    assert len(manifest_hash) == 64
    with pytest.raises(FileExistsError):
        write_manifest(
            manifest_path,
            experiment_id="contamination-pilot",
            requested_model="jev-test",
            prompts={"baseline": (state, questions)},
        )

    fake = _fake_decide()
    provider = ProviderMetadata(
        provider="offline-fake",
        endpoint="in-memory",
        requested_model="jev-test",
        client="pytest-fixture",
    )
    freezing = FreezingDecide(
        fake,
        responses_path=responses_path,
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=provider,
    )
    result = freezing(state, questions)
    assert result.answers["edge_is_real"].noul == 0.73

    records = load_response_records(responses_path)
    assert len(records) == 1
    record = records[0]
    assert record["manifest_sha256"] == manifest_hash
    assert record["arm_name"] == "baseline"
    assert record["replicate_index"] == 0
    assert record["request"]["state"] == state
    assert record["request"]["questions"]["edge_is_real"]["instructions"] == "Is the stated edge real?"
    assert record["response"]["answers"]["edge_is_real"]["noul"] == 0.73
    assert record["provider"]["provider"] == "offline-fake"
    assert record["provider"]["requested_model"] == "jev-test"
    assert record["provider"]["response_model"] == "fake-jev-0"
    assert len(record["prompt_sha256"]) == 64
    assert len(record["response_sha256"]) == 64

    replay = FrozenReplayDecide(
        responses_path, requested_model="jev-test", arm_name="baseline", manifest_path=manifest_path
    )
    assert replay(state, questions).answers["edge_is_real"].noul == 0.73
    with pytest.raises(KeyError, match="No frozen response"):
        replay(state + " edited", questions)


def test_manifest_can_freeze_per_arm_audit_metadata_without_changing_prompt_hash(tmp_path):
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    write_manifest(
        manifest_path,
        experiment_id="arm-metadata",
        requested_model="jev-test",
        prompts={"baseline": ("original", questions)},
        arm_metadata={
            "baseline": {
                "canary_ground_truth": {"expected_choices": {"alpha_identity": "Team A"}},
                "option_order": {"alpha_identity": ["Team A", "cannot_determine"]},
            }
        },
    )
    from ipl_sentiment_trading.research.freezing import prompt_hash

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    arm = payload["arms"][0]
    assert arm["prompt_sha256"] == prompt_hash("jev-test", "original", questions)
    assert arm["metadata"]["canary_ground_truth"]["expected_choices"]["alpha_identity"] == "Team A"
    assert arm["metadata"]["option_order"]["alpha_identity"] == ["Team A", "cannot_determine"]
    assert len(arm["prompt_sha256"]) == 64


def test_freezing_captures_redacted_raw_response_and_cache_hit(tmp_path):
    state = "Frozen experiment state: crowd confidence appears genuine."
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="raw-response-capture",
        requested_model="jev-test",
        prompts={"baseline": (state, questions)},
    )
    payload = {
        "model": "fake-jev-0",
        "answers": {"edge_is_real": {"type": "noul", "noul": 0.73}},
        "usage": {"input_tokens": 11, "output_tokens": 1},
        "provider_extra": {"api_key": "must-not-be-persisted", "request_id": "raw-1"},
    }
    client = DecideClient(
        api_key="test-key",
        base_url="https://decide.example.test/v1/decide",
        model="jev-test",
        cache=MemoryCache(),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
    )
    freezing = FreezingDecide(
        client.decide,
        responses_path=responses_path,
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
    )
    freezing(state, questions)
    freezing(state, questions)
    records = load_response_records(responses_path)
    assert len(records) == 2
    assert records[0]["cache_hit"] is False
    assert records[0]["raw_response"]["provider_extra"]["api_key"] == "<redacted>"
    assert records[0]["raw_response"]["provider_extra"]["request_id"] == "raw-1"
    assert records[0]["raw_response"]["usage"]["input_tokens"] == 11
    assert len(records[0]["raw_response_sha256"]) == 64
    assert records[1]["cache_hit"] is True
    assert "raw_response" not in records[1]
    replay = FrozenReplayDecide(
        responses_path,
        requested_model="jev-test",
        arm_name="baseline",
        manifest_path=manifest_path,
    )
    assert replay(state, questions).answers["edge_is_real"].noul == 0.73


def test_freezing_rejects_prompts_not_in_preregistered_arm(tmp_path):
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="strictness",
        requested_model="jev-test",
        prompts={"baseline": ("original", questions)},
    )
    freezing = FreezingDecide(
        _fake_decide(),
        responses_path=responses_path,
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=ProviderMetadata(provider="offline-fake", requested_model="jev-test"),
    )
    with pytest.raises(ValueError, match="Prompt hash mismatch"):
        freezing("edited after freezing", questions)
    assert not freezing.inner.calls


def test_tampered_manifest_fails_integrity_verification(tmp_path):
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    write_manifest(
        manifest_path,
        experiment_id="integrity",
        requested_model="jev-test",
        prompts={"baseline": ("original", questions)},
    )
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["metadata"] = {"tampered": "yes"}
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    freezing = FreezingDecide(
        _fake_decide(),
        responses_path=tmp_path / "responses.jsonl",
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=ProviderMetadata(provider="offline-fake", requested_model="jev-test"),
    )
    with pytest.raises(ValueError, match="integrity verification"):
        freezing("original", questions)


def test_replicates_are_indexed_and_replay_stays_strict(tmp_path):
    state = "repeatable frozen prompt"
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="replication",
        requested_model="jev-test",
        prompts={"baseline": (state, questions)},
    )
    freezing = FreezingDecide(
        _fake_decide(),
        responses_path=responses_path,
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=ProviderMetadata(provider="offline-fake", requested_model="jev-test"),
    )
    freezing(state, questions)
    freezing(state, questions)
    assert [row["replicate_index"] for row in load_response_records(responses_path)] == [0, 1]
    replay0 = FrozenReplayDecide(
        responses_path, requested_model="jev-test", arm_name="baseline", manifest_path=manifest_path
    )
    replay1 = FrozenReplayDecide(
        responses_path, requested_model="jev-test", arm_name="baseline", manifest_path=manifest_path,
        replicate_index=1,
    )
    assert replay0(state, questions).answers["edge_is_real"].noul == 0.73
    assert replay1(state, questions).answers["edge_is_real"].noul == 0.73


def test_tampered_frozen_response_fails_replay_integrity(tmp_path):
    state = "repeatable frozen prompt"
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="replay-integrity",
        requested_model="jev-test",
        prompts={"baseline": (state, questions)},
    )
    freezing = FreezingDecide(
        _fake_decide(),
        responses_path=responses_path,
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=ProviderMetadata(provider="offline-fake", requested_model="jev-test"),
    )
    freezing(state, questions)
    rows = [json.loads(line) for line in responses_path.read_text(encoding="utf-8").splitlines()]
    rows[0]["response"]["answers"]["edge_is_real"]["noul"] = 0.99
    responses_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="integrity verification"):
        FrozenReplayDecide(
        responses_path, requested_model="jev-test", arm_name="baseline", manifest_path=manifest_path
    )


def test_provider_metadata_from_injected_decide_is_explicitly_non_secret():
    metadata = metadata_from_decide(_fake_decide())
    assert metadata.provider == "injected"
    assert "key" not in json.dumps(metadata.extra).lower()
    enriched = with_response_model(metadata, DecideResult(model="fake-jev-0"))
    assert enriched.response_model == "fake-jev-0"


def test_endpoint_logging_strips_userinfo_query_and_fragment():
    assert (
        sanitize_endpoint("https://user:secret@example.test:8443/v1/decide?api_key=abc#frag")
        == "https://example.test:8443/v1/decide"
    )
    assert sanitize_endpoint("user:secret@example.test/v1/decide?api_key=abc") == "example.test/v1/decide"


def test_choice_option_order_changes_frozen_prompt_hash():
    from ipl_sentiment_trading.research.freezing import prompt_hash

    first = {"canary": ChoiceQ(instructions="identify", criteria={"a": "Alpha", "b": "Beta"})}
    reordered = {"canary": ChoiceQ(instructions="identify", criteria={"b": "Beta", "a": "Alpha"})}
    assert prompt_hash("model", "state", first) != prompt_hash("model", "state", reordered)


def test_freezing_rejects_wrong_wrapped_model_before_provider_call(tmp_path):
    questions = _questions()
    manifest_path = tmp_path / "manifest.json"
    write_manifest(
        manifest_path,
        experiment_id="model-binding",
        requested_model="jev-test",
        prompts={"baseline": ("original", questions)},
    )
    fake = _fake_decide()
    freezing = FreezingDecide(
        fake,
        responses_path=tmp_path / "responses.jsonl",
        manifest_path=manifest_path,
        arm_name="baseline",
        requested_model="jev-test",
        provider=ProviderMetadata(provider="offline-fake", requested_model="other-model"),
    )
    with pytest.raises(ValueError, match="not frozen model"):
        freezing("original", questions)
    assert not fake.calls
