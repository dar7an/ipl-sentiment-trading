"""Leak-safe evaluation inputs and match-level temporal resampling.

The sampling unit for all splitting and inference in this module is a match.
Intervals are observations nested inside that unit: they may be scored, but they
must never be assigned to different folds or treated as independent replicates.

Assumptions documented for downstream consumers:

* ``start_time`` is the best available match ordering key. The frozen corpus
  uses naive local timestamps, so ordering is chronological within the IPL 2024
  corpus rather than an absolute timezone-aware ordering.
* ``outcome_a`` is frozen result information. It is legal only as the evaluation
  label, never as an input feature.
* Point-in-time data cleaning (for example comment quarantine) must happen
  before rows are converted to :class:`EvaluationMatch`. This module preserves
  and aggregates those counts instead of silently repairing the raw corpus.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ipl_sentiment_trading.domain.models import AnalysisResult

FORBIDDEN_INPUT_TOKENS = (
    "winner",
    "forecast",
    "final_score",
    "winner_team",
    "won by",
    "margin",
)


class EvaluationInterval(BaseModel):
    """One interval feature row, explicitly tied to its parent match."""

    model_config = ConfigDict(extra="forbid")

    match_id: int
    name: str
    end_time: datetime
    features: dict[str, Any] = Field(default_factory=dict)
    comments_used: int = 0
    comments_quarantined: int = 0
    market_available: bool = False
    text_available: bool = False
    cricket_available: bool = False


class EvaluationMatch(BaseModel):
    """Match-level evaluation record.

    The outcome is stored once at match level to make the dependence structure
    explicit: every interval in ``intervals`` shares this same label.
    """

    model_config = ConfigDict(extra="forbid")

    match_id: int
    start_time: datetime
    team_a: str
    team_b: str
    outcome_a: Literal[0, 1] | None
    result_available_time: datetime | None = None
    pregame_features: dict[str, Any] = Field(default_factory=dict)
    intervals: list[EvaluationInterval]
    source_notes: list[str] = Field(default_factory=list)
    terminal_intervals_censored: int = 0
    invalid_intervals_quarantined: int = 0


@dataclass(frozen=True)
class MatchSplit:
    train: tuple[EvaluationMatch, ...]
    validation: tuple[EvaluationMatch, ...]
    test: tuple[EvaluationMatch, ...]

    def ids(self) -> dict[str, list[int]]:
        return {
            "train": [m.match_id for m in self.train],
            "validation": [m.match_id for m in self.validation],
            "test": [m.match_id for m in self.test],
        }


@dataclass(frozen=True)
class WalkForwardFold:
    index: int
    train: tuple[EvaluationMatch, ...]
    validation: tuple[EvaluationMatch, ...]
    test: tuple[EvaluationMatch, ...]

    def ids(self) -> dict[str, list[int]]:
        return {
            "train": [m.match_id for m in self.train],
            "validation": [m.match_id for m in self.validation],
            "test": [m.match_id for m in self.test],
        }


def chronological_matches(matches: list[EvaluationMatch]) -> list[EvaluationMatch]:
    """Return matches sorted by start time with match id as a stable tiebreak."""

    return sorted(matches, key=lambda match: (match.start_time, match.match_id))


def validate_leak_safe_matches(matches: list[EvaluationMatch]) -> list[str]:
    """Validate structural leak-safety properties and return data-quality warnings.

    The hard failures are structural leakage risks: duplicated match identities,
    duplicated interval keys, outcome leakage in feature names, or interval rows
    attached to the wrong parent. Data irregularities that are already present in
    the frozen corpus (such as non-monotonic interval times) are warnings.
    """

    warnings: list[str] = []
    seen_matches: set[int] = set()
    for match in matches:
        if match.match_id in seen_matches:
            raise ValueError(f"duplicate evaluation match id {match.match_id}")
        seen_matches.add(match.match_id)
        pregame_key_blob = " ".join(match.pregame_features).lower()
        pregame_value_blob = " ".join(
            str(value).lower()
            for value in match.pregame_features.values()
            if isinstance(value, str)
        )
        if any(token in pregame_key_blob for token in FORBIDDEN_INPUT_TOKENS):
            raise ValueError(f"match {match.match_id} contains a result-like pregame feature key")
        if "won by" in pregame_value_blob or "forecast" in pregame_value_blob:
            raise ValueError(f"match {match.match_id} contains result-like pregame text")
        seen_intervals: set[str] = set()
        previous_end: datetime | None = None
        monotonic = True
        for interval in match.intervals:
            if interval.match_id != match.match_id:
                raise ValueError(
                    f"interval {interval.name!r} has match_id {interval.match_id}, "
                    f"not parent id {match.match_id}"
                )
            if interval.name in seen_intervals:
                raise ValueError(
                    f"duplicate interval name {interval.name!r} in match {match.match_id}"
                )
            seen_intervals.add(interval.name)
            key_blob = " ".join(interval.features).lower()
            value_blob = " ".join(
                str(value).lower()
                for value in interval.features.values()
                if isinstance(value, str)
            )
            if any(token in key_blob for token in FORBIDDEN_INPUT_TOKENS):
                raise ValueError(
                    f"match {match.match_id} interval {interval.name} contains a result-like feature key"
                )
            if "won by" in value_blob or "forecast" in value_blob:
                raise ValueError(
                    f"match {match.match_id} interval {interval.name} contains result-like text"
                )
            if previous_end is not None and interval.end_time < previous_end:
                monotonic = False
            previous_end = interval.end_time
        if not monotonic:
            warnings.append(
                f"match {match.match_id} has non-monotonic interval end times"
            )
    return warnings


def evaluation_match_from_analysis(result: AnalysisResult) -> EvaluationMatch:
    """Convert one replay result into an evaluation record.

    This adapter does not expose trading fills, final equity, drawdown, or the
    frozen winner as features. The winner is used exactly once to construct the
    binary evaluation label for team A.
    """

    if result.winner == result.team_a:
        outcome: Literal[0, 1] | None = 1
    elif result.winner == result.team_b:
        outcome = 0
    else:
        outcome = None
    if not result.intervals:
        raise ValueError(f"match {result.match_id} has no replay intervals")
    valid_source_intervals = []
    for interval in result.intervals:
        if interval.end_time >= interval.start_time:
            valid_source_intervals.append(interval)
    if not valid_source_intervals:
        raise ValueError(f"match {result.match_id} has no non-negative-duration replay intervals")
    invalid_intervals = len(result.intervals) - len(valid_source_intervals)
    intervals = []
    for interval in valid_source_intervals:
        intervals.append(
            EvaluationInterval(
                match_id=result.match_id,
                name=interval.name,
                end_time=interval.end_time,
                features={
                    key: value
                    for key, value in interval.live_features.items()
                    if key not in {"execution", "execution_events"}
                },
                comments_used=interval.sentiment.total_comments,
                comments_quarantined=interval.sentiment.excluded_comments,
                market_available=interval.market is not None,
                text_available=(
                    interval.sentiment.total_comments > 0
                    and interval.sentiment.source != "none"
                ),
                cricket_available=interval.cricket.innings > 0,
            )
        )
    source_notes = ["converted from AnalysisResult; trading fields intentionally excluded"]
    if invalid_intervals:
        source_notes.append(
            f"quarantined {invalid_intervals} interval(s) whose end_time precedes start_time"
        )
    return EvaluationMatch(
        match_id=result.match_id,
        start_time=min(iv.start_time for iv in valid_source_intervals),
        team_a=result.team_a,
        team_b=result.team_b,
        outcome_a=outcome,
        result_available_time=max(iv.end_time for iv in valid_source_intervals),
        intervals=intervals,
        source_notes=source_notes,
        invalid_intervals_quarantined=invalid_intervals,
    )


def censor_intervals_at_or_after(
    match: EvaluationMatch,
    cutoff_time: datetime,
    *,
    reason: str,
) -> EvaluationMatch:
    """Remove prediction occasions at or after a terminal-event cutoff.

    This is sample construction, not a feature transformation: a forecast made
    after the target match has already ended is not a prediction. The cutoff is
    therefore applied to whole interval rows before scoring. The reason and row
    count are preserved in ``source_notes`` so the exclusion remains auditable.
    """

    kept = [iv for iv in match.intervals if iv.end_time < cutoff_time]
    removed = len(match.intervals) - len(kept)
    note = f"{reason}: censored {removed} terminal interval(s)"
    return match.model_copy(
        update={
            "intervals": kept,
            "source_notes": [*match.source_notes, note],
            "terminal_intervals_censored": match.terminal_intervals_censored + removed,
        }
    )


def result_available_time(match: EvaluationMatch) -> datetime:
    """Best available time at which a match outcome could be known."""

    if match.result_available_time is not None:
        return match.result_available_time
    if match.intervals:
        return max(iv.end_time for iv in match.intervals)
    return match.start_time


def assert_match_disjoint(*groups: tuple[EvaluationMatch, ...]) -> None:
    """Fail if the same match appears in more than one split group."""

    owner: dict[int, int] = {}
    for group_index, group in enumerate(groups):
        for match in group:
            if match.match_id in owner:
                raise ValueError(
                    f"match {match.match_id} appears in split groups "
                    f"{owner[match.match_id]} and {group_index}"
                )
            owner[match.match_id] = group_index


def chronological_match_split(
    matches: list[EvaluationMatch],
    *,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> MatchSplit:
    """Split whole matches chronologically into train/validation/test blocks.

    Fractions are converted with ``floor`` for train and validation; all
    remaining matches form the genuinely held-out test block. The function
    raises rather than silently returning an empty partition.
    """

    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be in (0, 1)")
    if not 0 <= validation_fraction < 1:
        raise ValueError("validation_fraction must be in [0, 1)")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train_fraction + validation_fraction must be below 1")
    ordered = chronological_matches(matches)
    n = len(ordered)
    n_train = int(n * train_fraction)
    n_validation = int(n * validation_fraction)
    if n_train < 1 or n_validation < 0 or n - n_train - n_validation < 1:
        raise ValueError("not enough matches for the requested chronological split")
    if validation_fraction > 0 and n_validation < 1:
        raise ValueError("validation_fraction is positive but selects zero matches")
    split = MatchSplit(
        train=tuple(ordered[:n_train]),
        validation=tuple(ordered[n_train : n_train + n_validation]),
        test=tuple(ordered[n_train + n_validation :]),
    )
    assert_match_disjoint(split.train, split.validation, split.test)
    return split


def walk_forward_splits(
    matches: list[EvaluationMatch],
    *,
    min_train_matches: int,
    validation_matches: int,
    test_matches: int,
    step_matches: int | None = None,
) -> list[WalkForwardFold]:
    """Construct expanding-window walk-forward folds over whole matches.

    Each fold trains on an expanding prefix, validates on the next chronological
    block, and tests on the following block. The default step equals the test
    block size, which makes test blocks non-overlapping and therefore suitable
    for pooled out-of-sample inference. A smaller step is allowed for sensitivity
    analysis, but overlapping test rows must not be pooled as if independent.
    """

    if min_train_matches < 1:
        raise ValueError("min_train_matches must be positive")
    if validation_matches < 0:
        raise ValueError("validation_matches cannot be negative")
    if test_matches < 1:
        raise ValueError("test_matches must be positive")
    step = step_matches or test_matches
    if step < 1:
        raise ValueError("step_matches must be positive")
    ordered = chronological_matches(matches)
    folds: list[WalkForwardFold] = []
    train_end = min_train_matches
    index = 0
    while train_end + validation_matches + test_matches <= len(ordered):
        validation_end = train_end + validation_matches
        test_end = validation_end + test_matches
        evaluation_block = ordered[train_end:validation_end] or ordered[validation_end:test_end]
        evaluation_start = min(match.start_time for match in evaluation_block)
        train = tuple(
            match
            for match in ordered[:train_end]
            if result_available_time(match) < evaluation_start
        )
        if len(train) < min_train_matches:
            train_end += 1
            continue
        fold = WalkForwardFold(
            index=index,
            train=train,
            validation=tuple(ordered[train_end:validation_end]),
            test=tuple(ordered[validation_end:test_end]),
        )
        assert_match_disjoint(fold.train, fold.validation, fold.test)
        folds.append(fold)
        index += 1
        train_end += step
    if not folds:
        raise ValueError("not enough matches for any walk-forward fold")
    return folds
