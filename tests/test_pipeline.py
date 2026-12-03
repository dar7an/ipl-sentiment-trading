"""End-to-end pipeline on the real corpus with a scripted fake DecideFn,
plus the lookahead invariant: live features never contain the winner."""

from __future__ import annotations

from ipl_sentiment_trading.corpus.loader import load_match
from ipl_sentiment_trading.jev.types import (
    ChoiceA,
    DecideResult,
    NoulA,
    ScoreA,
    Usage,
)
from ipl_sentiment_trading.pipeline.analyze import analyze_match
from ipl_sentiment_trading.pipeline.features import FORBIDDEN_FEATURE_SUBSTR


def _decide_probabilistic(state, questions):
    answers = {}
    for qid, q in questions.items():
        if q.type == "noul":
            answers[qid] = NoulA(type="noul", noul=0.6)
        elif q.type == "score":
            answers[qid] = ScoreA(type="score", score=3.5, confidence=0.7)
        else:
            keys = list(q.criteria.keys())
            first = keys[0]
            probs = {k: (0.7 if k == first else 0.3 / max(len(keys) - 1, 1)) for k in keys}
            answers[qid] = ChoiceA(type="choice", choice=first, confidence=0.7, probabilities=probs)
    return DecideResult(model="fake", answers=answers, usage=Usage(input_tokens=100))


def test_analyze_match_74_offline_vader():
    res = analyze_match(74, sentiment="vader")
    assert res.match_id == 74
    assert len(res.intervals) == 38
    assert res.sentiment_source == "vader"
    assert res.winner == "Kolkata Knight Riders"
    assert res.ending_equity > 0
    last = res.intervals[-1]
    assert last.ledger.n_open == 0  # everything settled
    assert all(f.settled_pnl is not None for f in res.fills)


def test_analyze_match_74_with_fake_jev():
    res = analyze_match(74, sentiment="jev", decide=_decide_probabilistic)
    assert res.sentiment_source == "jev"
    snaps = [i.sentiment for i in res.intervals if i.sentiment.source == "jev"]
    assert snaps, "jev engine should produce snapshots"
    assert any(s.interval_verdict for s in snaps)
    assert all(iv.live_features["sentiment_context_mode"] == "separate" for iv in res.intervals)


def test_future_dated_comments_are_quarantined_at_replay_time():
    res = analyze_match(68, sentiment="none")
    by_name = {iv.name: iv for iv in res.intervals}
    assert by_name["chunk_56"].sentiment.total_comments == 0
    assert by_name["chunk_56"].sentiment.excluded_comments == 27087
    assert "sent_comments_excluded" not in by_name["chunk_56"].live_features
    assert sum(iv.sentiment.excluded_comments for iv in res.intervals) == 27089


def test_causal_ball_prefix_quarantines_timestamp_disordered_suffixes():
    clean = analyze_match(74, sentiment="none")
    assert clean.ball_feed_rows_total == 184
    assert clean.ball_feed_rows_used == 184
    assert clean.ball_feed_rows_quarantined == 0

    corrupted = analyze_match(16, sentiment="none")
    assert corrupted.ball_feed_rows_total == 244
    assert corrupted.ball_feed_rows_used == 38
    assert corrupted.ball_feed_rows_quarantined == 206


def test_no_lookahead_in_live_features():
    res = analyze_match(74, sentiment="none")
    for iv in res.intervals:
        for key, value in iv.live_features.items():
            assert not any(t in key.lower() for t in FORBIDDEN_FEATURE_SUBSTR)
            text = str(value).lower()
            assert "forecast" not in text
            assert "won by" not in text
            assert "margin" not in text
    m = load_match(74)
    assert m.summary.winner == "Kolkata Knight Riders"  # frozen, eval only



def test_live_feature_guard_scans_every_forbidden_value_token():
    from datetime import datetime

    import pytest

    from ipl_sentiment_trading.pipeline.features import build_live_features

    result = analyze_match(74, sentiment="none")
    row = result.intervals[0]
    kwargs = {
        "interval_name": "i",
        "start": datetime(2024, 1, 1),
        "end": datetime(2024, 1, 1, 0, 5),
        "is_pregame": False,
        "is_innings_break": False,
        "team_a": "A",
        "team_b": "B",
        "cricket": row.cricket,
        "window": row.window,
        "market": None,
        "sentiment": row.sentiment,
        "signal": row.signal.model_copy(update={"reason": "winner momentum artifact"}),
    }
    with pytest.raises(RuntimeError, match="result leak"):
        build_live_features(**kwargs)


def test_match_74_live_features_expose_causal_chase_context():
    res = analyze_match(74, sentiment="none")
    assert all("team_a_nominal_target_differential" in iv.live_features for iv in res.intervals)
    assert all("team_a_window_runs_signed" in iv.live_features for iv in res.intervals)
    assert all("team_a_window_wickets_signed" in iv.live_features for iv in res.intervals)
    pregame = next(iv for iv in res.intervals if iv.is_pregame)
    assert pregame.live_features["nominal_target_runs"] is None
    chase_rows = [iv for iv in res.intervals if iv.live_features["innings"] == 2]
    assert chase_rows
    assert all(iv.live_features["nominal_target_runs"] == 114 for iv in chase_rows)
    assert any(iv.live_features["nominal_chase_runs_required"] is not None for iv in chase_rows)
    assert all(
        iv.live_features["chase_legal_balls_remaining_upper_bound"] is not None
        for iv in chase_rows
    )
