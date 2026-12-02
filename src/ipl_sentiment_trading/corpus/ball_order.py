"""Canonicalize the frozen ball feed without editing immutable raw data."""

from __future__ import annotations

from collections.abc import Iterable

from ipl_sentiment_trading.domain.models import RawBall


def innings_segments(balls: Iterable[RawBall]) -> list[list[RawBall]]:
    """Group deliveries by batting team in first-appearance innings order.

    IPL innings are team-level phases. A late correction row can be appended
    after the innings break even though it belongs to the earlier innings, so
    contiguous file runs are not sufficient evidence of innings membership.
    """
    rows = list(balls)
    team_order: list[str] = []
    for ball in rows:
        if ball.name not in team_order:
            team_order.append(ball.name)
    return [
        [ball for ball in rows if ball.name == team]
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
