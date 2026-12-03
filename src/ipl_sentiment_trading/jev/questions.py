"""Domain question builders — the Jev surface for this app.

Every fuzzy judgment in the pipeline is declared here as choice/score/noul
questions. Callers build the `state` text; these functions build the questions.
"""

from __future__ import annotations

from collections.abc import Iterable

from ipl_sentiment_trading.domain.models import Comment, TeamRef
from ipl_sentiment_trading.jev.types import ChoiceQ, NoulQ, Question, ScoreQ

MATCH_SITUATION_MARKER = "Match situation:"
DEVIGGED_MARKET_MARKER = "De-vigged market probabilities:"
OVERROUND_LABEL = "overround"
CONTEXT_QUESTION_KEYS = ("regime", "odds_stale", "narrate")

_BULL_LEVELS = [
    "firmly expects the favored side to lose; sarcasm or doom about them",
    "leaning pessimistic about the favored side",
    "mixed, hedged, or genuinely neutral read",
    "leaning optimistic about the favored side",
    "firmly expects the favored side to win; celebrating dominance",
]

_REGIMES = {
    "one_sided": "one team clearly dominant; outcome feels nearly decided",
    "tense": "close contest; either side can still win",
    "swing": "momentum actively flipping between sides within this window",
    "dead": "low-stakes passage; drift, dead rubbers, or pre-game idle chat",
}

_SIGNAL_LEVELS = [
    "useless: spam, noise, or almost no on-topic comments",
    "thin: a few on-topic comments, low conviction",
    "some signal but muddy or one-sided spam",
    "decent volume of on-topic opinion, mostly coherent",
    "rich: many on-topic comments with clear conviction about the match",
]


def comments_state(
    comments: list[Comment],
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    include_upvotes: bool = False,
) -> str:
    """Numbered candidate comments for one interval — the `state` for
    `comment_questions`. Indices must match the candidates' positions."""
    lines = [
        (
            f"Reddit match-thread comments, {team_a.name} ({team_a.abbreviation}) "
            f"vs {team_b.name} ({team_b.abbreviation}), IPL 2024."
        ),
        "Comments are numbered [i] chronologically within a short window:",
    ]
    for i, c in enumerate(comments):
        text = " ".join(c.text.split())
        vote = f" (+{c.upvotes})" if include_upvotes else ""
        lines.append(f"[{i}]{vote} {text}")
    return "\n".join(lines)


def comment_questions(
    comments: list[Comment], team_a: TeamRef, team_b: TeamRef
) -> dict[str, Question]:
    questions: dict[str, Question] = {}
    for i in range(len(comments)):
        questions[f"c{i}_relevant"] = NoulQ(
            instructions=(
                f"Is comment [{i}] about cricket or this match — teams, players, "
                "the game, the crowd, fantasy picks — rather than spam, links, "
                "or unrelated chat?"
            )
        )
        questions[f"c{i}_team"] = ChoiceQ(
            instructions=(
                f"Which side does comment [{i}] support or favor? Favoring a side "
                "means cheering it, praising its players, mocking or dooming the "
                "opponent, or celebrating its wickets/boundaries."
            ),
            criteria={
                "team_a": f"supports {team_a.name} ({team_a.abbreviation})",
                "team_b": f"supports {team_b.name} ({team_b.abbreviation})",
                "neutral": "general commentary, questions, memes, or evenly split",
            },
        )
        questions[f"c{i}_bullish"] = ScoreQ(
            instructions=(
                f"If comment [{i}] favors a side, how bullish is it on that side's "
                "chances right now? Score the middle level for neutral or "
                "off-topic comments."
            ),
            criteria=list(_BULL_LEVELS),
        )
    return questions


def text_only_interval_questions() -> dict[str, Question]:
    """Interval-level judgments answerable from the comment text alone."""
    return {
        "signal_quality": ScoreQ(
            instructions=(
                "How informative is this window's comment sample for judging "
                "which side the crowd believes will win? Use only the comments "
                "themselves, not outside cricket state, odds, or prior results."
            ),
            criteria=list(_SIGNAL_LEVELS),
        ),
    }


