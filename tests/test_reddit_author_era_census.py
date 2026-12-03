"""Offline synthetic tests for the author-era-informed thread-container census."""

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
from ipl_sentiment_trading.provenance.reddit_author_era_census import (
    AuthorEraPlanRecord,
    AuthorEraScanKind,
    AuthorEraScanUnitRecord,
    AuthorEraScanUnitStatus,
    CompressedArtifactStore,
    DeNovoDiscoveryState,
    PacedCapturedHttpClient,
    ScanSpec,
    register_reused_spine_zip,
    run_author_era_census,
    validate_author_era_artifacts,
    write_author_era_outputs,
)
from ipl_sentiment_trading.provenance.reddit_census import RequestBudget
from ipl_sentiment_trading.provenance.schemas import ArtifactRef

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


def noise_post(thread_id: str, created_utc: int, *, author: str = "CricketMatchBot") -> dict[str, Any]:
    payload = post(thread_id, "Daily Cricket Discussion", created_utc, author=author, num_comments=1)
    return payload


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


def register_test_spine(tmp_path: Path, zip_bytes: bytes):
    store = CompressedArtifactStore(tmp_path)
    artifact = ArtifactRef(
        artifact_id="synthetic-spine-artifact",
        source_id="cricsheet.ipl_json.fixture_spine",
        uri="https://cricsheet.org/downloads/ipl_json.zip",
        sha256=hashlib.sha256(zip_bytes).hexdigest(),
        byte_size=len(zip_bytes),
        media_type="application/zip",
        retrieved_at=FIXED_AT,
        retrieval_notes="synthetic offline test zip",
    )
    return register_reused_spine_zip(zip_bytes=zip_bytes, source_artifact=artifact, store=store)


def run_mocked(
    tmp_path: Path,
    *,
    zip_bytes: bytes,
    handler_payloads: Any,
    seasons: tuple[int, ...] = (2024,),
    budget: int = 30,
    benchmark_targets_path: Path | None = None,
    denovo_coverage_path: Path | None = None,
):
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if callable(handler_payloads):
            return handler_payloads(request)
        if isinstance(handler_payloads, httpx.Response):
            return handler_payloads
        return httpx.Response(200, json={"data": handler_payloads, "error": None})

    store = CompressedArtifactStore(tmp_path)
    spine_probe, spine_zip = register_test_spine(tmp_path, zip_bytes)
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = PacedCapturedHttpClient(
        client=http_client,
        budget=RequestBudget(budget),
        store=store,
        clock=lambda: FIXED_AT,
        min_interval_seconds=0,
    )
    result = run_author_era_census(
        seasons=seasons,
        client=client,
        generated_at=GENERATED_AT,
        spine_probe=spine_probe,
        spine_zip_bytes=spine_zip,
        benchmark_targets_path=benchmark_targets_path,
        denovo_coverage_path=denovo_coverage_path,
    )
    http_client.close()
    return result, requests


def row(result: Any, match_key: str) -> Any:
    return next(item for item in result.coverage if item.match_key == match_key)


def test_author_era_scan_validates_exact_date_team_and_preserves_raw_bodies(tmp_path: Path):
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
    result, requests = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=[opening])

    assert result.reddit_post_requests_attempted == len(requests)
    assert result.spine_requests_attempted == 0
    assert all("/api/comments/" not in str(request.url) for request in requests)
    assert all("open001" not in str(request.url) for request in requests)
    first = row(result, "ipl-2024-league-01")
    assert first.state is DeNovoDiscoveryState.VALIDATED_THREAD_OBSERVED
    assert first.validated_thread_ids == ("open001",)
    assert row(result, "ipl-2024-league-02").state is DeNovoDiscoveryState.NOT_SCANNED
    assert len(result.coverage) == 74
    assert len(result.missingness) == 74
    candidate = next(item for item in result.candidates if item.thread_id == "open001")
    assert candidate.parsed_match_number == 1
    assert set(candidate.parsed_teams) == {"Chennai Super Kings", "Royal Challengers Bengaluru"}
    assert "body" not in candidate.payload_fields
    assert "selftext" not in candidate.payload_fields

    reddit_probes = [probe for probe in result.probes if probe.endpoint_kind == "reddit-posts-search"]
    assert reddit_probes
    for probe in reddit_probes:
        artifact_path = tmp_path / probe.raw_artifact_path
        compressed = artifact_path.read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == probe.raw_artifact_sha256
        raw = gzip.decompress(compressed)
        assert hashlib.sha256(raw).hexdigest() == probe.response_sha256

    paths = write_author_era_outputs(result, tmp_path)
    summary = json.loads(read_artifact_text(paths["summary"]))
    assert summary["coverage_state_counts"]["validated-thread-observed"] == 1
    assert summary["de_novo_independence_claimed"] is False
    validation = validate_author_era_artifacts(result, tmp_path)
    assert validation["probe_hash_checks"]["failed"] == 0


