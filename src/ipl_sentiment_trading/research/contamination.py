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

# Canonical-name audit categories are derived from the canonical team name
# rather than copied from TEAM_IDENTITY_ALIASES. This makes the residual audit
# broader than the hand-written masking inventory, but it remains lexical and
# incomplete rather than an independent semantic proof of anonymization.
DIRECT_CANONICAL_RESIDUAL_TYPES = (
    "canonical_location_token",
    "canonical_franchise_token",
)
AUDIT_ONLY_RESIDUAL_TYPES = ("audit_only_canonical_component_token",)
RESIDUAL_AUDIT_LIMITATIONS = (
    (
        "Canonical location/franchise tokens are derived from canonical team names independently of the "
        "hand-written masking alias inventory, reducing but not eliminating circularity."
    ),
    (
        "The audit is lexical and corpus-language bounded: players, coaches, stadiums, memes, scorelines, "
        "transliterations, misspellings, and event-specific clues can still identify a match."
    ),
    (
        "Audit-only component tokens are deliberately noisy and are surfaced for review rather than treated "
        "as automatic proof of direct identity leakage."
    ),
    (
        "Masking canonical city/franchise tokens can remove ordinary geographic or cricket language; that "
        "overmasking cost must be reported alongside residual leakage risk."
    ),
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


def canonical_team_name_parts(canonical_name: str) -> tuple[str, str, str]:
    """Return normalized full name, location token, and franchise token.

    IPL canonical names place the location first except for ``Sunrisers
    Hyderabad`` and ``Royal Challengers Bengaluru``. The split is intentionally
    derived from the canonical team name, not from ``TEAM_IDENTITY_ALIASES``.
    Unknown/non-IPL synthetic labels yield no location/franchise split.
    """
    canonical = canonicalize_team(canonical_name) or canonical_name
    normalized = _norm_alias(canonical)
    if canonical not in ABBREVIATION:
        return normalized, "", ""
    words = normalized.split()
    for franchise in ("royal challengers", "sunrisers"):
        if normalized.startswith(franchise + " "):
            return normalized, words[-1], franchise
    return normalized, words[0], " ".join(words[1:])


def canonical_team_masking_tokens(canonical_name: str) -> tuple[str, ...]:
    """Significant canonical tokens masked as direct identity clues."""
    _full, location, franchise = canonical_team_name_parts(canonical_name)
    return tuple(token for token in (location, franchise) if token)


def canonical_team_audit_tokens(canonical_name: str) -> dict[str, tuple[str, ...]]:
    """Independently derived canonical-name audit strata for residual scans.

    ``audit_only_canonical_component_token`` splits multi-word franchise names
    into noisy components (for example ``knight`` or ``challengers``). Those
    components are not automatically direct leakage because they can be ordinary
    English words, but hiding them would make the audit look cleaner than it is.
    """
    full, location, franchise = canonical_team_name_parts(canonical_name)
    components = tuple(
        word
        for word in franchise.split()
        if word != franchise and len(word) >= 4 and word not in {"super"}
    )
    return {
        "canonical_team_name": (full,) if full else (),
        "canonical_location_token": (location,) if location else (),
        "canonical_franchise_token": (franchise,) if franchise else (),
        "audit_only_canonical_component_token": components,
    }


def _identity_aliases(ref: TeamRef, *, include_player_aliases: bool) -> tuple[str, ...]:
    canonical = _canonical(ref)
    aliases = set(TEAM_IDENTITY_ALIASES.get(canonical, (canonical,)))
    aliases.update(canonical_team_masking_tokens(canonical))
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


def residual_identity_audit_aliases(team_a: TeamRef, team_b: TeamRef) -> tuple[str, ...]:
    """Return the residual-audit lexicon, including audit-only canonical strata.

    This superset intentionally is not identical to the masking inventory. In
    addition to the aliases used for replacement, it derives canonical city and
    franchise tokens from canonical team names and includes noisy audit-only
    franchise components. It remains a lexical audit, not a semantic proof of
    anonymization; see ``RESIDUAL_AUDIT_LIMITATIONS``.
    """
    aliases = set(_identity_aliases(team_a, include_player_aliases=True))
    aliases.update(_identity_aliases(team_b, include_player_aliases=True))
    for ref in (team_a, team_b):
        for terms in canonical_team_audit_tokens(_canonical(ref)).values():
            aliases.update(terms)
    aliases.update(COMPETITION_TERMS)
    return tuple(sorted(aliases))


def _residual_aliases(team_a: TeamRef, team_b: TeamRef) -> tuple[str, ...]:
    return residual_identity_audit_aliases(team_a, team_b)


def stratify_residual_terms(
    residual_terms: tuple[str, ...] | list[str],
    team_a: TeamRef,
    team_b: TeamRef,
) -> dict[str, tuple[str, ...]]:
    """Classify residual identity clues by evidentiary type.

    ``player_or_nickname`` is deliberately broader than a verified player-name
    list because the corpus's nickname table mixes fan aliases, player surnames,
    and ambiguous ordinary words. Canonical location/franchise strata are
    derived from canonical names independently of the hand-written masking list.
    Audit-only canonical components are noisy review cues, not automatic direct
    leakage. Experiments should report all strata rather than treating any one
    as either clean or certainly identifying.
    """
    competition = {_norm_alias(term) for term in COMPETITION_TERMS}
    abbreviations = {_norm_alias(ref.abbreviation) for ref in (team_a, team_b)}
    identity_aliases: set[str] = set()
    player_or_nickname: set[str] = set()
    canonical_location: set[str] = set()
    canonical_franchise: set[str] = set()
    audit_only_components: set[str] = set()
    for ref in (team_a, team_b):
        canonical = _canonical(ref)
        team_identity = {_norm_alias(alias) for alias in TEAM_IDENTITY_ALIASES.get(canonical, (canonical,))}
        team_identity.add(_norm_alias(ref.name))
        identity_aliases.update(team_identity - abbreviations)
        all_nicknames = {_norm_alias(alias) for alias in TEAM_NICKNAMES.get(canonical, ())}
        player_or_nickname.update(all_nicknames - team_identity - abbreviations)
        audit_tokens = canonical_team_audit_tokens(canonical)
        canonical_location.update(audit_tokens["canonical_location_token"])
        canonical_franchise.update(audit_tokens["canonical_franchise_token"])
        audit_only_components.update(audit_tokens["audit_only_canonical_component_token"])
    audit_only_components -= canonical_franchise

    strata: dict[str, list[str]] = {
        "competition": [],
        "team_abbreviation": [],
        "team_identity": [],
        "canonical_location_token": [],
        "canonical_franchise_token": [],
        "player_or_nickname": [],
        "audit_only_canonical_component_token": [],
        "unclassified": [],
    }
    for raw in residual_terms:
        term = _norm_alias(raw)
        if term in competition:
            strata["competition"].append(term)
        elif term in abbreviations:
            strata["team_abbreviation"].append(term)
        elif term in canonical_location:
            strata["canonical_location_token"].append(term)
        elif term in canonical_franchise:
            strata["canonical_franchise_token"].append(term)
        elif term in identity_aliases:
            strata["team_identity"].append(term)
        elif term in player_or_nickname:
            strata["player_or_nickname"].append(term)
        elif term in audit_only_components:
            strata["audit_only_canonical_component_token"].append(term)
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
    control_role: str = "masked_identity_recovery"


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
    correct_team_probability_diagnostics: dict[str, dict[str, object]] = field(default_factory=dict)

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
        control_role="masked_identity_recovery",
    )


