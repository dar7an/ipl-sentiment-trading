"""Offline interval-level lead/lag/placebo evaluation for the frozen corpus.

The estimand is deliberately associational: within a match, does interval-level
VADER sentiment co-move with earlier, simultaneous, or later interval-level
market revisions and cricket events?  A non-zero association is not causal
proof.  In particular, a same-interval correlation cannot be ordered because
comments, balls, and bookmaker updates are aggregated over the same window.

The statistical unit is a match.  Interval pairs are never treated as
independent replicates; uncertainty resamples or sign-flips per-match effects.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from statistics import mean, median
from typing import Literal

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.corpus.loader import CorpusPaths, available_match_ids, load_match
from ipl_sentiment_trading.corpus.timeutil import parse_corpus_datetime
from ipl_sentiment_trading.domain.models import CorpusMatch
from ipl_sentiment_trading.eval.corpus import terminal_ball_update_time
from ipl_sentiment_trading.eval.stats import holm_adjusted_pvalues
from ipl_sentiment_trading.market.odds import quote_for_teams
from ipl_sentiment_trading.pipeline.analyze import analyze_match

TARGET_LABELS = {
    "market_revision": "de-vigged team-A market revision",
    "pro_a_runs": "team-A-favorable runs",
    "pro_a_wickets": "team-A-favorable wickets",
}


@dataclass(frozen=True)
class LeadLagConfig:
    min_team_volume: int = 5
    min_pairs_per_match: int = 15
    min_matches: int = 12
    ordering_guard_seconds: float = 1.0
    offsets: tuple[int, ...] = (-2, -1, 0, 1, 2)
    bootstrap_replicates: int = 2000
    confidence_level: float = 0.95
    seed: int = 202412
    min_train_matches: int = 20
    validation_matches: int = 5
    test_matches: int = 5


@dataclass(frozen=True)
class LeadLagRow:
    sequence_index: int
    interval_name: str
    start_time: datetime
    end_time: datetime
    is_pregame: bool
    is_innings_break: bool
    in_scope: bool
    terminal_censored: bool
    sentiment_balance: float | None
    sentiment_volume_a: int
    sentiment_volume_b: int
    comments_used: int
    comments_quarantined: int
    targets: dict[str, float | None]
    market_boundary_probability: float | None
    market_previous_boundary_probability: float | None
    market_boundary_exact: bool
    market_previous_boundary_exact: bool


@dataclass(frozen=True)
class LeadLagMatchPanel:
    match_id: int
    start_time: datetime
    team_a: str
    team_b: str
    rows: tuple[LeadLagRow, ...]
    exclusion_reasons: tuple[str, ...] = ()
    terminal_intervals_censored: int = 0
    raw_comments: int = 0
    raw_comments_outside_windows: int = 0

    @property
    def usable(self) -> bool:
        return bool(self.rows) and not self.exclusion_reasons


@dataclass(frozen=True)
class ClusterSummary:
    n_clusters: int
    mean: float | None
    median: float | None
    positive_share: float | None
    ci_lower: float | None
    ci_upper: float | None
    p_value: float | None
    confidence_level: float
    bootstrap_replicates: int


@dataclass(frozen=True)
class ArmDiagnostics:
    candidate_sentiment_rows: int
    out_of_range: int
    sentiment_missing: int
    target_row_out_of_scope: int
    target_missing: int
    boundary_contiguous_excluded: int
    placebo_self_pair_excluded: int
    zero_variance_matches: int
    insufficient_pair_matches: int
    ordering_counts: dict[str, int]


@dataclass(frozen=True)
class ArmEffect:
    target_key: str
    target_label: str
    offset: int
    direction: Literal["lag/reaction", "simultaneous", "lead/predictive"]
    n_matches: int
    n_pairs: int
    mean_effect: float | None
    median_effect: float | None
    positive_share: float | None
    ci_lower: float | None
    ci_upper: float | None
    p_value: float | None
    p_value_holm: float | None
    placebo_mean_effect: float | None
    placebo_ci_lower: float | None
    placebo_ci_upper: float | None
    placebo_p_value: float | None
    placebo_adjusted_mean: float | None
    placebo_adjusted_ci_lower: float | None
    placebo_adjusted_ci_upper: float | None
    placebo_adjusted_p_value: float | None
    guarded_n_matches: int
    guarded_n_pairs: int
    guarded_mean_effect: float | None
    guarded_ci_lower: float | None
    guarded_ci_upper: float | None
    guarded_support_status: str
    support_status: str
    interpretation: str
    diagnostics: ArmDiagnostics
    confidence_level: float
    bootstrap_replicates: int


@dataclass(frozen=True)
class FoldArmStability:
    target_key: str
    offset: int
    mean_effect: float | None
    n_matches: int
    n_pairs: int


@dataclass(frozen=True)
class WalkForwardStability:
    index: int
    train_match_ids: tuple[int, ...]
    validation_match_ids: tuple[int, ...]
    test_match_ids: tuple[int, ...]
    arms: tuple[FoldArmStability, ...]


@dataclass(frozen=True)
class LeadLagEvaluation:
    generated_at: str
    schema_version: str
    config: dict
    reproducibility: dict
    support: dict
    effects: tuple[ArmEffect, ...]
    walk_forward: tuple[WalkForwardStability, ...]
    warnings: tuple[str, ...]
    assumptions: tuple[str, ...]


def validate_interval_structure(match: CorpusMatch) -> list[str]:
    """Return structural timestamp problems that make interval ordering unsafe."""

    problems: list[str] = []
    previous_end: datetime | None = None
    for interval in match.intervals:
        if interval.end_time <= interval.start_time:
            problems.append(f"{interval.name}: inverted interval time")
        if previous_end is not None and interval.start_time < previous_end:
            problems.append(f"{interval.name}: overlaps a prior interval")
        previous_end = interval.end_time if previous_end is None else max(previous_end, interval.end_time)
    return problems


def exact_boundary_probabilities(match: CorpusMatch) -> dict[datetime, float]:
    """De-vigged team-A probabilities for odds prints exactly on interval ends.

    The frozen archive synchronizes most odds prints exactly to chunk boundaries.
    That convenient alignment is reported as a provenance threat; this function
    intentionally does not repair or interpolate missing prints.
    """

    team_a = match.summary.team_a.name
    team_b = match.summary.team_b.name
    probabilities: dict[datetime, float] = {}
    for snapshot in sorted(match.odds, key=lambda row: (row.last_update, row.source_index)):
        quote = quote_for_teams(snapshot, team_a, team_b)
        if quote is not None:
            probabilities[snapshot.last_update] = quote.p_fair[team_a]
    return probabilities


def _sentiment_balance(sentiment, *, min_team_volume: int) -> float | None:
    if sentiment.team_a.volume < min_team_volume or sentiment.team_b.volume < min_team_volume:
        return None
    return sentiment.team_a.mean - sentiment.team_b.mean


def _signed_event_targets(row) -> tuple[float | None, float | None]:
    """Team-A-oriented run/wicket targets for an interval.

    Windows can span an innings change, so the orientation must use the same
    per-delivery attribution as the live cricket features rather than the side
    batting at the interval boundary.
    """

    if row.window.legal_balls + row.window.wides + row.window.no_balls <= 0:
        return None, None
    runs = row.live_features.get("team_a_window_runs_signed")
    wickets = row.live_features.get("team_a_window_wickets_signed")
    if runs is None or wickets is None:
        return None, None
    return float(runs), float(wickets)


def _offline_decide_guard(state, questions):
    raise RuntimeError(f"lead/lag evaluation is offline and must not call a provider: {state!r}, {questions!r}")


def build_match_panel(
    match: int | CorpusMatch,
    *,
    data_root=None,
    config: LeadLagConfig | None = None,
) -> LeadLagMatchPanel:
    """Build one point-in-time interval panel without external API calls."""

    cfg = config or LeadLagConfig()
    corpus_match = (
        match
        if isinstance(match, CorpusMatch)
        else load_match(match, root=CorpusPaths(data_root) if data_root else None)
    )
    team_a = corpus_match.summary.team_a.name
    team_b = corpus_match.summary.team_b.name
    start_time = parse_corpus_datetime(corpus_match.summary.date) or min(
        iv.start_time for iv in corpus_match.intervals
    )
    raw_comments = sum(len(interval.comments) for interval in corpus_match.intervals)
    raw_outside = sum(
        not (interval.start_time <= comment.timestamp < interval.end_time)
        for interval in corpus_match.intervals
        for comment in interval.comments
    )
    problems = validate_interval_structure(corpus_match)
    if problems:
        return LeadLagMatchPanel(
            match_id=corpus_match.summary.match_id,
            start_time=start_time,
            team_a=team_a,
            team_b=team_b,
            rows=(),
            exclusion_reasons=tuple(problems),
            raw_comments=raw_comments,
            raw_comments_outside_windows=raw_outside,
        )

    result = analyze_match(
        corpus_match,
        sentiment="vader",
        use_upvotes=False,
        decide=_offline_decide_guard,
    )
    boundary_p = exact_boundary_probabilities(corpus_match)
    terminal = terminal_ball_update_time(corpus_match)
    rows: list[LeadLagRow] = []
    terminal_censored = 0
    previous_end: datetime | None = None
    for index, row in enumerate(result.intervals):
        censored = terminal is not None and row.end_time >= terminal
        terminal_censored += int(censored)
        in_scope = not row.is_pregame and not censored
        current_boundary = boundary_p.get(row.end_time)
        previous_boundary = boundary_p.get(previous_end) if previous_end is not None else None
        market_revision = None
        if current_boundary is not None and previous_boundary is not None:
            market_revision = current_boundary - previous_boundary
        pro_a_runs, pro_a_wickets = _signed_event_targets(row)
        rows.append(
            LeadLagRow(
                sequence_index=index,
                interval_name=row.name,
                start_time=row.start_time,
                end_time=row.end_time,
                is_pregame=row.is_pregame,
                is_innings_break=row.is_innings_break,
                in_scope=in_scope,
                terminal_censored=censored,
                sentiment_balance=_sentiment_balance(row.sentiment, min_team_volume=cfg.min_team_volume),
                sentiment_volume_a=row.sentiment.team_a.volume,
                sentiment_volume_b=row.sentiment.team_b.volume,
                comments_used=row.sentiment.total_comments,
                comments_quarantined=row.sentiment.excluded_comments,
                targets={
                    "market_revision": market_revision,
                    "pro_a_runs": pro_a_runs,
                    "pro_a_wickets": pro_a_wickets,
                },
                market_boundary_probability=current_boundary,
                market_previous_boundary_probability=previous_boundary,
                market_boundary_exact=current_boundary is not None,
                market_previous_boundary_exact=previous_boundary is not None,
            )
        )
        previous_end = row.end_time
    return LeadLagMatchPanel(
        match_id=corpus_match.summary.match_id,
        start_time=start_time,
        team_a=team_a,
        team_b=team_b,
        rows=tuple(rows),
        terminal_intervals_censored=terminal_censored,
        raw_comments=raw_comments,
        raw_comments_outside_windows=raw_outside,
    )


def _panel_worker(task) -> LeadLagMatchPanel:
    match_id, data_root, config = task
    try:
        return build_match_panel(match_id, data_root=data_root, config=config)
    except Exception as exc:
        raise RuntimeError(f"failed to build lead/lag panel for match {match_id}") from exc


def build_corpus_panels(
    *, data_root=None, config: LeadLagConfig | None = None, jobs: int = 1
) -> list[LeadLagMatchPanel]:
    cfg = config or LeadLagConfig()
    ids = available_match_ids(data_root)
    tasks = [(match_id, data_root, cfg) for match_id in ids]
    if jobs <= 1:
        return [_panel_worker(task) for task in tasks]
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(_panel_worker, tasks))


def pearson_correlation(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    x_mean = mean(xs)
    y_mean = mean(ys)
    x_ss = sum((value - x_mean) ** 2 for value in xs)
    y_ss = sum((value - y_mean) ** 2 for value in ys)
    if x_ss <= 0.0 or y_ss <= 0.0:
        return None
    covariance = sum((x - x_mean) * (y - y_mean) for x, y in pairs)
    return covariance / (x_ss * y_ss) ** 0.5


def circularly_rotated_sentiment_with_sources(
    rows: tuple[LeadLagRow, ...], *, shift: int | None = None
) -> tuple[dict[int, float | None], dict[int, int | None]]:
    """Rotate observed sentiment values and retain each value's source row."""

    observed = [
        (row.sequence_index, row.sentiment_balance)
        for row in rows
        if row.sentiment_balance is not None and row.in_scope
    ]
    rotated: dict[int, float | None] = {row.sequence_index: None for row in rows}
    sources: dict[int, int | None] = {row.sequence_index: None for row in rows}
    if len(observed) < 2:
        return rotated, sources
    n = len(observed)
    chosen = max(1, n // 2) if shift is None else shift % n
    if chosen == 0:
        raise ValueError("circular placebo shift must be non-zero after modulo series length")
    values = [value for _, value in observed if value is not None]
    source_indices = [index for index, _ in observed]
    values = values[-chosen:] + values[:-chosen]
    source_indices = source_indices[-chosen:] + source_indices[:-chosen]
    for (index, _), value, source_index in zip(observed, values, source_indices, strict=True):
        rotated[index] = value
        sources[index] = source_index
    return rotated, sources


def circularly_rotated_sentiment(
    rows: tuple[LeadLagRow, ...], *, shift: int | None = None
) -> dict[int, float | None]:
    """Rotate observed sentiment values across fixed row positions within a match."""

    return circularly_rotated_sentiment_with_sources(rows, shift=shift)[0]


def circular_placebo_rotation_maps(
    rows: tuple[LeadLagRow, ...]
) -> list[tuple[dict[int, float | None], dict[int, int | None]]]:
    """Circular value rotations with source-row provenance for placebo hygiene."""

    n = sum(row.sentiment_balance is not None and row.in_scope for row in rows)
    if n < 2:
        return []
    shifts = sorted({1, n // 4, n // 2, (3 * n) // 4, n - 1} - {0, n})
    return [circularly_rotated_sentiment_with_sources(rows, shift=shift) for shift in shifts]


def circular_placebo_maps(rows: tuple[LeadLagRow, ...]) -> list[dict[int, float | None]]:
    """Quarter/half/three-quarter circular value rotations, deduplicated for short series."""

    return [values for values, _sources in circular_placebo_rotation_maps(rows)]


def _ordering(
    sentiment_row: LeadLagRow, target_row: LeadLagRow, *, guard_seconds: float
) -> str:
    if sentiment_row.sequence_index == target_row.sequence_index:
        return "overlapping"
    if sentiment_row.end_time <= target_row.start_time:
        gap = (target_row.start_time - sentiment_row.end_time).total_seconds()
        return "before_contiguous" if gap < guard_seconds else "before_separated"
    if target_row.end_time <= sentiment_row.start_time:
        gap = (sentiment_row.start_time - target_row.end_time).total_seconds()
        return "after_contiguous" if gap < guard_seconds else "after_separated"
    return "overlapping"


def _match_arm_effect(
    panel: LeadLagMatchPanel,
    *,
    target_key: str,
    offset: int,
    min_pairs: int,
    ordering_guard_seconds: float,
    sentiment_values: dict[int, float | None] | None = None,
    sentiment_source_indices: dict[int, int | None] | None = None,
    exclude_boundary_contiguous: bool = False,
) -> tuple[float | None, int, ArmDiagnostics]:
    rows = {row.sequence_index: row for row in panel.rows}
    pairs: list[tuple[float, float]] = []
    diagnostics = {
        "candidate_sentiment_rows": 0,
        "out_of_range": 0,
        "sentiment_missing": 0,
        "target_row_out_of_scope": 0,
        "target_missing": 0,
        "boundary_contiguous_excluded": 0,
        "placebo_self_pair_excluded": 0,
        "zero_variance_matches": 0,
        "insufficient_pair_matches": 0,
    }
    ordering_counts: dict[str, int] = {
        "before_separated": 0,
        "before_contiguous": 0,
        "after_separated": 0,
        "after_contiguous": 0,
        "overlapping": 0,
    }
    for row in panel.rows:
        if not row.in_scope:
            continue
        diagnostics["candidate_sentiment_rows"] += 1
        target_index = row.sequence_index + offset
        target_row = rows.get(target_index)
        if target_row is None:
            diagnostics["out_of_range"] += 1
            continue
        if not target_row.in_scope:
            diagnostics["target_row_out_of_scope"] += 1
            continue
        x = sentiment_values.get(row.sequence_index) if sentiment_values is not None else row.sentiment_balance
        if x is None:
            diagnostics["sentiment_missing"] += 1
            continue
        if (
            sentiment_source_indices is not None
            and sentiment_source_indices.get(row.sequence_index) == target_row.sequence_index
        ):
            diagnostics["placebo_self_pair_excluded"] += 1
            continue
        y = target_row.targets.get(target_key)
        if y is None:
            diagnostics["target_missing"] += 1
            continue
        ordering = _ordering(row, target_row, guard_seconds=ordering_guard_seconds)
        if exclude_boundary_contiguous and ordering.endswith("_contiguous"):
            diagnostics["boundary_contiguous_excluded"] += 1
            continue
        ordering_counts[ordering] += 1
        pairs.append((x, y))
    effect = pearson_correlation(pairs)
    if len(pairs) < min_pairs:
        diagnostics["insufficient_pair_matches"] = 1
        return None, len(pairs), ArmDiagnostics(**diagnostics, ordering_counts=ordering_counts)
    if effect is None:
        diagnostics["zero_variance_matches"] = 1
    return effect, len(pairs), ArmDiagnostics(**diagnostics, ordering_counts=ordering_counts)


def _percentile(sorted_values: list[float], quantile: float) -> float:
    position = quantile * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def summarize_cluster_values(
    values: list[float],
    *,
    seed: int,
    bootstrap_replicates: int,
    confidence_level: float,
) -> ClusterSummary:
    """Match-cluster bootstrap and sign-flip summary for per-match effects."""

    if not values:
        return ClusterSummary(
            n_clusters=0,
            mean=None,
            median=None,
            positive_share=None,
            ci_lower=None,
            ci_upper=None,
            p_value=None,
            confidence_level=confidence_level,
            bootstrap_replicates=bootstrap_replicates,
        )
    estimate = mean(values)
    if len(values) == 1:
        ci_lower = ci_upper = None
    else:
        rng = random.Random(seed)
        bootstrapped = []
        for _ in range(bootstrap_replicates):
            sample = [rng.choice(values) for _ in values]
            bootstrapped.append(mean(sample))
        bootstrapped.sort()
        alpha = 1.0 - confidence_level
        ci_lower = _percentile(bootstrapped, alpha / 2)
        ci_upper = _percentile(bootstrapped, 1 - alpha / 2)

    observed = abs(estimate)
    if len(values) < 2:
        p_value = None
    elif observed == 0.0:
        p_value = 1.0
    elif len(values) <= 12:
        exceedances = 0
        total = 0
        tolerance = 1e-12
        for signs in product((1.0, -1.0), repeat=len(values)):
            total += 1
            permuted = abs(mean(sign * value for sign, value in zip(signs, values, strict=True)))
            exceedances += int(permuted >= observed - tolerance)
        p_value = exceedances / total
    else:
        rng = random.Random(seed + 1)
        exceedances = 0
        tolerance = 1e-12
        for _ in range(5000):
            permuted = abs(mean((1.0 if rng.random() < 0.5 else -1.0) * value for value in values))
            exceedances += int(permuted >= observed - tolerance)
        p_value = (exceedances + 1) / 5001
    return ClusterSummary(
        n_clusters=len(values),
        mean=estimate,
        median=median(values),
        positive_share=sum(value > 0 for value in values) / len(values),
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        p_value=p_value,
        confidence_level=confidence_level,
        bootstrap_replicates=bootstrap_replicates,
    )


def _combine_diagnostics(items: list[ArmDiagnostics]) -> ArmDiagnostics:
    keys = (
        "candidate_sentiment_rows",
        "out_of_range",
        "sentiment_missing",
        "target_row_out_of_scope",
        "target_missing",
        "boundary_contiguous_excluded",
        "placebo_self_pair_excluded",
        "zero_variance_matches",
        "insufficient_pair_matches",
    )
    combined = {key: sum(getattr(item, key) for item in items) for key in keys}
    ordering = {
        "before_separated": 0,
        "before_contiguous": 0,
        "after_separated": 0,
        "after_contiguous": 0,
        "overlapping": 0,
    }
    for item in items:
        for key, value in item.ordering_counts.items():
            ordering[key] = ordering.get(key, 0) + value
    return ArmDiagnostics(**combined, ordering_counts=ordering)


def evaluate_arm(
    panels: list[LeadLagMatchPanel] | tuple[LeadLagMatchPanel, ...],
    *,
    target_key: str,
    offset: int,
    config: LeadLagConfig | None = None,
) -> ArmEffect:
    cfg = config or LeadLagConfig()
    usable = [panel for panel in panels if panel.usable]
    real_values: list[float] = []
    placebo_values: list[float] = []
    placebo_deltas: list[float] = []
    guarded_values: list[float] = []
    total_pairs = 0
    guarded_pairs = 0
    diagnostics: list[ArmDiagnostics] = []
    for panel in usable:
        effect, n_pairs, diag = _match_arm_effect(
            panel,
            target_key=target_key,
            offset=offset,
            min_pairs=cfg.min_pairs_per_match,
            ordering_guard_seconds=cfg.ordering_guard_seconds,
        )
        guarded_effect, n_guarded, guarded_diag = _match_arm_effect(
            panel,
            target_key=target_key,
            offset=offset,
            min_pairs=cfg.min_pairs_per_match,
            ordering_guard_seconds=cfg.ordering_guard_seconds,
            exclude_boundary_contiguous=True,
        )
        diagnostics.append(
            replace(
                diag,
                boundary_contiguous_excluded=guarded_diag.boundary_contiguous_excluded,
            )
        )
        rotation_effects = []
        for rotated, source_indices in circular_placebo_rotation_maps(panel.rows):
            rotated_effect, _, _ = _match_arm_effect(
                panel,
                target_key=target_key,
                offset=offset,
                min_pairs=cfg.min_pairs_per_match,
                ordering_guard_seconds=cfg.ordering_guard_seconds,
                sentiment_values=rotated,
                sentiment_source_indices=source_indices,
            )
            if rotated_effect is not None:
                rotation_effects.append(rotated_effect)
        placebo_effect = mean(rotation_effects) if rotation_effects else None
        if effect is not None:
            real_values.append(effect)
            total_pairs += n_pairs
        if guarded_effect is not None:
            guarded_values.append(guarded_effect)
            guarded_pairs += n_guarded
        if placebo_effect is not None:
            placebo_values.append(placebo_effect)
        if effect is not None and placebo_effect is not None:
            placebo_deltas.append(effect - placebo_effect)

    real = summarize_cluster_values(
        real_values,
        seed=cfg.seed + offset * 17 + len(target_key),
        bootstrap_replicates=cfg.bootstrap_replicates,
        confidence_level=cfg.confidence_level,
    )
    placebo = summarize_cluster_values(
        placebo_values,
        seed=cfg.seed + offset * 31 + len(target_key),
        bootstrap_replicates=cfg.bootstrap_replicates,
        confidence_level=cfg.confidence_level,
    )
    delta = summarize_cluster_values(
        placebo_deltas,
        seed=cfg.seed + offset * 43 + len(target_key),
        bootstrap_replicates=cfg.bootstrap_replicates,
        confidence_level=cfg.confidence_level,
    )
    guarded = summarize_cluster_values(
        guarded_values,
        seed=cfg.seed + offset * 59 + len(target_key),
        bootstrap_replicates=cfg.bootstrap_replicates,
        confidence_level=cfg.confidence_level,
    )
    direction: Literal["lag/reaction", "simultaneous", "lead/predictive"]
    if offset < 0:
        direction = "lag/reaction"
    elif offset == 0:
        direction = "simultaneous"
    else:
        direction = "lead/predictive"
    if real.n_clusters < cfg.min_matches:
        support_status = "insufficient match support"
    elif total_pairs == 0:
        support_status = "no aligned pairs"
    else:
        support_status = "estimable association, not causal identification"
    if offset == 0:
        guarded_support_status = "not applicable: simultaneous arm is overlapping by design"
    elif guarded.n_clusters < cfg.min_matches:
        guarded_support_status = "insufficient guarded match support"
    elif guarded_pairs == 0:
        guarded_support_status = "no pairs survive the boundary-uncertainty guard"
    else:
        guarded_support_status = "estimable guarded sensitivity, not causal identification"
    if real.mean is None:
        interpretation = "not estimable"
    elif real.n_clusters < cfg.min_matches:
        interpretation = "inconclusive: too few independent match clusters"
    elif direction == "simultaneous":
        interpretation = "same-interval association; ordering is deliberately unresolved"
    elif direction == "lag/reaction":
        interpretation = "association with earlier target intervals, consistent with a reaction pattern if robust"
    else:
        interpretation = (
            "association with later target intervals, consistent with a leading pattern "
            "only if robust and placebo-discordant"
        )
    return ArmEffect(
        target_key=target_key,
        target_label=TARGET_LABELS[target_key],
        offset=offset,
        direction=direction,
        n_matches=real.n_clusters,
        n_pairs=total_pairs,
        mean_effect=real.mean,
        median_effect=real.median,
        positive_share=real.positive_share,
        ci_lower=real.ci_lower,
        ci_upper=real.ci_upper,
        p_value=real.p_value,
        p_value_holm=None,
        placebo_mean_effect=placebo.mean,
        placebo_ci_lower=placebo.ci_lower,
        placebo_ci_upper=placebo.ci_upper,
        placebo_p_value=placebo.p_value,
        placebo_adjusted_mean=delta.mean,
        placebo_adjusted_ci_lower=delta.ci_lower,
        placebo_adjusted_ci_upper=delta.ci_upper,
        placebo_adjusted_p_value=delta.p_value,
        guarded_n_matches=guarded.n_clusters,
        guarded_n_pairs=guarded_pairs,
        guarded_mean_effect=guarded.mean,
        guarded_ci_lower=guarded.ci_lower,
        guarded_ci_upper=guarded.ci_upper,
        guarded_support_status=guarded_support_status,
        support_status=support_status,
        interpretation=interpretation,
        diagnostics=_combine_diagnostics(diagnostics),
        confidence_level=cfg.confidence_level,
        bootstrap_replicates=cfg.bootstrap_replicates,
    )


def _apply_holm(effects: list[ArmEffect]) -> tuple[ArmEffect, ...]:
    estimable = [effect.p_value for effect in effects]
    if not estimable:
        return tuple(effects)
    # None is conservative evidence of absence only in the sense that no test
    # was possible; exclude it from the numerical family but disclose support.
    indexed = [(index, value) for index, value in enumerate(estimable) if value is not None]
    adjusted_values = holm_adjusted_pvalues([value for _, value in indexed])
    adjusted_by_index = {index: adjusted for (index, _), adjusted in zip(indexed, adjusted_values, strict=True)}
    return tuple(
        effect
        if effect.p_value is None
        else replace(effect, p_value_holm=adjusted_by_index.get(index))
        for index, effect in enumerate(effects)
    )


def chronological_panels(panels: list[LeadLagMatchPanel] | tuple[LeadLagMatchPanel, ...]) -> list[LeadLagMatchPanel]:
    return sorted(panels, key=lambda panel: (panel.start_time, panel.match_id))


def walk_forward_panel_folds(
    panels: list[LeadLagMatchPanel] | tuple[LeadLagMatchPanel, ...],
    *,
    min_train_matches: int,
    validation_matches: int,
    test_matches: int,
) -> list[
    tuple[tuple[LeadLagMatchPanel, ...], tuple[LeadLagMatchPanel, ...], tuple[LeadLagMatchPanel, ...]]
]:
    ordered = chronological_panels([panel for panel in panels if panel.usable])
    folds = []
    train_end = min_train_matches
    while train_end + validation_matches + test_matches <= len(ordered):
        validation_end = train_end + validation_matches
        test_end = validation_end + test_matches
        folds.append(
            (
                tuple(ordered[:train_end]),
                tuple(ordered[train_end:validation_end]),
                tuple(ordered[validation_end:test_end]),
            )
        )
        train_end += test_matches
    return folds


def _evaluate_all_arms(
    panels,
    *,
    config: LeadLagConfig,
    correct_multiple: bool = True,
) -> tuple[ArmEffect, ...]:
    effects = []
    for target_key in TARGET_LABELS:
        for offset in config.offsets:
            effects.append(evaluate_arm(panels, target_key=target_key, offset=offset, config=config))
    return _apply_holm(effects) if correct_multiple else tuple(effects)


def evaluate_corpus_panels(
    panels: list[LeadLagMatchPanel] | tuple[LeadLagMatchPanel, ...],
    *,
    config: LeadLagConfig | None = None,
) -> LeadLagEvaluation:
    """Evaluate fixed lead/lag arms on non-overlapping walk-forward test matches.

    No coefficients or thresholds are fitted.  Train/validation blocks therefore
    do not change the estimator; the walk-forward test union is a temporal
    holdout/stability construction, not proof of a predictive trading model.
    """

    cfg = config or LeadLagConfig()
    folds = walk_forward_panel_folds(
        panels,
        min_train_matches=cfg.min_train_matches,
        validation_matches=cfg.validation_matches,
        test_matches=cfg.test_matches,
    )
    test_ids: list[int] = []
    test_panels: list[LeadLagMatchPanel] = []
    stability: list[WalkForwardStability] = []
    for index, (train, validation, test) in enumerate(folds):
        test_ids.extend(panel.match_id for panel in test)
        test_panels.extend(test)
        fold_arms = []
        for target_key in TARGET_LABELS:
            for offset in cfg.offsets:
                arm = evaluate_arm(test, target_key=target_key, offset=offset, config=cfg)
                fold_arms.append(
                    FoldArmStability(
                        target_key=target_key,
                        offset=offset,
                        mean_effect=arm.mean_effect,
                        n_matches=arm.n_matches,
                        n_pairs=arm.n_pairs,
                    )
                )
        stability.append(
            WalkForwardStability(
                index=index,
                train_match_ids=tuple(panel.match_id for panel in train),
                validation_match_ids=tuple(panel.match_id for panel in validation),
                test_match_ids=tuple(panel.match_id for panel in test),
                arms=tuple(fold_arms),
            )
        )
    effects = _evaluate_all_arms(test_panels, config=cfg)
    support = corpus_support(panels, test_match_ids=set(test_ids))
    warnings = []
    if support["exact_boundary_odds_share"] and support["exact_boundary_odds_share"] > 0.8:
        warnings.append(
            "Most odds prints are exactly synchronized to interval boundaries; "
            "exact intra-interval ordering is not identified."
        )
    if support["excluded_matches"]:
        warnings.append("Structurally invalid matches are excluded rather than repaired.")
    warnings.append(
        "The estimator is unfitted; chronological train/validation/test blocks measure temporal stability only."
    )
    assumptions = (
        "Intervals are the analysis resolution; no claim is made about ordering inside an interval.",
        ("Non-zero offsets use whole non-overlapping interval positions, "
         "so adjacency is ordered only at interval resolution."),
        ("Bookmaker last_update is not archived publication/receipt proof; "
         "market timing uncertainty is unresolved and may be large."),
        "Ball updated_at is a visibility/update proxy, not a verified event occurrence time.",
        ("The circular placebo breaks time pairing while preserving observed sentiment values and timestamps; "
         "pairs whose rotated sentiment originated in the target interval itself are excluded; "
         "it is a control, not a causal null proof."),
        ("Match clusters are approximately independent, but shared teams, venues, tournament stage, "
         "and season drift remain."),
    )
    return LeadLagEvaluation(
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        schema_version="leadlag-eval/v1",
        config=asdict(cfg),
        reproducibility={},
        support=support,
        effects=effects,
        walk_forward=tuple(stability),
        warnings=tuple(warnings),
        assumptions=assumptions,
    )


def corpus_support(panels, *, test_match_ids: set[int] | None = None) -> dict:
    # Raw comment counts are a pre-exclusion census, while row/target support is
    # restricted to structurally usable matches so invalid panels do not masquerade as analysis support.
    usable_rows = [row for panel in panels if panel.usable for row in panel.rows]
    scoped = [row for row in usable_rows if row.in_scope]
    exact = sum(row.market_boundary_exact for row in usable_rows)
    opportunities = len(usable_rows)
    return {
        "match_files": len(panels),
        "usable_matches": sum(panel.usable for panel in panels),
        "excluded_matches": {
            str(panel.match_id): list(panel.exclusion_reasons) for panel in panels if panel.exclusion_reasons
        },
        "walkforward_test_matches": len(test_match_ids or set()),
        "interval_rows": len(usable_rows),
        "in_scope_rows": len(scoped),
        "pregame_rows": sum(row.is_pregame for row in usable_rows),
        "innings_break_rows": sum(row.is_innings_break for row in usable_rows),
        "terminal_intervals_censored": sum(panel.terminal_intervals_censored for panel in panels),
        "comments_used": sum(row.comments_used for row in usable_rows),
        "comments_quarantined": sum(row.comments_quarantined for row in usable_rows),
        "raw_comments": sum(panel.raw_comments for panel in panels),
        "raw_comments_outside_windows": sum(panel.raw_comments_outside_windows for panel in panels),
        "rows_with_minimum_sentiment": sum(row.sentiment_balance is not None for row in usable_rows),
        "exact_boundary_odds": exact,
        "boundary_opportunities": opportunities,
        "exact_boundary_odds_share": exact / opportunities if opportunities else None,
        "rows_with_market_revision": sum(row.targets.get("market_revision") is not None for row in usable_rows),
        "rows_with_cricket_events": sum(row.targets.get("pro_a_runs") is not None for row in usable_rows),
    }


def _json_default(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def evaluation_payload(evaluation: LeadLagEvaluation) -> dict:
    return json.loads(json.dumps(asdict(evaluation), default=_json_default))


def _fmt(value: float | None, digits: int = 4) -> str:
    return "—" if value is None else f"{value:+.{digits}f}"


def _fmt_p(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f}"


def _excludes_zero(lower: float | None, upper: float | None) -> bool:
    return lower is not None and upper is not None and (lower > 0 or upper < 0)


def _bottom_line(effects: tuple[ArmEffect, ...]) -> list[str]:
    """Cautious machine-generated synthesis; absence of a robust arm is not negative proof."""

    robust_leads = []
    nominal_reactions = []
    simultaneous = []
    for effect in effects:
        real_significant = (
            effect.p_value_holm is not None
            and effect.p_value_holm < 0.05
            and _excludes_zero(effect.ci_lower, effect.ci_upper)
        )
        placebo_discordant = _excludes_zero(
            effect.placebo_adjusted_ci_lower, effect.placebo_adjusted_ci_upper
        )
        guarded_confirms = (
            effect.guarded_mean_effect is not None
            and effect.mean_effect is not None
            and effect.guarded_mean_effect * effect.mean_effect > 0
            and _excludes_zero(effect.guarded_ci_lower, effect.guarded_ci_upper)
        )
        if effect.offset > 0 and real_significant and placebo_discordant and guarded_confirms:
            robust_leads.append(effect)
        if effect.offset < 0 and real_significant:
            nominal_reactions.append(effect)
        if effect.offset == 0 and real_significant:
            simultaneous.append(effect)

    lines = ["", "## Bottom line", ""]
    if not robust_leads:
        lines.append(
            "- No positive-offset arm passes the joint nominal, placebo-discordance, "
            "and boundary-guarded criteria. This scan therefore provides no statistically "
            "defensible evidence that VADER sentiment leads later market or cricket intervals."
        )
    else:
        names = ", ".join(f"{effect.target_key} +{effect.offset}" for effect in robust_leads)
        lines.append(f"- Robust positive-offset associations remain for: {names}.")
    if nominal_reactions:
        lines.append(
            "- The strongest directed signal is nominal rather than confirmatory: "
            + ", ".join(
                f"{effect.target_label} at {effect.offset:+d}" for effect in nominal_reactions
            )
            + " remains after Holm correction, but adjacent-boundary timing cannot survive "
            "the uncertainty guard."
        )
    if simultaneous:
        lines.append(
            "- Same-interval associations are visible, especially for market revision and wickets, "
            "but simultaneity is explicitly unordered and cannot distinguish reaction from anticipation."
        )
    lines.append(
        "- Because quote provenance and adjacent-interval ordering are unresolved, the causal "
        "lead/lag estimand is inconclusive in this corpus; this is not proof that sentiment is noise."
    )
    lines.append("")
    return lines


def markdown_report(evaluation: LeadLagEvaluation) -> str:
    support = evaluation.support
    exact_share = support["exact_boundary_odds_share"]
    exact_text = "—" if exact_share is None else f"{exact_share:.1%}"
    lines = [
        "# Frozen-corpus VADER lead/lag/placebo scan — 2026-12-02",
        "",
        (
            "Status: **exploratory and not confirmatory**. This scan measures "
            "interval-resolution associations only; it does not identify causality "
            "or executable predictive value."
        ),
        "",
        "## Method",
        "",
        (
            "- Sentiment: offline VADER plus cricket lexicon, team-A mean minus "
            "team-B mean, with no retrospective upvote weighting."
        ),
        (
            "- Rows: frozen point-in-time intervals; comments outside their half-open "
            "windows are quarantined; pregame and terminal-censored intervals are excluded."
        ),
        (
            "- Targets: same-interval team-A-favorable runs, team-A-favorable wickets, "
            "and boundary-stamped de-vigged market revisions."
        ),
        (
            "- Offsets: negative means the target interval precedes sentiment "
            "(reaction direction), zero is explicitly simultaneous, and positive means "
            "the target follows sentiment (leading direction)."
        ),
        (
            "- Effect size: within-match Pearson correlation, averaged over match clusters. "
            "Bootstrap intervals resample matches; sign-flip p-values use match-level effects; "
            "Holm correction covers the 15 real target/offset arms."
        ),
        (
            "- Placebo: sentiment values use quarter/half/three-quarter circular rotations "
            "within each match while in-scope timestamps and targets remain fixed. A rotated pair is "
            "discarded when its sentiment value originated in the target interval itself, so the placebo "
            "cannot reuse a genuine same-interval pairing. The placebo-adjusted estimand is the matched "
            "real-minus-placebo correlation difference."
        ),
        (
            "- Timestamp uncertainty: adjacent intervals sharing a boundary are counted as "
            "contiguous. The nominal scan retains them because the estimand is interval-level; "
            "a guarded sensitivity drops them rather than pretending exact boundary ordering."
        ),
        (
            "- Chronological evaluation: expanding train/validation/test walk-forward blocks "
            "over whole matches. Because the scan is unfitted, train/validation do not alter "
            "coefficients; the pooled test union is a temporal holdout/stability sample, "
            "not model confirmation."
        ),
        "",
        "## Corpus support",
        "",
        "| Quantity | Count |",
        "|---|---:|",
        f"| Match files | {support['match_files']} |",
        f"| Structurally usable matches | {support['usable_matches']} |",
        f"| Walk-forward test matches pooled | {support['walkforward_test_matches']} |",
        f"| Interval rows in usable matches | {support['interval_rows']} |",
        f"| In-scope rows after pregame/terminal exclusions | {support['in_scope_rows']} |",
        f"| Terminal intervals censored | {support['terminal_intervals_censored']} |",
        f"| Point-in-time comments used in usable matches | {support['comments_used']} |",
        f"| Comments quarantined in usable matches | {support['comments_quarantined']} |",
        (
            f"| Raw comments outside windows before match exclusion | "
            f"{support['raw_comments_outside_windows']}/{support['raw_comments']} |"
        ),
        f"| Rows with minimum two-team sentiment volume | {support['rows_with_minimum_sentiment']} |",
        (
            f"| Boundary-exact odds stamps | {support['exact_boundary_odds']}"
            f"/{support['boundary_opportunities']} ({exact_text}) |"
        ),
        f"| Rows with a boundary market revision | {support['rows_with_market_revision']} |",
        f"| Rows with signed cricket events | {support['rows_with_cricket_events']} |",
        "",
    ]
    if support["excluded_matches"]:
        lines.extend([
            "Structurally excluded matches: "
            + ", ".join(sorted(support["excluded_matches"], key=int))
            + ". They are not repaired or silently included.",
            "",
        ])
    lines.extend([
        "## Results",
        "",
        (
            "Effects are mean within-match correlations. Positive market/run/wicket targets "
            "are favorable to team A. CIs are match-cluster bootstrap intervals."
        ),
        "",
        (
            "| Target | Offset | Direction | Matches | Pairs | Effect [CI] | Holm p | "
            "Placebo effect | Real−placebo [CI] | Guarded effect [CI] | Interpretation |"
        ),
        "|---|---:|---|---:|---:|---|---:|---:|---:|---|---|",
    ])
    for effect in evaluation.effects:
        ci = f"{_fmt(effect.mean_effect)} [{_fmt(effect.ci_lower)}, {_fmt(effect.ci_upper)}]"
        delta_ci = (
            f"{_fmt(effect.placebo_adjusted_mean)} "
            f"[{_fmt(effect.placebo_adjusted_ci_lower)}, {_fmt(effect.placebo_adjusted_ci_upper)}]"
        )
        guarded_ci = (
            "—"
            if effect.offset == 0
            else (
                f"{_fmt(effect.guarded_mean_effect)} "
                f"[{_fmt(effect.guarded_ci_lower)}, {_fmt(effect.guarded_ci_upper)}]"
            )
        )
        lines.append(
            f"| {effect.target_label} | {effect.offset:+d} | {effect.direction} | "
            f"{effect.n_matches} | {effect.n_pairs} | {ci} | {_fmt_p(effect.p_value_holm)} | "
            f"{_fmt(effect.placebo_mean_effect)} | {delta_ci} | {guarded_ci} | {effect.interpretation} |"
        )
    lines.extend(_bottom_line(evaluation.effects))
    lines.extend([
        "",
        "## Walk-forward stability",
        "",
        (
            "Each fold uses an expanding train prefix, the next validation block, and a later "
            "non-overlapping test block. Entries below summarize only the sign/count of "
            "estimable fold-level mean effects; full fold values are in the JSON artifact."
        ),
        "",
        "| Target | Offset | Folds estimable | Positive fold means | Negative fold means | Mean of fold means |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for target_key in TARGET_LABELS:
        for offset in evaluation.config["offsets"]:
            values = []
            for fold in evaluation.walk_forward:
                arm = next(
                    row for row in fold.arms if row.target_key == target_key and row.offset == offset
                )
                if arm.mean_effect is not None:
                    values.append(arm.mean_effect)
            fold_mean = "—" if not values else f"{mean(values):+.4f}"
            lines.append(
                f"| {TARGET_LABELS[target_key]} | {offset:+d} | {len(values)}/{len(evaluation.walk_forward)} | "
                f"{sum(value > 0 for value in values)} | {sum(value < 0 for value in values)} | {fold_mean} |"
            )
    lines.extend([
        "",
        "## Interpretation guardrails",
        "",
        (
            "- A positive lag/reaction association is evidence of a reaction pattern only "
            "descriptively; it does not prove which event caused which comment."
        ),
        (
            "- A positive lead association is not evidence of causal or tradable foresight "
            "unless it is robust, placebo-discordant, and survives market/cricket controls "
            "in a provenance-valid dataset."
        ),
        (
            "- Same-interval estimates are simultaneity diagnostics. They must never be "
            "described as leading or lagging evidence."
        ),
        "- Wide intervals or insufficient cluster support are inconclusive, not negative proof.",
        "",
        "## Warnings",
        "",
    ])
    lines.extend(f"- {warning}" for warning in evaluation.warnings)
    lines.extend([
        "",
        "## Limitations",
        "",
        (
            "1. Odds prints are almost always exactly synchronized to interval boundaries and "
            "`last_update` is not archived receipt/publication proof, so market timing "
            "uncertainty is unbounded rather than merely one resolution bin."
        ),
        (
            "2. Ball `updated_at` is an update/visibility proxy, not a verified event time; "
            "late correction rows can distort event alignment and terminal censoring."
        ),
        (
            "3. Timestamps are naive local wall times; matches 32, 68, 69, and 71 have "
            "irreconcilable interval-date structure and are excluded rather than repaired. "
            "Adjacent-offset guarded estimates additionally collapse because contiguous interval "
            "boundaries cannot establish exact ordering."
        ),
        (
            "4. Team attribution is lexical and cannot reliably handle sarcasm, player-team "
            "ambiguity, or match-neutral text."
        ),
        (
            "5. The signed run/wicket targets are crude orientations, not win-probability "
            "event values; they do not control for chase state, wickets in hand, or innings transitions."
        ),
        (
            "6. Associations are unadjusted for time-varying market and cricket state. This scan "
            "is therefore a lead/lag diagnostic, not the incremental predictive estimand in "
            "the walk-forward proper-score evaluation."
        ),
        (
            "7. One season, missing matches 63/66/70, no playing-XI data, retrospective Reddit "
            "collection artifacts, and possible selection bias remain unresolved."
        ),
        "",
        "## Machine-readable output",
        "",
        (
            "The complete arm diagnostics, exclusions, fold assignments, and assumptions are "
            "stored in the sibling JSON artifact."
        ),
    ])
    return "\n".join(lines) + "\n"


def write_leadlag_reports(
    evaluation: LeadLagEvaluation,
    output_dir: str | Path,
    *,
    stem: str,
) -> dict[str, Path]:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / f"{stem}.json"
    md_path = target / f"{stem}.md"
    stored_json = write_artifact_text(json_path, json.dumps(evaluation_payload(evaluation), indent=2) + "\n")
    md_path.write_text(markdown_report(evaluation), encoding="utf-8")
    return {"json": stored_json, "markdown": md_path}
