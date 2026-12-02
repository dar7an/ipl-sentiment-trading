"""Tests for the Cricsheet provenance ingestion prototype using synthetic fixtures."""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from ipl_sentiment_trading.provenance.cricsheet import (
    CricsheetAccessError,
    download_cricsheet_zip,
    ingest_cricsheet_zip,
    ingestion_summary_payload,
    validate_cricsheet_zip,
)
from ipl_sentiment_trading.provenance.schemas import (
    MissingnessReason,
    ObservationFacet,
    QuarantineReason,
    TimestampSemantics,
)

RETRIEVED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def synthetic_match(
    *,
    season: str | int,
    match_date: str,
    match_number: int | None = None,
    stage: str | None = None,
) -> dict:
    event: dict[str, object] = {"name": "Indian Premier League"}
    if match_number is not None:
        event["match_number"] = match_number
    if stage is not None:
        event["stage"] = stage
    return {
        "meta": {"data_version": "1.3.0", "created": "2026-01-01", "revision": 1},
        "info": {
            "balls_per_over": 6,
            "dates": [match_date],
            "event": event,
            "gender": "male",
            "match_type": "T20",
            "overs": 20,
            "outcome": {"winner": "Team A", "by": {"runs": 1}},
            "players": {"Team A": ["A Player"], "Team B": ["B Player"]},
            "registry": {"people": {"A Player": "aaa", "B Player": "bbb"}},
            "season": season,
            "team_type": "club",
            "teams": ["Team A", "Team B"],
            "toss": {"decision": "bat", "winner": "Team A"},
            "venue": "Synthetic Ground",
        },
        "innings": [
            {
                "team": "Team A",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            {
                                "actual_delivery": "0.1",
                                "batter": "A Player",
                                "bowler": "B Player",
                                "non_striker": "A Other",
                                "runs": {"batter": 1, "extras": 0, "total": 1},
                            }
                        ],
                    }
                ],
            }
        ],
    }


def write_synthetic_zip(path: Path, matches: dict[str, dict]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("README.txt", "This archive contains 2 Indian Premier League matches.\n")
        archive.writestr("LICENSE.txt", "ODC Attribution License (ODC-By)\n")
        for name, payload in matches.items():
            archive.writestr(name, json.dumps(payload))


def test_ingestion_preserves_hash_retrieval_time_missingness_and_clock_quarantine(tmp_path: Path):
    zip_path = tmp_path / "synthetic-ipl.zip"
    write_synthetic_zip(
        zip_path,
        {
            "1001.json": synthetic_match(season=2017, match_date="2017-04-05", match_number=1),
            "1003.json": synthetic_match(season=2017, match_date="2017-04-07", match_number=3),
        },
    )
    result, paths = ingest_cricsheet_zip(
        zip_path=zip_path,
        output_dir=tmp_path / "out",
        retrieved_at=RETRIEVED_AT,
        target_seasons=(2017,),
        retrieval_notes="synthetic test artifact",
    )

    assert result.artifact.retrieved_at == RETRIEVED_AT
    assert len(result.artifact.sha256) == 64
    assert (tmp_path / "out" / "raw" / "artifacts" / f"{result.artifact.sha256}.zip").exists()
    assert len(result.envelopes) == 2
    assert all(envelope.observation.temporal.event_time is None for envelope in result.envelopes)
    assert all(
        envelope.observation.temporal.event_time_semantics is TimestampSemantics.DATE_ONLY
        for envelope in result.envelopes
    )
    assert len(result.quarantine_decisions) == 2
    assert {decision.reason for decision in result.quarantine_decisions} == {
        QuarantineReason.MISSING_EVENT_TIME
    }

    missing_gap = [
        record
        for record in result.missingness_records
        if record.match_key == "ipl-2017-league-02"
        and record.facet is ObservationFacet.CRICKET_STRUCTURE
    ]
    assert len(missing_gap) == 1
    assert missing_gap[0].reason is MissingnessReason.SOURCE_NOT_FOUND

    odds_missing = [
        record
        for record in result.missingness_records
        if record.facet is ObservationFacet.MARKET_ODDS
    ]
    assert odds_missing
    assert all(record.reason is MissingnessReason.NOT_COLLECTED for record in odds_missing)

    manifest_rows = [
        json.loads(line) for line in paths["observations"].read_text(encoding="utf-8").splitlines()
    ]
    assert len(manifest_rows) == 2
    assert all("payload" not in row for row in manifest_rows)
    with zipfile.ZipFile(zip_path) as archive:
        member_hashes = {
            name: hashlib.sha256(archive.read(name)).hexdigest()
            for name in archive.namelist()
            if name.endswith(".json")
        }
    assert {row["zip_member"]: row["payload_sha256"] for row in manifest_rows} == member_hashes
    report = paths["markdown"].read_text(encoding="utf-8")
    assert "no ball clock, odds print, comment, timestamp, or match statistic is imputed" in report
    assert "not an independent official season denominator" in report
    summary = ingestion_summary_payload(result)
    assert summary["quarantine_by_facet_reason"] == [
        {
            "target_facet": "cricket.ball_by_ball",
            "reason": "missing-event-time",
            "count": 2,
            "rationale": result.quarantine_decisions[0].rationale,
        }
    ]
    missing_groups = {
        (row["facet"], row["reason"]): row["count"] for row in summary["missingness_by_facet_reason"]
    }
    assert missing_groups[("cricket.structure", "source-not-found")] == 58
    assert missing_groups[("market.odds", "not-collected")] == 60


def test_cricsheet_cross_year_label_is_assigned_by_match_date_year(tmp_path: Path):
    zip_path = tmp_path / "synthetic-2020.zip"
    write_synthetic_zip(
        zip_path,
        {
            "2001.json": synthetic_match(
                season="2020/21", match_date="2020-09-19", match_number=1
            )
        },
    )
    result, _ = ingest_cricsheet_zip(
        zip_path=zip_path,
        output_dir=tmp_path / "out",
        retrieved_at=RETRIEVED_AT,
        target_seasons=(2020,),
    )
    assert result.envelopes[0].observation.season == 2020
    facts = result.inspection.seasons[0]
    assert facts.season == 2020
    assert facts.cricsheet_season_labels == ("2020/21",)


def test_non_zip_access_interstitial_is_rejected(tmp_path: Path):
    html_path = tmp_path / "interstitial.html"
    html_path.write_text("<html>Please wait while your request is being verified</html>")
    with pytest.raises(CricsheetAccessError, match="not a zip archive"):
        validate_cricsheet_zip(html_path)


def test_scripted_download_fails_closed_on_html_response(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>verification</html>", headers={"content-type": "text/html"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(CricsheetAccessError, match="does not bypass access verification"):
        download_cricsheet_zip(destination_dir=tmp_path, client=client)
    client.close()
