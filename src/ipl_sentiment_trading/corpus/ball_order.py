"""Canonicalize the frozen ball feed without editing immutable raw data."""

from __future__ import annotations

from collections.abc import Iterable

from ipl_sentiment_trading.domain.models import RawBall


def innings_segments(balls: Iterable[RawBall]) -> list[list[RawBall]]:
    """Split the frozen feed into batting-team segments in file order."""
    segments: list[list[RawBall]] = []
    current: list[RawBall] = []
    previous_team = None
    for ball in balls:
        if current and ball.name != previous_team:
            segments.append(current)
            current = []
        current.append(ball)
        previous_team = ball.name
    if current:
        segments.append(current)
    return segments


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
