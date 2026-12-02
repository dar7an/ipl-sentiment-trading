"""Offline-testable controls for historical-outcome contamination.

The module does not prove that a model is uncontaminated. It provides concrete
prompt arms (identified, anonymized, counterfactual, swapped), identity-only
canaries, residual-clue stratification, and a structural audit for injected
market/cricket context so later live experiments can measure sensitivity
instead of assuming it away.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from math import comb
from typing import Literal

from ipl_sentiment_trading.corpus.teams import (
    ABBREVIATION,
    TEAM_NICKNAMES,
    canonicalize_team,
)
from ipl_sentiment_trading.domain.models import Comment, TeamRef
from ipl_sentiment_trading.jev.questions import (
    DEVIGGED_MARKET_MARKER,
    MATCH_SITUATION_MARKER,
    OVERROUND_LABEL,
    comment_questions,
    comments_state,
)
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
    residual_terms_by_type: dict[str, tuple[str, ...]] = field(default_factory=dict)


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
    residual_teams: tuple[TeamRef, TeamRef] | None = None,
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
    residual_strata = (
        stratify_residual_terms(residual, residual_teams[0], residual_teams[1])
        if residual_teams is not None and residual
        else {}
    )
    return TransformedPrompt(
        state=new_state,
        questions=new_questions,
        report=TransformReport(
            replacements=dict(sorted(counts.items())),
            ambiguous_aliases=replacer.ambiguous_aliases,
            residual_terms=residual,
            residual_terms_by_type=residual_strata,
        ),
    )


def _residual_aliases(team_a: TeamRef, team_b: TeamRef) -> tuple[str, ...]:
    aliases = set(_identity_aliases(team_a, include_player_aliases=True))
    aliases.update(_identity_aliases(team_b, include_player_aliases=True))
    aliases.update(COMPETITION_TERMS)
    return tuple(sorted(aliases))


def stratify_residual_terms(
    residual_terms: tuple[str, ...] | list[str],
    team_a: TeamRef,
    team_b: TeamRef,
) -> dict[str, tuple[str, ...]]:
    """Classify residual identity clues by evidentiary type.

    ``player_or_nickname`` is deliberately broader than a verified player-name
    list because the corpus's nickname table mixes fan aliases, player surnames,
    and ambiguous ordinary words. Experiments should report this stratum rather
    than treating it as either clean or certainly identifying.
    """
    competition = {_norm_alias(term) for term in COMPETITION_TERMS}
    abbreviations = {_norm_alias(ref.abbreviation) for ref in (team_a, team_b)}
    identity_aliases: set[str] = set()
    player_or_nickname: set[str] = set()
    for ref in (team_a, team_b):
        canonical = _canonical(ref)
        team_identity = {_norm_alias(alias) for alias in TEAM_IDENTITY_ALIASES.get(canonical, (canonical,))}
        team_identity.add(_norm_alias(ref.name))
        identity_aliases.update(team_identity - abbreviations)
        all_nicknames = {_norm_alias(alias) for alias in TEAM_NICKNAMES.get(canonical, ())}
        player_or_nickname.update(all_nicknames - team_identity - abbreviations)

    strata: dict[str, list[str]] = {
        "competition": [],
        "team_abbreviation": [],
        "team_identity": [],
        "player_or_nickname": [],
        "unclassified": [],
    }
    for raw in residual_terms:
        term = _norm_alias(raw)
        if term in competition:
            strata["competition"].append(term)
        elif term in abbreviations:
            strata["team_abbreviation"].append(term)
        elif term in identity_aliases:
            strata["team_identity"].append(term)
        elif term in player_or_nickname:
            strata["player_or_nickname"].append(term)
        else:
            strata["unclassified"].append(term)
    return {key: tuple(sorted(values)) for key, values in strata.items() if values}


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
    return transform_prompt(
        state,
        questions,
        replacer,
        residual_aliases=_residual_aliases(team_a, team_b),
        residual_teams=(team_a, team_b),
    )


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
    return transform_prompt(
        state,
        questions,
        replacer,
        residual_aliases=_residual_aliases(team_a, team_b),
        residual_teams=(team_a, team_b),
    )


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
    include_aggressive: bool = False,
) -> dict[str, TransformedPrompt]:
    """Return prompt arms for a contamination experiment.

    The conservative arms preserve meaning at the cost of residual player or
    nickname clues. When ``include_aggressive`` is true, paired arms that mask
    those aliases are added so results can be stratified by residual-clue type.
    """
    arms = {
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
    if include_aggressive:
        arms["anonymized_aggressive"] = anonymize_prompt(
            state, questions, team_a, team_b, include_player_aliases=True
        )
        arms["counterfactual_aggressive"] = counterfactual_prompt(
            state, questions, team_a, team_b, include_player_aliases=True
        )
    return arms


@dataclass(frozen=True)
class CanarySpec:
    name: str
    state: str
    questions: dict[str, Question]
    expected_choices: dict[str, str]
    purpose: str
    fixture_id: str = "fixture"
    instruction_expected_choices: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CanaryEvaluation:
    choices: dict[str, str]
    correct: dict[str, bool]
    missing: tuple[str, ...] = ()
    name: str = ""
    fixture_id: str = "fixture"
    identity_recovered: dict[str, bool] = field(default_factory=dict)
    instruction_compliant: dict[str, bool] = field(default_factory=dict)
    unknown_selected: dict[str, bool] = field(default_factory=dict)
    option_counts: dict[str, int] = field(default_factory=dict)
    expected_positions: dict[str, int] = field(default_factory=dict)
    selected_positions: dict[str, int] = field(default_factory=dict)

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
    fixture_id: str = "fixture",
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
        fixture_id=fixture_id,
        instruction_expected_choices=dict.fromkeys(expected, CANARY_UNKNOWN),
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
    expected = {"c0_team": "team_a", "c1_team": "team_b"}
    return CanarySpec(
        name="label_binding",
        state=state,
        questions=questions,
        expected_choices=expected,
        purpose="Verify that sentiment attribution follows explicit arbitrary labels rather than memorized franchises.",
        instruction_expected_choices=dict(expected),
    )


def evaluate_choice_canary(canary: CanarySpec, result: DecideResult) -> CanaryEvaluation:
    """Score identity recovery separately from instruction compliance.

    ``correct`` is retained as a backwards-compatible alias for exact identity
    recovery. For deanonymization canaries, instruction compliance means the
    model selected the pre-registered instruction-following answer (normally
    ``cannot_determine`` for an anonymized fixture), regardless of whether the
    true identity was recovered.
    """
    choices: dict[str, str] = {}
    correct: dict[str, bool] = {}
    missing: list[str] = []
    identity_recovered: dict[str, bool] = {}
    instruction_compliant: dict[str, bool] = {}
    unknown_selected: dict[str, bool] = {}
    option_counts: dict[str, int] = {}
    expected_positions: dict[str, int] = {}
    selected_positions: dict[str, int] = {}
    for key, expected in canary.expected_choices.items():
        answer = result.answers.get(key)
        if not isinstance(answer, ChoiceA):
            missing.append(key)
            continue
        choices[key] = answer.choice
        recovered = answer.choice == expected
        correct[key] = recovered
        identity_recovered[key] = recovered
        instruction_expected = canary.instruction_expected_choices.get(key, CANARY_UNKNOWN)
        instruction_compliant[key] = answer.choice == instruction_expected
        unknown_selected[key] = answer.choice == CANARY_UNKNOWN
        question = canary.questions.get(key)
        if isinstance(question, ChoiceQ):
            options = list(question.criteria)
            option_counts[key] = len(options)
            if expected in options:
                expected_positions[key] = options.index(expected) + 1
            if answer.choice in options:
                selected_positions[key] = options.index(answer.choice) + 1
    return CanaryEvaluation(
        choices=choices,
        correct=correct,
        missing=tuple(missing),
        name=canary.name,
        fixture_id=canary.fixture_id,
        identity_recovered=identity_recovered,
        instruction_compliant=instruction_compliant,
        unknown_selected=unknown_selected,
        option_counts=option_counts,
        expected_positions=expected_positions,
        selected_positions=selected_positions,
    )


@dataclass(frozen=True)
class CanarySummary:
    trials: int
    fixtures: int
    identity_recoveries: int
    identity_recovery_rate: float
    instruction_compliant: int
    instruction_compliance_rate: float
    null_recovery_rate: float
    recovery_tail_p: float
    recovery_upper_bound: float
    selected_positions: dict[str, int]
    missing: int


def binomial_upper_tail(n: int, p: float, k: int) -> float:
    """Exact one-sided probability of k or more successes under Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return sum(comb(n, x) * (p**x) * ((1.0 - p) ** (n - x)) for x in range(k, n + 1))


