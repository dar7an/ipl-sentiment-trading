from __future__ import annotations

from datetime import datetime

from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order, innings_segments
from ipl_sentiment_trading.domain.models import RawBall, RawBallScore


def _ball(number: float, team: str) -> RawBall:
    return RawBall(
        ball=number,
        updated_at=datetime(2024, 5, 26, 20, 0),
        name=team,
        score=RawBallScore(ball=True),
    )


def test_team_alias_variants_do_not_create_extra_innings_segments():
    rows = [
        _ball(1.0, "Royal Challengers Bangalore"),
        _ball(2.0, "Royal Challengers Bengaluru"),
        _ball(1.0, "Kolkata Knight Riders"),
    ]
    segments = innings_segments(rows)
    assert len(segments) == 2
    assert len(segments[0]) == 2
    ordered = canonical_ball_order(rows)
    assert [ball.ball for ball in ordered] == [1.0, 2.0, 1.0]
