"""Offline tests for de novo Reddit thread discovery and immutable capture."""

from __future__ import annotations

import gzip
import hashlib
import json
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx

from ipl_sentiment_trading.artifact_store import read_artifact_text
from ipl_sentiment_trading.provenance.reddit_census import RequestBudget, parse_match_thread_title
from ipl_sentiment_trading.provenance.reddit_denovo_census import (
    CapturedHttpClient,
    CompressedArtifactStore,
    DeNovoDiscoveryState,
    ScanUnitStatus,
    run_denovo_census,
    write_denovo_outputs,
)
from ipl_sentiment_trading.provenance.schemas import MissingnessReason

FIXED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
GENERATED_AT = datetime(2026, 1, 2, 4, 5, 6, tzinfo=UTC)


def epoch(day: str, hhmm: str) -> int:
    hour, minute = (int(part) for part in hhmm.split(":"))
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:{minute:02d}:00+00:00").timestamp())


def post(
    thread_id: str,
    title: str,
    created_utc: int,
    *,
    author: str = "CricketMatchBot",
    num_comments: int = 100,
) -> dict[str, Any]:
    return {
        "id": thread_id,
        "title": title,
        "created_utc": created_utc,
        "subreddit": "Cricket",
        "author": author,
        "num_comments": num_comments,
        "score": 10,
        "url": f"https://www.reddit.com/r/Cricket/comments/{thread_id}/synthetic/",
    }


def cricsheet_zip(rows: list[dict[str, Any]]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for index, row in enumerate(rows):
            event = {"name": "Indian Premier League"}
            if "match_number" in row:
                event["match_number"] = row["match_number"]
            if "stage" in row:
                event["stage"] = row["stage"]
            payload = {
                "meta": {"data_version": "test"},
                "info": {
                    "event": event,
                    "dates": [row["date"]],
                    "teams": row["teams"],
                },
                "innings": [],
            }
            archive.writestr(f"{index + 1}.json", json.dumps(payload))
    return buffer.getvalue()


def run_mocked(
    tmp_path: Path,
    *,
    zip_bytes: bytes,
    opening_payloads: list[dict[str, Any]],
    author_payloads: list[dict[str, Any]] | httpx.Response,
    budget: int = 20,
    benchmark_targets_path: Path | None = None,
):
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if str(request.url).startswith("https://cricsheet.org/downloads/ipl_json.zip"):
            return httpx.Response(200, content=zip_bytes, headers={"content-type": "application/zip"})
        if isinstance(author_payloads, httpx.Response) and "author=" in str(request.url):
            return author_payloads
        payloads = author_payloads if "author=" in str(request.url) else opening_payloads
        return httpx.Response(200, json={"data": payloads, "error": None})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = CapturedHttpClient(
        client=http_client,
        budget=RequestBudget(budget),
        store=CompressedArtifactStore(tmp_path),
        clock=lambda: FIXED_AT,
    )
    result = run_denovo_census(
        seasons=(2024,),
        client=client,
        generated_at=GENERATED_AT,
        benchmark_targets_path=benchmark_targets_path,
    )
    http_client.close()
    return result, requests


def row(result: Any, match_key: str) -> Any:
    return next(item for item in result.coverage if item.match_key == match_key)


def test_de_novo_discovery_validates_team_date_structure_and_preserves_raw_bodies(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            },
            {"date": "2024-03-23", "teams": ["Mumbai Indians", "Kolkata Knight Riders"], "match_number": 2},
        ]
    )
    opening = post(
        "open001",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    second = post(
        "second1",
        "Match Thread: 2nd Match - Mumbai Indians vs Kolkata Knight Riders",
        epoch("2024-03-23", "13:00"),
    )
    unrelated_same_day = post(
        "noise001",
        "Match Thread: 9th Match - Delhi Capitals vs Punjab Kings",
        epoch("2024-03-22", "14:00"),
    )
    result, requests = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        opening_payloads=[opening],
        author_payloads=[opening, second, unrelated_same_day],
    )

    assert result.requests_attempted == 3
    assert result.reddit_requests_attempted == 2
    assert result.spine_requests_attempted == 1
    assert len(requests) == 3
    assert all("open001" not in str(request.url) for request in requests)
    assert all("1bkyp43" not in str(request.url) for request in requests)
    assert result.author_discoveries[0].selected_author == "CricketMatchBot"
    assert result.scan_units[0].status is ScanUnitStatus.COMPLETED

    first = row(result, "ipl-2024-league-01")
    second_row = row(result, "ipl-2024-league-02")
    missing_spine = row(result, "ipl-2024-league-03")
    assert first.state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
    assert first.validated_thread_ids == ("open001",)
    assert second_row.state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
    assert second_row.validated_thread_ids == ("second1",)
    assert missing_spine.state is DeNovoDiscoveryState.NOT_SCANNED
    assert len(result.coverage) == 74
    assert len(result.missingness) == 74

    candidates = {candidate.thread_id: candidate for candidate in result.candidates}
    assert "noise001" in candidates
    assert all(assessment.thread_id != "noise001" for assessment in result.assessments)
    assert candidates["open001"].parsed_match_number == 1
    assert set(candidates["open001"].parsed_teams) == {"Chennai Super Kings", "Royal Challengers Bengaluru"}
    assert all("body" not in candidate.payload_fields for candidate in result.candidates)
    assert all("selftext" not in candidate.payload_fields for candidate in result.candidates)

    assert len(result.probes) == 3
    for probe in result.probes:
        artifact_path = tmp_path / probe.raw_artifact_path
        assert artifact_path.exists()
        compressed = artifact_path.read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == probe.raw_artifact_sha256
        raw = gzip.decompress(compressed)
        assert hashlib.sha256(raw).hexdigest() == probe.response_sha256
        assert len(raw) == probe.response_byte_size

    paths = write_denovo_outputs(result, tmp_path)
    summary = json.loads(read_artifact_text(paths["summary"]))
    assert summary["coverage_state_counts"]["validated-thread-observed"] == 2
    assert summary["coverage_state_counts"]["not-scanned"] == 72
    lineage_rows = [json.loads(line) for line in read_artifact_text(paths["derivation_lineage"]).splitlines()]
    assert any(row["output_type"] == "coverage-record" and row["input_probe_ids"] for row in lineage_rows)
    lineage_ids = {row["derivation_id"] for row in lineage_rows}
    assert all(assessment.derivation_id in lineage_ids for assessment in result.assessments)