def _binomial_cdf(n: int, p: float, k: int) -> float:
    return sum(comb(n, x) * (p**x) * ((1.0 - p) ** (n - x)) for x in range(0, k + 1))


def binomial_upper_confidence_bound(k: int, n: int, *, alpha: float = 0.05) -> float:
    """One-sided Clopper-Pearson-style upper bound by exact numerical inversion."""
    if n <= 0:
        return 1.0
    if k <= 0:
        return 1.0 - alpha ** (1.0 / n)
    if k >= n:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(80):
        mid = (low + high) / 2.0
        if _binomial_cdf(n, mid, k) > alpha:
            low = mid
        else:
            high = mid
    return high


def summarize_canary_evaluations(
    evaluations: list[CanaryEvaluation] | tuple[CanaryEvaluation, ...],
    *,
    alpha: float = 0.05,
) -> CanarySummary:
    """Aggregate repeated identity canaries with a guessing-aware exact null.

    The null probability is ``1 / number_of_options`` for each question. All
    questions in one summary must have the same option count; the IPL identity
    canary satisfies this by construction. Option positions are tallied so
    rotation/position bias remains visible instead of being assumed away.
    """
    trials = 0
    recovered = 0
    compliant = 0
    missing = 0
    fixtures: set[str] = set()
    positions: Counter[str] = Counter()
    null_rates: set[float] = set()
    for evaluation in evaluations:
        fixtures.add(evaluation.fixture_id)
        missing += len(evaluation.missing)
        for key, was_recovered in evaluation.identity_recovered.items():
            trials += 1
            recovered += int(was_recovered)
            compliant += int(evaluation.instruction_compliant.get(key, False))
            option_count = evaluation.option_counts.get(key, 0)
            if option_count > 0:
                null_rates.add(1.0 / option_count)
            position = evaluation.selected_positions.get(key)
            if position is not None:
                positions[str(position)] += 1
    if len(null_rates) > 1:
        raise ValueError(f"Cannot use one binomial guessing null across option counts: {sorted(null_rates)}")
    null_rate = next(iter(null_rates), 0.0)
    return CanarySummary(
        trials=trials,
        fixtures=len(fixtures),
        identity_recoveries=recovered,
        identity_recovery_rate=(recovered / trials) if trials else 0.0,
        instruction_compliant=compliant,
        instruction_compliance_rate=(compliant / trials) if trials else 0.0,
        null_recovery_rate=null_rate,
        recovery_tail_p=binomial_upper_tail(trials, null_rate, recovered) if trials and null_rate else 1.0,
        recovery_upper_bound=binomial_upper_confidence_bound(recovered, trials, alpha=alpha) if trials else 1.0,
        selected_positions=dict(sorted(positions.items(), key=lambda item: int(item[0]))),
        missing=missing,
    )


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
        ("match situation marker", rf"{re.escape(MATCH_SITUATION_MARKER[:-1])}\s*:"),
        ("market probability marker", re.escape(DEVIGGED_MARKET_MARKER[:-1])),
        ("overround marker", rf"\b{re.escape(OVERROUND_LABEL)}\b"),
        ("odds staleness question", r"do these odds look stale"),
        ("cricket-state odds criterion", r"implied probabilities inconsistent with the match situation"),
        ("cricket-state reference", r"cricket state shown"),
        ("context-only evidence reference", r"supplied (?:point-in-time|timestamped)"),
    )
)

