"""Causally knowable match-context derivations from cumulative cricket state.

The frozen ball feed contains neither official reduced-over allocations nor
official DLS/revised chase targets. This module therefore never pretends that a
nominal 20-over allocation is exact for every match. Target-derived quantities
use the nominal first-innings-plus-one target; ball-derived quantities use the
120-ball regulation allocation as an upper bound on remaining balls, and
corresponding required run rates are nominal lower bounds under regulation
continuation. In uninterrupted 20-over innings those values are exact; in
reduced or revised matches they are causal nominal proxies rather than exact
official values, but they never use future information.
"""

from __future__ import annotations

from typing import Any

from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.cricket.legal import is_legal_delivery, total_runs
from ipl_sentiment_trading.domain.models import CricketState, RawBall

REGULATION_T20_LEGAL_BALLS = 120
WICKETS_PER_INNINGS = 10

CAUSAL_CRICKET_FEATURE_VERSION = "causal-target-context/v3"
CAUSAL_CRICKET_FEATURE_ASSUMPTION = (
    "Cricket target and chase features use only cumulative state visible at the interval boundary; "
    "because official reduced-over allocations are absent from the frozen feed, legal balls remaining "
    "is a regulation upper bound; targets are nominal first-innings-plus-one because official "
    "DLS/revised targets are absent, and required run rate is a nominal lower bound under regulation "
    "continuation. Team-A-signed features are positive when favorable to team A, except "
    "required-run-rate pressure, which is "
    "positive when adverse. Opening/middle/late phases are fixed ball-count phases (<36, 36-89, "
    ">=90 legal balls), not official reduced-over phase allocations."
)


def _completed_regulation_innings(cricket: CricketState) -> bool:
    return (
        cricket.innings_wickets >= WICKETS_PER_INNINGS
        or cricket.innings_legal_balls >= REGULATION_T20_LEGAL_BALLS
    )


def _active_innings(cricket: CricketState, *, innings_complete: bool) -> bool:
    # The frozen interval flag describes the first-innings break. It can remain
    # set on a mixed boundary interval even after second-innings deliveries have
    # been applied, so it must not suppress a chase that has observably started.
    break_before_chase = cricket.is_innings_break and cricket.innings <= 1
    return bool(
        cricket.innings in (1, 2)
        and cricket.batting_team
        and not cricket.is_pregame
        and not break_before_chase
        and not innings_complete
    )


def _signed_for_team_a(value: float | None, signed_positive: bool | None) -> float | None:
    if value is None or signed_positive is None:
        return None
    return float(value if signed_positive else -value)


def attribute_window_balls(
    balls: list[RawBall],
    *,
    team_a: str,
    team_b: str,
) -> dict[str, dict[str, int]]:
    """Attribute one interval's deliveries to the batting team shown by the feed.

    Interval windows can span an innings change. Attributing each delivery before
    aggregation avoids assigning the whole mixed window to whichever side happens
    to be batting at the interval boundary.
    """

    attribution = {
        team: {"runs": 0, "wickets": 0, "legal_balls": 0}
        for team in (team_a, team_b)
    }
    for ball in balls:
        batting = canonicalize_team(ball.name) or ball.name
        if batting not in attribution:
            continue
        attribution[batting]["runs"] += total_runs(ball.score)
        attribution[batting]["wickets"] += int(ball.score.is_wicket)
        attribution[batting]["legal_balls"] += int(is_legal_delivery(ball.score))
    return attribution


