from __future__ import annotations

from datetime import datetime

from ipl_sentiment_trading.domain.models import (
    Comment,
    CricketState,
    Interval,
    MarketQuote,
    TeamRef,
)
from ipl_sentiment_trading.jev.types import ChoiceA, DecideResult, NoulA, ScoreA
from ipl_sentiment_trading.research.contamination import audit_text_only_prompt
from ipl_sentiment_trading.sentiment.jev_engine import JevSentimentEngine, market_context_state

TEAM_A = TeamRef(name="Sunrisers Hyderabad", abbreviation="SRH")
TEAM_B = TeamRef(name="Kolkata Knight Riders", abbreviation="KKR")


def _fixture_interval() -> Interval:
    return Interval(
        name="test window",
        start_time=datetime(2024, 5, 26, 20, 0),
        end_time=datetime(2024, 5, 26, 20, 5),
        comments=[
            Comment(timestamp=datetime(2024, 5, 26, 20, 0), text="SRH look finished here", upvotes=0),
            Comment(timestamp=datetime(2024, 5, 26, 20, 1), text="KKR are cruising now", upvotes=0),
        ],
    )


def _fixture_cricket() -> CricketState:
    return CricketState(
        innings=2,
        batting_team="Sunrisers Hyderabad",
        bowling_team="Kolkata Knight Riders",
        innings_runs=91,
        innings_wickets=5,
        innings_legal_balls=72,
    )


def _fixture_market() -> MarketQuote:
    return MarketQuote(
        as_of=datetime(2024, 5, 26, 20, 4),
        decimal={"Sunrisers Hyderabad": 4.0, "Kolkata Knight Riders": 1.25},
        p_raw={"Sunrisers Hyderabad": 0.25, "Kolkata Knight Riders": 0.8},
        p_fair={"Sunrisers Hyderabad": 0.238095, "Kolkata Knight Riders": 0.761905},
        overround=0.05,
    )


def _fake_decide():
    calls = []

    def decide(state, questions):
        calls.append((state, questions))
        answers = {}
        for i in range(2):
            answers[f"c{i}_relevant"] = NoulA(type="noul", noul=0.9)
            team = "team_a" if i == 0 else "team_b"
            answers[f"c{i}_team"] = ChoiceA(
                type="choice",
                choice=team,
                confidence=0.8,
                probabilities={"team_a": 0.8, "team_b": 0.1, "neutral": 0.1}
                if team == "team_a"
                else {"team_a": 0.1, "team_b": 0.8, "neutral": 0.1},
            )
            answers[f"c{i}_bullish"] = ScoreA(type="score", score=2.0 if i == 0 else 4.5)
        answers["signal_quality"] = ScoreA(type="score", score=4.0)
        answers["regime"] = ChoiceA(
            type="choice",
            choice="one_sided",
            confidence=0.8,
            probabilities={"one_sided": 0.8, "tense": 0.2},
        )
        answers["odds_stale"] = NoulA(type="noul", noul=0.2)
        answers["narrate"] = NoulA(type="noul", noul=0.7)
        return DecideResult(model="fake-jev", answers=answers)

    decide.calls = calls
    return decide


def test_text_only_mode_excludes_privileged_context_and_context_questions():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="text_only")
    snap = engine.analyze(_fixture_interval(), _fixture_cricket(), _fixture_market())
    assert len(decide.calls) == 1
    state, questions = decide.calls[0]
    assert "Match situation:" not in state
    assert "De-vigged market probabilities" not in state
    assert "91/5" not in state
    assert "overround" not in state
    assert "odds_stale" not in questions
    assert "regime" not in questions
    assert "narrate" not in questions
    assert audit_text_only_prompt(state, questions) == []
    assert snap.interval_verdict is None
    assert snap.team_a.volume == 1
    assert snap.team_b.volume == 1


def test_separate_mode_isolates_comment_extraction_from_market_aware_call():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="separate")
    snap = engine.analyze(_fixture_interval(), _fixture_cricket(), _fixture_market())
    assert len(decide.calls) == 2
    text_state, text_questions = decide.calls[0]
    context_state, context_questions = decide.calls[1]
    assert "Match situation:" not in text_state
    assert "De-vigged market probabilities" not in text_state
    assert "odds_stale" not in text_questions
    assert "signal_quality" in text_questions
    assert audit_text_only_prompt(text_state, text_questions) == []
    assert "Match situation:" in context_state
    assert "De-vigged market probabilities" in context_state
    assert "SRH look finished" not in context_state
    assert set(context_questions) == {"regime", "odds_stale", "narrate"}
    assert snap.interval_verdict is not None
    assert snap.interval_verdict.signal_quality == 4.0
    assert snap.interval_verdict.regime == "one_sided"
    assert snap.interval_verdict.odds_stale == 0.2


def test_legacy_joint_mode_is_explicit_and_replicates_original_prompt_shape():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="legacy_joint")
    snap = engine.analyze(_fixture_interval(), _fixture_cricket(), _fixture_market())
    assert len(decide.calls) == 1
    state, questions = decide.calls[0]
    assert "Match situation:" in state
    assert "De-vigged market probabilities" in state
    assert {"regime", "odds_stale", "narrate", "signal_quality"}.issubset(questions)
    assert snap.interval_verdict is not None


def test_market_context_state_has_no_fan_comments():
    state = market_context_state(TEAM_A, TEAM_B, _fixture_cricket(), _fixture_market())
    assert "No fan comments are included" in state
    assert "91/5" in state
    assert "76.2%" in state or "76.1%" in state