def test_multiple_validated_threads_are_preserved_as_ambiguous(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            }
        ]
    )
    first = post(
        "open001",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    duplicate = post(
        "open002",
        "Match Thread: IPL Match 1 Chennai Super Kings v Royal Challengers Bangalore",
        epoch("2024-03-22", "13:05"),
        author="manual-user",
    )
    result, _ = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=[first, duplicate])
    opening = row(result, "ipl-2024-league-01")
    assert opening.state is DeNovoDiscoveryState.AMBIGUOUS_MATCH_THREAD_CANDIDATES
    assert opening.ambiguous_thread_ids == ("open001", "open002")


def test_exact_limit_response_is_split_and_not_treated_complete(tmp_path: Path):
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
        "second",
        "Match Thread: 2nd Match - Mumbai Indians vs Kolkata Knight Riders",
        epoch("2024-03-23", "13:00"),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        after = request.url.params["after"]
        if after == "2024-03-22 00:00:00" and request.url.params["before"] == "2024-03-24 00:00:00":
            return httpx.Response(
                200,
                json={
                    "data": [noise_post(f"noise{i:03d}", epoch("2024-03-22", "00:01")) for i in range(100)],
                    "error": None,
                },
            )
        if after == "2024-03-22 00:00:00":
            return httpx.Response(200, json={"data": [opening], "error": None})
        return httpx.Response(200, json={"data": [second], "error": None})

    result, _ = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=handler)
    statuses = [unit.status for unit in result.scan_units]
    assert AuthorEraScanUnitStatus.TRUNCATED_SPLIT in statuses
    assert AuthorEraScanUnitStatus.COMPLETED in statuses
    assert row(result, "ipl-2024-league-01").validated_thread_ids == ("open001",)
    assert row(result, "ipl-2024-league-02").validated_thread_ids == ("second",)


def test_timeout_failure_is_split_once_and_partial_scan_is_explicit(tmp_path: Path):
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

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"data": None, "error": "Timeout. Maybe slow down a bit"})

    result, _ = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=handler, budget=20)
    statuses = [unit.status for unit in result.scan_units]
    assert AuthorEraScanUnitStatus.FAILED_SPLIT in statuses
    assert AuthorEraScanUnitStatus.FAILED_TERMINAL in statuses
    assert row(result, "ipl-2024-league-01").state is DeNovoDiscoveryState.PARTIAL_SCAN
    assert row(result, "ipl-2024-league-02").state is DeNovoDiscoveryState.PARTIAL_SCAN
    assert all(probe.api_error == "Timeout. Maybe slow down a bit" for probe in result.probes[1:])


def test_mixed_2017_opening_scan_expands_observed_manual_author(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2017-04-05",
                "teams": ["Sunrisers Hyderabad", "Royal Challengers Bengaluru"],
                "match_number": 1,
            },
            {"date": "2017-04-06", "teams": ["Mumbai Indians", "Kolkata Knight Riders"], "match_number": 2},
        ]
    )
    opening = post(
        "manual1",
        "Match Thread: IPL Match 1 Sunrisers Hyderabad v Royal Challengers Bangalore",
        epoch("2017-04-05", "13:30"),
        author="ManualUser",
    )
    second = post(
        "manual2",
        "Match Thread: IPL Match 2 Mumbai Indians v Kolkata Knight Riders",
        epoch("2017-04-06", "13:30"),
        author="ManualUser",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        author = request.url.params.get("author")
        if author is None:
            return httpx.Response(200, json={"data": [opening], "error": None})
        if author == "ManualUser":
            return httpx.Response(200, json={"data": [opening, second], "error": None})
        return httpx.Response(200, json={"data": [], "error": None})

    result, _ = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=handler, seasons=(2017,))
    plan = result.author_era_plans[0]
    assert plan.opening_subreddit_scan_used is True
    assert plan.observed_manual_authors_scanned == ("ManualUser",)
    assert any(unit.scan_kind is AuthorEraScanKind.MIXED_OPENING_SUBREDDIT for unit in result.scan_units)
    assert any(unit.scan_kind is AuthorEraScanKind.OBSERVED_MANUAL_AUTHOR_SEASON for unit in result.scan_units)
    assert row(result, "ipl-2017-league-01").validated_thread_ids == ("manual1",)
    assert row(result, "ipl-2017-league-02").validated_thread_ids == ("manual2",)


