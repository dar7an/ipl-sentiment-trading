from __future__ import annotations

from ipl_sentiment_trading.corpus.loader import load_match
from ipl_sentiment_trading.cricket.context import (
    attribute_window_balls,
    derive_causal_cricket_context,
)
from ipl_sentiment_trading.cricket.legal import (
    is_dot,
    is_legal_delivery,
    is_no_ball,
    is_wide,
)
from ipl_sentiment_trading.cricket.state import CricketTracker
from ipl_sentiment_trading.domain.models import CricketState, RawBall, RawBallScore


def _ball(runs=1, wicket=False, four=False, six=False, name="", legal=True, team="A"):
    return RawBall(
        ball=0.1,
        name=team,
        score=RawBallScore(
            name=name, runs=runs, is_wicket=wicket, four=four, six=six, ball=legal
        ),
    )


def test_legal_delivery_rules():
    assert is_legal_delivery(_ball().score)
    assert not is_legal_delivery(_ball(name="Wide", legal=False).score)
    assert not is_legal_delivery(_ball(name="No Ball", legal=False).score)
    assert is_wide(_ball(name="Wide", legal=False).score)
    assert is_no_ball(_ball(name="No Ball", legal=False).score)
    assert is_dot(_ball(runs=0).score)
    assert is_dot(_ball(runs=0, wicket=True).score)  # wicket ball with 0 runs is a dot
    assert not is_dot(_ball(runs=0, name="Wide", legal=False).score)


def test_tracker_accumulates_and_switches_innings():
    t = CricketTracker("A", "B")
    t.apply_balls([_ball(runs=4, four=True, team="A"), _ball(runs=2, team="A")])
    s = t.snapshot(is_pregame=False, is_innings_break=False)
    assert s.innings == 1 and s.batting_team == "A"
    assert s.innings_runs == 6 and s.innings_legal_balls == 2
    assert s.partnership_runs == 6
    t.apply_balls([_ball(runs=0, wicket=True, team="A")])
    assert t.snapshot(is_pregame=False, is_innings_break=False).partnership_runs == 0
    s = t.snapshot(is_pregame=False, is_innings_break=False)
    assert s.innings_wickets == 1
    t.apply_balls([_ball(runs=1, team="B")])
    s = t.snapshot(is_pregame=False, is_innings_break=False)
    assert s.innings == 2 and s.batting_team == "B"
    assert s.team_a_runs == 6 and s.team_b_runs == 1


def test_match_74_first_innings_total():
    m = load_match(74)
    t = CricketTracker(m.summary.team_a.name, m.summary.team_b.name)
    # Cumulative state must come from the complete balls feed, not the
    # chunk-embedded subsets.
    t.apply_balls(sorted(m.balls, key=lambda b: (b.updated_at or b.ball, b.ball)))
    final = t.snapshot(is_pregame=False, is_innings_break=False)
    # SRH 113 all out; KKR 114/2 in the 2024 final (byes + leg-byes included).
    assert final.team_a_runs == 113
    assert final.team_b_runs == 114
    assert final.team_a_wickets == 10
    assert final.team_b_wickets == 2
    assert final.innings == 2


