"""Jev sentiment engine with explicit separation of text and market context.

`text_only` mode judges comments without privileged cricket state or market
prices. `separate` mode keeps that extraction call text-only and makes a second,
explicitly market-aware call for interval context. `legacy_joint` reproduces
the original one-call behavior for contamination comparisons only.
"""

from __future__ import annotations

from typing import Literal

from ipl_sentiment_trading.domain.models import (
    Comment,
    CommentVerdict,
    CricketState,
    Interval,
    IntervalVerdict,
    MarketQuote,
    SentimentSnapshot,
    TeamRef,
)
from ipl_sentiment_trading.jev.questions import (
    comment_questions,
    comments_state,
    interval_questions,
    market_context_questions,
    text_only_interval_questions,
)
from ipl_sentiment_trading.jev.types import ChoiceA, DecideFn, NoulA, ScoreA
from ipl_sentiment_trading.sentiment.aggregate import aggregate
from ipl_sentiment_trading.sentiment.candidates import select_candidates

JevContextMode = Literal["text_only", "separate", "legacy_joint"]


def _argmax_key(probs: dict[str, float]) -> str:
    return max(probs, key=probs.get) if probs else "neutral"  # type: ignore[arg-type]


def _interval_state(
    candidates: list[Comment],
    team_a: TeamRef,
    team_b: TeamRef,
    cricket: CricketState | None,
    market: MarketQuote | None,
    *,
    include_upvotes: bool = False,
) -> str:
    """Legacy joint state: fan text plus privileged cricket/market context."""
    state = comments_state(candidates, team_a, team_b, include_upvotes=include_upvotes)
    ctx = _context_lines(team_a, team_b, cricket, market)
    if ctx:
        state += "\n\n" + "\n".join(ctx)
    return state


def _context_lines(
    team_a: TeamRef,
    team_b: TeamRef,
    cricket: CricketState | None,
    market: MarketQuote | None,
) -> list[str]:
    ctx: list[str] = []
    if cricket is not None and cricket.innings > 0:
        ctx.append(
            f"Match situation: innings {cricket.innings}, "
            f"{cricket.batting_team or '?'} batting, "
            f"{cricket.innings_runs}/{cricket.innings_wickets} "
            f"off {cricket.innings_legal_balls} legal balls."
        )
    if market is not None:
        ctx.append(
            "De-vigged market probabilities: "
            + ", ".join(f"{t} {p:.1%}" for t, p in market.p_fair.items())
            + f" (overround {market.overround:.1%})."
        )
    if not ctx:
        ctx.append(
            f"No usable cricket or market context is available for {team_a.abbreviation} vs {team_b.abbreviation}."
        )
    return ctx


def market_context_state(
    team_a: TeamRef,
    team_b: TeamRef,
    cricket: CricketState | None,
    market: MarketQuote | None,
) -> str:
    """State for context-only judgments; deliberately contains no fan comments."""
    lines = [
        (
            f"Cricket/market context for {team_a.name} ({team_a.abbreviation}) vs "
            f"{team_b.name} ({team_b.abbreviation})."
        ),
        "No fan comments are included. Answer only the interval-level context questions.",
    ]
    lines.extend(_context_lines(team_a, team_b, cricket, market))
    return "\n".join(lines)


def _comment_verdicts(
    answers: dict,
    selected: list[tuple[int, Comment]],
) -> list[CommentVerdict]:
    verdicts: list[CommentVerdict] = []
    for pos, (orig_i, _c) in enumerate(selected):
        rel_a = answers.get(f"c{pos}_relevant")
        team_a_ = answers.get(f"c{pos}_team")
        bull_a = answers.get(f"c{pos}_bullish")
        relevant = rel_a.noul if isinstance(rel_a, NoulA) else 0.0
        team_probs = team_a_.probabilities if isinstance(team_a_, ChoiceA) else {}
        bullish = bull_a.score if isinstance(bull_a, ScoreA) else 3.0
        verdicts.append(
            CommentVerdict(
                index=orig_i,
                relevant=relevant,
                team=_argmax_key(team_probs),
                team_probs=team_probs,
                bullish=bullish,
                confidence=getattr(team_a_, "confidence", 0.0) or 0.0,
            )
        )
    return verdicts