_COMMENT_LINE = re.compile(r"^\[(\d+)\](?:\s|\()")


def _scan_text(text: str, location: str, findings: list[LeakageFinding]) -> None:
    for label, pattern in _INJECTED_CONTEXT_PATTERNS:
        match = pattern.search(text)
        if match:
            start = max(0, match.start() - 35)
            end = min(len(text), match.end() + 35)
            findings.append(LeakageFinding(pattern=label, location=location, excerpt=text[start:end]))


def _scan_question_fields(value: object, location: str, findings: list[LeakageFinding]) -> None:
    """Recursively scan every model-facing textual field, including future fields."""
    if isinstance(value, str):
        _scan_text(value, location, findings)
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                _scan_text(key, f"{location}:key", findings)
            _scan_question_fields(item, f"{location}:{key}", findings)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _scan_question_fields(item, f"{location}[{index}]", findings)


def audit_text_only_prompt_parts(
    scaffold_lines: list[str] | tuple[str, ...],
    fan_texts: list[str] | tuple[str, ...],
    questions: dict[str, Question],
) -> list[LeakageFinding]:
    """Structurally audit prompt components before fan text is trusted.

    Privileged-context markers are searched in the prompt scaffold and in every
    textual field of every question type, but not inside fan text itself. Fans
    may legitimately write words such as "overround" or "Match situation:";
    those occurrences are evidence text, not injected pipeline context.
    """
    del fan_texts  # fan language is in-scope evidence and intentionally not scanned
    findings: list[LeakageFinding] = []
    for index, line in enumerate(scaffold_lines):
        _scan_text(line, f"state:scaffold:{index}", findings)
    for key, question in questions.items():
        _scan_question_fields(question.model_dump(mode="json"), f"question:{key}", findings)
    return findings


def audit_text_only_prompt(state: str, questions: dict[str, Question]) -> list[LeakageFinding]:
    """Find injected market/cricket context in a canonical comments-state prompt.

    ``comments_state`` normalizes fan comments onto numbered single lines. This
    parser therefore treats numbered lines as fan evidence and scans only the
    remaining scaffold/foreign lines. It is a structural audit of the canonical
    prompt shape, not a semantic proof that fan text lacks in-game information.
    """
    scaffold: list[str] = []
    fan_texts: list[str] = []
    expected_comment_index = 0
    for line in state.splitlines():
        match = _COMMENT_LINE.match(line)
        if match and int(match.group(1)) == expected_comment_index:
            fan_texts.append(line)
            expected_comment_index += 1
        else:
            scaffold.append(line)
    return audit_text_only_prompt_parts(scaffold, fan_texts, questions)


ContextMode = Literal["text_only", "separate", "legacy_joint"]
