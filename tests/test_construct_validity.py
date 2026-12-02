from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from ipl_sentiment_trading.artifact_store import verify_compressed_artifact
from ipl_sentiment_trading.domain.models import CorpusMatch, MatchSummary, RawBall, RawBallScore, TeamRef
from ipl_sentiment_trading.research.construct_validity import (
    ConstructValidityConfig,
    _causal_event_rows,
    build_construct_validity_report,
    write_construct_validity_reports,
)
from ipl_sentiment_trading.sentiment.construct import (
    classify_text,
    conservative_team_patterns,
    direction_category,
    duplicate_profile,
    normalize_text,
    tokenize,
)


def test_text_quality_flags_are_transparent_and_overlapping():
    spam = classify_text("FREE HD STREAM watch live https://spam.example")
    assert spam["flags"]["contains_url"]
    assert spam["flags"]["stream_spam"]

    deleted = classify_text("[deleted]")
    assert deleted["flags"]["deletion_marker"]
    assert not deleted["scorable"]

    emote = classify_text("![img](emote|t5_2qhe0|30516)")
    assert emote["flags"]["emoji_or_emoticon"]
    assert emote["flags"]["non_informative"]

    assert classify_text("WHAT A SHOT THIS IS")["flags"]["all_caps"]
    assert classify_text("यह एक लंबा क्रिकेट संदेश है")["flags"]["non_latin_script"]
    assert classify_text("I am a bot, and this action was performed automatically")["flags"]["bot_text_artifact"]


def test_conservative_directionality_uses_only_exact_canonical_team_aliases():
    patterns = conservative_team_patterns("Royal Challengers Bengaluru", "Mumbai Indians")
    assert direction_category("RCB look strong", patterns) == "team_a_only"
    assert direction_category("Royal Challengers Bangalore look strong", patterns) == "team_a_only"
    assert direction_category("Mumbai Indians look strong", patterns) == "team_b_only"
    assert direction_category("RCB versus Mumbai Indians", patterns) == "both"
    assert direction_category("Kohli looks strong", patterns) == "neither"
    assert direction_category("RCBian dreams", patterns) == "neither"
    assert direction_category("Mumbai look strong", patterns) == "neither"


def test_duplicate_profile_detects_exact_and_conservative_near_duplicates():
    base = "this is a very long copypasta comment about cricket momentum and the crowd reaction"
    variant = "this is a very long copypasta comment about cricket momentum and the crowd reactions"
    items = [
        (normalize_text(text), tokenize(text))
        for text in (base, base, variant, "short", "another independent cricket comment")
    ]
    profile = duplicate_profile(items)
    assert profile.summary["exact_duplicate_groups"] == 1
    assert profile.summary["exact_duplicate_extra_comments"] == 1
    assert profile.summary["near_duplicate_confirmed_clusters"] == 1
    assert profile.summary["near_duplicate_variant_members"] == 2
    assert profile.summary["near_duplicate_comments_in_clusters"] == 3
    assert normalize_text(base) in profile.near_duplicate_norms
    assert normalize_text(variant) in profile.near_duplicate_norms


def _ball(number: float, updated: str, *, wicket: bool = False, four: bool = False) -> dict:
    return {
        "ball": number,
        "updated_at": updated,
        "name": "Royal Challengers Bengaluru",
        "score": {
            "name": "Wicket" if wicket else ("Four" if four else "No Run"),
            "runs": 4 if four else 0,
            "four": four,
            "six": False,
            "bye": 0,
            "leg_bye": 0,
            "is_wicket": wicket,
            "ball": True,
            "out": wicket,
        },
        "batsman": {"fullname": "A Batter"},
        "bowler": {"fullname": "A Bowler"},
    }


def _write_synthetic_corpus(root: Path) -> None:
    for subdir in ("chunks", "balls", "odds"):
        (root / subdir).mkdir()
    chunks = [
        ("pregame", "2024-05-01 07:00:00 PM", "2024-05-01 07:03:00 PM", True),
        ("first", "2024-05-01 07:03:00 PM", "2024-05-01 07:06:00 PM", False),
        ("second", "2024-05-01 07:06:00 PM", "2024-05-01 07:20:00 PM", False),
        ("post", "2024-05-01 07:20:00 PM", "2024-05-01 07:22:00 PM", False),
    ]
    comments = {
        "pregame": [
            ("2024-05-01 07:00:10 PM", "RCB will win easily"),
            ("2024-05-01 07:00:20 PM", "Mumbai Indians are stronger"),
            ("2024-05-01 07:00:30 PM", "RCB vs Mumbai Indians will be close"),
            ("2024-05-01 07:00:40 PM", "lol"),
            ("2024-05-01 07:00:50 PM", "[deleted]"),
        ],
        "first": [
            ("2024-05-01 07:03:50 PM", "RCB are calm before the ball"),
            ("2024-05-01 07:03:55 PM", "good length but no wicket yet"),
            ("2024-05-01 07:04:05 PM", "RCB collapse what a wicket carnage 🔥"),
            ("2024-05-01 07:04:10 PM", "Mumbai Indians are absolutely amazing"),
            (
                "2024-05-01 07:04:20 PM",
                "this is a very long copypasta comment about cricket momentum and the crowd reaction",
            ),
            (
                "2024-05-01 07:04:25 PM",
                "this is a very long copypasta comment about cricket momentum and the crowd reaction",
            ),
            (
                "2024-05-01 07:04:30 PM",
                "this is a very long copypasta comment about cricket momentum and the crowd reactions",
            ),
            ("2024-05-01 07:07:00 PM", "outside the assigned window"),
        ],
        "second": [
            ("2024-05-01 07:10:00 PM", "the game continues with tactical discussion"),
        ],
        "post": [
            ("2024-05-01 07:20:10 PM", "RCB fans are devastated"),
            ("2024-05-01 07:20:20 PM", "Mumbai Indians fans are celebrating"),
        ],
    }
    chunk_payload = {
        "match_info": {
            "team1": {"name": "Royal Challengers Bengaluru", "xi": []},
            "team2": {"name": "Mumbai Indians", "xi": []},
        },
        "chunks": [
            {
                "name": name,
                "start_time": start,
                "end_time": end,
                "is_pregame": is_pregame,
                "is_innings_break": False,
                "comments": [
                    {"timestamp": stamp, "comment": text, "upvotes": 0}
                    for stamp, text in comments[name]
                ],
                "odds": [],
                "balls": [],
            }
            for name, start, end, is_pregame in chunks
        ],
    }
    (root / "chunks" / "1.json").write_text(json.dumps(chunk_payload), encoding="utf-8")
    balls_payload = {
        "summary": {
            "starting_at": "2024-05-01 07:00:00 PM",
            "round": "test",
            "winner_team_id": 6,
        },
        "balls": [
            _ball(0.1, "2024-05-01 07:03:10 PM"),
            _ball(0.2, "2024-05-01 07:04:00 PM", wicket=True),
            _ball(0.3, "2024-05-01 07:05:00 PM"),
            _ball(0.4, "2024-05-01 07:20:00 PM"),
        ],
    }
    (root / "balls" / "1.json").write_text(json.dumps(balls_payload), encoding="utf-8")
    (root / "odds" / "1.json").write_text("[]", encoding="utf-8")


