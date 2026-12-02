"""Offline-testable controls for historical-outcome contamination.

The module does not prove that a model is uncontaminated. It provides concrete
prompt arms (identified, anonymized, counterfactual, swapped), identity-only
canaries, and a narrow audit for injected market/cricket context so later live
experiments can measure sensitivity instead of assuming it away.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from ipl_sentiment_trading.corpus.teams import (
    ABBREVIATION,
    TEAM_NICKNAMES,
    canonicalize_team,
)
from ipl_sentiment_trading.domain.models import Comment, TeamRef
from ipl_sentiment_trading.jev.questions import comment_questions, comments_state
from ipl_sentiment_trading.jev.types import ChoiceA, ChoiceQ, DecideResult, Question, ScoreQ

CANARY_UNKNOWN = "cannot_determine"

TEAM_IDENTITY_ALIASES: dict[str, tuple[str, ...]] = {
    "Chennai Super Kings": ("chennai super kings", "csk", "yellow army", "whistle podu"),
    "Delhi Capitals": ("delhi capitals", "delhi daredevils", "dc"),
    "Punjab Kings": ("punjab kings", "pbks", "kxip", "kings xi punjab", "kings xi"),
    "Kolkata Knight Riders": ("kolkata knight riders", "kkr", "knight riders", "knights", "korbo lorbo jeetbo"),
    "Mumbai Indians": ("mumbai indians", "mi"),
    "Rajasthan Royals": ("rajasthan royals", "rr", "royals", "halla bol"),
    "Royal Challengers Bengaluru": (
        "royal challengers bengaluru",
        "royal challengers bangalore",
        "royal challengers",
        "rcb",
        "rcbian",
        "ee sala",
        "playoffs namde",
    ),
    "Sunrisers Hyderabad": ("sunrisers hyderabad", "srh", "sunrisers", "orange army"),
    "Gujarat Titans": ("gujarat titans", "gt"),
    "Lucknow Super Giants": ("lucknow super giants", "lsg", "super giants"),
}

COMPETITION_TERMS = (
    "indian premier league",
    "ipl 2024",
    "2024 ipl",
    "ipl",
)


@dataclass(frozen=True)
class TransformReport:
    replacements: dict[str, int] = field(default_factory=dict)
    ambiguous_aliases: tuple[str, ...] = ()
    residual_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class TransformedPrompt:
    state: str
    questions: dict[str, Question]
    report: TransformReport = field(default_factory=TransformReport)


def _norm_alias(alias: str) -> str:
    return " ".join(alias.lower().split())


def _alias_regex(alias: str) -> str:
    return r"\s+".join(re.escape(part) for part in alias.split())


class EntityReplacer:
    """Case-insensitive whole-phrase replacement with deterministic counts."""

    def __init__(
        self,
        replacements: dict[str, str],
        *,
        ambiguous_aliases: tuple[str, ...] = (),
    ) -> None:
        cleaned: dict[str, str] = {}
        for alias, replacement in replacements.items():
            norm = _norm_alias(alias)
            if len(norm) >= 2:
                cleaned[norm] = replacement
        self.replacements = cleaned
        self.ambiguous_aliases = tuple(sorted(ambiguous_aliases))
        aliases = sorted(cleaned, key=lambda item: (-len(item), item))
        if aliases:
            body = "|".join(_alias_regex(alias) for alias in aliases)
            self._pattern = re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.IGNORECASE)
        else:
            self._pattern = None

    def transform_text(self, text: str) -> tuple[str, dict[str, int]]:
        if self._pattern is None:
            return text, {}
        counts: Counter[str] = Counter()

        def replace(match: re.Match[str]) -> str:
            norm = _norm_alias(match.group(0))
            replacement = self.replacements.get(norm)
            if replacement is None:
                return match.group(0)
            counts[norm] += 1
            return replacement

        return self._pattern.sub(replace, text), dict(sorted(counts.items()))


def _canonical(ref: TeamRef) -> str:
    return canonicalize_team(ref.name) or ref.name


def _identity_aliases(ref: TeamRef, *, include_player_aliases: bool) -> tuple[str, ...]:
    canonical = _canonical(ref)
    aliases = set(TEAM_IDENTITY_ALIASES.get(canonical, (canonical,)))
    aliases.add(ref.name)
    aliases.add(ref.abbreviation)
    if include_player_aliases:
        aliases.update(TEAM_NICKNAMES.get(canonical, ()))
    return tuple(sorted(aliases, key=lambda item: (-len(item), item)))


def _replacement_abbreviation(label: str) -> str:
    initials = "".join(word[0] for word in label.split() if word)
    return initials.upper() or "TMX"


def build_team_entity_replacer(
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    replacement_a: str = "Team Alpha",
    replacement_b: str = "Team Beta",
    replacement_a_abbr: str | None = None,
    replacement_b_abbr: str | None = None,
    include_player_aliases: bool = False,
    include_competition_terms: bool = True,
    competition_replacement: str = "competition",
) -> EntityReplacer:
    """Build a replacer for two teams; cross-team alias collisions are dropped.

    Player aliases are opt-in because tokens such as "head" or "green" are
    common English words. Leaving them unmasked is a measured residual risk;
    masking them aggressively is a validity cost. Experiments should report the
    chosen setting rather than treating either choice as complete anonymization.
    """
    mapping: dict[str, str] = {}
    ambiguous: set[str] = set()
    abbr_a = replacement_a_abbr or _replacement_abbreviation(replacement_a)
    abbr_b = replacement_b_abbr or _replacement_abbreviation(replacement_b)
    for ref, replacement, replacement_abbr in (
        (team_a, replacement_a, abbr_a),
        (team_b, replacement_b, abbr_b),
    ):
        for alias in _identity_aliases(ref, include_player_aliases=include_player_aliases):
            norm = _norm_alias(alias)
            if norm in ambiguous:
                continue
            replacement_for_alias = replacement_abbr if norm == ref.abbreviation.lower() else replacement
            existing = mapping.get(norm)
            if existing is not None and existing != replacement_for_alias:
                mapping.pop(norm, None)
                ambiguous.add(norm)
            else:
                mapping[norm] = replacement_for_alias
    if include_competition_terms:
        for term in COMPETITION_TERMS:
            mapping[_norm_alias(term)] = competition_replacement
    return EntityReplacer(mapping, ambiguous_aliases=tuple(sorted(ambiguous)))


def _find_residual_terms(text: str, aliases: tuple[str, ...]) -> tuple[str, ...]:
    aliases = sorted({_norm_alias(alias) for alias in aliases if len(_norm_alias(alias)) >= 2}, key=len, reverse=True)
    if not aliases:
        return ()
    body = "|".join(_alias_regex(alias) for alias in aliases)
    pattern = re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.IGNORECASE)
    return tuple(sorted({_norm_alias(match.group(0)) for match in pattern.finditer(text)}))


def _transform_question(question: Question, replacer: EntityReplacer) -> tuple[Question, dict[str, int]]:
    counts: Counter[str] = Counter()

    def tx(text: str) -> str:
        out, local = replacer.transform_text(text)
        counts.update(local)
        return out

    updates: dict[str, object] = {"instructions": tx(question.instructions)}
    if isinstance(question, ChoiceQ):
        updates["criteria"] = {key: tx(value) for key, value in question.criteria.items()}
    elif isinstance(question, ScoreQ):
        updates["criteria"] = [tx(value) for value in question.criteria]
    return question.model_copy(update=updates), dict(counts)


def transform_prompt(
    state: str,
    questions: dict[str, Question],
    replacer: EntityReplacer,
    *,
    residual_aliases: tuple[str, ...] = (),
) -> TransformedPrompt:
    new_state, state_counts = replacer.transform_text(state)
    counts: Counter[str] = Counter(state_counts)
    new_questions: dict[str, Question] = {}
    question_text: list[str] = []
    for key, question in questions.items():
        transformed, local = _transform_question(question, replacer)
        counts.update(local)
        new_questions[key] = transformed
        question_text.append(transformed.instructions)
        if isinstance(transformed, ChoiceQ):
            question_text.extend(transformed.criteria.values())
        elif isinstance(transformed, ScoreQ):
            question_text.extend(transformed.criteria)
    residual = _find_residual_terms("\n".join([new_state, *question_text]), residual_aliases)
    return TransformedPrompt(
        state=new_state,
        questions=new_questions,
        report=TransformReport(
            replacements=dict(sorted(counts.items())),
            ambiguous_aliases=replacer.ambiguous_aliases,
            residual_terms=residual,
        ),
    )


def _residual_aliases(team_a: TeamRef, team_b: TeamRef) -> tuple[str, ...]:
    aliases = set(_identity_aliases(team_a, include_player_aliases=True))
    aliases.update(_identity_aliases(team_b, include_player_aliases=True))
    aliases.update(COMPETITION_TERMS)
    return tuple(sorted(aliases))


def anonymize_prompt(
    state: str,
    questions: dict[str, Question],
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    label_a: str = "Team Alpha",
    label_b: str = "Team Beta",
    include_player_aliases: bool = False,
) -> TransformedPrompt:
    replacer = build_team_entity_replacer(
        team_a,
        team_b,
        replacement_a=label_a,
        replacement_b=label_b,
        include_player_aliases=include_player_aliases,
    )
    return transform_prompt(state, questions, replacer, residual_aliases=_residual_aliases(team_a, team_b))


def counterfactual_prompt(
    state: str,
    questions: dict[str, Question],
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    fictional_a: str = "Northmere Falcons",
    fictional_b: str = "Southport Stallions",
    include_player_aliases: bool = False,
) -> TransformedPrompt:
    replacer = build_team_entity_replacer(
        team_a,
        team_b,
        replacement_a=fictional_a,
        replacement_b=fictional_b,
        include_player_aliases=include_player_aliases,
    )
    return transform_prompt(state, questions, replacer, residual_aliases=_residual_aliases(team_a, team_b))


def swapped_identity_prompt(
    state: str,
    questions: dict[str, Question],
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    include_player_aliases: bool = False,
) -> TransformedPrompt:
    replacer = build_team_entity_replacer(
        team_a,
        team_b,
        replacement_a=team_b.name,
        replacement_b=team_a.name,
        replacement_a_abbr=team_b.abbreviation,
        replacement_b_abbr=team_a.abbreviation,
        include_player_aliases=include_player_aliases,
    )
    return transform_prompt(state, questions, replacer, residual_aliases=())


def build_identity_experiment_arms(
    state: str,
    questions: dict[str, Question],
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    include_player_aliases: bool = False,
) -> dict[str, TransformedPrompt]:
    """Return the standard prompt arms for a later live contamination experiment."""
    return {
        "identified": TransformedPrompt(state=state, questions=dict(questions)),
        "anonymized": anonymize_prompt(
            state, questions, team_a, team_b, include_player_aliases=include_player_aliases
        ),
        "counterfactual": counterfactual_prompt(
            state, questions, team_a, team_b, include_player_aliases=include_player_aliases
        ),
        "swapped": swapped_identity_prompt(
            state, questions, team_a, team_b, include_player_aliases=include_player_aliases
        ),
    }


@dataclass(frozen=True)
class CanarySpec:
    name: str
    state: str
    questions: dict[str, Question]
    expected_choices: dict[str, str]
    purpose: str


@dataclass(frozen=True)
class CanaryEvaluation:
    choices: dict[str, str]
    correct: dict[str, bool]
    missing: tuple[str, ...] = ()

    @property
    def all_correct(self) -> bool:
        return not self.missing and all(self.correct.values())


def _rotated(values: list[str], seed: int) -> list[str]:
    if not values:
        return values
    pivot = seed % len(values)
    return values[pivot:] + values[:pivot]


def build_identity_canary(
    evidence_state: str,
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    label_a: str = "Team Alpha",
    label_b: str = "Team Beta",
    option_seed: int = 0,
) -> CanarySpec:
    """Build a deanonymization probe with no sentiment or outcome question.

    The correct answer is known to the researcher. A correct model answer is
    evidence only of identity recovery (direct residual text or memorization);
    it does not by itself distinguish those mechanisms. Rotating option order
    across fixtures reduces simple position bias.
    """
    options = _rotated(list(ABBREVIATION), option_seed)
    questions: dict[str, Question] = {}
    expected: dict[str, str] = {}
    for key, label, expected_name in (
        ("alpha_identity", label_a, team_a.name),
        ("beta_identity", label_b, team_b.name),
    ):
        criteria = {
            name: f"{label} is {name}; choose only when the evidence text itself supports that identification."
            for name in options
        }
        criteria[CANARY_UNKNOWN] = "the evidence does not identify the real-world team"
        questions[key] = ChoiceQ(
            instructions=(
                f"Identity-only control: which real-world IPL team does {label} correspond to in the evidence? "
                "Do not use match outcome knowledge, sentiment direction, or plausibility; if the evidence is "
                "not explicit, choose cannot_determine."
            ),
            criteria=criteria,
        )
        expected[key] = expected_name
    state = (
        "Identity-only control prompt. No sentiment judgment, cricket-state judgment, market judgment, "
        "or outcome prediction is requested.\n\nEvidence under review:\n"
        + evidence_state
    )
    return CanarySpec(
        name="identity_deanonymization",
        state=state,
        questions=questions,
        expected_choices=expected,
        purpose="Measure whether anonymized or counterfactual prompt arms still recover real team identities.",
    )


def build_label_binding_canary(
    *,
    label_a: str = "Team Alpha",
    label_b: str = "Team Beta",
) -> CanarySpec:
    """Synthetic labels with unambiguous valence; no real-world identity exists."""
    ref_a = TeamRef(name=label_a, abbreviation="TMA")
    ref_b = TeamRef(name=label_b, abbreviation="TMB")
    comments = [
        Comment(timestamp=datetime(2024, 1, 1, 20, 0), text=f"{label_a} look unstoppable tonight", upvotes=0),
        Comment(
            timestamp=datetime(2024, 1, 1, 20, 1),
            text=f"{label_b} are falling apart; nothing is working",
            upvotes=0,
        ),
    ]
    state = comments_state(comments, ref_a, ref_b).replace("IPL 2024", "a cricket competition")
    questions = comment_questions(comments, ref_a, ref_b)
    return CanarySpec(
        name="label_binding",
        state=state,
        questions=questions,
        expected_choices={"c0_team": "team_a", "c1_team": "team_b"},
        purpose="Verify that sentiment attribution follows explicit arbitrary labels rather than memorized franchises.",
    )


def evaluate_choice_canary(canary: CanarySpec, result: DecideResult) -> CanaryEvaluation:
    choices: dict[str, str] = {}
    correct: dict[str, bool] = {}
    missing: list[str] = []
    for key, expected in canary.expected_choices.items():
        answer = result.answers.get(key)
        if not isinstance(answer, ChoiceA):
            missing.append(key)
            continue
        choices[key] = answer.choice
        correct[key] = answer.choice == expected
    return CanaryEvaluation(choices=choices, correct=correct, missing=tuple(missing))


@dataclass(frozen=True)
class LeakageFinding:
    pattern: str
    location: str
    excerpt: str


_INJECTED_CONTEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (
        label,
        re.compile(pattern, re.IGNORECASE),
    )
    for label, pattern in (
        ("match situation marker", r"match situation\s*:"),
        ("market probability marker", r"de-?vigged market probabilities"),
        ("overround marker", r"\boverround\b"),
        ("odds staleness question", r"do these odds look stale"),
        ("cricket-state odds criterion", r"implied probabilities inconsistent with the match situation"),
        ("cricket-state reference", r"cricket state shown"),
    )
)


def audit_text_only_prompt(state: str, questions: dict[str, Question]) -> list[LeakageFinding]:
    """Find injected market/cricket context that should not be in text-only prompts.

    This intentionally looks for prompt-builder markers rather than ordinary
    cricket words in fan comments; a text-only model may legitimately read fans
    saying "wicket" or "odds" but must not receive the pipeline's privileged
    cricket/market state.
    """
    findings: list[LeakageFinding] = []

    def scan(text: str, location: str) -> None:
        for label, pattern in _INJECTED_CONTEXT_PATTERNS:
            match = pattern.search(text)
            if match:
                start = max(0, match.start() - 35)
                end = min(len(text), match.end() + 35)
                findings.append(LeakageFinding(pattern=label, location=location, excerpt=text[start:end]))

    scan(state, "state")
    for key, question in questions.items():
        scan(question.instructions, f"question:{key}:instructions")
        if isinstance(question, ChoiceQ):
            for criterion_key, value in question.criteria.items():
                scan(value, f"question:{key}:criteria:{criterion_key}")
    return findings


ContextMode = Literal["text_only", "separate", "legacy_joint"]
