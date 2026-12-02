from __future__ import annotations

import json

import pytest

from ipl_sentiment_trading.jev.types import DecideCall, DecideResult, NoulQ, Usage
from ipl_sentiment_trading.research.contamination_pilot import (
    BudgetedDeciderFactory,
    BudgetMeter,
    CappedDecide,
    PilotBudgetError,
    PilotSelection,
    build_pilot_fixture,
    estimate_manifest_budget,
    run_pilot,
    verify_frozen_run,
)
from ipl_sentiment_trading.research.freezing import write_manifest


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
    assert machine["pilot"]["frozen_response_records"] == 70
    assert report_prefix.with_suffix(".json").exists()
    assert report_prefix.with_suffix(".md").exists()

    verification = verify_frozen_run(output_dir, requested_model="offline-injected-decider")
    assert verification["valid"] is True
    assert verification["response_records"] == 70
    assert verification["replayed_arms"] == 70

    written = json.loads(report_prefix.with_suffix(".json").read_text())
    assert written["pilot"]["selections"][0]["upvotes_used"] is False
    assert written["pilot"]["selections"][0]["candidate_timestamps"]