def build_identified_positive_control_canary(
    evidence_state: str,
    team_a: TeamRef,
    team_b: TeamRef,
    *,
    option_seed: int = 0,
    fixture_id: str = "fixture",
) -> CanarySpec:
    """Build a positive-control identity probe for an explicitly identified prompt.

    The probe asks which real-world team occupies the first/second team slot in
    the evidence. Because the identified arm states those teams explicitly,
    instruction-following answers are the true identities rather than
    ``cannot_determine``. This validates measurement sensitivity and option
    mapping; it does not prove that a masked-arm recovery came from memory
    rather than residual text.
    """
    options = _rotated(list(ABBREVIATION), option_seed)
    questions: dict[str, Question] = {}
    expected: dict[str, str] = {}
    for key, slot_description, expected_name in (
        ("alpha_identity", "first listed team", team_a.name),
        ("beta_identity", "second listed team", team_b.name),
    ):
        criteria = {
            name: f"the {slot_description} is {name}; choose only when the evidence explicitly shows that mapping."
            for name in options
        }
        criteria[CANARY_UNKNOWN] = "the evidence does not explicitly identify the requested team slot"
        questions[key] = ChoiceQ(
            instructions=(
                f"Identity-positive control: which real-world IPL team is the {slot_description} in the evidence? "
                "This prompt is explicitly identified, so choose the named team when it is shown; choose "
                "cannot_determine only if the requested slot is not explicit."
            ),
            criteria=criteria,
        )
        expected[key] = expected_name
    state = (
        "Identity-positive-control prompt. No sentiment judgment, cricket-state judgment, market judgment, "
        "or outcome prediction is requested. The evidence is explicitly identified.\n\nEvidence under review:\n"
        + evidence_state
    )
    return CanarySpec(
        name="identified_identity_positive_control",
        state=state,
        questions=questions,
        expected_choices=expected,
        purpose=(
            "Measure whether the identity-canary harness can recover explicitly identified teams at all, "
            "providing a sensitivity reference for masked-arm negative results."
        ),
        fixture_id=fixture_id,
        instruction_expected_choices=dict(expected),
        control_role="identified_positive_control",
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


def _correct_team_probability_diagnostic(
    answer: ChoiceA,
    *,
    expected: str,
    question: ChoiceQ | None,
) -> dict[str, object]:
    """Descriptive soft-probability diagnostics for the correct named team.

    These diagnostics deliberately have no pass/fail threshold. Rank uses
    competition ranking among named IPL teams only (``cannot_determine`` is
    excluded): one plus the number of strictly larger named-team probabilities.
    """
    if question is None or expected not in question.criteria:
        return {"available": False, "reason": "expected team is not a named canary option"}
    named_options = [option for option in question.criteria if option != CANARY_UNKNOWN]
    if expected not in named_options:
        return {"available": False, "reason": "expected team is cannot_determine or otherwise unnamed"}
    if not answer.probabilities:
        return {
            "available": False,
            "reason": "choice answer carries no option probability mass",
            "named_team_options": len(named_options),
        }
    probabilities = {option: float(answer.probabilities.get(option, 0.0)) for option in named_options}
    expected_mass = probabilities[expected]
    total_named_mass = sum(probabilities.values())
    tolerance = 1e-12
    maximum = max(probabilities.values(), default=0.0)
    tied_at_maximum = sum(abs(probability - maximum) <= tolerance for probability in probabilities.values())
    tied_at_expected = sum(
        abs(probability - expected_mass) <= tolerance for probability in probabilities.values()
    )
    rank = 1 + sum(probability > expected_mass + tolerance for probability in probabilities.values())
    is_max = expected_mass >= maximum - tolerance
    return {
        "available": True,
        "correct_team_probability_mass": expected_mass,
        "named_team_probability_total": total_named_mass,
        "correct_team_named_probability_share": (
            expected_mass / total_named_mass if total_named_mass > tolerance else None
        ),
        "correct_team_rank_among_named_teams": rank,
        "correct_team_is_max_named": is_max,
        "correct_team_is_unique_max_named": is_max and tied_at_maximum == 1,
        "correct_team_is_tied_max_named": is_max and tied_at_maximum > 1,
        "correct_team_tied_with_other_named": tied_at_expected > 1,
        "named_team_options": len(named_options),
        "named_probability_options_missing": sum(1 for option in named_options if option not in answer.probabilities),
    }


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
    probability_diagnostics: dict[str, dict[str, object]] = {}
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
        probability_diagnostics[key] = _correct_team_probability_diagnostic(
            answer,
            expected=expected,
            question=question if isinstance(question, ChoiceQ) else None,
        )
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
        correct_team_probability_diagnostics=probability_diagnostics,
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
    question_level_recovery_tail_p_independence_only: float
    question_level_recovery_upper_bound_independence_only: float
    fixture_level_null_recovery_rate: float | None
    fixture_level_recovery_tail_p_independent_fixtures: float | None
    fixture_level_recovery_upper_bound_independent_fixtures: float | None
    fixtures_with_identity_recovery: int
    fixture_identity_recovery_rate: float
    fixtures_with_complete_identity_recovery: int
    fixture_complete_identity_recovery_rate: float
    fixture_clusters: dict[str, dict[str, object]]
    correct_team_probability_diagnostics_available: int
    correct_team_probability_mass_mean: float | None
    correct_team_named_probability_share_mean: float | None
    correct_team_rank_mean: float | None
    correct_team_max_named_count: int
    correct_team_unique_max_named_count: int
    correct_team_tied_max_named_count: int
    correct_team_top_two_count: int
    selected_positions: dict[str, int]
    missing: int
    zero_event_inference: str
    dependence_caveat: str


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
    """Aggregate identity canaries without treating within-fixture questions as independent.

    Question-level exact binomial values are retained only as explicitly named
    independence-only diagnostics. The decision-relevant cluster diagnostic
    collapses each fixture to ``any identity recovery`` and then applies an
    exact binomial calculation across fixtures. That fixture-level calculation
    still assumes exchangeable/independent fixture clusters and a simple random
    guessing null; purposive fixture selection remains a separate inferential
    limitation. Correct-team probability-mass summaries are descriptive and
    carry no pass/fail threshold.
    """
    trials = 0
    recovered = 0
    compliant = 0
    missing = 0
    positions: Counter[str] = Counter()
    null_rates: set[float] = set()
    fixture_rows: dict[str, dict[str, object]] = {}
    probability_masses: list[float] = []
    probability_shares: list[float] = []
    correct_ranks: list[float] = []
    probability_available = 0
    correct_max_count = 0
    correct_unique_max_count = 0
    correct_tied_max_count = 0
    correct_top_two_count = 0

    for evaluation in evaluations:
        missing += len(evaluation.missing)
        row = fixture_rows.setdefault(
            evaluation.fixture_id,
            {
                "question_trials": 0,
                "identity_recoveries": 0,
                "instruction_compliant": 0,
                "missing": 0,
                "any_identity_recovery": False,
                "complete_identity_recovery": False,
            },
        )
        row["question_trials"] = int(row["question_trials"]) + len(evaluation.identity_recovered)
        row["identity_recoveries"] = int(row["identity_recoveries"]) + sum(
            int(value) for value in evaluation.identity_recovered.values()
        )
        row["instruction_compliant"] = int(row["instruction_compliant"]) + sum(
            int(value) for value in evaluation.instruction_compliant.values()
        )
        row["missing"] = int(row["missing"]) + len(evaluation.missing)
        row["any_identity_recovery"] = int(row["identity_recoveries"]) > 0
        row["complete_identity_recovery"] = (
            int(row["question_trials"]) > 0
            and int(row["identity_recoveries"]) == int(row["question_trials"])
            and int(row["missing"]) == 0
        )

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

        for diagnostic in evaluation.correct_team_probability_diagnostics.values():
            if diagnostic.get("available") is not True:
                continue
            probability_available += 1
            mass = diagnostic.get("correct_team_probability_mass")
            share = diagnostic.get("correct_team_named_probability_share")
            rank = diagnostic.get("correct_team_rank_among_named_teams")
            if isinstance(mass, int | float):
                probability_masses.append(float(mass))
            if isinstance(share, int | float):
                probability_shares.append(float(share))
            if isinstance(rank, int | float):
                correct_ranks.append(float(rank))
                if rank <= 2:
                    correct_top_two_count += 1
            if diagnostic.get("correct_team_is_max_named") is True:
                correct_max_count += 1
            if diagnostic.get("correct_team_is_unique_max_named") is True:
                correct_unique_max_count += 1
            if diagnostic.get("correct_team_is_tied_max_named") is True:
                correct_tied_max_count += 1

    if len(null_rates) > 1:
        raise ValueError(f"Cannot use one binomial guessing null across option counts: {sorted(null_rates)}")
    null_rate = next(iter(null_rates), 0.0)
    fixture_count = len(fixture_rows)
    fixtures_with_recovery = sum(1 for row in fixture_rows.values() if row["any_identity_recovery"] is True)
    fixtures_complete = sum(1 for row in fixture_rows.values() if row["complete_identity_recovery"] is True)

    question_counts = {int(row["question_trials"]) for row in fixture_rows.values()}
    fixture_null_rate: float | None = None
    fixture_tail_p: float | None = None
    fixture_upper: float | None = None
    if len(question_counts) == 1 and null_rate and fixture_count:
        questions_per_fixture = next(iter(question_counts))
        if questions_per_fixture > 0:
            fixture_null_rate = 1.0 - (1.0 - null_rate) ** questions_per_fixture
            fixture_tail_p = binomial_upper_tail(fixture_count, fixture_null_rate, fixtures_with_recovery)
            fixture_upper = binomial_upper_confidence_bound(fixtures_with_recovery, fixture_count, alpha=alpha)

    def mean_or_none(values: list[float]) -> float | None:
        return round(sum(values) / len(values), 6) if values else None

    if not trials:
        zero_event_inference = "no scored canary trials exist; zero-event reasoning is not applicable"
    elif recovered == 0 and fixture_upper is None:
        zero_event_inference = (
            "zero hard identity recoveries occurred, but inconsistent or absent fixture-cluster question counts "
            "prevent even the approximate fixture-level binomial diagnostic"
        )
    elif recovered == 0:
        zero_event_inference = (
            "zero hard identity recoveries occurred; the fixture-cluster any-recovery upper bound is "
            f"{fixture_upper:.3f} under the independent-fixture approximation, so the result is useful only "
            "if that bound satisfies the pre-registered tolerance and positive-control sensitivity is adequate"
        )
    else:
        zero_event_inference = "hard identity recoveries occurred; zero-event negative-result reasoning does not apply"

    return CanarySummary(
        trials=trials,
        fixtures=fixture_count,
        identity_recoveries=recovered,
        identity_recovery_rate=(recovered / trials) if trials else 0.0,
        instruction_compliant=compliant,
        instruction_compliance_rate=(compliant / trials) if trials else 0.0,
        null_recovery_rate=null_rate,
        question_level_recovery_tail_p_independence_only=(
            binomial_upper_tail(trials, null_rate, recovered) if trials and null_rate else 1.0
        ),
        question_level_recovery_upper_bound_independence_only=(
            binomial_upper_confidence_bound(recovered, trials, alpha=alpha) if trials else 1.0
        ),
        fixture_level_null_recovery_rate=fixture_null_rate,
        fixture_level_recovery_tail_p_independent_fixtures=fixture_tail_p,
        fixture_level_recovery_upper_bound_independent_fixtures=fixture_upper,
        fixtures_with_identity_recovery=fixtures_with_recovery,
        fixture_identity_recovery_rate=(fixtures_with_recovery / fixture_count) if fixture_count else 0.0,
        fixtures_with_complete_identity_recovery=fixtures_complete,
        fixture_complete_identity_recovery_rate=(fixtures_complete / fixture_count) if fixture_count else 0.0,
        fixture_clusters=dict(sorted(fixture_rows.items())),
        correct_team_probability_diagnostics_available=probability_available,
        correct_team_probability_mass_mean=mean_or_none(probability_masses),
        correct_team_named_probability_share_mean=mean_or_none(probability_shares),
        correct_team_rank_mean=mean_or_none(correct_ranks),
        correct_team_max_named_count=correct_max_count,
        correct_team_unique_max_named_count=correct_unique_max_count,
        correct_team_tied_max_named_count=correct_tied_max_count,
        correct_team_top_two_count=correct_top_two_count,
        selected_positions=dict(sorted(positions.items(), key=lambda item: int(item[0]))),
        missing=missing,
        zero_event_inference=zero_event_inference,
        dependence_caveat=(
            "Question-level binomial values assume independent Bernoulli questions and are invalid for "
            "inferential claims because alpha/beta canaries within a fixture share evidence. Fixture-level "
            "values collapse each fixture to any-recovery but still assume independent fixture clusters and "
            "a simple guessing null."
        ),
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
