"""Adapters from the frozen corpus to leak-safe evaluation inputs."""

from __future__ import annotations

from datetime import datetime

from ipl_sentiment_trading.corpus.loader import CorpusPaths, load_match
from ipl_sentiment_trading.domain.models import CorpusMatch
from ipl_sentiment_trading.eval.leak_safe import (
    EvaluationMatch,
    censor_intervals_at_or_after,
    evaluation_match_from_analysis,
)
from ipl_sentiment_trading.pipeline.analyze import analyze_match


def terminal_ball_update_time(match: CorpusMatch) -> datetime | None:
    """Best available proxy for when the terminal delivery became visible.

    The frozen feed does not store an official match-completion timestamp, and
    ``updated_at`` can reflect late corrections. This proxy is therefore a
    disclosure-bearing censoring rule, not proof of exact match completion time.
    """

    times = [ball.updated_at for ball in match.balls if ball.updated_at is not None]
    return max(times) if times else None


def evaluation_match_from_corpus(
    match: int | CorpusMatch,
    *,
    data_root=None,
    sentiment: str = "vader",
    censor_post_completion: bool = True,
) -> EvaluationMatch:
    """Replay one frozen match and convert it to an evaluation record.

    When ``censor_post_completion`` is true, intervals ending at or after the
    best available terminal-ball timestamp are removed before scoring. This
    prevents trivial post-result rows from being counted as predictions, while
    preserving the exclusion count in ``source_notes``.
    """

    corpus_match = (
        match
        if isinstance(match, CorpusMatch)
        else load_match(match, root=CorpusPaths(data_root) if data_root else None)
    )
    result = analyze_match(corpus_match, sentiment=sentiment)
    evaluation = evaluation_match_from_analysis(result)
    terminal = terminal_ball_update_time(corpus_match)
    if censor_post_completion and terminal is not None:
        evaluation = censor_intervals_at_or_after(
            evaluation,
            terminal,
            reason=(
                "post-completion censoring using terminal ball updated_at proxy; "
                "exact completion time is unverified"
            ),
        )
    return evaluation
