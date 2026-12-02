from __future__ import annotations

import gzip
import json
from datetime import datetime
from pathlib import Path

import pytest

from ipl_sentiment_trading.artifact_store import verify_compressed_artifact
from ipl_sentiment_trading.domain.models import (
    Comment,
    CorpusMatch,
    Interval,
    MatchSummary,
    RawBall,
    RawBallScore,
    TeamRef,
)
from ipl_sentiment_trading.research.team_attributed_construct import (
    VALIDATION_HYPOTHESES,
    TeamAttributedConstructConfig,
    aggregate_intervals,
    audit_match_team_attributed_construct,
    build_team_attributed_construct_report,
    canonical_alphabetical_orientation,
    causal_team_event_rows,
    orientation_for_match,
    prepare_match_records,
    quality_quarantined,
    write_team_attributed_construct_reports,
)
from ipl_sentiment_trading.sentiment.construct import OfflineVaderScorer


def _match(
    *,
    intervals: list[Interval] | None = None,
    balls: list[RawBall] | None = None,
) -> CorpusMatch:
    return CorpusMatch(
        summary=MatchSummary(
            match_id=1,
            team_a=TeamRef(name="Royal Challengers Bengaluru", abbreviation="RCB"),
            team_b=TeamRef(name="Mumbai Indians", abbreviation="MI"),
            winner="Mumbai Indians",
        ),
        intervals=intervals or [],
        odds=[],
        balls=balls or [],
    )


def _comment(minute: int, second: int, text: str) -> Comment:
    return Comment(timestamp=datetime(2024, 5, 1, 19, minute, second), text=text)


def _ball(
    number: float,
    minute: int,
    second: int,
    *,
    team: str = "Royal Challengers Bengaluru",
    wicket: bool = False,
    four: bool = False,
    runs: int = 0,
) -> RawBall:
    return RawBall(
        ball=number,
        updated_at=datetime(2024, 5, 1, 19, minute, second),
        name=team,
        score=RawBallScore(
            name="Wicket" if wicket else ("Four" if four else "No Run"),
            runs=4 if four else runs,
            four=four,
            is_wicket=wicket,
            out=wicket,
            ball=True,
        ),
    )


def test_orientation_is_alphabetical_not_feed_order():
    assert canonical_alphabetical_orientation("Royal Challengers Bengaluru", "Mumbai Indians") == (
        "Mumbai Indians",
        "Royal Challengers Bengaluru",
    )
    match = _match()
    assert orientation_for_match(match) == ("Mumbai Indians", "Royal Challengers Bengaluru")


def test_exact_one_attribution_clean_quarantine_and_excluded_strata():
    interval = Interval(
        name="i",
        start_time=datetime(2024, 5, 1, 19, 0),
        end_time=datetime(2024, 5, 1, 19, 10),
        comments=[
            _comment(0, 1, "RCB are excellent tonight"),
            _comment(0, 2, "RCB are excellent tonight"),
            _comment(0, 3, "Mumbai Indians are terrible tonight"),
            _comment(0, 4, "RCB versus Mumbai Indians is tense"),
            _comment(0, 5, "Kohli is excellent"),
            _comment(0, 6, "[deleted]"),
            _comment(0, 7, "RCB!"),
            _comment(0, 8, "RCB stream https://spam.example"),
        ],
    )
    records = prepare_match_records(_match(intervals=[interval]), OfflineVaderScorer())
    assert records[0]["direction"] == "team_b_only"  # RCB is alphabetically team B in this match.
    assert records[2]["direction"] == "team_a_only"
    assert records[3]["direction"] == "both"
    assert records[4]["direction"] == "neither"
    assert records[0]["clean_attributed"] is True
    assert records[1]["all_attributed"] is True
    assert records[1]["clean_attributed"] is False
    assert records[1]["flags"]["exact_duplicate_extra"] is True
    assert records[5]["scorable"] is False
    assert quality_quarantined(records[6]["flags"]) is True
    assert records[6]["clean_attributed"] is False
    assert records[7]["quality_quarantined_attributed"] is True


def test_interval_signed_affect_missingness_and_canonical_differential():
    interval = Interval(
        name="i",
        start_time=datetime(2024, 5, 1, 19, 0),
        end_time=datetime(2024, 5, 1, 19, 10),
        comments=[
            _comment(0, 1, "Mumbai Indians are terrible tonight"),
            _comment(0, 2, "RCB are excellent tonight"),
            _comment(0, 3, "the crowd is loud"),
        ],
    )
    match = _match(intervals=[interval])
    rows = aggregate_intervals(match, prepare_match_records(match, OfflineVaderScorer()))
    row = rows[0]
    assert row["orientation_team_a"] == "Mumbai Indians"
    assert row["orientation_team_b"] == "Royal Challengers Bengaluru"
    assert row["clean_attributed"]["team_a_mean"] < 0
    assert row["clean_attributed"]["team_b_mean"] > 0
    assert row["clean_attributed"]["differential_a_minus_b"] < 0
    assert row["direction_counts"]["neither"] == 1

    one_sided = Interval(
        name="missing",
        start_time=datetime(2024, 5, 1, 19, 10),
        end_time=datetime(2024, 5, 1, 19, 20),
        comments=[_comment(10, 1, "RCB are excellent tonight")],
    )
    match = _match(intervals=[one_sided])
    row = aggregate_intervals(match, prepare_match_records(match, OfflineVaderScorer()))[0]
    assert row["clean_attributed"]["team_a_mean"] is None
    assert row["clean_attributed"]["differential_a_minus_b"] is None
    assert row["clean_attributed"]["team_b_n"] == 1


