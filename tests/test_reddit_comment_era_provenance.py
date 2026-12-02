"""Offline tests for the season-era Reddit comment-provenance pilot."""

from __future__ import annotations

import gzip
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from ipl_sentiment_trading.provenance.reddit_census import RequestBudget
from ipl_sentiment_trading.provenance.reddit_comment_era_provenance import (
    BackoffPolicy,
    EraValidatedTarget,
    SelectionStatus,
    TargetFinalStatus,
    TargetRole,
    build_exact_window_url,
    fixed_comment_window,
    input_artifact_reference,
    load_inputs_and_select,
    render_markdown_report,
    run_era_comment_pilot,
    scan_payload_for_forbidden_content,
    validate_era_pilot_artifacts,
    write_era_pilot_outputs,
)
from ipl_sentiment_trading.provenance.reddit_comment_provenance import TransientCommentHttpClient

REPO_ROOT = Path(__file__).resolve().parents[1]
CENSUS_DIR = REPO_ROOT / "docs/research/reddit-thread-census-author-era-2016-2026"
FIXED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
HMAC_KEY = b"offline-era-test-key-not-a-secret"


@pytest.fixture(scope="module")
def census_inputs():
    return load_inputs_and_select(census_dir=CENSUS_DIR, repo_root=REPO_ROOT)


class FakeMonotonic:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def polarity(text: str) -> dict[str, float]:
    return {"positive": 0.2, "neutral": 0.8, "negative": 0.0, "compound": 0.4}


def make_target(slot: str, season: int, role: TargetRole, thread_id: str, created: datetime) -> EraValidatedTarget:
    window = fixed_comment_window(created)
    return EraValidatedTarget(
        target_slot_id=slot,
        season=season,
        role=role,
        match_key=f"ipl-{season}-league-01" if role is TargetRole.OPENING else f"ipl-{season}-playoff-final",
        fixture_date=created.date().isoformat(),
        thread_id=thread_id,
        thread_created_utc=created,
        window_start=window.start,
        window_end=window.end,
        coverage_derivation_id=f"coverage-{thread_id}",
        candidate_id=f"candidate-{thread_id}",
        candidate_payload_sha256="0" * 64,
        candidate_discovery_probe_ids=("discovery-probe",),
        spine_payload_sha256="1" * 64,
    )


def make_targets(count: int) -> tuple[EraValidatedTarget, ...]:
    base = datetime(2024, 3, 22, 13, 2, 6, tzinfo=UTC)
    roles = (TargetRole.OPENING, TargetRole.FINAL)
    return tuple(
        make_target(
            slot=f"ipl-{2024 + index}-{roles[index % 2].value}",
            season=2024 + index,
            role=roles[index % 2],
            thread_id=f"thread{index}",
            created=base + timedelta(days=index),
        )
        for index in range(count)
    )


def comment_payload(target: EraValidatedTarget, suffix: str, offset_seconds: int, *, parent: str) -> dict[str, Any]:
    created = int((target.window_start + timedelta(seconds=offset_seconds)).timestamp())
    return {
        "id": f"raw-comment-id-{suffix}-must-not-leak",
        "author": f"raw-author-{suffix}-must-not-leak",
        "body": f"raw body {suffix} must not leak",
        "created_utc": created,
        "retrieved_on": created + 17,
        "edited": False,
        "score": 2,
        "link_id": f"t3_{target.thread_id}",
        "parent_id": parent,
        "permalink": f"raw-permalink-{suffix}-must-not-leak",
        "_meta": {"retrieved_2nd_on": created + 129_600, "is_edited": False, "was_deleted_later": False},
    }


def success_payload(target: EraValidatedTarget) -> dict[str, Any]:
    top = comment_payload(target, "top", 5, parent=f"t3_{target.thread_id}")
    reply = comment_payload(target, "reply", 10, parent="t1_raw-parent-id-must-not-leak")
    outside = comment_payload(target, "outside", 7200, parent=f"t3_{target.thread_id}")
    return {"data": [top, reply, outside], "error": None}


