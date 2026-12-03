"""Canonicalize the frozen ball feed without editing immutable raw data."""

from __future__ import annotations

from collections.abc import Iterable

from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.domain.models import RawBall


def _canonical_feed_team(ball: RawBall) -> str:
    return canonicalize_team(ball.name) or ball.name


def innings_segments(balls: Iterable[RawBall]) -> list[list[RawBall]]:
    """Group deliveries by batting team in first-appearance innings order.

    IPL innings are team-level phases. A late correction row can be appended
    after the innings break even though it belongs to the earlier innings, so
    contiguous file runs are not sufficient evidence of innings membership.
    """
    rows = list(balls)
    canonical_names = [_canonical_feed_team(ball) for ball in rows]
    team_order: list[str] = []
    for team in canonical_names:
        if team not in team_order:
            team_order.append(team)
    return [
        [ball for ball, ball_team in zip(rows, canonical_names, strict=True) if ball_team == team]
        for team in team_order
    ]


def canonical_ball_order(balls: Iterable[RawBall]) -> list[RawBall]:
    """Order deliveries by innings, then legal-delivery number.

    Extras do not advance the printed ball number, so Python's stable sort keeps
    same-number deliveries in their original relative order. The sort also moves
    late correction rows back before later overs instead of treating their file
    position as delivery order.
    """
    ordered: list[RawBall] = []
    for segment in innings_segments(balls):
        ordered.extend(sorted(segment, key=lambda ball: ball.ball))
    return ordered