def _event_match() -> CorpusMatch:
    comments = [
        # Boundary pre-window: both sides close to neutral.
        _comment(3, 50, "RCB looks quite okay before the boundary"),
        _comment(3, 51, "Mumbai Indians look quite okay before the boundary"),
        _comment(3, 52, "the match feels quite okay before the boundary"),
        # Boundary post-window: positive explicit batting-team affect and negative bowling-team affect.
        _comment(4, 5, "RCB is wonderful after that boundary"),
        _comment(4, 6, "Mumbai Indians look terrible after that boundary"),
        _comment(4, 7, "what a shot in this match"),
        # Wicket pre-window.
        _comment(7, 50, "Mumbai Indians look quite okay before the wicket"),
        _comment(7, 51, "RCB looks quite okay before the wicket"),
        _comment(7, 52, "the match feels quite okay before the wicket"),
        # Wicket post-window: negative batting-team affect and positive bowling-team affect.
        _comment(8, 5, "Mumbai Indians look terrible after that wicket"),
        _comment(8, 6, "RCB is wonderful after that wicket"),
        _comment(8, 7, "a big moment in this match"),
        # Quiet control remains close to neutral.
        _comment(11, 50, "Mumbai Indians look quite okay before the quiet ball"),
        _comment(11, 51, "RCB looks quite okay before the quiet ball"),
        _comment(11, 52, "the match feels quite okay before the quiet ball"),
        _comment(12, 5, "Mumbai Indians look quite okay after the quiet ball"),
        _comment(12, 6, "RCB looks quite okay after the quiet ball"),
        _comment(12, 7, "the match feels quite okay after the quiet ball"),
        # Terminal control is separate and post-result.
        _comment(19, 50, "Mumbai Indians look quite okay before the terminal ball"),
        _comment(19, 51, "RCB looks quite okay before the terminal ball"),
        _comment(19, 52, "the match feels quite okay before the terminal ball"),
        _comment(20, 5, "Mumbai Indians are wonderful after the result"),
        _comment(20, 6, "RCB are terrible after the result"),
        _comment(20, 7, "the result is wonderful for this crowd"),
        # Outside its assigned half-open interval and therefore quarantined.
        Comment(timestamp=datetime(2024, 5, 1, 19, 21, 0), text="RCB is wonderful after the match"),
    ]
    interval = Interval(
        name="play",
        start_time=datetime(2024, 5, 1, 19, 0),
        end_time=datetime(2024, 5, 1, 19, 21),
        comments=comments,
    )
    balls = [
        _ball(0.1, 3, 0),
        _ball(0.2, 4, 0, four=True),
        _ball(0.3, 5, 0),
        _ball(0.4, 8, 0, team="Mumbai Indians", wicket=True),
        _ball(0.5, 12, 0, team="Mumbai Indians"),
        _ball(0.6, 20, 0, team="Mumbai Indians"),
    ]
    return _match(intervals=[interval], balls=balls)


def test_event_expectation_orientation_and_negative_control_separation():
    config = TeamAttributedConstructConfig(
        min_window_comments=3,
        min_team_window_comments=1,
        event_window_seconds=60,
        bootstrap_replicates=100,
    )
    result = audit_match_team_attributed_construct(_event_match(), config=config)
    pairs = {(row["event_type"], row["event_index"]): row for row in result["event_pairs"]}
    boundary = next(row for row in result["event_pairs"] if row["event_type"] == "boundary")
    wicket = next(row for row in result["event_pairs"] if row["event_type"] == "wicket")
    quiet = next(row for row in result["event_pairs"] if row["event_type"] == "quiet_control")
    terminal = next(row for row in result["event_pairs"] if row["event_type"] == "terminal")

    assert boundary["batting_team"] == "Royal Challengers Bengaluru"
    assert boundary["bowling_team"] == "Mumbai Indians"
    assert boundary["clean_batting_team_delta"] > 0
    assert boundary["clean_bowling_team_delta"] < 0
    assert boundary["clean_event_differential_delta"] > 0
    assert boundary["clean_canonical_differential_delta"] < 0
    assert boundary["clean_expected_event_differential_sign"] == 1
    assert boundary["clean_expected_canonical_differential_sign"] == -1

    assert wicket["batting_team"] == "Mumbai Indians"
    assert wicket["bowling_team"] == "Royal Challengers Bengaluru"
    assert wicket["clean_batting_team_delta"] < 0
    assert wicket["clean_bowling_team_delta"] > 0
    assert wicket["clean_event_differential_delta"] < 0
    assert wicket["clean_canonical_differential_delta"] < 0
    assert wicket["clean_expected_event_differential_sign"] == -1
    assert wicket["clean_expected_canonical_differential_sign"] == -1

    assert quiet["post_window_is_post_result"] is False
    assert terminal["post_window_is_post_result"] is True
    assert terminal["terminal_censoring_applied"] is False
    assert quiet["event_type"] != terminal["event_type"]
    assert "both_team_delta" in boundary
    assert "unattributed_delta" in boundary
    assert "quality_quarantined_delta" in boundary
    assert pairs