def _score_answer(answers: dict, key: str) -> float:
    answer = answers.get(key)
    return answer.score if isinstance(answer, ScoreA) else 0.0


def _noul_answer(answers: dict, key: str) -> float:
    answer = answers.get(key)
    return answer.noul if isinstance(answer, NoulA) else 0.0


class JevSentimentEngine:
    def __init__(
        self,
        decide: DecideFn,
        team_a: TeamRef,
        team_b: TeamRef,
        max_candidates: int = 30,
        use_upvotes: bool = False,
        context_mode: JevContextMode = "separate",
    ) -> None:
        if context_mode not in {"text_only", "separate", "legacy_joint"}:
            raise ValueError(f"Unsupported Jev context mode: {context_mode}")
        self.decide = decide
        self.team_a = team_a
        self.team_b = team_b
        self.max_candidates = max_candidates
        self.use_upvotes = use_upvotes
        self.context_mode: JevContextMode = context_mode

    def analyze(
        self,
        interval: Interval,
        cricket: CricketState | None = None,
        market: MarketQuote | None = None,
    ) -> SentimentSnapshot:
        selected = select_candidates(
            interval.comments, self.max_candidates, use_upvotes=self.use_upvotes
        )
        if not selected:
            return SentimentSnapshot(
                total_comments=len(interval.comments), source="jev"
            )
        cand_comments = [c for _, c in selected]
        by_index = dict(selected)

        if self.context_mode == "legacy_joint":
            state = _interval_state(
                cand_comments,
                self.team_a,
                self.team_b,
                cricket,
                market,
                include_upvotes=self.use_upvotes,
            )
            questions = {
                **comment_questions(cand_comments, self.team_a, self.team_b),
                **interval_questions(self.team_a, self.team_b),
            }
            answers = self.decide(state, questions).answers
            verdicts = _comment_verdicts(answers, selected)
            regime_a = answers.get("regime")
            interval_verdict = IntervalVerdict(
                regime=regime_a.choice if isinstance(regime_a, ChoiceA) else "tense",
                regime_probs=regime_a.probabilities if isinstance(regime_a, ChoiceA) else {},
                signal_quality=_score_answer(answers, "signal_quality"),
                odds_stale=_noul_answer(answers, "odds_stale"),
                narrate=_noul_answer(answers, "narrate"),
            )
            return aggregate(
                verdicts,
                by_index,
                source="jev",
                interval_verdict=interval_verdict,
                use_upvotes=self.use_upvotes,
            )

        text_state = comments_state(
            cand_comments,
            self.team_a,
            self.team_b,
            include_upvotes=self.use_upvotes,
        )
        text_questions = comment_questions(cand_comments, self.team_a, self.team_b)
        if self.context_mode == "separate":
            text_questions.update(text_only_interval_questions())
        text_answers = self.decide(text_state, text_questions).answers
        verdicts = _comment_verdicts(text_answers, selected)

        interval_verdict = None
        if self.context_mode == "separate":
            context_state = market_context_state(self.team_a, self.team_b, cricket, market)
            context_answers = self.decide(
                context_state,
                market_context_questions(self.team_a, self.team_b),
            ).answers
            regime_a = context_answers.get("regime")
            interval_verdict = IntervalVerdict(
                regime=regime_a.choice if isinstance(regime_a, ChoiceA) else "tense",
                regime_probs=regime_a.probabilities if isinstance(regime_a, ChoiceA) else {},
                signal_quality=_score_answer(text_answers, "signal_quality"),
                odds_stale=_noul_answer(context_answers, "odds_stale"),
                narrate=_noul_answer(context_answers, "narrate"),
            )

        return aggregate(
            verdicts,
            by_index,
            source="jev",
            interval_verdict=interval_verdict,
            use_upvotes=self.use_upvotes,
        )
