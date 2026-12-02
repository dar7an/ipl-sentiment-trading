"""Adapters from the frozen corpus to leak-safe evaluation inputs."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
from ipl_sentiment_trading.corpus.loader import CorpusPaths, available_match_ids, load_match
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

    ordered = canonical_ball_order(match.balls)
    for ball in reversed(ordered):
        if ball.updated_at is not None:
            return ball.updated_at
    return None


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


def _evaluation_worker(task) -> EvaluationMatch:
    match_id, data_root, sentiment, censor_post_completion = task
    try:
        return evaluation_match_from_corpus(
            match_id,
            data_root=data_root,
            sentiment=sentiment,
            censor_post_completion=censor_post_completion,
        )
    except Exception as exc:
        raise RuntimeError(f"failed to build evaluation input for match {match_id}") from exc


def evaluation_matches_from_corpus(
    *,
    data_root=None,
    sentiment: str = "vader",
    censor_post_completion: bool = True,
    jobs: int = 1,
) -> list[EvaluationMatch]:
    """Build evaluation inputs for every available frozen match.

    Any load or replay exception is raised with the match id attached; failed
    matches are never silently dropped from the evaluation denominator.
    """

    ids = available_match_ids(data_root)
    tasks = [
        (match_id, data_root, sentiment, censor_post_completion)
        for match_id in ids
    ]
    if jobs <= 1:
        return [_evaluation_worker(task) for task in tasks]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(_evaluation_worker, tasks))
