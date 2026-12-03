from __future__ import annotations

from datetime import datetime

from ipl_sentiment_trading.domain.models import (
    Comment,
    CricketState,
    Interval,
    MarketQuote,
    TeamRef,
    WindowStats,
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


def _fixture_prior_market() -> MarketQuote:
    return MarketQuote(
        as_of=datetime(2024, 5, 26, 20, 2),
        decimal={"Sunrisers Hyderabad": 3.5, "Kolkata Knight Riders": 1.3},
        p_raw={"Sunrisers Hyderabad": 0.285714, "Kolkata Knight Riders": 0.769231},
        p_fair={"Sunrisers Hyderabad": 0.270833, "Kolkata Knight Riders": 0.729167},
        overround=0.055,
    )


def _fixture_window() -> WindowStats:
    return WindowStats(
        runs=9,
        legal_balls=12,
        wickets=2,
        dots=5,
        fours=1,
        sixes=0,
        wides=1,
        no_balls=0,
        boundary_runs=4,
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
    snap = engine.analyze(
        _fixture_interval(),
        _fixture_cricket(),
        _fixture_market(),
        window=_fixture_window(),
        market_history=[_fixture_prior_market(), _fixture_market()],
    )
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


def test_separate_mode_marks_underdetermined_context_questions_unavailable():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="separate")
    snap = engine.analyze(_fixture_interval(), _fixture_cricket(), _fixture_market())
    assert len(decide.calls) == 1
    assert snap.interval_verdict is not None
    assert snap.interval_verdict.unavailable_questions == ["regime", "odds_stale", "narrate"]


def test_zero_window_without_phase_evidence_is_not_treated_as_answerable():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="separate")
    snap = engine.analyze(
        _fixture_interval(),
        _fixture_cricket(),
        _fixture_market(),
        window=WindowStats(),
        market_history=[_fixture_prior_market(), _fixture_market()],
    )
    assert len(decide.calls) == 1
    assert snap.interval_verdict is not None
    assert snap.interval_verdict.unavailable_questions == ["regime", "odds_stale", "narrate"]


def test_separate_mode_supplies_window_deltas_and_odds_history():
    decide = _fake_decide()
    engine = JevSentimentEngine(decide, TEAM_A, TEAM_B, context_mode="separate")
    snap = engine.analyze(
        _fixture_interval(),
        _fixture_cricket(),
        _fixture_market(),
        window=_fixture_window(),
        market_history=[_fixture_prior_market(), _fixture_market()],
    )
    assert len(decide.calls) == 2
    context_state, context_questions = decide.calls[1]
    assert set(context_questions) == {"regime", "odds_stale", "narrate"}
    assert "Window delta since interval start: 9 runs, 2 wickets, 12 legal balls" in context_state
    assert "Point-in-time odds history" in context_state
    assert "prior print at 2024-05-26 20:02:00" in context_state
    assert "delta vs previous print" in context_state
    assert snap.interval_verdict is not None
    assert snap.interval_verdict.unavailable_questions == []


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


def test_odds_staleness_requires_current_valid_quote():
    from datetime import datetime

    from ipl_sentiment_trading.domain.models import CricketState, MarketQuote, WindowStats
    from ipl_sentiment_trading.sentiment.jev_engine import context_question_availability

    old = MarketQuote(
        as_of=datetime(2024, 1, 1, 12, 0),
        decimal={"A": 2.0, "B": 1.8},
        p_raw={"A": 0.5, "B": 1 / 1.8},
        overround=0.05,
        p_fair={"A": 0.47, "B": 0.53},
    )
    history = [old, old.model_copy(update={"as_of": datetime(2024, 1, 1, 12, 1)})]
    window = WindowStats(legal_balls=6)
    cricket = CricketState(is_pregame=True)
    assert "odds_stale" not in context_question_availability(cricket, None, window, history)
    assert "odds_stale" in context_question_availability(cricket, old, window, history)


def test_completed_chase_context_does_not_report_negative_runs_required():
    from ipl_sentiment_trading.domain.models import CricketState
    from ipl_sentiment_trading.sentiment.jev_engine import _chase_context_lines

    cricket = CricketState(
        innings=2,
        batting_team="Sunrisers Hyderabad",
        innings_runs=115,
        team_a_runs=115,
        team_b_runs=113,
    )
    lines = _chase_context_lines(cricket, TEAM_A, TEAM_B)
    assert "no further runs are required" in lines[0]
    assert "-1 more runs" not in lines[0]
