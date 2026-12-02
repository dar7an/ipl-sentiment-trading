"""Probability-weighted aggregation of Jev comment verdicts.

Each comment contributes with weight w = relevant×p(team). Retrospective
upvote weights are disabled by default because they were not necessarily
visible at the decision time; team attribution and bullishness still enter as
probabilities rather than hard labels.
"""

from __future__ import annotations

from math import sqrt

from ipl_sentiment_trading.domain.models import (
    Comment,
    CommentVerdict,
    SentimentBucket,
    SentimentSnapshot,
)

_RELEVANT_CUT = 0.5
_ATTR_CUT = 0.5


def bullish_unit(bullish_score: float) -> float:
    """Map Jev's 1..5 bullishness score to [-1, +1] (middle level = 0)."""
    return max(-1.0, min(1.0, (bullish_score - 3.0) / 2.0))


def _bucket(
    verdicts: list[tuple[CommentVerdict, Comment]],
    team_key: str,
    *,
    use_upvotes: bool = False,
) -> SentimentBucket:
    weights: list[float] = []
    units: list[float] = []
    texts: list[tuple[float, str]] = []
    volume = 0
    for v, c in verdicts:
        if v.relevant < _RELEVANT_CUT:
            continue
        p_team = v.team_probs.get(team_key, 0.0)
        if team_key != "match":
            if p_team <= 0.0 or v.team != team_key:
                continue
            if p_team >= _ATTR_CUT:
                volume += 1
        else:
            if v.team != "neutral":
                continue
            p_team = max(p_team, v.team_probs.get("neutral", 0.0))
            volume += 1
        vote_weight = sqrt(1.0 + max(c.upvotes, 0)) if use_upvotes else 1.0
        w = v.relevant * vote_weight * p_team
        u = bullish_unit(v.bullish)
        weights.append(w)
        units.append(u)
        texts.append((u, " ".join(c.text.split())))
    if not weights:
        return SentimentBucket()
    mean = sum(w * u for w, u in zip(weights, units, strict=True)) / sum(weights)
    eff_vol = sum(weights)
    pos = [t for u, t in sorted(texts, key=lambda x: -x[0]) if u > 0.2][:2]
    neg = [t for u, t in sorted(texts, key=lambda x: x[0]) if u < -0.2][:2]
    return SentimentBucket(
        mean=mean,
        volume=volume,
        effective_volume=eff_vol,
        upvote_weighted_mean=mean,
        sample_positive=pos,
        sample_negative=neg,
    )


def aggregate(
    verdicts: list[CommentVerdict],
    comments_by_index: dict[int, Comment],
    source: str = "jev",
    interval_verdict=None,
    *,
    use_upvotes: bool = False,
) -> SentimentSnapshot:
    pairs = [(v, comments_by_index[v.index]) for v in verdicts if v.index in comments_by_index]
    return SentimentSnapshot(
        team_a=_bucket(pairs, "team_a", use_upvotes=use_upvotes),
        team_b=_bucket(pairs, "team_b", use_upvotes=use_upvotes),
        match_level=_bucket(pairs, "match", use_upvotes=use_upvotes),
        total_comments=len(comments_by_index),
        source=source,  # type: ignore[arg-type]
        verdicts=verdicts,
        interval_verdict=interval_verdict,
    )