def derive_causal_cricket_context(
    cricket: CricketState,
    *,
    team_a: str,
    team_b: str,
) -> dict[str, Any]:
    """Derive target/chase context available at the current interval boundary.

    Sign convention for team-A-oriented chase fields: positive values are more
    favorable for team A in ``team_a_nominal_target_differential`` and
    ``team_a_chasing_wickets_signed``; positive values are adverse pressure in
    ``team_a_nominal_required_run_rate_pressure``. Fields whose condition does not yet
    exist (for example a target before the first innings is complete) are
    ``None`` rather than zero-filled.
    """

    scores = {
        team_a: cricket.team_a_runs,
        team_b: cricket.team_b_runs,
    }
    chase_target_reached = False
    if (
        cricket.innings >= 2
        and cricket.batting_team in scores
        and cricket.bowling_team in scores
    ):
        chase_target_reached = (
            scores[cricket.batting_team] >= scores[cricket.bowling_team] + 1
        )
    innings_complete = _completed_regulation_innings(cricket) or chase_target_reached
    active = _active_innings(cricket, innings_complete=innings_complete)
    completed = (
        cricket.innings in (1, 2)
        and innings_complete
        and (cricket.innings == 2 or not cricket.is_innings_break)
    )
    balls = cricket.innings_legal_balls
    wickets_in_hand = max(WICKETS_PER_INNINGS - cricket.innings_wickets, 0)

    team_a_batting = None
    if active and cricket.batting_team in (team_a, team_b):
        team_a_batting = cricket.batting_team == team_a
    team_a_innings_side = None
    innings_score_visible = active or innings_complete
    if innings_score_visible and cricket.batting_team in (team_a, team_b):
        team_a_innings_side = cricket.batting_team == team_a

    if active:
        innings_balls_remaining = max(REGULATION_T20_LEGAL_BALLS - balls, 0)
        innings_completion = min(balls / REGULATION_T20_LEGAL_BALLS, 1.0)
        current_wickets_in_hand = wickets_in_hand
        phase_opening = balls < 36
        phase_middle = 36 <= balls < 90
        phase_late = balls >= 90
    elif completed:
        innings_balls_remaining = 0
        innings_completion = 1.0
        current_wickets_in_hand = wickets_in_hand
        phase_opening = phase_middle = phase_late = False
    else:
        innings_balls_remaining = None
        innings_completion = None
        current_wickets_in_hand = None
        phase_opening = phase_middle = phase_late = False

    first_innings_team = None
    chasing_team = None
    chase_active = False
    if cricket.innings >= 2 and cricket.batting_team and cricket.bowling_team:
        first_innings_team = cricket.bowling_team
        chasing_team = cricket.batting_team
        chase_active = True
    elif (
        cricket.innings == 1
        and cricket.batting_team
        and cricket.bowling_team
        and (cricket.is_innings_break or completed)
    ):
        first_innings_team = cricket.batting_team
        chasing_team = cricket.bowling_team

    nominal_target_runs = None
    nominal_chase_runs_required = None
    chase_balls_remaining = None
    chase_wickets_in_hand = None
    required_run_rate = None
    team_a_chasing = None
    team_a_nominal_target_differential = None
    team_a_nominal_required_run_rate_pressure = None
    team_a_chasing_wickets_signed = None
    team_a_chase_balls_remaining_signed = None

    if first_innings_team in scores and chasing_team in scores:
        nominal_target_runs = scores[first_innings_team] + 1
        chasing_score = scores[chasing_team]
        nominal_chase_runs_required = max(nominal_target_runs - chasing_score, 0)
        chase_balls_used = balls if chase_active else 0
        chase_balls_remaining = max(REGULATION_T20_LEGAL_BALLS - chase_balls_used, 0)
        if chase_active and (
            cricket.innings_wickets >= WICKETS_PER_INNINGS
            or chasing_score >= nominal_target_runs
        ):
            chase_balls_remaining = 0
        chase_wickets_used = cricket.innings_wickets if chase_active else 0
        chase_wickets_in_hand = max(WICKETS_PER_INNINGS - chase_wickets_used, 0)
        if nominal_chase_runs_required == 0:
            required_run_rate = 0.0
        elif chase_balls_remaining > 0:
            required_run_rate = nominal_chase_runs_required * 6.0 / chase_balls_remaining

        team_a_chasing = chasing_team == team_a
        if team_a_chasing:
            team_a_nominal_target_differential = float(chasing_score - nominal_target_runs)
        else:
            team_a_nominal_target_differential = float(nominal_target_runs - chasing_score)
        team_a_nominal_required_run_rate_pressure = _signed_for_team_a(required_run_rate, team_a_chasing)
        team_a_chasing_wickets_signed = _signed_for_team_a(chase_wickets_in_hand, team_a_chasing)
        team_a_chase_balls_remaining_signed = _signed_for_team_a(chase_balls_remaining, team_a_chasing)

    return {
        "team_a_score_differential": cricket.team_a_runs - cricket.team_b_runs,
        "team_a_batting": team_a_batting,
        "team_a_innings_runs_signed": _signed_for_team_a(
            cricket.innings_runs if innings_score_visible else None,
            team_a_innings_side,
        ),
        "team_a_run_rate_signed": _signed_for_team_a(
            cricket.run_rate if innings_score_visible else None,
            team_a_innings_side,
        ),
        "current_innings_wickets_in_hand": current_wickets_in_hand,
        "current_innings_legal_balls_remaining_upper_bound": innings_balls_remaining,
        "team_a_current_innings_balls_remaining_signed": _signed_for_team_a(
            None if innings_balls_remaining is None else float(innings_balls_remaining),
            team_a_batting,
        ),
        "current_innings_completion_fraction_lower_bound": innings_completion,
        "innings_phase_opening": phase_opening,
        "innings_phase_middle": phase_middle,
        "innings_phase_late": phase_late,
        "nominal_target_runs": nominal_target_runs,
        "nominal_chase_runs_required": nominal_chase_runs_required,
        "chase_wickets_in_hand": chase_wickets_in_hand,
        "chase_legal_balls_remaining_upper_bound": chase_balls_remaining,
        "nominal_chase_required_run_rate_lower_bound": required_run_rate,
        "team_a_chasing": team_a_chasing,
        "team_a_nominal_target_differential": team_a_nominal_target_differential,
        "team_a_nominal_required_run_rate_pressure": team_a_nominal_required_run_rate_pressure,
        "team_a_chasing_wickets_signed": team_a_chasing_wickets_signed,
        "team_a_chase_balls_remaining_signed": team_a_chase_balls_remaining_signed,
    }
