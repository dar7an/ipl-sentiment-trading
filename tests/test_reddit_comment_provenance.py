"""Offline synthetic tests for privacy-preserving Reddit comment provenance."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from ipl_sentiment_trading.artifact_store import verify_compressed_artifact
from ipl_sentiment_trading.provenance.reddit_census import RequestBudget
from ipl_sentiment_trading.provenance.reddit_comment_provenance import (
    ComparisonStatus,
    TransientCommentHttpClient,
    ValidatedThreadReference,
    build_comments_search_url,
    build_probe_windows,
    normalize_comment_text,
    run_comment_provenance_pilot,
    scan_payload_for_forbidden_keys,
    validate_pilot_artifacts,
    write_pilot_outputs,
)

FIXED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
GENERATED_AT = datetime(2026, 1, 2, 4, 5, 6, tzinfo=UTC)
THREAD_ID = "syntheticthread"
HMAC_KEY = b"offline-test-key-not-a-secret"


def epoch(day: str, hhmmss: str) -> int:
    return int(datetime.fromisoformat(f"{day}T{hhmmss}+00:00").timestamp())


def thread_ref() -> ValidatedThreadReference:
    return ValidatedThreadReference(
        season=2024,
        match_key="ipl-2024-league-01",
        thread_id=THREAD_ID,
        created_utc=datetime.fromisoformat("2024-03-22T13:02:06+00:00"),
        coverage_state="validated-thread-observed",
        coverage_derivation_id="coverage-derivation",
        candidate_id="candidate-id",
        candidate_payload_sha256="0" * 64,
        candidate_discovery_probe_ids=("probe",),
        spine_payload_sha256="1" * 64,
    )


def comment(
    comment_id: str,
    created: int,
    body: str,
    *,
    parent: str,
    edited: bool | int = False,
    score: int = 1,
) -> dict[str, Any]:
    return {
        "id": comment_id,
        "author": "synthetic-user-must-not-be-persisted",
        "body": body,
        "created_utc": created,
        "retrieved_on": created + 14,
        "edited": edited,
        "score": score,
        "link_id": f"t3_{THREAD_ID}",
        "parent_id": parent,
        "_meta": {
            "retrieved_2nd_on": created + 129_600,
            "is_edited": bool(edited),
            "was_deleted_later": False,
        },
    }


def synthetic_payloads() -> list[dict[str, Any]]:
    clean_created = epoch("2024-03-22", "13:03:05")
    return [
        comment("clean001", clean_created, "A clean synthetic crowd reaction", parent=f"t3_{THREAD_ID}", score=3),
        comment("clean002", clean_created, "A clean synthetic crowd reaction", parent=f"t3_{THREAD_ID}", score=4),
        comment(
            "edited001",
            epoch("2024-03-22", "13:03:10"),
            "Edited synthetic statement",
            parent=f"t3_{THREAD_ID}",
            edited=clean_created + 400,
        ),
        comment("deleted001", epoch("2024-03-22", "13:03:20"), "[deleted]", parent=f"t3_{THREAD_ID}"),
        comment("reply001", epoch("2024-03-22", "13:03:30"), "Reply-only synthetic text", parent="t1_parent"),
    ]


def frozen_file(tmp_path: Path) -> Path:
    rows = [
        ("2024-03-22 06:33:05 PM", "A clean synthetic crowd reaction"),
        ("2024-03-22 06:33:10 PM", "Edited synthetic statement"),
        ("2024-03-22 06:33:30 PM", "Reply-only synthetic text"),
        ("2024-03-22 06:33:45 PM", "Frozen unmatched synthetic text"),
        ("2024-03-22 06:48:00 PM", "Frozen text in failed window"),
    ]
    payload = {
        "match_info": {"team1": {"name": "A", "xi": []}, "team2": {"name": "B", "xi": []}},
        "chunks": [
            {
                "name": "chunk_1",
                "start_time": "2024-03-22 06:30:00 PM",
                "end_time": "2024-03-22 07:00:00 PM",
                "is_pregame": True,
                "comments": [{"timestamp": stamp, "comment": text, "upvotes": 1} for stamp, text in rows],
            }
        ],
    }
    path = tmp_path / "frozen.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def polarity(text: str) -> dict[str, float]:
    return {"positive": 0.25, "neutral": 0.75, "negative": 0.0, "compound": 0.5}


def run_synthetic(tmp_path: Path):
    payloads = synthetic_payloads()
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if "13%3A03%3A00" in str(request.url) or "13%3A03" in str(request.url):
            return httpx.Response(200, json={"data": payloads, "error": None})
        return httpx.Response(422, json={"data": None, "error": "Timeout. Maybe slow down a bit"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(5), clock=lambda: FIXED_AT)
    windows = build_probe_windows(
        first_start=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        count=2,
        window_seconds=60,
        step_seconds=900,
    )
    result = run_comment_provenance_pilot(
        thread=thread_ref(),
        windows=windows,
        client=client,
        frozen_path=frozen_file(tmp_path),
        generated_at=GENERATED_AT,
        comment_limit=25,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
    )
    http_client.close()
    return result, requests


def artifact_payloads(output_dir: Path) -> str:
    chunks: list[str] = []
    for path in sorted(output_dir.glob("*.gz")):
        if path.name.endswith(".integrity.json"):
            continue
        chunks.append(gzip.decompress(path.read_bytes()).decode("utf-8"))
    return "\n".join(chunks)


def test_bounded_pilot_processes_provenance_without_persisting_raw_private_fields(tmp_path: Path):
    result, requests = run_synthetic(tmp_path)

    assert len(requests) == 2
    assert result.summary["requests_attempted"] == 2
    assert result.summary["successful_probe_count"] == 1
    assert result.summary["records"]["record_count"] == 5
    assert result.summary["records"]["edited_count"] == 1
    assert result.summary["records"]["deleted_or_removed_count"] == 1
    assert result.summary["records"]["failed_probe_count"] == 1
    assert result.probes[1].status_code == 422
    assert result.probes[1].api_error == "Timeout. Maybe slow down a bit"
    assert result.probes[0].response_sha256
    assert result.probes[0].response_byte_size is not None

    first = result.comments[0]
    assert first.archive_retrieval_lag_seconds == 14
    assert first.archive_second_retrieval_lag_seconds == 129_600
    assert first.vader_compound == 0.5
    assert first.comment_keyed_hash != "clean001"
    assert first.score_as_of_archive_retrieval == 3

    comparison = result.summary["comparison"]
    assert comparison["frozen_rows_total"] == 5
    assert comparison["overlap_keys_any_archive"] == 3
    assert comparison["overlap_keys_top_level_archive"] == 2
    assert comparison["overlap_keys_clean_top_level_archive"] == 1
    assert comparison["overlap_groups_with_duplicates_or_ambiguity"] >= 1
    assert comparison["naive_wall_time_interpreted_as_utc_overlap_keys_control"] == 0
    statuses = comparison["frozen_status_counts"]
    assert statuses[ComparisonStatus.MATCHED_CLEAN_TOP_LEVEL.value] == 1
    assert statuses[ComparisonStatus.MATCHED_EXCLUDED_TOP_LEVEL.value] == 1
    assert statuses[ComparisonStatus.MATCHED_REPLY_ONLY.value] == 1
    assert statuses[ComparisonStatus.FROZEN_ONLY_IN_SUCCESSFUL_SAMPLE_WINDOW.value] == 1
    assert statuses[ComparisonStatus.NOT_IN_SUCCESSFUL_SAMPLE_WINDOW.value] == 1

    output_dir = tmp_path / "artifacts"
    paths = write_pilot_outputs(result, output_dir)
    validation = validate_pilot_artifacts(output_dir, paths.values())
    assert validation["valid"] is True
    assert validation["offline_only"] is True
    assert not (output_dir / "raw").exists()
    for path in list(paths.values()) + [output_dir / "artifact-validation.json.gz"]:
        assert path.exists()
        assert verify_compressed_artifact(path)["valid"] is True

    all_payload_text = artifact_payloads(output_dir)
    assert "synthetic-user-must-not-be-persisted" not in all_payload_text
    assert "A clean synthetic crowd reaction" not in all_payload_text
    assert "Edited synthetic statement" not in all_payload_text
    assert "Reply-only synthetic text" not in all_payload_text
    assert "clean001" not in all_payload_text
    assert "t1_parent" not in all_payload_text


def test_request_failure_is_preserved_as_negative_result(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline synthetic connect failure", request=request)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(2), clock=lambda: FIXED_AT)
    windows = build_probe_windows(
        first_start=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        count=1,
        window_seconds=60,
        step_seconds=900,
    )
    result = run_comment_provenance_pilot(
        thread=thread_ref(),
        windows=windows,
        client=client,
        frozen_path=frozen_file(tmp_path),
        generated_at=GENERATED_AT,
        comment_limit=5,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
    )
    http_client.close()

    assert len(result.probes) == 1
    assert result.probes[0].ok is False
    assert "ConnectError" in result.probes[0].transport_error
    assert result.probes[0].response_sha256 == ""
    assert result.comments == ()
    assert result.summary["successful_probe_count"] == 0
    assert result.summary["comparison"]["frozen_rows_in_successful_sample_windows"] == 0


def test_normalization_is_conservative_and_privacy_scanner_fails_closed():
    assert normalize_comment_text("A\u00a0crowd\n reaction\t") == "A crowd reaction"
    assert normalize_comment_text("Case Sensitive") == "Case Sensitive"
    problems = scan_payload_for_forbidden_keys({"outer": [{"body": "must not persist"}]})
    assert problems
    assert "body" in problems[0]


def test_pullpush_url_builder_uses_epoch_bounds_and_low_limit_without_network():
    url, params = build_comments_search_url(
        thread_id=THREAD_ID,
        after=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        before=datetime.fromisoformat("2024-03-22T13:04:00+00:00"),
        limit=7,
        base_url="https://api.pullpush.io",
        endpoint_kind="pullpush-comments-search",
    )
    assert url.startswith("https://api.pullpush.io/reddit/search/comment/?")
    assert params["link_id"] == THREAD_ID
    assert params["after"] == str(epoch("2024-03-22", "13:03:00"))
    assert params["before"] == str(epoch("2024-03-22", "13:04:00"))
    assert params["size"] == "7"
    assert params["sort"] == "asc"


def test_missing_schema_fields_are_flags_and_exclusions(tmp_path: Path):
    sparse = {
        "id": "sparse001",
        "author": "sparse-user",
        "body": "schema drift synthetic",
        "created_utc": epoch("2024-03-22", "13:03:05"),
        "link_id": f"t3_{THREAD_ID}",
        "parent_id": f"t3_{THREAD_ID}",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [sparse], "error": None})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(1), clock=lambda: FIXED_AT)
    windows = build_probe_windows(
        first_start=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        count=1,
        window_seconds=60,
        step_seconds=900,
    )
    result = run_comment_provenance_pilot(
        thread=thread_ref(),
        windows=windows,
        client=client,
        frozen_path=frozen_file(tmp_path),
        generated_at=GENERATED_AT,
        comment_limit=5,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
    )
    http_client.close()

    record = result.comments[0]
    assert record.archive_retrieval_time is None
    assert "missing-archive-retrieval-time" in record.quarantine_reasons
    assert not record.exclusion_reasons
    assert "missing-edit-indicator" in record.schema_flags
    assert "missing-score" in record.schema_flags
    assert record.parent_relationship.value == "top-level"


def test_request_spacing_is_not_skipped_after_failed_probes(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"data": None, "error": "Too many requests"})

    sleeps: list[float] = []
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(2), clock=lambda: FIXED_AT)
    windows = build_probe_windows(
        first_start=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        count=2,
        window_seconds=60,
        step_seconds=900,
    )
    result = run_comment_provenance_pilot(
        thread=thread_ref(),
        windows=windows,
        client=client,
        frozen_path=frozen_file(tmp_path),
        generated_at=GENERATED_AT,
        comment_limit=5,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
        request_spacing_seconds=5.0,
        sleeper=sleeps.append,
    )
    http_client.close()

    assert len(result.probes) == 2
    assert sleeps == [5.0]


def test_payloads_outside_intended_half_open_window_are_not_derived(tmp_path: Path):
    inside = comment("inside001", epoch("2024-03-22", "13:03:59"), "inside window", parent=f"t3_{THREAD_ID}")
    at_end = comment("outside001", epoch("2024-03-22", "13:04:00"), "outside window", parent=f"t3_{THREAD_ID}")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [inside, at_end], "error": None})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TransientCommentHttpClient(client=http_client, budget=RequestBudget(1), clock=lambda: FIXED_AT)
    windows = build_probe_windows(
        first_start=datetime.fromisoformat("2024-03-22T13:03:00+00:00"),
        count=1,
        window_seconds=60,
        step_seconds=900,
    )
    result = run_comment_provenance_pilot(
        thread=thread_ref(),
        windows=windows,
        client=client,
        frozen_path=frozen_file(tmp_path),
        generated_at=GENERATED_AT,
        comment_limit=5,
        vader_scorer=polarity,
        hmac_key=HMAC_KEY,
    )
    http_client.close()

    assert len(result.comments) == 1
    assert result.comments[0].created_utc == datetime.fromisoformat("2024-03-22T13:03:59+00:00")


def test_probe_endpoint_default_matches_default_arctic_source():
    from ipl_sentiment_trading.provenance.reddit_comment_provenance import CommentRetrievalProbe

    assert CommentRetrievalProbe.model_fields["endpoint_kind"].default == "arctic-shift-comments-search"