def test_construct_validity_offline_synthetic_corpus_and_compressed_artifacts(tmp_path):
    _write_synthetic_corpus(tmp_path)
    report = build_construct_validity_report(
        data_dir=tmp_path,
        config=ConstructValidityConfig(
            min_interval_comments=1,
            min_window_comments=1,
            event_window_seconds=60,
            bootstrap_replicates=100,
        ),
        jobs=1,
    )

    assert report["offline_only"] is True
    assert report["network_or_provider_calls"] == 0
    assert report["corpus_summary"]["matches_available"] == 1
    assert report["corpus_summary"]["stored_comments"] == 16
    assert report["corpus_summary"]["outside_window_comments"] == 1
    assert report["corpus_summary"]["in_window_comments"] == 15

    direction = report["directionality"]["in_window_counts"]
    assert direction["both"] == 1
    assert direction["team_a_only"] >= 3
    assert direction["team_b_only"] >= 3
    assert direction["neither"] > 0

    quality = report["text_quality"]["corpus"]
    assert quality["deletion_marker"] == 1
    assert quality["exact_duplicate_extra"] == 1
    assert quality["near_duplicate_cluster_member"] == 3
    assert quality["emoji_or_emoticon"] == 1
    assert quality["shares_of_in_window"]["deletion_marker"] == pytest.approx(1 / 15, abs=1e-6)

    probes = {row["probe_id"]: row for row in report["probes"]["rows"]}
    assert probes["good_length"]["scorable_in_window_matches"] == 1
    assert probes["carnage"]["scorable_in_window_matches"] == 1
    assert probes["not_good_length"]["scorable_in_window_matches"] == 0
    assert probes["good_length"]["synthetic_examples"]

    wicket = report["event_consistency"]["arms"]["wicket"]
    assert wicket["event_pairs"] == 1
    assert wicket["matches_with_pairs"] == 1
    assert report["event_consistency"]["arms"]["terminal"]["event_pairs"] == 0
    assert report["event_consistency"]["exclusions"]["terminal:insufficient_window_comments"] == 1
    assert report["baseline_comparison"]["constant_zero_distribution"]["variance"] == 0.0
    assert "no predictive edge" in report["baseline_comparison"]["design"]

    paths = write_construct_validity_reports(report, tmp_path / "out", stem="synthetic-construct")
    assert paths["json"].name == "synthetic-construct.json.gz"
    verification = verify_compressed_artifact(paths["json"])
    assert verification["valid"] is True
    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert "Directionality and fan-camp cancellation" in markdown
    assert "Cricket/language probe suite" in markdown
    assert "Product consequence" in markdown


def test_causal_visibility_uses_latest_prior_update_not_own_timestamp():
    match = CorpusMatch(
        summary=MatchSummary(
            match_id=99,
            team_a=TeamRef(name="Team A", abbreviation="TA"),
            team_b=TeamRef(name="Team B", abbreviation="TB"),
        ),
        intervals=[],
        odds=[],
        balls=[
            RawBall(
                ball=0.1,
                updated_at=datetime(2024, 5, 1, 20, 0),
                name="Team A",
                score=RawBallScore(name="correction", runs=0),
            ),
            RawBall(
                ball=0.2,
                updated_at=datetime(2024, 5, 1, 19, 4),
                name="Team A",
                score=RawBallScore(name="Four", runs=4, four=True),
            ),
            RawBall(
                ball=0.3,
                updated_at=datetime(2024, 5, 1, 20, 5),
                name="Team A",
                score=RawBallScore(name="No Run", runs=0),
            ),
        ],
    )
    rows = _causal_event_rows(match)
    boundary = next(row for row in rows if row["event_type"] == "boundary")
    assert boundary["updated_at"] == datetime(2024, 5, 1, 19, 4)
    assert boundary["causal_visible_at"] == datetime(2024, 5, 1, 20, 0)