def test_causal_context_first_innings_has_no_target_or_chase_features():
    state = CricketState(
        innings=1,
        batting_team="A",
        bowling_team="B",
        innings_runs=80,
        innings_wickets=2,
        innings_legal_balls=60,
        run_rate=8.0,
        team_a_runs=80,
        team_a_wickets=2,
        team_a_legal_balls=60,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["nominal_target_runs"] is None
    assert context["nominal_chase_runs_required"] is None
    assert context["team_a_chasing"] is None
    assert context["team_a_batting"] is True
    assert context["team_a_innings_runs_signed"] == 80.0
    assert context["current_innings_wickets_in_hand"] == 8
    assert context["current_innings_legal_balls_remaining_upper_bound"] == 60
    assert context["team_a_current_innings_balls_remaining_signed"] == 60.0
    assert context["current_innings_completion_fraction_lower_bound"] == 0.5
    assert context["innings_phase_middle"] is True


def test_causal_context_innings_break_exposes_target_without_active_innings_leakage():
    state = CricketState(
        innings=1,
        batting_team="A",
        bowling_team="B",
        innings_runs=140,
        innings_wickets=7,
        innings_legal_balls=120,
        run_rate=7.0,
        team_a_runs=140,
        team_a_wickets=7,
        team_a_legal_balls=120,
        is_innings_break=True,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["nominal_target_runs"] == 141
    assert context["nominal_chase_runs_required"] == 141
    assert context["chase_wickets_in_hand"] == 10
    assert context["chase_legal_balls_remaining_upper_bound"] == 120
    assert context["nominal_chase_required_run_rate_lower_bound"] == 7.05
    assert context["team_a_chasing"] is False
    assert context["team_a_nominal_target_differential"] == 141.0
    assert context["team_a_nominal_required_run_rate_pressure"] == -7.05
    assert context["team_a_batting"] is None
    assert context["team_a_innings_runs_signed"] == 140.0
    assert context["team_a_run_rate_signed"] == 7.0
    assert context["current_innings_wickets_in_hand"] is None
    assert context["current_innings_completion_fraction_lower_bound"] is None


def test_causal_context_active_chase_is_team_a_oriented():
    state = CricketState(
        innings=2,
        batting_team="B",
        bowling_team="A",
        innings_runs=80,
        innings_wickets=5,
        innings_legal_balls=60,
        run_rate=8.0,
        team_a_runs=140,
        team_a_wickets=7,
        team_a_legal_balls=120,
        team_b_runs=80,
        team_b_wickets=5,
        team_b_legal_balls=60,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["nominal_target_runs"] == 141
    assert context["nominal_chase_runs_required"] == 61
    assert context["nominal_chase_required_run_rate_lower_bound"] == 6.1
    assert context["team_a_chasing"] is False
    assert context["team_a_nominal_target_differential"] == 61.0
    assert context["team_a_nominal_required_run_rate_pressure"] == -6.1
    assert context["team_a_chasing_wickets_signed"] == -5.0
    assert context["team_a_chase_balls_remaining_signed"] == -60.0
    assert context["team_a_innings_runs_signed"] == -80.0

    mirrored = state.model_copy(
        update={
            "batting_team": "A",
            "bowling_team": "B",
            "team_a_runs": 80,
            "team_a_wickets": 5,
            "team_a_legal_balls": 60,
            "team_b_runs": 140,
            "team_b_wickets": 7,
            "team_b_legal_balls": 120,
        }
    )
    mirrored_context = derive_causal_cricket_context(mirrored, team_a="A", team_b="B")
    assert mirrored_context["team_a_chasing"] is True
    assert mirrored_context["team_a_nominal_target_differential"] == -61.0
    assert mirrored_context["team_a_nominal_required_run_rate_pressure"] == 6.1
    assert mirrored_context["team_a_chasing_wickets_signed"] == 5.0
    assert mirrored_context["team_a_chase_balls_remaining_signed"] == 60.0


def test_window_attribution_handles_mixed_innings_without_boundary_bias():
    balls = [
        _ball(runs=4, team="A"),
        _ball(runs=0, wicket=True, team="A"),
        _ball(runs=6, six=True, team="B"),
        _ball(runs=1, team="B"),
    ]
    attribution = attribute_window_balls(balls, team_a="A", team_b="B")
    assert attribution["A"] == {"runs": 4, "wickets": 1, "legal_balls": 2}
    assert attribution["B"] == {"runs": 7, "wickets": 0, "legal_balls": 2}


def test_reduced_over_allocation_is_not_fabricated_from_future_state():
    state = CricketState(
        innings=1,
        batting_team="A",
        bowling_team="B",
        innings_runs=150,
        innings_wickets=5,
        innings_legal_balls=96,
        team_a_runs=150,
        team_a_wickets=5,
        team_a_legal_balls=96,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    # In a rain-reduced innings the causal feed cannot distinguish 96 balls
    # completed from a still-active regulation innings. The feature therefore
    # remains an upper bound/lower bound pair rather than exact allocation knowledge.
    assert context["current_innings_legal_balls_remaining_upper_bound"] == 24
    assert context["current_innings_completion_fraction_lower_bound"] == 0.8


def test_all_out_or_completed_chase_has_no_playable_nominal_balls_remaining():
    base = {
        "innings": 2,
        "batting_team": "B",
        "bowling_team": "A",
        "innings_runs": 100,
        "innings_wickets": 10,
        "innings_legal_balls": 100,
        "team_a_runs": 140,
        "team_a_wickets": 7,
        "team_a_legal_balls": 120,
        "team_b_runs": 100,
        "team_b_wickets": 10,
        "team_b_legal_balls": 100,
    }
    all_out = derive_causal_cricket_context(CricketState(**base), team_a="A", team_b="B")
    assert all_out["chase_legal_balls_remaining_upper_bound"] == 0
    assert all_out["nominal_chase_required_run_rate_lower_bound"] is None

    won = base | {"innings_runs": 141, "innings_wickets": 2, "team_b_runs": 141, "team_b_wickets": 2}
    completed = derive_causal_cricket_context(CricketState(**won), team_a="A", team_b="B")
    assert completed["chase_legal_balls_remaining_upper_bound"] == 0
    assert completed["nominal_chase_required_run_rate_lower_bound"] == 0.0


def test_started_chase_is_active_even_when_mixed_interval_keeps_break_flag():
    state = CricketState(
        innings=2,
        batting_team="B",
        bowling_team="A",
        innings_runs=1,
        innings_wickets=0,
        innings_legal_balls=1,
        run_rate=6.0,
        team_a_runs=140,
        team_a_wickets=7,
        team_a_legal_balls=120,
        team_b_runs=1,
        team_b_wickets=0,
        team_b_legal_balls=1,
        is_innings_break=True,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["team_a_batting"] is False
    assert context["team_a_innings_runs_signed"] == -1.0
    assert context["innings_phase_opening"] is True
    assert context["chase_legal_balls_remaining_upper_bound"] == 119


def test_completed_first_innings_score_is_visible_before_break_flag():
    state = CricketState(
        innings=1,
        batting_team="A",
        bowling_team="B",
        innings_runs=140,
        innings_wickets=7,
        innings_legal_balls=120,
        run_rate=7.0,
        team_a_runs=140,
        team_a_wickets=7,
        team_a_legal_balls=120,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["team_a_batting"] is None
    assert context["team_a_innings_runs_signed"] == 140.0
    assert context["team_a_run_rate_signed"] == 7.0
    assert context["current_innings_completion_fraction_lower_bound"] == 1.0


def test_target_completed_chase_is_complete_even_on_mixed_break_interval():
    state = CricketState(
        innings=2,
        batting_team="B",
        bowling_team="A",
        innings_runs=141,
        innings_wickets=2,
        innings_legal_balls=100,
        run_rate=8.46,
        team_a_runs=140,
        team_a_wickets=7,
        team_a_legal_balls=120,
        team_b_runs=141,
        team_b_wickets=2,
        team_b_legal_balls=100,
        is_innings_break=True,
    )
    context = derive_causal_cricket_context(state, team_a="A", team_b="B")
    assert context["team_a_innings_runs_signed"] == -141.0
    assert context["current_innings_completion_fraction_lower_bound"] == 1.0
    assert context["innings_phase_opening"] is False
    assert context["chase_legal_balls_remaining_upper_bound"] == 0