def artifact_payload_text(output_dir: Path) -> str:
    chunks: list[str] = []
    for path in sorted(output_dir.glob("*.gz")):
        chunks.append(gzip.decompress(path.read_bytes()).decode("utf-8"))
    return "\n".join(chunks)


def run_synthetic(
    tmp_path: Path,
    census_inputs,
    handler,
    *,
    target_count: int = 2,
    max_requests: int = 30,
    policy: BackoffPolicy | None = None,
):
    manifest, selection_rows, _selected = census_inputs
    targets = make_targets(target_count)
    rows = tuple(row for row in selection_rows if row.target_slot_id in {target.target_slot_id for target in targets})
    fake_time = FakeMonotonic()
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(max_requests), clock=lambda: FIXED_AT)
    result = run_era_comment_pilot(
        targets=targets,
        client=client,
        generated_at=FIXED_AT,
        selection_rows=rows,
        input_manifest=manifest,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
        policy=policy or BackoffPolicy(),
        monotonic=fake_time,
        sleeper=fake_time.sleep,
        clock=lambda: FIXED_AT,
    )
    http_client.close()
    return result, targets, fake_time


def test_real_census_selection_preserves_exact_22_slot_denominator_and_input_hashes(census_inputs):
    manifest, rows, targets = census_inputs

    assert len(rows) == 22
    assert len(targets) == 20
    assert sum(row.selection_status is SelectionStatus.SELECTED for row in rows) == 20
    excluded = {row.target_slot_id: row for row in rows if row.selection_status is SelectionStatus.EXCLUDED}
    assert set(excluded) == {"ipl-2017-final", "ipl-2023-final"}
    assert excluded["ipl-2017-final"].coverage_state == "unvalidated-match-thread-candidates"
    assert excluded["ipl-2023-final"].coverage_state == "unvalidated-match-thread-candidates"
    assert "coverage-state-not-validated-thread-observed" in excluded["ipl-2017-final"].exclusion_reasons
    assert excluded["ipl-2017-final"].unvalidated_thread_ids
    assert all(row.denominator_key_present for row in rows)
    assert all(row.spine_row_count == 1 for row in rows)
    assert all(row.coverage_row_count == 1 for row in rows)

    by_name = {Path(row.logical_path).name: row for row in manifest}
    assert by_name["coverage.jsonl"].uncompressed_sha256 == (
        "225841bb0b98791eb3b4cef83c8ee5d7eb42780962b26c45aeadb002d1ee14e5"
    )
    assert by_name["thread-candidates.jsonl"].uncompressed_sha256 == (
        "0065c8144832c666c18bf7cc2b1c89aec2c24aab8c9236c42df636f567923c60"
    )
    assert by_name["fixture-spine.jsonl"].uncompressed_sha256 == (
        "b855db52dfcd67db27e23edab3743a58dfdb7985c5911ba1e34f101f67573c26"
    )
    assert by_name["denominators.json"].uncompressed_sha256 == (
        "c6dd31a4689a915fa734b5c2cdd8e3f09d06a15b5f3568d522d858bd3ee77aa1"
    )
    assert all("benchmark" not in row.logical_path for row in manifest)


def test_fixed_window_and_exact_arctic_url_are_cross_era_comparable():
    created = datetime(2024, 3, 22, 13, 2, 6, tzinfo=UTC)
    target = make_target("ipl-2024-opening", 2024, TargetRole.OPENING, "threadx", created)

    assert target.window_start == datetime(2024, 3, 22, 14, 2, 6, tzinfo=UTC)
    assert target.window_end == datetime(2024, 3, 22, 16, 2, 6, tzinfo=UTC)
    url, params = build_exact_window_url(target)

    assert url.startswith("https://arctic-shift.photon-reddit.com/api/comments/search?")
    assert params == {
        "link_id": "threadx",
        "after": "2024-03-22 14:02:06",
        "before": "2024-03-22 16:02:06",
        "limit": "10",
        "sort": "asc",
    }
    assert "sort_type" not in params
    assert "size" not in params


