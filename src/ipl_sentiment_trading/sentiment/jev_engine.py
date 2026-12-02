"""Jev sentiment engine with explicit separation of text and market context.

`text_only` mode judges comments without privileged cricket state or market
prices. `separate` mode keeps that extraction call text-only and makes a second,
explicitly market-aware call for interval context. `legacy_joint` reproduces
the original one-call behavior for contamination comparisons only.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ipl_sentiment_trading.domain.models import (
    Comment,
    CommentVerdict,
    CricketState,
    Interval,
    IntervalVerdict,
    MarketQuote,
    SentimentSnapshot,
    TeamRef,
    WindowStats,
)
from ipl_sentiment_trading.jev.questions import (
    CONTEXT_QUESTION_KEYS,
    DEVIGGED_MARKET_MARKER,
    MATCH_SITUATION_MARKER,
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
            f"{MATCH_SITUATION_MARKER} innings {cricket.innings}, "
            f"{cricket.batting_team or '?'} batting, "
            f"{cricket.innings_runs}/{cricket.innings_wickets} "
            f"off {cricket.innings_legal_balls} legal balls."
        )
    if market is not None:
        ctx.append(
            f"{DEVIGGED_MARKET_MARKER} "
            + ", ".join(f"{t} {p:.1%}" for t, p in market.p_fair.items())
            + f" (overround {market.overround:.1%})."
        )
    if not ctx:
        ctx.append(
            f"No usable cricket or market context is available for {team_a.abbreviation} vs {team_b.abbreviation}."
        )
    return ctx


class ContextualIntervalVerdict(IntervalVerdict):
    """Interval verdict plus explicit machine-readable evidence availability."""

    unavailable_questions: list[str] = Field(default_factory=list)


def _effective_market_history(
    market: MarketQuote | None,
    market_history: list[MarketQuote] | tuple[MarketQuote, ...] | None,
) -> list[MarketQuote]:
    history = list(market_history or [])
    if market is not None and not any(
        quote.as_of == market.as_of and quote.decimal == market.decimal for quote in history
    ):
        history.append(market)
    return sorted(history, key=lambda quote: quote.as_of)


def context_question_availability(
    cricket: CricketState | None,
    market: MarketQuote | None,
    window: WindowStats | None,
    market_history: list[MarketQuote] | tuple[MarketQuote, ...] | None = None,
) -> tuple[str, ...]:
    """Return context questions answerable from supplied point-in-time evidence.

    ``regime`` and ``narrate`` require explicit within-window cricket deltas.
    ``odds_stale`` additionally requires at least two observed quote prints so
    the model is not asked to infer staleness it cannot see.
    """
    available: set[str] = set()
    has_window_evidence = (
        cricket is not None
        and window is not None
        and (
            window.legal_balls + window.wides + window.no_balls > 0
            or cricket.is_pregame
            or cricket.is_innings_break
        )
    )
    if has_window_evidence:
        available.update(("regime", "narrate"))
    history = _effective_market_history(market, market_history)
    if has_window_evidence and market is not None and len(history) >= 2:
        available.add("odds_stale")
    return tuple(key for key in CONTEXT_QUESTION_KEYS if key in available)


def _chase_context_lines(cricket: CricketState, team_a: TeamRef, team_b: TeamRef) -> list[str]:
    if cricket.innings != 2 or cricket.batting_team not in {team_a.name, team_b.name}:
        return []
    first_innings_team = team_b if cricket.batting_team == team_a.name else team_a
    first_runs = cricket.team_b_runs if first_innings_team is team_b else cricket.team_a_runs
    target = first_runs + 1
    required = max(0, target - cricket.innings_runs)
    requirement = (
        "no further runs are required; the target has been reached in the supplied state"
        if required == 0
        else f"{required} more runs are required"
    )
    return [
        (
            f"First-innings target context: {first_innings_team.name} scored {first_runs}; "
            f"target is {target}; {requirement}. "
            "This is derived only from the supplied cumulative state."
        )
    ]


def _window_delta_lines(window: WindowStats) -> list[str]:
    return [
        (
            "Window delta since interval start: "
            f"{window.runs} runs, {window.wickets} wickets, {window.legal_balls} legal balls, "
            f"{window.fours} fours, {window.sixes} sixes, {window.dots} dot balls, "
            f"{window.wides} wides, {window.no_balls} no-balls, "
            f"boundary runs {window.boundary_runs}."
        )
    ]


def _odds_history_lines(
    team_a: TeamRef,
    team_b: TeamRef,
    market: MarketQuote | None,
    market_history: list[MarketQuote] | tuple[MarketQuote, ...] | None,
    interval_end,
) -> list[str]:
    history = _effective_market_history(market, market_history)
    if not history:
        return []
    lines = ["Point-in-time odds history (oldest to newest; observed prints only):"]
    previous: MarketQuote | None = None
    for quote in history:
        is_current = (
            market is not None and quote.as_of == market.as_of and quote.decimal == market.decimal
        )
        age = ""
        if interval_end is not None:
            age_seconds = (interval_end - quote.as_of).total_seconds()
            age = f", age at cutoff {age_seconds:.0f}s"
        carry = ", carried forward at this decision boundary" if is_current and market.is_carry_forward else ""
        delta = ""
        if previous is not None:
            parts = []
            for team in (team_a.name, team_b.name):
                if team in quote.p_fair and team in previous.p_fair:
                    parts.append(f"{team} {quote.p_fair[team] - previous.p_fair[team]:+.1%}")
            if parts:
                delta = ", delta vs previous print " + "/".join(parts)
        label = "current" if is_current else "prior"
        lines.append(
            f"- {label} print at {quote.as_of.isoformat(sep=' ')}{age}{carry}: "
            + ", ".join(f"{team} {prob:.1%}" for team, prob in quote.p_fair.items())
            + f" ({quote.overround:.1%} overround){delta}."
        )
        previous = quote
    return lines


def market_context_state(
    team_a: TeamRef,
    team_b: TeamRef,
    cricket: CricketState | None,
    market: MarketQuote | None,
    *,
    interval_end=None,
    window: WindowStats | None = None,
    market_history: list[MarketQuote] | tuple[MarketQuote, ...] | None = None,
    unavailable_questions: list[str] | tuple[str, ...] = (),
) -> str:
    """State for context-only judgments; deliberately contains no fan comments.

    The state includes only evidence supplied by the caller at the decision
    boundary. Missing judgments are named unavailable rather than being left for
    the model to reconstruct from memory.
    """
    lines = [
        (
            f"Cricket/market context for {team_a.name} ({team_a.abbreviation}) vs "
            f"{team_b.name} ({team_b.abbreviation})."
        ),
        "No fan comments are included. Answer only the interval-level context questions.",
    ]
    if interval_end is not None:
        lines.append(f"Point-in-time decision cutoff: {interval_end.isoformat(sep=' ')}.")
    lines.extend(_context_lines(team_a, team_b, cricket, market))
    if cricket is not None:
        if cricket.is_pregame:
            lines.append("Match phase: pregame; no play has started in the supplied state.")
        if cricket.is_innings_break:
            lines.append("Match phase: innings break in the supplied state.")
        lines.extend(_chase_context_lines(cricket, team_a, team_b))
    if window is not None:
        lines.extend(_window_delta_lines(window))
    lines.extend(_odds_history_lines(team_a, team_b, market, market_history, interval_end))
    if unavailable_questions:
        lines.append(
            "Unavailable context judgments: "
            + ", ".join(unavailable_questions)
            + ". The evidence required for those judgments is not supplied; do not infer it."
        )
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
        *,
        window: WindowStats | None = None,
        market_history: list[MarketQuote] | tuple[MarketQuote, ...] | None = None,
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
            available = context_question_availability(cricket, market, window, market_history)
            unavailable = [key for key in CONTEXT_QUESTION_KEYS if key not in available]
            context_questions = market_context_questions(
                self.team_a,
                self.team_b,
                available=available,
            )
            context_state = market_context_state(
                self.team_a,
                self.team_b,
                cricket,
                market,
                interval_end=interval.end_time,
                window=window,
                market_history=market_history,
                unavailable_questions=unavailable,
            )
            context_answers = (
                self.decide(context_state, context_questions).answers if context_questions else {}
            )
            regime_a = context_answers.get("regime")
            interval_verdict = ContextualIntervalVerdict(
                regime=regime_a.choice if isinstance(regime_a, ChoiceA) else "tense",
                regime_probs=regime_a.probabilities if isinstance(regime_a, ChoiceA) else {},
                signal_quality=_score_answer(text_answers, "signal_quality"),
                odds_stale=_noul_answer(context_answers, "odds_stale"),
                narrate=_noul_answer(context_answers, "narrate"),
                unavailable_questions=unavailable,
            )

        return aggregate(
            verdicts,
            by_index,
            source="jev",
            interval_verdict=interval_verdict,
            use_upvotes=self.use_upvotes,
        )
