"""Offline tests for Arctic Shift/Reddit thread-census provenance ingestion."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from ipl_sentiment_trading.artifact_store import read_artifact_text
from ipl_sentiment_trading.provenance.reddit_census import (
    ArcticShiftClient,
    RequestBudget,
    RequestBudgetExhausted,
    ThreadDiscoveryState,
    ThreadSelectionValidation,
    analyze_thread_candidate,
    parse_match_thread_title,
    run_thread_census,
    structural_denominator_for_season,
    targets_for_seasons,
    write_census_outputs,
)
from ipl_sentiment_trading.provenance.schemas import MissingnessReason, VerificationStatus

FIXED_REQUESTED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
FIXED_GENERATED_AT = datetime(2026, 1, 2, 4, 5, 6, tzinfo=UTC)


def post(
    thread_id: str,
    title: str,
    created_utc: int,
    *,
    author: str = "CricketMatchBot",
    num_comments: int = 10,
    score: int = 5,
    retrieved_on: int | None = None,
    retrieved_utc: int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": thread_id,
        "title": title,
        "created_utc": created_utc,
        "subreddit": "Cricket",
        "author": author,
        "num_comments": num_comments,
        "score": score,
        "url": f"https://www.reddit.com/r/Cricket/comments/{thread_id}/synthetic/",
    }
    if retrieved_on is not None:
        payload["retrieved_on"] = retrieved_on
    if retrieved_utc is not None:
        payload["retrieved_utc"] = retrieved_utc
    return payload


def run_mocked_census(
    payloads: list[dict[str, Any]] | dict[str, Any],
    *,
    seasons: tuple[int, ...],
    labels: tuple[str, ...] = ("opening",),
    budget: int = 10,
) -> tuple[Any, list[httpx.Request]]:
    requests: list[httpx.Request] = []
    responses = payloads if isinstance(payloads, list) else [payloads]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        response_payload = responses[min(len(requests) - 1, len(responses) - 1)]
        return httpx.Response(200, json=response_payload)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = ArcticShiftClient(
        client=http_client,
        budget=RequestBudget(budget),
        clock=lambda: FIXED_REQUESTED_AT,
    )
    targets = targets_for_seasons(seasons, labels=labels)
    result = run_thread_census(
        targets=targets,
        seasons=seasons,
        client=client,
        generated_at=FIXED_GENERATED_AT,
    )
    http_client.close()
    return result, requests


def target_row(result: Any, match_key: str) -> Any:
    return next(row for row in result.coverage if row.match_key == match_key)


def test_opening_discovery_selects_benchmark_and_preserves_exact_probe_provenance(tmp_path: Path):
    created = 1711112526
    retrieved = 1711112542
    correct = post(
        "1bkyp43",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        created,
        num_comments=16746,
        score=838,
        retrieved_on=retrieved,
    )
    wrong_match = post(
        "wrong02",
        "Match Thread: 2nd Match - Punjab Kings vs Delhi Capitals",
        created + 10,
        retrieved_on=retrieved + 10,
    )
    noise = post("noise", "IPL opening ceremony discussion", created - 100, retrieved_on=retrieved)
    result, requests = run_mocked_census({"data": [noise, correct, wrong_match], "error": None}, seasons=(2024,))

    row = target_row(result, "ipl-2024-league-01")
    assert row.state is ThreadDiscoveryState.CANONICAL_THREAD_OBSERVED
    assert row.canonical_thread_id == "1bkyp43"
    assert row.selection_validation is ThreadSelectionValidation.STRUCTURE_VALIDATED_TEAM_SPINE_MISSING
    assert row.benchmark_observed is True
    assert row.benchmark_rediscovered is True
    assert row.returned_post_count == 3
    assert len(result.coverage) == 74
    assert len(result.missingness) == 74
    assert sum(row.state is ThreadDiscoveryState.NOT_SCANNED for row in result.coverage) == 73

    selected = next(candidate for candidate in result.candidates if candidate.selected)
    assert selected.thread_id == "1bkyp43"
    assert selected.match_score == 90
    assert selected.retrieval_time_field == "retrieved_on"
    assert selected.archive_retrieval_lag_seconds == 16
    assert selected.payload_sha256 == hashlib.sha256(
        json.dumps(correct, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    rejected = next(candidate for candidate in result.candidates if candidate.thread_id == "wrong02")
    assert not rejected.selected
    assert "different-match-number" in rejected.contradictions
    assert all("body" not in candidate.payload_fields for candidate in result.candidates)
    assert all("selftext" not in candidate.payload_fields for candidate in result.candidates)

    assert len(requests) == 1
    assert requests[0].method == "GET"
    probe = result.probes[0]
    assert probe.exact_url == str(requests[0].url)
    assert "after=2024-03-22+11%3A30%3A00" in probe.exact_url
    assert "before=2024-03-22+14%3A10%3A00" in probe.exact_url
    assert "retrieved_utc" not in probe.exact_url
    assert probe.status_code == 200
    assert probe.ok is True
    assert probe.requested_at == FIXED_REQUESTED_AT
    assert probe.artifact is not None
    assert probe.artifact.uri == probe.exact_url
    assert probe.artifact.retrieved_at == FIXED_REQUESTED_AT
    assert probe.artifact.sha256 == probe.response_sha256
    assert len(probe.response_sha256) == 64
    assert probe.response_byte_size is not None and probe.response_byte_size > 0

    not_scanned = target_row(result, "ipl-2024-playoff-final")
    assert not_scanned.state is ThreadDiscoveryState.NOT_SCANNED
    not_scanned_missing = next(record for record in result.missingness if record.match_key == "ipl-2024-playoff-final")
    assert not_scanned_missing.reason is MissingnessReason.SOURCE_COVERAGE_NOT_STARTED
    target_missing = next(record for record in result.missingness if record.match_key == "ipl-2024-league-01")
    assert target_missing.reason is MissingnessReason.NOT_COLLECTED
    assert "comment ingestion is outside" in target_missing.detail

    paths = write_census_outputs(result, tmp_path)
    assert len(read_artifact_text(paths["coverage"]).splitlines()) == 74
    assert len(read_artifact_text(paths["missingness"]).splitlines()) == 74
    probes = [json.loads(line) for line in read_artifact_text(paths["probes"]).splitlines()]
    assert probes[0]["response_sha256"] == probe.response_sha256
    summary = json.loads(read_artifact_text(paths["summary"]))
    assert summary["requests_attempted"] == 1
    assert summary["benchmarks"]["rediscovered"] == 1
    assert summary["coverage_state_counts"]["not-scanned"] == 73


def test_final_matching_uses_team_pair_when_fixture_spine_supplies_it():
    created = 1716728361
    correct = post(
        "1d10tre",
        "Match Thread: Final - Kolkata Knight Riders vs Sunrisers Hyderabad",
        created,
        num_comments=100,
        retrieved_on=created + 20,
    )
    alternate_wrong_teams = post(
        "altfinal",
        "Match Thread: Final - Chennai Super Kings vs Mumbai Indians",
        created + 20,
        num_comments=999,
        retrieved_on=created + 40,
    )
    result, _ = run_mocked_census(
        {"data": [alternate_wrong_teams, correct], "error": None},
        seasons=(2024,),
        labels=("final",),
    )
    # The audit-benchmark target has no team spine. Injecting teams here tests
    # the production matching path without treating benchmark labels as input.
    target = targets_for_seasons((2024,), labels=("final",))[0].model_copy(
        update={"teams": ("Kolkata Knight Riders", "Sunrisers Hyderabad")}
    )

    probe = result.probes[0]
    candidates = tuple(
        analyze_thread_candidate(payload=payload, target=target, probe=probe)
        for payload in (alternate_wrong_teams, correct)
    )
    by_id = {candidate.thread_id: candidate for candidate in candidates}
    assert by_id["1d10tre"].target_team_match_count == 2
    assert by_id["1d10tre"].match_score == 110
    assert "team-pair-mismatch" in by_id["altfinal"].contradictions
    assert set(by_id["1d10tre"].parsed_teams) == {"Kolkata Knight Riders", "Sunrisers Hyderabad"}


def test_title_parser_normalizes_historical_team_aliases():
    is_match, number, stage, teams = parse_match_thread_title(
        "Match Thread: 1st Match - Mumbai Indians vs Rising Pune Supergiants"
    )
    assert is_match is True
    assert number == 1
    assert stage is None
    assert set(teams) == {"Mumbai Indians", "Rising Pune Supergiant"}

    is_match, number, stage, teams = parse_match_thread_title(
        "Match Thread: Eliminator - Royal Challengers Bangalore vs Delhi Daredevils"
    )
    assert is_match is True
    assert number is None
    assert stage == "eliminator"
    assert set(teams) == {"Royal Challengers Bengaluru", "Delhi Capitals"}


def test_schema_heterogeneity_is_normalized_without_discarding_field_provenance():
    target = targets_for_seasons((2021,), labels=("opening",))[0]
    probe = run_mocked_census({"data": [], "error": None}, seasons=(2021,))[0].probes[0]
    created = 1617971435
    retrieved_on_payload = post(
        "mng5mo",
        "Match Thread: 1st Match - Mumbai Indians vs Royal Challengers Bengaluru",
        created,
        retrieved_on=created + 15,
    )
    retrieved_utc_payload = post(
        "mng5mo",
        "Match Thread: 1st Match - Mumbai Indians vs Royal Challengers Bengaluru",
        created,
    )
    retrieved_utc_payload["retrieved_utc"] = created + 10368000

    newer = analyze_thread_candidate(payload=retrieved_on_payload, target=target, probe=probe)
    older = analyze_thread_candidate(payload=retrieved_utc_payload, target=target, probe=probe)
    assert newer.retrieval_time_field == "retrieved_on"
    assert newer.archive_retrieval_lag_seconds == 15
    assert older.retrieval_time_field == "retrieved_utc"
    assert older.archive_retrieval_lag_seconds == 10368000
    assert "retrieved_utc" in older.payload_fields


def test_api_timeout_is_scan_failure_not_source_absence():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"data": None, "error": "Timeout. Maybe slow down a bit"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = ArcticShiftClient(
        client=http_client,
        budget=RequestBudget(2),
        clock=lambda: FIXED_REQUESTED_AT,
    )
    targets = targets_for_seasons((2016,), labels=("opening",))
    result = run_thread_census(
        targets=targets,
        seasons=(2016,),
        client=client,
        generated_at=FIXED_GENERATED_AT,
    )
    http_client.close()

    row = target_row(result, "ipl-2016-league-01")
    assert row.state is ThreadDiscoveryState.SCAN_FAILED
    assert row.benchmark_rediscovered is None
    assert result.candidates == ()
    missing = next(record for record in result.missingness if record.match_key == row.match_key)
    assert missing.reason is MissingnessReason.RETRIEVAL_UNVERIFIED
    assert missing.confidence is VerificationStatus.UNKNOWN
    assert "not evidence that no thread exists" in missing.detail
    assert result.api_reachable is False
    assert result.probes[0].response_sha256


def test_legacy_title_candidate_is_preserved_without_inventing_canonical_identity():
    created = 1460208631
    legacy = post(
        "4e1916",
        "Match Thread: Mumbai Indians vs Rising Pune Supergiants at Wankhede Stadium, Mumbai",
        created,
        author="rCricketBot",
        num_comments=1304,
        retrieved_on=created + 3324080,
    )
    result, _ = run_mocked_census({"data": [legacy], "error": None}, seasons=(2016,))
    row = target_row(result, "ipl-2016-league-01")
    assert row.state is ThreadDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
    assert row.canonical_thread_id is None
    assert row.unvalidated_thread_ids == ("4e1916",)
    assert row.benchmark_observed is True
    assert row.selection_validation is ThreadSelectionValidation.NO_SELECTION
    missing = next(record for record in result.missingness if record.match_key == row.match_key)
    assert missing.reason is MissingnessReason.SOURCE_IDENTITY_UNVALIDATED
    assert "without inventing a canonical thread identity" in missing.detail



def test_legacy_schema_candidate_suppresses_exact_duplicate_without_team_spine():
    created = 1464529843
    legacy = post(
        "4lkfmh",
        "Match Thread: Royal Challengers Bangalore vs To Be Decided at M. Chinnaswamy Stadium, Bengaluru",
        created,
        author="rCricketBot",
        num_comments=3400,
        retrieved_on=created + 100,
    )
    exact_duplicate = post(
        "4lkhuk",
        "Match Thread: Indian Premier League, Final: Royal Challengers Bangalore v Sunrisers Hyderabad at Bangalore",
        created + 30,
        author="[deleted]",
        num_comments=3,
        retrieved_on=created + 130,
    )
    result, _ = run_mocked_census(
        {"data": [legacy, exact_duplicate], "error": None},
        seasons=(2016,),
        labels=("final",),
    )
    row = target_row(result, "ipl-2016-playoff-final")
    assert row.state is ThreadDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
    assert row.canonical_thread_id is None
    assert set(row.unvalidated_thread_ids) == {"4lkfmh", "4lkhuk"}
    assert row.benchmark_observed is True
    assert all(not candidate.selected for candidate in result.candidates)



def test_successful_empty_scan_is_source_not_found_within_window_only():
    result, _ = run_mocked_census({"data": [], "error": None}, seasons=(2021,))
    row = target_row(result, "ipl-2021-league-01")
    assert row.state is ThreadDiscoveryState.NO_MATCH_THREAD_OBSERVED
    assert row.benchmark_rediscovered is False
    missing = next(record for record in result.missingness if record.match_key == row.match_key)
    assert missing.reason is MissingnessReason.SOURCE_NOT_FOUND
    assert "does not prove" in missing.detail


def test_request_budget_is_a_hard_stop_before_transport():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"data": [], "error": None})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = ArcticShiftClient(
        client=http_client,
        budget=RequestBudget(0),
        clock=lambda: FIXED_REQUESTED_AT,
    )
    with pytest.raises(RequestBudgetExhausted):
        run_thread_census(
            targets=targets_for_seasons((2024,), labels=("opening",)),
            seasons=(2024,),
            client=client,
            generated_at=FIXED_GENERATED_AT,
        )
    http_client.close()
    assert calls == 0


def test_structural_denominators_match_independent_cricsheet_shape():
    denominator_2016 = structural_denominator_for_season(2016)
    denominator_2024 = structural_denominator_for_season(2024)
    assert denominator_2016.expected_match_count == 60
    assert denominator_2024.expected_match_count == 74
    assert "ipl-2016-league-56" in denominator_2016.match_keys
    assert "ipl-2024-league-70" in denominator_2024.match_keys
    assert denominator_2024.match_keys[-4:] == (
        "ipl-2024-playoff-qualifier-1",
        "ipl-2024-playoff-eliminator",
        "ipl-2024-playoff-qualifier-2",
        "ipl-2024-playoff-final",
    )
    assert denominator_2024.verification_status is VerificationStatus.VERIFIED_SOURCE_INSPECTION