def test_synthetic_success_derives_provenance_without_persisting_raw_private_fields(tmp_path, census_inputs):
    def handler(request: httpx.Request) -> httpx.Response:
        thread_id = request.url.params["link_id"]
        target = next(target for target in make_targets(2) if target.thread_id == thread_id)
        return httpx.Response(200, json=success_payload(target))

    result, targets, fake_time = run_synthetic(tmp_path, census_inputs, handler)

    assert len(result.probes) == 2
    assert result.summary["request_accounting"]["requests_attempted"] == 2
    assert result.summary["overall"]["successful_request_count"] == 2
    assert result.summary["overall"]["returned_payload_count"] == 6
    assert result.summary["overall"]["derived_record_count"] == 4
    assert result.summary["overall"]["top_level_count"] == 2
    assert result.summary["overall"]["reply_count"] == 2
    assert result.summary["overall"]["retrieval_time_available_count"] == 4
    assert result.summary["overall"]["second_retrieval_time_available_count"] == 4
    assert fake_time.sleeps == [10.0]
    assert result.probes[1].seconds_since_prior_request_start == 10.0
    assert all(record.vader_compound == 0.4 for record in result.records)
    assert all(record.comment_keyed_hash != "raw-comment-id-top-must-not-leak" for record in result.records)

    output_dir = tmp_path / "artifacts"
    paths = write_era_pilot_outputs(result, output_dir)
    validation = validate_era_pilot_artifacts(output_dir, paths.values(), repo_root=REPO_ROOT)
    assert validation["valid"] is True
    assert validation["offline_only"] is True
    assert validation["input_artifact_hash_scan"] == "all exact uncompressed hashes match"
    payload_text = artifact_payload_text(output_dir)
    for forbidden in (
        "raw-author-top-must-not-leak",
        "raw body top must not leak",
        "raw-comment-id-top-must-not-leak",
        "t1_raw-parent-id-must-not-leak",
        "raw-permalink-top-must-not-leak",
        HMAC_KEY.decode(),
    ):
        assert forbidden not in payload_text
    assert not (output_dir / "raw").exists()


def test_retry_uses_real_pacing_and_exponential_backoff_policy(tmp_path, census_inputs):
    attempts: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        thread_id = request.url.params["link_id"]
        attempts[thread_id] = attempts.get(thread_id, 0) + 1
        if thread_id == "thread0" and attempts[thread_id] == 1:
            return httpx.Response(429, json={"data": None, "error": "Too many requests"})
        return httpx.Response(200, json={"data": [], "error": None})

    result, _targets, fake_time = run_synthetic(tmp_path, census_inputs, handler)

    assert len(result.probes) == 3
    assert attempts == {"thread0": 2, "thread1": 1}
    retry = result.probes[-1]
    assert retry.target_slot_id == "ipl-2024-opening"
    assert retry.is_retry is True
    assert retry.attempt_number == 2
    assert retry.retry_reason == "http-429-rate-limited"
    assert retry.backoff_seconds_required == 20.0
    assert retry.backoff_sleep_seconds_before_request == 10.0
    assert fake_time.sleeps == [10.0, 10.0]
    assert all(
        probe.seconds_since_prior_request_start is None or probe.seconds_since_prior_request_start >= 10.0
        for probe in result.probes
    )
    outcome = next(item for item in result.outcomes if item.target_slot_id == "ipl-2024-opening")
    assert outcome.final_status is TargetFinalStatus.SUCCESS_ZERO_PAYLOAD
    assert outcome.request_count == 2

    policy = BackoffPolicy(initial_backoff_seconds=20, multiplier=2, maximum_backoff_seconds=75)
    assert [policy.backoff_after_attempt(number) for number in (1, 2, 3, 4)] == [20, 40, 75, 75]