def test_causal_visibility_never_uses_future_ball_updates():
    match = _match(
        balls=[
            _ball(0.1, 20, 0),
            RawBall(
                ball=0.2,
                updated_at=datetime(2024, 5, 1, 19, 4),
                name="Royal Challengers Bengaluru",
                score=RawBallScore(name="Four", runs=4, four=True),
            ),
            _ball(0.3, 20, 5),
        ]
    )
    boundary = next(row for row in causal_team_event_rows(match) if row["event_type"] == "boundary")
    assert boundary["updated_at"] == datetime(2024, 5, 1, 19, 4)
    assert boundary["causal_visible_at"] == datetime(2024, 5, 1, 19, 20)


def _write_synthetic_corpus(root: Path) -> None:
    for subdir in ("chunks", "balls", "odds"):
        (root / subdir).mkdir()
    match = _event_match()
    chunks = []
    for interval in match.intervals:
        chunks.append(
            {
                "name": interval.name,
                "start_time": "2024-05-01 07:00:00 PM",
                "end_time": "2024-05-01 07:21:00 PM",
                "is_pregame": False,
                "is_innings_break": False,
                "comments": [
                    {
                        "timestamp": comment.timestamp.strftime("%Y-%m-%d %I:%M:%S %p"),
                        "comment": comment.text,
                        "upvotes": 0,
                    }
                    for comment in interval.comments
                ],
                "odds": [],
                "balls": [],
            }
        )
    (root / "chunks" / "1.json").write_text(
        json.dumps(
            {
                "match_info": {
                    "team1": {"name": "Royal Challengers Bengaluru", "xi": []},
                    "team2": {"name": "Mumbai Indians", "xi": []},
                },
                "chunks": chunks,
            }
        ),
        encoding="utf-8",
    )
    balls_payload = {
        "summary": {"starting_at": "2024-05-01 07:00:00 PM", "round": "test", "winner_team_id": 6},
        "balls": [
            {
                "ball": ball.ball,
                "updated_at": ball.updated_at.strftime("%Y-%m-%d %I:%M:%S %p"),
                "name": ball.name,
                "score": ball.score.model_dump(mode="json"),
                "batsman": {"fullname": "A Batter"},
                "bowler": {"fullname": "A Bowler"},
            }
            for ball in match.balls
        ],
    }
    (root / "balls" / "1.json").write_text(json.dumps(balls_payload), encoding="utf-8")
    (root / "odds" / "1.json").write_text("[]", encoding="utf-8")


def test_offline_report_compressed_artifact_and_no_predictive_overclaim(tmp_path):
    _write_synthetic_corpus(tmp_path)
    report = build_team_attributed_construct_report(
        data_dir=tmp_path,
        config=TeamAttributedConstructConfig(
            min_window_comments=3,
            min_team_window_comments=1,
            event_window_seconds=60,
            bootstrap_replicates=100,
        ),
        jobs=1,
    )
    assert report["offline_only"] is True
    assert report["network_or_provider_calls"] == 0
    assert len(VALIDATION_HYPOTHESES) == 12
    assert len(report["predeclared_event_validation"]["hypotheses"]) == 12
    assert report["corpus_summary"]["stored_comments"] == 25
    assert report["corpus_summary"]["outside_window_comments"] == 1
    assert report["attribution_summary"]["in_window_counts"]["team_a_only"] > 0
    assert report["attribution_summary"]["in_window_counts"]["team_b_only"] > 0
    assert report["event_validation"]["arms"]["terminal"]["event_pairs"] == 1
    assert report["predeclared_event_validation"]["gate_passed"] is False
    assert report["predictive_sensitivity"]["justified_by_event_validation"] is False
    assert report["predictive_sensitivity"]["implemented"] is False
    assert report["verdict"]["aggregate_vader_retirement_stands"] is True

    paths = write_team_attributed_construct_reports(report, tmp_path / "out", stem="synthetic-team-construct")
    assert paths["json"].name == "synthetic-team-construct.json.gz"
    verification = verify_compressed_artifact(paths["json"])
    assert verification["valid"] is True
    payload = json.loads(gzip.decompress(paths["json"].read_bytes()))
    assert payload["schema_version"] == report["schema_version"]
    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert "Predeclared event-validation family" in markdown
    assert "Event-arm comparison and negative controls" in markdown
    assert "descriptive reaction tests, not causal identification" in markdown
    with pytest.raises(FileExistsError):
        write_team_attributed_construct_reports(report, tmp_path / "out", stem="synthetic-team-construct")