def market_context_questions(
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    available: Iterable[str] | None = None,
) -> dict[str, Question]:
    """Interval-level judgments that require point-in-time cricket/market evidence.

    These must stay out of a supposedly text-only sentiment extraction call.
    When ``available`` is supplied, only those answerable questions are returned;
    callers must mark the remainder unavailable rather than inviting the model to
    fill gaps from memory.
    """
    questions: dict[str, Question] = {
        "regime": ChoiceQ(
            instructions=(
                f"Using only the supplied point-in-time cricket state and window deltas, "
                f"classify the match regime in this window of "
                f"{team_a.abbreviation} vs {team_b.abbreviation}. Do not use memory of "
                "real matches, outcomes, or outside knowledge."
            ),
            criteria=dict(_REGIMES),
        ),
        "odds_stale": NoulQ(
            instructions=(
                "Using only the supplied timestamped odds history, cumulative cricket state, "
                "and window deltas, do these odds look stale or erroneous — for example "
                "unchanged prices through a collapse or implied probabilities inconsistent "
                "with the match situation? Do not use memory of real matches or outcomes."
            )
        ),
        "narrate": NoulQ(
            instructions=(
                "Using only the supplied point-in-time cricket state and window deltas, "
                "did anything narratively interesting happen in this window — a collapse, "
                "a comeback, a milestone, a controversial moment — worth a sentence of prose? "
                "Do not use memory of real matches or outcomes."
            )
        ),
    }
    if available is None:
        return questions
    wanted = set(available)
    return {key: question for key, question in questions.items() if key in wanted}


def interval_questions(team_a: TeamRef, team_b: TeamRef) -> dict[str, Question]:
    """Original legacy joint question set retained for explicit replication runs."""
    return {
        "regime": ChoiceQ(
            instructions=(
                f"Classify the match regime in this window of "
                f"{team_a.abbreviation} vs {team_b.abbreviation}."
            ),
            criteria=dict(_REGIMES),
        ),
        "signal_quality": ScoreQ(
            instructions=(
                "How informative is this window's comment sample for judging "
                "which side the crowd believes will win?"
            ),
            criteria=list(_SIGNAL_LEVELS),
        ),
        "odds_stale": NoulQ(
            instructions=(
                "Do these odds look stale or erroneous for the cricket state "
                "shown — e.g. unchanged prices through a collapse, implied "
                "probabilities inconsistent with the match situation?"
            )
        ),
        "narrate": NoulQ(
            instructions=(
                "Did anything narratively interesting happen in this window — "
                "a collapse, a comeback, a milestone, a controversial moment — "
                "worth a sentence of prose?"
            )
        ),
    }


def trade_gate_question() -> dict[str, Question]:
    return {
        "gate": NoulQ(
            instructions=(
                "The system wants to place a paper bet on the stated edge. Is "
                "the edge genuine signal — coherent crowd conviction diverging "
                "from the market — rather than noise, a spam burst, or a "
                "data artifact? Answer yes only for a real, defensible edge."
            )
        )
    }


def route_question() -> dict[str, Question]:
    return {
        "drama": ScoreQ(
            instructions=(
                "How dramatic or newsworthy is this match window — the kind of "
                "passage a highlights writer would linger on?"
            ),
            criteria=[
                "routine passage, nothing notable",
                "minor interest only",
                "solid cricket, some talking points",
                "big moment: collapse, milestone, or momentum swing",
                "peak drama: the passage people will remember",
            ],
        )
    }


def compaction_questions(n_facts: int) -> dict[str, Question]:
    """Per stale memory fact i: keep full, trim to a clause, or drop."""
    return {
        f"f{i}": ChoiceQ(
            instructions=(
                f"Is memory item [{i}] still needed for narrating the rest of "
                "the match? keep = load-bearing context; trim = keep one "
                "clause; drop = stale or redundant."
            ),
            criteria={
                "keep": "still load-bearing context",
                "trim": "worth one compressed clause",
                "drop": "stale or redundant",
            },
        )
        for i in range(n_facts)
    }
