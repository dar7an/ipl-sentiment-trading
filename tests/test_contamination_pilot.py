from __future__ import annotations

import json

import pytest

from ipl_sentiment_trading.artifact_store import artifact_exists, compress_artifact_in_place, read_artifact_text
from ipl_sentiment_trading.jev.types import DecideCall, DecideResult, NoulA, NoulQ, Usage
from ipl_sentiment_trading.research.contamination_pilot import (
    BudgetedDeciderFactory,
    BudgetMeter,
    CappedDecide,
    PilotBudgetError,
    PilotInputError,
    PilotSelection,
    build_pilot_fixture,
    estimate_manifest_budget,
    run_pilot,
    verify_frozen_run,
)
from ipl_sentiment_trading.research.freezing import append_frozen_response, write_manifest
from ipl_sentiment_trading.research.provenance import ProviderMetadata


def test_pilot_fixture_uses_real_point_in_time_comments_without_upvotes():
    built = build_pilot_fixture(PilotSelection(1, "chunk_10", "test"), sample_k=4)
    metadata = built.metadata

    assert metadata["eligible_comment_count"] == 136
    assert metadata["quarantined_outside_window_count"] == 0
    assert metadata["upvotes_used"] is False
    assert len(metadata["candidate_timestamps"]) == 4
    assert len(metadata["candidate_sha256"]) == 4
    assert all(
        metadata["interval_start"] <= timestamp < metadata["interval_end_cutoff"]
        for timestamp in metadata["candidate_timestamps"]
    )
    assert "(+" not in built.fixture.state
    assert len(built.fixture.questions) == 13
    assert "Royal Challengers Bengaluru" in built.fixture.state
    assert metadata["source_file_sha256"]


def test_manifest_budget_counts_frozen_calls_and_conservative_cost():
    manifest = {
        "requested_model": "jev-1.14.0",
        "arms": [
            {"name": "a", "state": "x" * 100, "questions": {}},
            {"name": "b", "state": "x" * 200, "questions": {}},
        ],
    }

    estimate = estimate_manifest_budget(manifest, replicates=2)

    assert estimate["planned_decide_calls"] == 4
    assert estimate["planned_unique_prompts"] == 2
    assert estimate["planning_cost_upper_bound_usd"] < 0.001
    assert estimate["max_single_call_input_token_upper_bound"] > 0
    assert estimate["planning_bytes_per_token"] == 0.5


def test_manifest_budget_accepts_configured_planning_proxy_and_validates_it():
    manifest = {
        "requested_model": "jev-1.14.0",
        "arms": [{"name": "a", "state": "x" * 100, "questions": {}}],
    }

    default_estimate = estimate_manifest_budget(manifest)
    byte_proportional_estimate = estimate_manifest_budget(manifest, planning_bytes_per_token=1.0)

    assert byte_proportional_estimate["planning_bytes_per_token"] == 1.0
    assert "not a tokenizer guarantee" in byte_proportional_estimate["method"]
    assert (
        byte_proportional_estimate["planning_input_token_upper_bound"]
        < default_estimate["planning_input_token_upper_bound"]
    )
    with pytest.raises(PilotInputError, match="planning_bytes_per_token"):
        estimate_manifest_budget(manifest, planning_bytes_per_token=0)


def test_capped_decide_blocks_projected_cost_cap_before_provider_call():
    class ExplodingClient:
        calls = 0

        def decide_with_raw(self, state, questions):
            del state, questions
            self.calls += 1
            raise AssertionError("provider must not be called")

    meter = BudgetMeter(max_calls=2, max_cost_usd=0.01, price_per_input_token_usd=0.001)
    decide = CappedDecide(ExplodingClient(), meter, 10)

    with pytest.raises(PilotBudgetError, match=">= cap"):
        decide("state", {})

    assert meter.request_attempts == 0
    assert meter.completed_calls == 0


def test_capped_decide_counts_attempts_and_blocks_call_cap():
    class FakeClient:
        def __init__(self):
            self.calls = 0

        def decide_with_raw(self, state, questions):
            del state, questions
            self.calls += 1
            return DecideCall(
                result=DecideResult(model="fake", usage=Usage(input_tokens=10, output_tokens=1)),
                raw_response={"answers": {}},
                cache_hit=False,
            )

    client = FakeClient()
    meter = BudgetMeter(max_calls=1, max_cost_usd=1.0, price_per_input_token_usd=0.000001)
    decide = CappedDecide(client, meter, 10)

    decide("state", {})
    with pytest.raises(PilotBudgetError, match="decide-call cap"):
        decide("state", {})

    assert client.calls == 1
    assert meter.request_attempts == 1
    assert meter.completed_calls == 1
    assert meter.input_tokens == 10


def test_budget_preflight_rejects_excess_calls_before_provider_use(tmp_path):
    manifest_path = tmp_path / "manifest.json"
    questions = {"q": NoulQ(instructions="Is this cricket?")}
    write_manifest(
        manifest_path,
        experiment_id="budget-test",
        requested_model="jev-1.14.0",
        prompts={"a": ("state a", questions), "b": ("state b", questions)},
    )

    class ExplodingClient:
        calls = 0

    factory = BudgetedDeciderFactory(
        client=ExplodingClient(),
        manifest_path=manifest_path,
        max_calls=1,
        max_cost_usd=5.0,
        replicates=1,
    )

    with pytest.raises(PilotBudgetError, match="above cap"):
        factory("anonymized", "main")

    assert ExplodingClient.calls == 0
    assert not (tmp_path / "preinvocation_budget.json").exists()
    assert factory.budget_estimate is not None


