

def test_cross_innings_correction_is_ordered_with_owning_innings():
    from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
    from ipl_sentiment_trading.domain.models import RawBall, RawBallScore

    def row(team, ball):
        return RawBall(name=team, ball=ball, score=RawBallScore())

    ordered = canonical_ball_order([row("A", 19.6), row("B", 0.1), row("A", 18.2)])
    assert [(ball.name, ball.ball) for ball in ordered] == [
        ("A", 18.2),
        ("A", 19.6),
        ("B", 0.1),
    ]