def test_exact_date_team_with_structural_contradiction_remains_unvalidated(tmp_path: Path):
    zip_bytes = cricsheet_zip(
        [
            {
                "date": "2024-03-22",
                "teams": ["Chennai Super Kings", "Royal Challengers Bengaluru"],
                "match_number": 1,
            }
        ]
    )
    contradicted = post(
        "wrong01",
        "Match Thread: 2nd Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    result, _ = run_mocked(tmp_path, zip_bytes=zip_bytes, handler_payloads=[contradicted])
    opening = row(result, "ipl-2024-league-01")
    assert opening.state is DeNovoDiscoveryState.UNVALIDATED_MATCH_THREAD_CANDIDATES
    assert opening.unvalidated_thread_ids == ("wrong01",)
    assessment = next(item for item in result.assessments if item.thread_id == "wrong01")
    assert "exact-fixture-date" in assessment.evidence
    assert "exact-team-pair" in assessment.evidence
    assert "match-number-mismatch" in assessment.contradictions


def test_benchmark_and_de_novo_rows_are_evaluation_only(tmp_path: Path):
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
        "eval001",
        "Match Thread: 1st Match - Chennai Super Kings vs Royal Challengers Bengaluru",
        epoch("2024-03-22", "13:00"),
    )
    benchmark_file = tmp_path / "benchmarks.json"
    benchmark_file.write_text(
        json.dumps(
            [
                {
                    "season": 2024,
                    "match_key": "ipl-2024-league-01",
                    "target_label": "opening",
                    "benchmark_thread_id": "eval001",
                }
            ]
        ),
        encoding="utf-8",
    )
    denovo_file = tmp_path / "denovo-coverage.jsonl"
    denovo_file.write_text(
        json.dumps(
            {
                "season": 2024,
                "match_key": "ipl-2024-league-01",
                "state": "not-scanned",
                "validated_thread_ids": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    result, requests = run_mocked(
        tmp_path,
        zip_bytes=zip_bytes,
        handler_payloads=[opening],
        benchmark_targets_path=benchmark_file,
        denovo_coverage_path=denovo_file,
    )
    assert all("eval001" not in str(request.url) for request in requests)
    assert result.benchmark_comparisons[0].benchmark_thread_validated is True
    comparison = result.denovo_comparisons[0]
    assert comparison.author_era_only_validated_row is True
    assert "not scan-planning evidence" in comparison.note
    validation = validate_author_era_artifacts(result, tmp_path)
    assert validation["benchmark_ids_in_discovery_urls"]["violations"] == []


def test_supplemental_scan_supersedes_failed_terminal_without_erasing_failure(tmp_path: Path):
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
    store = CompressedArtifactStore(tmp_path)
    spine_probe, spine_zip = register_test_spine(tmp_path, zip_bytes)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [opening], "error": None})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = PacedCapturedHttpClient(
        client=http_client,
        budget=RequestBudget(10),
        store=store,
        clock=lambda: FIXED_AT,
        min_interval_seconds=0,
    )
    failed = AuthorEraScanUnitRecord(
        scan_unit_id="failed-unit",
        season=2024,
        scan_kind=AuthorEraScanKind.ERA_AUTHOR_SEASON,
        author="CricketMatchBot",
        window_start=datetime(2024, 3, 22, tzinfo=UTC),
        window_end=datetime(2024, 3, 24, tzinfo=UTC),
        depth=1,
        status=AuthorEraScanUnitStatus.FAILED_TERMINAL,
    )
    spec = ScanSpec(
        season=2024,
        scan_kind=AuthorEraScanKind.SUPPLEMENTAL_AUTHOR_SEASON,
        author="CricketMatchBot",
        start=failed.window_start,
        end=failed.window_end,
    )
    result = run_author_era_census(
        seasons=(2024,),
        client=client,
        generated_at=GENERATED_AT,
        spine_probe=spine_probe,
        spine_zip_bytes=spine_zip,
        initial_scan_units=(failed,),
        initial_author_era_plans=(
            AuthorEraPlanRecord(
                season=2024,
                era_authors=("CricketMatchBot",),
                mixed_manual_authorship=False,
                opening_subreddit_scan_used=False,
                rationale="synthetic prior scan plan",
            ),
        ),
        supplemental_scan_specs=((spec, (failed.scan_unit_id,)),),
        perform_initial_scans=False,
    )
    http_client.close()

    assert row(result, "ipl-2024-league-01").validated_thread_ids == ("open001",)
    assert any(unit.status is AuthorEraScanUnitStatus.FAILED_TERMINAL for unit in result.scan_units)
    supplemental = next(
        unit for unit in result.scan_units if unit.scan_kind is AuthorEraScanKind.SUPPLEMENTAL_AUTHOR_SEASON
    )
    assert supplemental.supersedes_scan_unit_ids == ("failed-unit",)