def test_offline_pilot_run_is_replayable_and_not_real_model_evidence(tmp_path, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.delenv("JEV_API_KEY", raising=False)
    output_dir = tmp_path / "run"
    report_prefix = tmp_path / "report" / "pilot"

    machine = run_pilot(
        mode="offline-fake",
        output_dir=output_dir,
        report_prefix=report_prefix,
        sample_k=2,
    )

    assert machine["pilot"]["real_model_ran"] is False
    assert machine["pilot"]["offline_validation_only"] is True
    assert machine["pilot"]["provider_request_attempts"] == 0
    assert machine["replay_verified"] is True
    assert machine["pilot"]["frozen_response_records"] == 121
    assert machine["positive_control"]["status"] == "insufficient"
    assert artifact_exists(report_prefix.with_suffix(".json"))
    assert report_prefix.with_suffix(".md").exists()

    verification = verify_frozen_run(output_dir, requested_model="offline-injected-decider")
    assert verification["valid"] is True
    assert verification["response_records"] == 121
    assert verification["replayed_arms"] == 121

    written = json.loads(read_artifact_text(report_prefix.with_suffix(".json")))
    assert written["pilot"]["selections"][0]["upvotes_used"] is False
    assert written["pilot"]["selections"][0]["candidate_timestamps"]
    markdown = report_prefix.with_suffix(".md").read_text()
    assert "byte/token planning proxy, not a tokenizer guarantee" in markdown
    assert "Descriptive correct-team probability-mass diagnostics" in markdown
    assert "Clusters with recovery" in markdown
    assert "not validated inferential evidence" in markdown


def test_cli_report_prefix_defaults_to_fresh_output_dir(monkeypatch, tmp_path):
    from argparse import Namespace

    from ipl_sentiment_trading.research import contamination_pilot

    output_dir = tmp_path / "fresh-run"
    captured = {}

    def fake_run_pilot(**kwargs):
        captured.update(kwargs)
        return {"overall_status": "pass", "pilot": {"mode": "offline-fake"}}

    monkeypatch.setattr(contamination_pilot, "run_pilot", fake_run_pilot)
    args = Namespace(
        mode="offline-fake",
        output_dir=output_dir,
        report_prefix=None,
        no_report_files=False,
        data_dir=None,
        sample_k=1,
        max_calls=1,
        max_cost_usd=1.0,
        model="offline-injected-decider",
        replicates=1,
        planning_bytes_per_token=0.5,
    )

    assert contamination_pilot._cmd_run(args) == 0
    assert captured["report_prefix"] == output_dir


def test_verify_frozen_run_replays_every_replicate_record(tmp_path):
    state = "small replicated prompt"
    questions = {"q": NoulQ(instructions="Is this cricket?")}
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="verify-replicates",
        requested_model="jev-test",
        prompts={"arm": (state, questions)},
    )
    provider = ProviderMetadata(provider="offline-fake", requested_model="jev-test")
    for replicate in range(2):
        result = DecideResult(
            model="offline-fake",
            answers={"q": NoulA(type="noul", noul=0.5 + replicate * 0.1)},
        )
        append_frozen_response(
            responses_path,
            manifest_path=manifest_path,
            arm_name="arm",
            requested_model="jev-test",
            state=state,
            questions=questions,
            result=result,
            provider=provider,
        )

    verification = verify_frozen_run(tmp_path, requested_model="jev-test")

    assert verification["valid"] is True
    assert verification["response_records"] == 2
    assert verification["replayed_response_records"] == 2
    assert verification["replayed_arms"] == 1


def test_verify_frozen_run_replays_compressed_manifest_and_responses(tmp_path):
    state = "compressed replay prompt"
    questions = {"q": NoulQ(instructions="Is this cricket?")}
    manifest_path = tmp_path / "manifest.json"
    responses_path = tmp_path / "responses.jsonl"
    write_manifest(
        manifest_path,
        experiment_id="verify-compressed",
        requested_model="jev-test",
        prompts={"arm": (state, questions)},
    )
    append_frozen_response(
        responses_path,
        manifest_path=manifest_path,
        arm_name="arm",
        requested_model="jev-test",
        state=state,
        questions=questions,
        result=DecideResult(model="offline-fake", answers={"q": NoulA(type="noul", noul=0.5)}),
        provider=ProviderMetadata(provider="offline-fake", requested_model="jev-test"),
    )

    compress_artifact_in_place(manifest_path, force_compress=True)
    compress_artifact_in_place(responses_path, force_compress=True)
    verification = verify_frozen_run(tmp_path, requested_model="jev-test")

    assert verification["valid"] is True
    assert verification["artifact_storage_valid"] is True
    assert verification["artifact_storage"]["manifest"]["valid"] is True
    assert verification["artifact_storage"]["responses"]["valid"] is True
    assert verification["response_records"] == 1
    assert verification["replayed_response_records"] == 1