def test_legacy_numeric_title_and_opening_author_selection_do_not_need_benchmark_input(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Sunrisers Hyderabad", "Royal Challengers Bengaluru"],
                "match_number": 1,
            }
        ]
    )
    low = post(
        "low001",
        "Match Thread: IPL: Match 1: Sunrisers Hyderabad v Royal Challengers Bangalore",
        epoch("2024-03-22", "13:00"),
        author="smallbot",
        num_comments=3,
    )
    high = post(
        "high001",
        "Match Thread: IPL: Match 1: Sunrisers Hyderabad v Royal Challengers Bangalore",
        epoch("2024-03-22", "13:01"),
        author="CricketMatchBot",
        num_comments=300,
    )
    result, _ = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        opening_payloads=[low, high],
        author_payloads=[high],
    )
    assert parse_match_thread_title(low["title"])[1] == 1
    assert result.author_discoveries[0].selected_author == "CricketMatchBot"
    opening = row(result, "ipl-2024-league-01")
    assert opening.state is DeNovoDiscoveryState.AMBIGUOUS_MATCH_THREAD_CANDIDATES
    assert set(opening.ambiguous_thread_ids) == {"low001", "high001"}
    missing = next(item for item in result.missingness if item.match_key == opening.match_key)
    assert missing.reason is MissingnessReason.SOURCE_IDENTITY_UNVALIDATED


def test_benchmark_ids_are_evaluation_only_after_coverage(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            }
        ]
    )
    opening = post(
        "benchmark-evaluated-id",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    benchmark_file = tmp_path / "benchmark-targets.json"
    benchmark_file.write_text(
        json.dumps(
            [
                {
                    "season": 2024,
                    "match_key": "ipl-2024-league-01",
                    "target_label": "opening",
                    "benchmark_thread_id": "benchmark-evaluated-id",
                }
            ]
        ),
        encoding="utf-8",
    )
    result, requests = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        opening_payloads=[opening],
        author_payloads=[opening],
        benchmark_targets_path=benchmark_file,
    )
    assert all("benchmark-evaluated-id" not in str(request.url) for request in requests)
    assert len(result.benchmark_comparisons) == 1
    comparison = result.benchmark_comparisons[0]
    assert comparison.benchmark_thread_observed is True
    assert comparison.benchmark_thread_validated is True
    assert "not used in scan planning" in comparison.note


def test_failed_author_scan_is_explicitly_partial_and_error_body_is_retained(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            },
            {"date": "2024-03-23", "teams": ["Mumbai Indians", "Kolkata Knight Riders"], "match_number": 2},
        ]
    )
    opening = post(
        "open001",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    result, _ = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        opening_payloads=[opening],
        author_payloads=httpx.Response(422, json={"data": None, "error": "synthetic timeout"}),
    )
    assert result.scan_units[0].status is ScanUnitStatus.FAILED
    assert row(result, "ipl-2024-league-01").state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
    assert row(result, "ipl-2024-league-02").state is DeNovoDiscoveryState.PARTIAL_SCAN
    author_probe = next(probe for probe in result.probes if "author=" in probe.exact_url)
    assert author_probe.status_code == 422
    assert author_probe.api_error == "synthetic timeout"
    assert gzip.decompress((tmp_path / author_probe.raw_artifact_path).read_bytes())


def test_budget_exhaustion_is_recorded_without_transport_or_retries(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            }
        ]
    )
    opening = post(
        "open001",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    result, requests = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        opening_payloads=[opening],
        author_payloads=[opening],
        budget=2,
    )
    assert result.requests_attempted == 2
    assert len(requests) == 2
    assert result.scan_units[0].status is ScanUnitStatus.NOT_RUN_BUDGET
    assert "budget exhausted" in result.scan_units[0].detail