def test_persistent_429_opens_circuit_and_preserves_not_requested_missingness(tmp_path, census_inputs):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"data": None, "error": "Too many requests"})

    result, _targets, fake_time = run_synthetic(tmp_path, census_inputs, handler, target_count=4)

    assert len(result.probes) == 3
    assert all(probe.status_code == 429 for probe in result.probes)
    assert (
        result.summary["request_accounting"]["circuit_open_reason"]
        == "consecutive-failure-circuit-open-during-initial-pass"
    )
    assert fake_time.sleeps == [10.0, 10.0]
    outcomes = {outcome.target_slot_id: outcome for outcome in result.outcomes}
    assert outcomes["ipl-2027-final"].final_status is TargetFinalStatus.NOT_REQUESTED
    assert outcomes["ipl-2027-final"].missingness_category == "not-requested-consecutive-failure-circuit"
    assert outcomes["ipl-2024-opening"].endpoint_unavailable is True
    assert outcomes["ipl-2024-opening"].fixed_window_absence_observed is False
    assert "not evidence that the fixed window lacked comments" in outcomes["ipl-2024-opening"].explicit_missingness


def test_successful_zero_payload_is_distinct_from_endpoint_unavailability(tmp_path, census_inputs):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [], "error": None})

    result, _targets, _fake_time = run_synthetic(tmp_path, census_inputs, handler, target_count=1)

    outcome = result.outcomes[0]
    assert outcome.final_status is TargetFinalStatus.SUCCESS_ZERO_PAYLOAD
    assert outcome.endpoint_unavailable is False
    assert outcome.fixed_window_absence_observed is True
    assert result.summary["endpoint_unavailability_vs_absence"]["fixed_window_zero_payload_target_count"] == 1
    assert result.summary["endpoint_unavailability_vs_absence"]["endpoint_unavailable_target_count"] == 0


def test_budget_exhaustion_leaves_explicit_missingness(tmp_path, census_inputs):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [], "error": None})

    result, _targets, _fake_time = run_synthetic(tmp_path, census_inputs, handler, target_count=2, max_requests=1)

    assert len(result.probes) == 1
    outcomes = {outcome.target_slot_id: outcome for outcome in result.outcomes}
    assert outcomes["ipl-2025-final"].final_status is TargetFinalStatus.NOT_REQUESTED
    assert outcomes["ipl-2025-final"].missingness_category == "not-requested-budget-exhausted"
    assert result.summary["request_accounting"]["budget_exhausted"] is True


def test_privacy_scanner_fails_closed_on_forbidden_keys():
    problems = scan_payload_for_forbidden_content({"outer": {"body": "raw", "permalink": "raw"}})
    assert len(problems) == 2
    assert any("body" in problem for problem in problems)
    assert any("permalink" in problem for problem in problems)


def test_markdown_report_contains_exact_urls_negative_results_and_conservative_verdict(tmp_path, census_inputs):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [], "error": None})

    result, _targets, _fake_time = run_synthetic(tmp_path, census_inputs, handler, target_count=1)
    report = render_markdown_report(
        result,
        {
            "valid": True,
            "valid_compressed_artifacts": 1,
            "artifact_count": 1,
            "privacy_forbidden_key_scan": "no forbidden keys",
            "raw_response_retention_scan": "no raw directory",
            "input_artifact_hash_scan": "all exact uncompressed hashes match",
        },
    )

    assert "not adequate for causal point-in-time sentiment research" in report
    assert "ipl-2017-final" in report or "ipl-2024-opening" in report
    assert result.probes[0].exact_url in report
    assert "HTTP status distribution" in report
    assert "No PullPush or bulk fallback" in report


def test_input_artifact_reference_reads_compressed_artifact_exactly():
    reference = input_artifact_reference(CENSUS_DIR / "coverage.jsonl", repo_root=REPO_ROOT)
    assert reference.uncompressed_sha256 == "225841bb0b98791eb3b4cef83c8ee5d7eb42780962b26c45aeadb002d1ee14e5"
    assert reference.uncompressed_size_bytes == 754697
