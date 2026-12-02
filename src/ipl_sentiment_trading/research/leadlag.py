"""Lead/lag/placebo experiment design with explicit timestamp uncertainty.

The corpus uses naive wall-clock datetimes and strips timezone labels rather
than converting them. These utilities therefore model an uncertainty interval
inside that clock instead of pretending that a displayed second or minute is a
precise instant. They do not infer timezone correctness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Literal

TemporalOrdering = Literal["before", "after", "overlapping"]
ArmKind = Literal["lead", "lag", "simultaneous", "placebo"]
_EPOCH = datetime(1970, 1, 1)


def parse_resolution(value: str | float | timedelta) -> timedelta:
    """Parse a configurable resolution: seconds or strings like 30s/5min/1h."""
    if isinstance(value, timedelta):
        result = value
    elif isinstance(value, int | float):
        result = timedelta(seconds=float(value))
    else:
        match = re.fullmatch(
            r"\s*(\d+(?:\.\d+)?)\s*"
            r"(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hour|hours)\s*",
            value.lower(),
        )
        if not match:
            raise ValueError(f"Unsupported time resolution: {value!r}")
        amount = float(match.group(1))
        unit = match.group(2)
        multiplier = 1.0 if unit.startswith("s") else 60.0 if unit.startswith("m") else 3600.0
        result = timedelta(seconds=amount * multiplier)
    if result.total_seconds() <= 0:
        raise ValueError("Time resolution must be positive")
    return result


def _seconds_since_epoch(value: datetime) -> float:
    return (value - _EPOCH).total_seconds()


def floor_time(value: datetime, resolution: timedelta) -> datetime:
    width = resolution.total_seconds()
    index = int(_seconds_since_epoch(value) // width)
    return _EPOCH + timedelta(seconds=index * width)


def ceil_time(value: datetime, resolution: timedelta) -> datetime:
    floored = floor_time(value, resolution)
    return floored if floored == value else floored + resolution


def bin_index(value: datetime, resolution: timedelta) -> int:
    return int(_seconds_since_epoch(value) // resolution.total_seconds())


@dataclass(frozen=True)
class TimestampUncertainty:
    """A nominal timestamp plus the interval it may represent in corpus time."""

    nominal: datetime
    earliest: datetime
    latest: datetime
    resolution: timedelta
    basis: str = "naive corpus wall clock"
    notes: tuple[str, ...] = (
        "timezone labels are stripped by the corpus loader; no absolute-time conversion is implied",
    )

    @classmethod
    def for_observation(
        cls,
        observed: datetime,
        resolution: str | float | timedelta,
        *,
        source_error: timedelta = timedelta(0),
        notes: tuple[str, ...] = (),
    ) -> TimestampUncertainty:
        res = parse_resolution(resolution)
        earliest = floor_time(observed, res) - source_error
        latest = floor_time(observed, res) + res + source_error
        return cls(
            nominal=observed,
            earliest=earliest,
            latest=latest,
            resolution=res,
            notes=notes or cls.notes,
        )

    @classmethod
    def for_window(
        cls,
        start: datetime,
        end: datetime,
        resolution: str | float | timedelta,
        *,
        notes: tuple[str, ...] = (),
    ) -> TimestampUncertainty:
        if end < start:
            raise ValueError("Window end precedes start")
        res = parse_resolution(resolution)
        return cls(
            nominal=end,
            earliest=floor_time(start, res),
            latest=ceil_time(end, res),
            resolution=res,
            notes=notes or cls.notes,
        )

    def ordering(self, other: TimestampUncertainty) -> TemporalOrdering:
        """Ordering only when uncertainty intervals are disjoint; otherwise overlapping."""
        if self.latest <= other.earliest:
            return "before"
        if self.earliest >= other.latest:
            return "after"
        return "overlapping"

    def definitely_before(self, other: TimestampUncertainty, *, min_gap: timedelta = timedelta(0)) -> bool:
        return self.latest + min_gap <= other.earliest

    def definitely_after(self, other: TimestampUncertainty, *, min_gap: timedelta = timedelta(0)) -> bool:
        return other.latest + min_gap <= self.earliest

    def shifted(self, offset: timedelta) -> TimestampUncertainty:
        return TimestampUncertainty(
            nominal=self.nominal + offset,
            earliest=self.earliest + offset,
            latest=self.latest + offset,
            resolution=self.resolution,
            basis=self.basis,
            notes=self.notes,
        )


@dataclass(frozen=True)
class SeriesPoint:
    time: TimestampUncertainty
    value: float
    label: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


def point_from_window(
    start: datetime,
    end: datetime,
    value: float,
    *,
    label: str = "",
    resolution: str | float | timedelta,
    metadata: dict[str, str] | None = None,
) -> SeriesPoint:
    return SeriesPoint(
        time=TimestampUncertainty.for_window(start, end, resolution),
        value=value,
        label=label,
        metadata=metadata or {},
    )


def circular_value_placebo(
    points: list[SeriesPoint] | tuple[SeriesPoint, ...],
    *,
    shift: int = 1,
) -> tuple[SeriesPoint, ...]:
    """Rotate values across fixed timestamps as a deterministic placebo series.

    This preserves the marginal value distribution and observation times while
    breaking their original pairing. It is a null-control construction, not a
    causal proof: autocorrelated series can still show nonzero placebo effects.
    """
    ordered = tuple(sorted(points, key=lambda point: point.time.nominal))
    n = len(ordered)
    if n < 2:
        raise ValueError("At least two points are required for a circular placebo")
    shift %= n
    if shift == 0:
        raise ValueError("Placebo shift must be non-zero after modulo series length")
    values = [point.value for point in ordered]
    rotated = values[-shift:] + values[:-shift]
    output = []
    for point, value in zip(ordered, rotated, strict=True):
        metadata = dict(point.metadata)
        metadata["placebo"] = f"circular_value_shift_{shift}"
        output.append(replace(point, value=value, metadata=metadata))
    return tuple(output)


@dataclass(frozen=True)
class LeadLagArm:
    """One analysis arm. Positive offsets mean sentiment leads the target."""

    name: str
    offset: timedelta
    resolution: timedelta
    kind: ArmKind


def build_experiment_grid(
    resolution: str | float | timedelta,
    *,
    lead_steps: tuple[int, ...] = (1, 2),
    lag_steps: tuple[int, ...] = (1, 2),
    placebo_steps: tuple[int, ...] = (-4, 4),
    include_simultaneous: bool = True,
) -> tuple[LeadLagArm, ...]:
    """Build signed lead/lag arms in multiples of the chosen resolution.

    Positive offsets shift sentiment forward to align with later targets and
    therefore test whether sentiment leads. Negative offsets test whether
    sentiment is a lagging reaction. Placebo arms are separated by larger,
    explicitly labeled shifts; they are not evidence of causality either way.
    """
    res = parse_resolution(resolution)
    arms: list[LeadLagArm] = []
    if include_simultaneous:
        arms.append(LeadLagArm("simultaneous", timedelta(0), res, "simultaneous"))
    for step in lead_steps:
        if step <= 0:
            raise ValueError("lead_steps must be positive multiples of resolution")
        arms.append(LeadLagArm(f"lead_{step}x", step * res, res, "lead"))
    for step in lag_steps:
        if step <= 0:
            raise ValueError("lag_steps must be positive multiples of resolution")
        arms.append(LeadLagArm(f"lag_{step}x", -step * res, res, "lag"))
    for step in placebo_steps:
        if step == 0:
            raise ValueError("placebo_steps must be non-zero")
        arms.append(LeadLagArm(f"placebo_{step:+d}x", step * res, res, "placebo"))
    return tuple(arms)


@dataclass(frozen=True)
class AlignedPair:
    sentiment: SeriesPoint
    target: SeriesPoint
    arm: LeadLagArm
    ordering: TemporalOrdering


@dataclass(frozen=True)
class AlignmentExclusion:
    label: str
    reason: str


@dataclass(frozen=True)
class AlignmentResult:
    pairs: tuple[AlignedPair, ...]
    exclusions: tuple[AlignmentExclusion, ...]


def _expected_ordering(offset: timedelta) -> Literal["before", "after", "simultaneous"]:
    if offset > timedelta(0):
        return "before"
    if offset < timedelta(0):
        return "after"
    return "simultaneous"


def align_series(
    sentiment_points: list[SeriesPoint] | tuple[SeriesPoint, ...],
    target_points: list[SeriesPoint] | tuple[SeriesPoint, ...],
    arm: LeadLagArm,
    *,
    strict: bool = True,
) -> AlignmentResult:
    """Align two uncertain-time series for one arm.

    Sentiment is shifted by `arm.offset` only for binning; ordering tests use
    the original uncertainty intervals. In strict mode, a purported lead/lag
    pair is dropped when the uncertainty intervals overlap enough that the
    ordering is unknowable at the configured resolution.
    """
    resolution = arm.resolution
    sentiment = sorted(sentiment_points, key=lambda point: point.time.nominal)
    targets = sorted(target_points, key=lambda point: point.time.nominal)
    shifted_by_bin: dict[int, list[tuple[SeriesPoint, TimestampUncertainty]]] = {}
    for point in sentiment:
        shifted = point.time.shifted(arm.offset)
        shifted_by_bin.setdefault(bin_index(shifted.nominal, resolution), []).append((point, shifted))

    pairs: list[AlignedPair] = []
    exclusions: list[AlignmentExclusion] = []
    expected = _expected_ordering(arm.offset)
    for target in targets:
        key = bin_index(target.time.nominal, resolution)
        candidates = shifted_by_bin.get(key, [])
        if not candidates:
            exclusions.append(AlignmentExclusion(target.label, "no sentiment observation in aligned resolution bin"))
            continue
        sentiment_point, shifted_time = min(
            candidates,
            key=lambda item: abs((item[1].nominal - target.time.nominal).total_seconds()),
        )
        ordering = sentiment_point.time.ordering(target.time)
        if strict:
            if expected == "before" and ordering != "before":
                exclusions.append(
                    AlignmentExclusion(target.label, f"sentiment ordering is {ordering}, not definitely before target")
                )
                continue
            if expected == "after" and ordering != "after":
                exclusions.append(
                    AlignmentExclusion(target.label, f"sentiment ordering is {ordering}, not definitely after target")
                )
                continue
            if expected == "simultaneous" and ordering != "overlapping":
                exclusions.append(
                    AlignmentExclusion(target.label, "uncertainty intervals do not overlap at simultaneous alignment")
                )
                continue
        pairs.append(AlignedPair(sentiment=sentiment_point, target=target, arm=arm, ordering=ordering))
    return AlignmentResult(pairs=tuple(pairs), exclusions=tuple(exclusions))
