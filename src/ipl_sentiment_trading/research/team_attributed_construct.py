"""Construct validation for explicit team-attributed Reddit sentiment.

This module tests a narrower measurement construct than aggregate VADER:
comments that explicitly mention exactly one canonical IPL team.  Attribution is
only textual mention attribution.  It is not authorship, fan identity, or
supporter-intent inference.  The signed-affect interpretation is an explicit
measurement assumption: positive VADER affect in a team-only comment is treated
as affect toward/about that team and negative affect as affect
against/concerning that team.  That assumption is tested descriptively through
ball-event responses before any prediction is contemplated.

Everything here is offline and uses the frozen corpus only.  Event windows are
pre/post causal ball-visibility reactions, not causal identification.
"""

from __future__ import annotations

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Any, Literal

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
from ipl_sentiment_trading.corpus.loader import available_match_ids, data_root, load_match
from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.domain.models import CorpusMatch, RawBall
from ipl_sentiment_trading.eval.corpus import terminal_ball_update_time
from ipl_sentiment_trading.eval.stats import cluster_mean_inference, holm_adjusted_pvalues
from ipl_sentiment_trading.sentiment.construct import (
    OfflineVaderScorer,
    classify_text,
    conservative_team_patterns,
    direction_category,
)

SCHEMA_VERSION = "team-attributed-sentiment-construct/v1"
EVENT_TYPES = ("boundary", "wicket", "quiet_control", "terminal")
DIRECTION_CATEGORIES = ("team_a_only", "team_b_only", "both", "neither")
CLEAN_QUARANTINE_FLAGS = (
    "deletion_marker",
    "very_short",
    "non_informative",
    "contains_url",
    "stream_spam",
    "exact_duplicate_extra",
)
EVENT_VARIANTS = ("all_attributed", "clean_attributed")
TEAM_TARGETS = ("batting_team", "bowling_team", "event_differential")

# This is fixed before looking at corpus results.  Quiet and terminal rows are
# negative/comparison controls, not validation hypotheses.  Raw aggregate VADER
# is likewise a comparison measurement because the prior audit already found it
# construct-invalid as a team/outcome feature.
VALIDATION_HYPOTHESES: tuple[dict[str, Any], ...] = tuple(
    {
        "hypothesis_id": f"{event_type}__{variant}__{target}",
        "event_type": event_type,
        "variant": variant,
        "target": target,
        "expected_sign": expected_sign,
    }
    for event_type, target_signs in (
        ("boundary", {"batting_team": 1, "bowling_team": -1, "event_differential": 1}),
        ("wicket", {"batting_team": -1, "bowling_team": 1, "event_differential": -1}),
    )
    for variant in EVENT_VARIANTS
    for target, expected_sign in target_signs.items()
)

VALIDATION_CRITERIA = {
    "direction": "match-cluster mean response must have the predeclared event-specific sign",
    "inference": "Holm-adjusted two-sided sign-flip p-value below 0.05 within the 12-hypothesis event family",
    "coverage": "at least one valid event-window row, one match cluster, and one relevant window-comment observation",
    "negative_controls": (
        "the event-arm mean multiplied by its predeclared expected sign must exceed the corresponding "
        "quiet-window and terminal/post-result control means multiplied by that same sign; this is a "
        "deterministic descriptive comparison, not a causal test"
    ),
}


@dataclass(frozen=True)
class TeamAttributedConstructConfig:
    min_window_comments: int = 3
    min_team_window_comments: int = 1
    event_window_seconds: int = 180
    bootstrap_replicates: int = 1000
    confidence_level: float = 0.95
    seed: int = 20261202


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(sep=" ") if value is not None else None


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(value, digits)


def _mean(values: Iterable[float]) -> float | None:
    rows = list(values)
    return mean(rows) if rows else None


def _share(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def canonical_alphabetical_orientation(team_a: str, team_b: str) -> tuple[str, str]:
    """Return canonical alphabetical A/B orientation used for all differentials."""

    canonical = sorted({canonicalize_team(team_a) or team_a, canonicalize_team(team_b) or team_b})
    if len(canonical) != 2:
        raise ValueError("team attribution requires two distinct teams")
    return canonical[0], canonical[1]


def orientation_for_match(match: CorpusMatch) -> tuple[str, str]:
    return canonical_alphabetical_orientation(match.summary.team_a.name, match.summary.team_b.name)


def quality_quarantined(flags: dict[str, bool]) -> bool:
    """Whether text is excluded from the clean variant under the fixed quarantine."""

    return any(bool(flags.get(flag, False)) for flag in CLEAN_QUARANTINE_FLAGS)


def _refresh_measurement_fields(record: dict[str, Any]) -> None:
    exact_one = record["direction"] in {"team_a_only", "team_b_only"}
    record["exact_one_team"] = exact_one
    record["clean_text"] = bool(record["scorable"]) and not quality_quarantined(record["flags"])
    record["all_attributed"] = exact_one and bool(record["scorable"])
    record["clean_attributed"] = exact_one and record["clean_text"]
    record["quality_quarantined"] = bool(record["scorable"]) and quality_quarantined(record["flags"])
    record["quality_quarantined_attributed"] = record["all_attributed"] and not record["clean_text"]


def prepare_match_records(match: CorpusMatch, scorer: OfflineVaderScorer) -> list[dict[str, Any]]:
    """Flatten comments and attach conservative attribution/quality measurements.

    Exact duplicates are quarantined only after the first occurrence in frozen
    corpus order.  The first occurrence remains in the clean variant, preserving
    a transparent denominator rather than deleting the whole duplicate class.
    """

    alpha_a, alpha_b = orientation_for_match(match)
    patterns = conservative_team_patterns(alpha_a, alpha_b)
    records: list[dict[str, Any]] = []
    for interval_index, interval in enumerate(match.intervals):
        for comment_index, comment in enumerate(interval.comments):
            quality = classify_text(comment.text)
            scorable = bool(quality["scorable"])
            record = {
                "match_id": match.summary.match_id,
                "interval_index": interval_index,
                "comment_index": comment_index,
                "timestamp": comment.timestamp,
                "normalized": quality["normalized"],
                "direction": direction_category(comment.text, patterns),
                "scorable": scorable,
                "in_window": interval.start_time <= comment.timestamp < interval.end_time,
                "flags": dict(quality["flags"]),
                "raw_vader": scorer.raw_score(comment.text) if scorable else None,
            }
            records.append(record)

    occurrence: Counter[str] = Counter()
    for record in records:
        normalized = record["normalized"]
        record["flags"]["exact_duplicate_member"] = False
        record["flags"]["exact_duplicate_extra"] = False
        occurrence[normalized] += 1
    group_sizes = Counter(record["normalized"] for record in records)
    occurrence = Counter()
    for record in records:
        normalized = record["normalized"]
        group_size = group_sizes[normalized]
        record["flags"]["exact_duplicate_member"] = group_size > 1
        record["flags"]["exact_duplicate_extra"] = group_size > 1 and occurrence[normalized] > 0
        occurrence[normalized] += 1
        _refresh_measurement_fields(record)
    return records


def _variant_summary(rows: list[dict[str, Any]], predicate: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    selected = [record for record in rows if predicate(record)]
    a_rows = [record for record in selected if record["direction"] == "team_a_only"]
    b_rows = [record for record in selected if record["direction"] == "team_b_only"]
    a_mean = _mean(float(record["raw_vader"]) for record in a_rows)
    b_mean = _mean(float(record["raw_vader"]) for record in b_rows)
    return {
        "n": len(selected),
        "team_a_n": len(a_rows),
        "team_b_n": len(b_rows),
        "team_a_mean": _round(a_mean),
        "team_b_mean": _round(b_mean),
        "differential_a_minus_b": _round(None if a_mean is None or b_mean is None else a_mean - b_mean),
        "both_sides_covered": bool(a_rows and b_rows),
    }


def _plain_stratum_summary(rows: list[dict[str, Any]], predicate: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    selected = [record for record in rows if predicate(record)]
    return {
        "n": len(selected),
        "mean_raw_vader": _round(_mean(float(record["raw_vader"]) for record in selected)),
    }


def summarize_comment_window(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate one comment window without dropping denominator information."""

    scorable = [record for record in rows if record["scorable"]]
    return {
        "total_comments": len(rows),
        "scorable_comments": len(scorable),
        "raw_vader_mean": _round(_mean(float(record["raw_vader"]) for record in scorable)),
        "all_attributed": _variant_summary(rows, lambda record: bool(record["all_attributed"])),
        "clean_attributed": _variant_summary(rows, lambda record: bool(record["clean_attributed"])),
        "quality_quarantined_attributed": _variant_summary(
            rows,
            lambda record: bool(record["quality_quarantined_attributed"]),
        ),
        "both_team": _plain_stratum_summary(
            scorable,
            lambda record: record["direction"] == "both",
        ),
        "unattributed": _plain_stratum_summary(
            scorable,
            lambda record: record["direction"] == "neither",
        ),
        "quality_quarantined": _plain_stratum_summary(
            scorable,
            lambda record: bool(record["quality_quarantined"]),
        ),
        "direction_counts": {
            key: sum(1 for record in rows if record["direction"] == key) for key in DIRECTION_CATEGORIES
        },
    }


def aggregate_intervals(
    match: CorpusMatch,
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Per-interval team-A/B means, coverage counts, and canonical differentials."""

    alpha_a, alpha_b = orientation_for_match(match)
    terminal = terminal_ball_update_time(match)
    rows = []
    for interval_index, interval in enumerate(match.intervals):
        interval_records = [record for record in records if record["interval_index"] == interval_index]
        eligible = [record for record in interval_records if record["in_window"]]
        summary = summarize_comment_window(eligible)
        rows.append(
            {
                "match_id": match.summary.match_id,
                "interval_index": interval_index,
                "interval_name": interval.name,
                "start_time": _iso(interval.start_time),
                "end_time": _iso(interval.end_time),
                "is_pregame": interval.is_pregame,
                "is_innings_break": interval.is_innings_break,
                "terminal_censored": terminal is not None and interval.end_time >= terminal,
                "stored_comments": len(interval_records),
                "in_window_comments": len(eligible),
                "outside_window_comments": len(interval_records) - len(eligible),
                "orientation_team_a": alpha_a,
                "orientation_team_b": alpha_b,
                **summary,
            }
        )
    return rows


def _event_sort_key(ball: RawBall) -> tuple[float, str]:
    return (ball.ball, ball.score.name)


def causal_team_event_rows(match: CorpusMatch) -> list[dict[str, Any]]:
    """Causal visibility rows with batting/bowling team orientation.

    A ball is visible only when every prior canonical ball is visible; this is
    deliberately conservative when updated_at values are non-monotonic.
    """

    alpha_a, alpha_b = orientation_for_match(match)
    ordered = canonical_ball_order(match.balls)
    timestamped_indices = [index for index, ball in enumerate(ordered) if ball.updated_at is not None]
    terminal_index = timestamped_indices[-1] if timestamped_indices else None
    rows: list[dict[str, Any]] = []
    latest: datetime | None = None
    for index, ball in enumerate(ordered):
        updated = ball.updated_at
        if updated is None:
            continue
        if latest is None or updated > latest:
            latest = updated
        visible_at = latest
        wicket = bool(ball.score.is_wicket or ball.score.out)
        boundary = bool(ball.score.four or ball.score.six)
        terminal = index == terminal_index
        if terminal:
            event_type = "terminal"
        elif wicket and not boundary:
            event_type = "wicket"
        elif boundary and not wicket:
            event_type = "boundary"
        elif not wicket and not boundary and ball.score.ball and ball.score.runs <= 1:
            event_type = "quiet_control"
        else:
            event_type = "mixed_or_other"
        batting_team = canonicalize_team(ball.name) or ball.name
        bowling_team = None
        if batting_team == alpha_a:
            bowling_team = alpha_b
        elif batting_team == alpha_b:
            bowling_team = alpha_a
        rows.append(
            {
                "sequence_index": index,
                "event_type": event_type,
                "updated_at": updated,
                "causal_visible_at": visible_at,
                "terminal": terminal,
                "wicket": wicket,
                "boundary": boundary,
                "runs": ball.score.runs,
                "batting_team": batting_team,
                "bowling_team": bowling_team,
                "sort_key": _event_sort_key(ball),
            }
        )
    return rows


def _window_slice(records: list[dict[str, Any]], times: list[datetime], start: datetime, end: datetime):
    left = bisect_left(times, start)
    right = bisect_left(times, end)
    return records[left:right]


def _delta(pre: float | None, post: float | None) -> float | None:
    return None if pre is None or post is None else post - pre


def _direction_for_team(team: str | None, alpha_a: str, alpha_b: str) -> str | None:
    if team == alpha_a:
        return "team_a_only"
    if team == alpha_b:
        return "team_b_only"
    return None


def _team_mean_key(direction: str | None) -> str | None:
    if direction == "team_a_only":
        return "team_a_mean"
    if direction == "team_b_only":
        return "team_b_mean"
    return None


def _team_n_key(direction: str | None) -> str | None:
    if direction == "team_a_only":
        return "team_a_n"
    if direction == "team_b_only":
        return "team_b_n"
    return None


def _coverage_valid(
    pre: dict[str, Any],
    post: dict[str, Any],
    variant: str,
    target: str,
    *,
    batting_direction: str | None,
    bowling_direction: str | None,
    minimum: int,
) -> bool:
    if target == "batting_team":
        key = _team_n_key(batting_direction)
    elif target == "bowling_team":
        key = _team_n_key(bowling_direction)
    else:
        key = None
    if key is not None:
        return pre[variant][key] >= minimum and post[variant][key] >= minimum
    return all(
        pre[variant][side_key] >= minimum and post[variant][side_key] >= minimum
        for side_key in ("team_a_n", "team_b_n")
    )


def _add_event_derived_metrics(
    row: dict[str, Any],
    *,
    alpha_a: str,
    alpha_b: str,
    minimum: int,
) -> None:
    pre = row["pre_window"]
    post = row["post_window"]
    batting_direction = _direction_for_team(row["batting_team"], alpha_a, alpha_b)
    bowling_direction = _direction_for_team(row["bowling_team"], alpha_a, alpha_b)
    row["orientation"] = {
        "canonical_team_a": alpha_a,
        "canonical_team_b": alpha_b,
        "batting_direction": batting_direction,
        "bowling_direction": bowling_direction,
    }
    row["raw_vader_delta"] = _round(_delta(pre["raw_vader_mean"], post["raw_vader_mean"]))
    row["raw_coverage_valid"] = pre["scorable_comments"] > 0 and post["scorable_comments"] > 0

    for prefix, variant in (
        ("all", "all_attributed"),
        ("clean", "clean_attributed"),
        ("quality", "quality_quarantined_attributed"),
    ):
        batting_mean_key = _team_mean_key(batting_direction)
        bowling_mean_key = _team_mean_key(bowling_direction)
        batting_delta = None
        bowling_delta = None
        if batting_mean_key is not None:
            batting_delta = _delta(pre[variant][batting_mean_key], post[variant][batting_mean_key])
        if bowling_mean_key is not None:
            bowling_delta = _delta(pre[variant][bowling_mean_key], post[variant][bowling_mean_key])
        canonical_diff_delta = _delta(
            pre[variant]["differential_a_minus_b"],
            post[variant]["differential_a_minus_b"],
        )
        diff_delta = canonical_diff_delta
        if diff_delta is not None and row["batting_team"] == alpha_b:
            diff_delta = -diff_delta
        row[f"{prefix}_batting_team_delta"] = _round(batting_delta)
        row[f"{prefix}_bowling_team_delta"] = _round(bowling_delta)
        row[f"{prefix}_event_differential_delta"] = _round(diff_delta)
        row[f"{prefix}_batting_team_coverage_valid"] = _coverage_valid(
            pre,
            post,
            variant,
            "batting_team",
            batting_direction=batting_direction,
            bowling_direction=bowling_direction,
            minimum=minimum,
        )
        row[f"{prefix}_bowling_team_coverage_valid"] = _coverage_valid(
            pre,
            post,
            variant,
            "bowling_team",
            batting_direction=batting_direction,
            bowling_direction=bowling_direction,
            minimum=minimum,
        )
        row[f"{prefix}_event_differential_coverage_valid"] = _coverage_valid(
            pre,
            post,
            variant,
            "event_differential",
            batting_direction=batting_direction,
            bowling_direction=bowling_direction,
            minimum=minimum,
        )
        row[f"{prefix}_canonical_differential_delta"] = _round(canonical_diff_delta)
        if row["event_type"] in {"boundary", "wicket"}:
            event_expected = 1 if row["event_type"] == "boundary" else -1
            canonical_expected = event_expected if row["batting_team"] == alpha_a else -event_expected
        else:
            event_expected = 0
            canonical_expected = 0
        row[f"{prefix}_expected_event_differential_sign"] = event_expected
        row[f"{prefix}_expected_canonical_differential_sign"] = canonical_expected

    for target, stratum in (
        ("both_team", "both_team"),
        ("unattributed", "unattributed"),
        ("quality_quarantined", "quality_quarantined"),
    ):
        row[f"{target}_delta"] = _round(_delta(pre[stratum]["mean_raw_vader"], post[stratum]["mean_raw_vader"]))
        row[f"{target}_coverage_valid"] = pre[stratum]["n"] > 0 and post[stratum]["n"] > 0


def ball_centered_team_event_reactions(
    match: CorpusMatch,
    records: list[dict[str, Any]],
    *,
    config: TeamAttributedConstructConfig,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Descriptive pre/post causal-visibility reactions by event and stratum."""

    alpha_a, alpha_b = orientation_for_match(match)
    width = timedelta(seconds=config.event_window_seconds)
    eligible = sorted((record for record in records if record["in_window"]), key=lambda record: record["timestamp"])
    times = [record["timestamp"] for record in eligible]
    scorable = [record for record in eligible if record["scorable"]]
    scorable_times = [record["timestamp"] for record in scorable]
    terminal = terminal_ball_update_time(match)
    preterminal = [record for record in eligible if terminal is None or record["timestamp"] < terminal]
    preterminal_times = [record["timestamp"] for record in preterminal]
    preterminal_scorable = [record for record in preterminal if record["scorable"]]
    preterminal_scorable_times = [record["timestamp"] for record in preterminal_scorable]
    events = causal_team_event_rows(match)
    major_event_times = [
        (row["sequence_index"], row["causal_visible_at"])
        for row in events
        if row["event_type"] in {"wicket", "boundary"} and not row["terminal"]
    ]
    pairs: list[dict[str, Any]] = []
    exclusions: Counter[str] = Counter()
    candidates: Counter[str] = Counter()
    last_selected_quiet: datetime | None = None

    def build_row(event: dict[str, Any], *, terminal_arm: bool = False) -> dict[str, Any] | None:
        visible_at = event["causal_visible_at"]
        source_rows = eligible if terminal_arm else preterminal
        source_times = times if terminal_arm else preterminal_times
        source_scorable = scorable if terminal_arm else preterminal_scorable
        source_scorable_times = scorable_times if terminal_arm else preterminal_scorable_times
        pre = _window_slice(source_rows, source_times, visible_at - width, visible_at)
        post = _window_slice(source_rows, source_times, visible_at, visible_at + width)
        pre_scorable = _window_slice(source_scorable, source_scorable_times, visible_at - width, visible_at)
        post_scorable = _window_slice(source_scorable, source_scorable_times, visible_at, visible_at + width)
        if len(pre_scorable) < config.min_window_comments or len(post_scorable) < config.min_window_comments:
            exclusions[f"{event['event_type']}:insufficient_window_comments"] += 1
            return None
        row = {
            "match_id": match.summary.match_id,
            "event_index": event["sequence_index"],
            "event_type": event["event_type"],
            "causal_visible_at": _iso(visible_at),
            "updated_at": _iso(event["updated_at"]),
            "batting_team": event["batting_team"],
            "bowling_team": event["bowling_team"],
            "window_seconds": config.event_window_seconds,
            "isolated_from_wicket_boundary_events": not terminal_arm,
            "terminal_censoring_applied": not terminal_arm,
            "post_window_is_post_result": terminal_arm,
            "pre_window": summarize_comment_window(pre),
            "post_window": summarize_comment_window(post),
            "pre_scorable_comments": len(pre_scorable),
            "post_scorable_comments": len(post_scorable),
        }
        _add_event_derived_metrics(
            row,
            alpha_a=alpha_a,
            alpha_b=alpha_b,
            minimum=config.min_team_window_comments,
        )
        return row

    for event in events:
        event_type = event["event_type"]
        if event_type not in {"wicket", "boundary", "quiet_control"}:
            continue
        candidates[event_type] += 1
        visible_at = event["causal_visible_at"]
        if terminal is not None and visible_at + width >= terminal:
            exclusions[f"{event_type}:post_window_crosses_terminal_censor"] += 1
            continue
        isolated = all(
            abs((other_time - visible_at).total_seconds()) >= width.total_seconds()
            for other_index, other_time in major_event_times
            if other_index != event["sequence_index"]
        )
        if (
            event_type == "quiet_control"
            and last_selected_quiet is not None
            and abs((visible_at - last_selected_quiet).total_seconds()) < 2 * width.total_seconds()
        ):
            exclusions["quiet_control:overlaps_selected_quiet_control"] += 1
            continue
        if not isolated:
            exclusions[f"{event_type}:not_isolated_from_major_event"] += 1
            continue
        row = build_row(event)
        if row is not None:
            pairs.append(row)
            if event_type == "quiet_control":
                last_selected_quiet = visible_at

    if terminal is not None:
        terminal_events = [event for event in events if event["terminal"]]
        candidates["terminal"] += 1
        if terminal_events:
            terminal_row = build_row(terminal_events[-1], terminal_arm=True)
            if terminal_row is not None:
                pairs.append(terminal_row)
        else:
            exclusions["terminal:no_terminal_event_row"] += 1

    diagnostics = {
        "candidate_events": dict(candidates),
        "exclusions": dict(exclusions),
        "event_window_seconds": config.event_window_seconds,
        "minimum_scorable_comments_per_window": config.min_window_comments,
        "minimum_team_window_comments": config.min_team_window_comments,
        "terminal_censoring_proxy": _iso(terminal),
    }
    return pairs, diagnostics


def audit_match_team_attributed_construct(
    match: CorpusMatch,
    *,
    config: TeamAttributedConstructConfig | None = None,
    scorer: OfflineVaderScorer | None = None,
) -> dict[str, Any]:
    cfg = config or TeamAttributedConstructConfig()
    scorer = scorer or OfflineVaderScorer()
    alpha_a, alpha_b = orientation_for_match(match)
    records = prepare_match_records(match, scorer)
    intervals = aggregate_intervals(match, records)
    event_pairs, event_diagnostics = ball_centered_team_event_reactions(match, records, config=cfg)
    stored_direction = Counter(record["direction"] for record in records)
    in_window_direction = Counter(record["direction"] for record in records if record["in_window"])
    in_window = [record for record in records if record["in_window"]]
    quality_counts = {
        flag: sum(1 for record in records if record["flags"].get(flag, False)) for flag in CLEAN_QUARANTINE_FLAGS
    }
    return {
        "match_id": match.summary.match_id,
        "team_a": match.summary.team_a.name,
        "team_b": match.summary.team_b.name,
        "orientation_team_a": alpha_a,
        "orientation_team_b": alpha_b,
        "winner": match.summary.winner,
        "stored_comments": len(records),
        "in_window_comments": len(in_window),
        "outside_window_comments": len(records) - len(in_window),
        "scorable_in_window_comments": sum(1 for record in in_window if record["scorable"]),
        "directionality": {
            "stored_counts": {key: stored_direction.get(key, 0) for key in DIRECTION_CATEGORIES},
            "in_window_counts": {key: in_window_direction.get(key, 0) for key in DIRECTION_CATEGORIES},
        },
        "measurement_counts": {
            "all_attributed_in_window": sum(1 for record in in_window if record["all_attributed"]),
            "clean_attributed_in_window": sum(1 for record in in_window if record["clean_attributed"]),
            "quality_quarantined_attributed_in_window": sum(
                1 for record in in_window if record["quality_quarantined_attributed"]
            ),
            "quality_quarantined_in_window": sum(1 for record in in_window if record["quality_quarantined"]),
        },
        "clean_quality_exclusion_counts": quality_counts,
        "terminal_censoring_proxy": _iso(terminal_ball_update_time(match)),
        "intervals": intervals,
        "event_pairs": event_pairs,
        "event_diagnostics": event_diagnostics,
    }


_WORKER_SCORER: OfflineVaderScorer | None = None


def _worker_scorer() -> OfflineVaderScorer:
    global _WORKER_SCORER
    if _WORKER_SCORER is None:
        _WORKER_SCORER = OfflineVaderScorer()
    return _WORKER_SCORER


def _team_construct_worker(task) -> dict[str, Any]:
    match_id, root, config = task
    try:
        return audit_match_team_attributed_construct(
            load_match(match_id, root=root),
            config=config,
            scorer=_worker_scorer(),
        )
    except Exception as exc:
        raise RuntimeError(f"failed team-attributed construct audit for match {match_id}") from exc


def _cluster_payload(values: list[float], *, seed: int, config: TeamAttributedConstructConfig) -> dict[str, Any]:
    if not values:
        return {
            "n_clusters": 0,
            "mean": None,
            "ci_lower": None,
            "ci_upper": None,
            "confidence_level": config.confidence_level,
            "bootstrap_replicates": config.bootstrap_replicates,
            "p_value": None,
            "positive_share": None,
            "negative_share": None,
        }
    inference = cluster_mean_inference(
        values,
        bootstrap_replicates=config.bootstrap_replicates,
        confidence_level=config.confidence_level,
        seed=seed,
    )
    return {
        "n_clusters": inference.n_clusters,
        "mean": _round(inference.mean_difference),
        "ci_lower": _round(inference.ci_lower),
        "ci_upper": _round(inference.ci_upper),
        "confidence_level": inference.confidence_level,
        "bootstrap_replicates": inference.bootstrap_replicates,
        "p_value": _round(inference.p_value, 6),
        "positive_share": _round(sum(value > 0 for value in values) / len(values)),
        "negative_share": _round(sum(value < 0 for value in values) / len(values)),
    }


def _metric_key(prefix: str, target: str) -> str:
    return f"{prefix}_{target}_delta"


def _coverage_key(prefix: str, target: str) -> str:
    return f"{prefix}_{target}_coverage_valid"


def _coverage_for_row(row: dict[str, Any], metric_key: str) -> bool:
    if metric_key == "raw_vader_delta":
        return bool(row["raw_coverage_valid"])
    for target, key in (
        ("both_team_delta", "both_team_coverage_valid"),
        ("unattributed_delta", "unattributed_coverage_valid"),
        ("quality_quarantined_delta", "quality_quarantined_coverage_valid"),
    ):
        if metric_key == key:
            return bool(row[target])
    for prefix in ("all", "clean", "quality"):
        for target in TEAM_TARGETS:
            if metric_key == _metric_key(prefix, target):
                return bool(row[_coverage_key(prefix, target)])
    return row.get(metric_key) is not None


def _relevant_window_comments(row: dict[str, Any], metric_key: str, when: Literal["pre_window", "post_window"]) -> int:
    window = row[when]
    if metric_key == "raw_vader_delta":
        return int(window["scorable_comments"])
    if metric_key == "both_team_delta":
        return int(window["both_team"]["n"])
    if metric_key == "unattributed_delta":
        return int(window["unattributed"]["n"])
    if metric_key == "quality_quarantined_delta":
        return int(window["quality_quarantined"]["n"])
    for prefix, variant in (
        ("all", "all_attributed"),
        ("clean", "clean_attributed"),
        ("quality", "quality_quarantined_attributed"),
    ):
        for target in TEAM_TARGETS:
            if metric_key != _metric_key(prefix, target):
                continue
            if target == "batting_team":
                direction = row["orientation"]["batting_direction"]
                key = _team_n_key(direction)
                return int(window[variant][key]) if key else 0
            if target == "bowling_team":
                direction = row["orientation"]["bowling_direction"]
                key = _team_n_key(direction)
                return int(window[variant][key]) if key else 0
            return int(window[variant]["team_a_n"] + window[variant]["team_b_n"])
    return 0


def summarize_metric_across_matches(
    pairs: list[dict[str, Any]],
    metric_key: str,
    *,
    seed: int,
    config: TeamAttributedConstructConfig,
) -> dict[str, Any]:
    valid_rows = [row for row in pairs if row.get(metric_key) is not None and _coverage_for_row(row, metric_key)]
    by_match: dict[int, list[float]] = defaultdict(list)
    for row in valid_rows:
        by_match[int(row["match_id"])].append(float(row[metric_key]))
    cluster_values = [mean(values) for _, values in sorted(by_match.items())]
    payload = _cluster_payload(cluster_values, seed=seed, config=config)
    payload.update(
        {
            "valid_event_rows": len(valid_rows),
            "candidate_event_rows": len(pairs),
            "window_comment_observations": sum(
                _relevant_window_comments(row, metric_key, "pre_window")
                + _relevant_window_comments(row, metric_key, "post_window")
                for row in valid_rows
            ),
            "window_comment_observation_note": (
                "pre+post window observations summed over valid event rows; overlapping events "
                "are not distinct comments"
            ),
        }
    )
    return payload


def event_metric_summary(
    match_rows: list[dict[str, Any]],
    *,
    config: TeamAttributedConstructConfig,
) -> dict[str, Any]:
    all_pairs = [pair for match in match_rows for pair in match["event_pairs"]]
    metric_keys = [
        "raw_vader_delta",
        "both_team_delta",
        "unattributed_delta",
        "quality_quarantined_delta",
    ]
    for prefix in ("all", "clean", "quality"):
        metric_keys.extend(_metric_key(prefix, target) for target in TEAM_TARGETS)
        metric_keys.append(f"{prefix}_canonical_differential_delta")
    arms: dict[str, Any] = {}
    for arm_index, event_type in enumerate(EVENT_TYPES):
        pairs = [pair for pair in all_pairs if pair["event_type"] == event_type]
        metrics = {}
        for metric_index, key in enumerate(metric_keys):
            metrics[key] = summarize_metric_across_matches(
                pairs,
                key,
                seed=config.seed + arm_index * 101 + metric_index,
                config=config,
            )
        arms[event_type] = {
            "event_pairs": len(pairs),
            "matches_with_pairs": len({int(pair["match_id"]) for pair in pairs}),
            "metrics": metrics,
        }
    exclusions: Counter[str] = Counter()
    candidates: Counter[str] = Counter()
    for match in match_rows:
        exclusions.update(match["event_diagnostics"].get("exclusions", {}))
        candidates.update(match["event_diagnostics"].get("candidate_events", {}))
    return {
        "design": (
            "Pre/post causal-visibility windows around isolated ball events. These are descriptive reaction tests, "
            "not causal identification: updated_at is visibility/update time, comments can be delayed, and no "
            "supporter intent is inferred. Nonterminal windows crossing the terminal censoring proxy are excluded; "
            "terminal windows are separate post-result controls."
        ),
        "arms": arms,
        "candidate_events": dict(candidates),
        "exclusions": dict(exclusions),
    }


def _direction_aligned(mean_value: float | None, expected_sign: int) -> float | None:
    return None if mean_value is None else mean_value * expected_sign


def evaluate_validation_hypotheses(event_summary: dict[str, Any]) -> dict[str, Any]:
    rows = []
    raw_p_values = []
    for spec in VALIDATION_HYPOTHESES:
        metric_key = _metric_key(
            "all" if spec["variant"] == "all_attributed" else "clean",
            spec["target"],
        )
        metric = event_summary["arms"][spec["event_type"]]["metrics"][metric_key]
        p_value = metric["p_value"]
        raw_p_values.append(1.0 if p_value is None else float(p_value))
        rows.append({**spec, "metric_key": metric_key, "metric": metric})
    adjusted = holm_adjusted_pvalues(raw_p_values)
    evaluations = []
    for row, p_holm in zip(rows, adjusted, strict=True):
        metric = row["metric"]
        mean_value = metric["mean"]
        expected = int(row["expected_sign"])
        correct_direction = mean_value is not None and (mean_value > 0) == (expected > 0) and mean_value != 0
        coverage_nonzero = (
            metric["valid_event_rows"] > 0 and metric["n_clusters"] > 0 and metric["window_comment_observations"] > 0
        )
        quiet_metric = event_summary["arms"]["quiet_control"]["metrics"][row["metric_key"]]
        terminal_metric = event_summary["arms"]["terminal"]["metrics"][row["metric_key"]]
        aligned = _direction_aligned(mean_value, expected)
        quiet_aligned = _direction_aligned(quiet_metric["mean"], expected)
        terminal_aligned = _direction_aligned(terminal_metric["mean"], expected)
        stronger_than_quiet = aligned is not None and quiet_aligned is not None and aligned > quiet_aligned
        stronger_than_terminal = aligned is not None and terminal_aligned is not None and aligned > terminal_aligned
        passed = bool(
            correct_direction and p_holm < 0.05 and coverage_nonzero and stronger_than_quiet and stronger_than_terminal
        )
        evaluations.append(
            {
                **row,
                "p_value_holm": round(p_holm, 6),
                "correct_direction": correct_direction,
                "holm_significant": p_holm < 0.05,
                "coverage_nonzero": coverage_nonzero,
                "direction_aligned_mean": _round(aligned),
                "quiet_control": {
                    "mean": quiet_metric["mean"],
                    "direction_aligned_mean": _round(quiet_aligned),
                    "valid_event_rows": quiet_metric["valid_event_rows"],
                    "n_clusters": quiet_metric["n_clusters"],
                    "window_comment_observations": quiet_metric["window_comment_observations"],
                },
                "terminal_control": {
                    "mean": terminal_metric["mean"],
                    "direction_aligned_mean": _round(terminal_aligned),
                    "valid_event_rows": terminal_metric["valid_event_rows"],
                    "n_clusters": terminal_metric["n_clusters"],
                    "window_comment_observations": terminal_metric["window_comment_observations"],
                },
                "stronger_than_quiet_control": stronger_than_quiet,
                "stronger_than_terminal_control": stronger_than_terminal,
                "passes_predeclared_gate": passed,
            }
        )
    passing = [row["hypothesis_id"] for row in evaluations if row["passes_predeclared_gate"]]
    failure_counts = {
        "wrong_direction": sum(1 for row in evaluations if not row["correct_direction"]),
        "not_holm_significant": sum(1 for row in evaluations if not row["holm_significant"]),
        "zero_coverage": sum(1 for row in evaluations if not row["coverage_nonzero"]),
        "not_stronger_than_quiet": sum(1 for row in evaluations if not row["stronger_than_quiet_control"]),
        "not_stronger_than_terminal": sum(1 for row in evaluations if not row["stronger_than_terminal_control"]),
    }
    return {
        "family_method": "Holm correction within the fixed 12-hypothesis team-aware event-validation family",
        "empty_tests_are_conservatively_assigned_p1": True,
        "criteria": VALIDATION_CRITERIA,
        "hypotheses": evaluations,
        "passing_hypotheses": passing,
        "gate_passed": bool(passing),
        "failure_counts_not_mutually_exclusive": failure_counts,
    }


def _interval_coverage_summary(match_rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [row for match in match_rows for row in match["intervals"]]
    inplay = [row for row in rows if not row["is_pregame"] and not row["terminal_censored"]]

    def count_variant(variant: str) -> dict[str, int | float | None]:
        any_team = [row for row in inplay if row[variant]["n"] > 0]
        both = [row for row in inplay if row[variant]["both_sides_covered"]]
        return {
            "inplay_nonterminal_intervals": len(inplay),
            "with_any_attributed_coverage": len(any_team),
            "with_both_side_coverage": len(both),
            "any_coverage_share": _share(len(any_team), len(inplay)),
            "both_side_coverage_share": _share(len(both), len(inplay)),
        }

    return {
        "all_attributed": count_variant("all_attributed"),
        "clean_attributed": count_variant("clean_attributed"),
    }


def build_team_attributed_construct_report(
    *,
    data_dir: str | Path | None = None,
    config: TeamAttributedConstructConfig | None = None,
    jobs: int = 4,
    reproducibility: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or TeamAttributedConstructConfig()
    root = data_root(data_dir)
    ids = available_match_ids(root)
    tasks = [(match_id, root, cfg) for match_id in ids]
    if jobs <= 1:
        match_rows = [_team_construct_worker(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            match_rows = list(pool.map(_team_construct_worker, tasks))
    match_rows.sort(key=lambda row: row["match_id"])

    stored = Counter()
    in_window = Counter()
    measurement_counts: Counter[str] = Counter()
    quality_counts: Counter[str] = Counter()
    totals = Counter()
    for match in match_rows:
        stored.update(match["directionality"]["stored_counts"])
        in_window.update(match["directionality"]["in_window_counts"])
        measurement_counts.update(match["measurement_counts"])
        quality_counts.update(match["clean_quality_exclusion_counts"])
        totals["stored_comments"] += match["stored_comments"]
        totals["in_window_comments"] += match["in_window_comments"]
        totals["outside_window_comments"] += match["outside_window_comments"]
        totals["scorable_in_window_comments"] += match["scorable_in_window_comments"]

    events = event_metric_summary(match_rows, config=cfg)
    validation = evaluate_validation_hypotheses(events)
    gate_passed = bool(validation["gate_passed"])
    zero_comment_matches = [match["match_id"] for match in match_rows if match["stored_comments"] == 0]
    coverage = _interval_coverage_summary(match_rows)

    if gate_passed:
        construct_verdict = "proceed_to_confirmatory_data"
        verdict_reason = (
            "At least one fixed team-aware event-validation hypothesis passed direction, Holm, coverage, and "
            "quiet/terminal control gates. A separate predictive sensitivity is warranted before any stronger claim."
        )
    elif validation["failure_counts_not_mutually_exclusive"]["zero_coverage"] == len(validation["hypotheses"]):
        construct_verdict = "restructure"
        verdict_reason = (
            "No team-aware validation arm had usable coverage. The construct should be restructured or measured "
            "in richer data rather than fitted as a predictive feature."
        )
    else:
        construct_verdict = "control-only"
        verdict_reason = (
            "No team-aware event arm passed the fixed validation gate. Explicit team-attributed VADER may remain "
            "a negative/control measurement, but it is not validated as a predictive team-sentiment construct."
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "offline_only": True,
        "network_or_provider_calls": 0,
        "construct_question": (
            "whether exact-one-team-attributed VADER affect is a team-specific fan-camp measurement construct "
            "with event-consistent responses in the frozen IPL 2024 corpus"
        ),
        "measurement_assumption": (
            "For a comment mentioning exactly one canonical team X, positive VADER affect is treated as affect "
            "toward/about X and negative affect as affect against/concerning X. This is only a measurement "
            "assumption; it does not prove supporter identity, fan-camp membership, or intent."
        ),
        "attribution_policy": (
            "Canonical exact team-name/canonical-variant/official-abbreviation matching only. Primary rows mention "
            "exactly one team; both-team and unattributed comments are excluded from the primary construct and "
            "reported as separate comparison strata. No authors, player names, nicknames, pronouns, slogans, or "
            "noncanonical abbreviations are used."
        ),
        "orientation_policy": (
            "Canonical alphabetical team ordering defines team A and team B for every A−B differential. Event "
            "responses are also reported in batting/bowling orientation so signs do not depend on alphabetical order."
        ),
        "clean_text_policy": {
            "quarantined_flags": list(CLEAN_QUARANTINE_FLAGS),
            "note": (
                "The clean variant quarantines deletion markers, exact duplicates beyond the first "
                "occurrence in frozen corpus order, very short text, URL/stream spam, and non-informative "
                "text. Flags overlap and denominators are retained."
            ),
        },
        "configuration": {
            "min_window_comments": cfg.min_window_comments,
            "min_team_window_comments": cfg.min_team_window_comments,
            "event_window_seconds": cfg.event_window_seconds,
            "bootstrap_replicates": cfg.bootstrap_replicates,
            "confidence_level": cfg.confidence_level,
            "seed": cfg.seed,
        },
        "predeclared_event_validation": validation,
        "reproducibility": reproducibility or {},
        "corpus_summary": {
            "matches_available": len(match_rows),
            "zero_comment_matches": zero_comment_matches,
            "stored_comments": totals["stored_comments"],
            "in_window_comments": totals["in_window_comments"],
            "outside_window_comments": totals["outside_window_comments"],
            "scorable_in_window_comments": totals["scorable_in_window_comments"],
        },
        "attribution_summary": {
            "stored_counts": {key: stored.get(key, 0) for key in DIRECTION_CATEGORIES},
            "in_window_counts": {key: in_window.get(key, 0) for key in DIRECTION_CATEGORIES},
            "in_window_shares": {
                key: _share(in_window.get(key, 0), totals["in_window_comments"]) for key in DIRECTION_CATEGORIES
            },
            "exact_one_team_in_window": in_window.get("team_a_only", 0) + in_window.get("team_b_only", 0),
            "exact_one_team_share": _share(
                in_window.get("team_a_only", 0) + in_window.get("team_b_only", 0),
                totals["in_window_comments"],
            ),
            "measurement_counts": dict(measurement_counts),
            "measurement_shares_of_in_window": {
                key: _share(value, totals["in_window_comments"]) for key, value in sorted(measurement_counts.items())
            },
            "clean_quality_exclusion_counts": dict(quality_counts),
        },
        "interval_coverage": coverage,
        "event_validation": events,
        "predictive_sensitivity": {
            "justified_by_event_validation": gate_passed,
            "implemented": False,
            "result": None,
            "note": (
                "A predictive sensitivity is permitted only because at least one validation arm passed"
                if gate_passed
                else "No predictive sensitivity was implemented because no validation arm passed the fixed gate."
            ),
        },
        "verdict": {
            "team_attributed_construct": construct_verdict,
            "reason": verdict_reason,
            "aggregate_vader_retirement_stands": True,
            "aggregate_vader_use": (
                "negative/control input only; the prior aggregate-construct invalidation is not reinterpreted"
            ),
        },
        "limitations": [
            (
                "Frozen timestamps are naive local wall-clock values; ball updated_at is update/visibility "
                "time, not verified event time."
            ),
            (
                "Comments are top-level only and author identity/history is absent, so explicit team mention "
                "is not proof of supporter intent."
            ),
            (
                "VADER is a lexical affect scorer and can misread cricket terminology, sarcasm, negation, "
                "emoji, and Hinglish."
            ),
            (
                "Comments outside assigned half-open intervals are retained in denominators but excluded "
                "from point-in-time windows."
            ),
            (
                "Event reactions are descriptive associations around causal visibility, not causal "
                "identification or evidence of anticipation."
            ),
            (
                "Terminal-window reactions are post-result diagnostics and are never pooled with in-play "
                "validation evidence."
            ),
            (
                "Window-comment observation denominators count observations within event windows and can "
                "overlap across nearby event rows."
            ),
        ],
        "negative_and_inconclusive_findings_preserved": True,
        "matches": match_rows,
    }


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{100 * value:.1f}%"


def render_team_attributed_construct_markdown(report: dict[str, Any]) -> str:
    attribution = report["attribution_summary"]
    validation = report["predeclared_event_validation"]
    event_validation = report["event_validation"]
    lines = [
        "# Explicit team-attributed sentiment construct validation",
        "",
        (
            "Offline validation in the frozen IPL 2024 corpus. Event responses are descriptive reaction "
            "tests, not causal identification."
        ),
        "",
        "## Bottom line",
        "",
        f"- Team-attributed construct verdict: **{report['verdict']['team_attributed_construct']}**.",
        f"- {report['verdict']['reason']}",
        "- Aggregate VADER retirement stands: it remains a negative/control input only.",
        (
            "- Predictive sensitivity justified: "
            f"**{report['predictive_sensitivity']['justified_by_event_validation']}**; "
            f"implemented: **{report['predictive_sensitivity']['implemented']}**."
        ),
        "",
        "## Measurement definitions and denominators",
        "",
        report["measurement_assumption"],
        "",
        report["attribution_policy"],
        "",
        report["orientation_policy"],
        "",
        f"- Matches available: {report['corpus_summary']['matches_available']}",
        f"- Stored comments: {report['corpus_summary']['stored_comments']}",
        f"- In-window comments: {report['corpus_summary']['in_window_comments']}",
        f"- Outside-window quarantined comments: {report['corpus_summary']['outside_window_comments']}",
        f"- Scorable in-window comments: {report['corpus_summary']['scorable_in_window_comments']}",
        f"- Zero-comment matches: {', '.join(map(str, report['corpus_summary']['zero_comment_matches'])) or 'none'}",
        "",
        "| Attribution stratum | In-window comments | Share |",
        "|---|---:|---:|",
    ]
    for key in DIRECTION_CATEGORIES:
        lines.append(
            f"| {key} | {attribution['in_window_counts'][key]} | {_pct(attribution['in_window_shares'][key])} |"
        )
    counts = attribution["measurement_counts"]
    shares = attribution["measurement_shares_of_in_window"]
    lines.extend(
        [
            "",
            "| Measurement set | In-window comments | Share |",
            "|---|---:|---:|",
            (
                f"| exact-one-team all-attributed | {counts.get('all_attributed_in_window', 0)} | "
                f"{_pct(shares.get('all_attributed_in_window'))} |"
            ),
            (
                f"| exact-one-team clean-attributed | {counts.get('clean_attributed_in_window', 0)} | "
                f"{_pct(shares.get('clean_attributed_in_window'))} |"
            ),
            (
                "| exact-one-team quality-quarantined | "
                f"{counts.get('quality_quarantined_attributed_in_window', 0)} | "
                f"{_pct(shares.get('quality_quarantined_attributed_in_window'))} |"
            ),
            (
                f"| any quality-quarantined scorable text | {counts.get('quality_quarantined_in_window', 0)} | "
                f"{_pct(shares.get('quality_quarantined_in_window'))} |"
            ),
            "",
            "Clean quarantine flags: " + ", ".join(report["clean_text_policy"]["quarantined_flags"]) + ".",
            "",
            "| Clean exclusion flag | Stored comments flagged |",
            "|---|---:|",
        ]
    )
    for flag, count in attribution["clean_quality_exclusion_counts"].items():
        lines.append(f"| {flag} | {count} |")
    lines.extend(
        [
            "",
            "## Interval coverage",
            "",
            "| Variant | In-play nonterminal intervals | Any attributed coverage | Both-side coverage |",
            "|---|---:|---:|---:|",
        ]
    )
    for variant in ("all_attributed", "clean_attributed"):
        row = report["interval_coverage"][variant]
        lines.append(
            f"| {variant} | {row['inplay_nonterminal_intervals']} | "
            f"{row['with_any_attributed_coverage']} ({_pct(row['any_coverage_share'])}) | "
            f"{row['with_both_side_coverage']} ({_pct(row['both_side_coverage_share'])}) |"
        )
    lines.extend(
        [
            "",
            "## Predeclared event-validation family",
            "",
            validation["family_method"]
            + ". Empty tests are conservatively assigned p=1. Criteria: "
            + "; ".join(validation["criteria"].values())
            + ".",
            "",
            "| Hypothesis | Events | Matches | Mean Δ | 95% CI | Holm p | Direction | Controls gate | Pass |",
            "|---|---:|---:|---:|---|---:|---|---|---|",
        ]
    )
    for row in validation["hypotheses"]:
        metric = row["metric"]
        controls = (
            f"quiet {'yes' if row['stronger_than_quiet_control'] else 'no'}; "
            f"terminal {'yes' if row['stronger_than_terminal_control'] else 'no'}"
        )
        lines.append(
            f"| {row['hypothesis_id']} | {metric['valid_event_rows']} | {metric['n_clusters']} | "
            f"{_fmt(metric['mean'])} | [{_fmt(metric['ci_lower'])}, {_fmt(metric['ci_upper'])}] | "
            f"{_fmt(row['p_value_holm'], 4)} | {'yes' if row['correct_direction'] else 'no'} | {controls} | "
            f"{'yes' if row['passes_predeclared_gate'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            "Passing hypotheses: " + (", ".join(validation["passing_hypotheses"]) or "none") + ".",
            (
                "Failure counts (overlapping): "
                + ", ".join(
                    f"{key}={value}"
                    for key, value in validation["failure_counts_not_mutually_exclusive"].items()
                )
                + "."
            ),
            "",
            "## Event-arm comparison and negative controls",
            "",
            event_validation["design"],
            "",
            "| Arm | Metric | Valid rows | Matches | Mean Δ | 95% CI | p | Window-comment observations |",
            "|---|---|---:|---:|---:|---|---:|---:|",
        ]
    )
    comparison_metrics = (
        ("raw aggregate VADER", "raw_vader_delta"),
        ("all-attributed batting-team affect", "all_batting_team_delta"),
        ("all-attributed bowling-team affect", "all_bowling_team_delta"),
        ("all-attributed event differential", "all_event_differential_delta"),
        ("clean-attributed batting-team affect", "clean_batting_team_delta"),
        ("clean-attributed bowling-team affect", "clean_bowling_team_delta"),
        ("clean-attributed event differential", "clean_event_differential_delta"),
        ("both-team comments", "both_team_delta"),
        ("unattributed comments", "unattributed_delta"),
        ("quality-quarantined comments", "quality_quarantined_delta"),
        ("quality-quarantined attributed differential", "quality_event_differential_delta"),
    )
    for event_type in EVENT_TYPES:
        arm = event_validation["arms"][event_type]
        for label, key in comparison_metrics:
            metric = arm["metrics"].get(key)
            if metric is None:
                continue
            lines.append(
                f"| {event_type} | {label} | {metric['valid_event_rows']} | {metric['n_clusters']} | "
                f"{_fmt(metric['mean'])} | [{_fmt(metric['ci_lower'])}, {_fmt(metric['ci_upper'])}] | "
                f"{_fmt(metric['p_value'], 4)} | {metric['window_comment_observations']} |"
            )
    lines.extend(
        [
            "",
            (
                "Quiet-window, terminal/post-result, both-team, unattributed, and quality-quarantined rows "
                "are negative/comparison controls. If responses are present only in terminal windows or "
                "contaminated strata, the construct is not validated; the exact rows above preserve those failures."
            ),
            "",
            "## Verdict and limitations",
            "",
            f"- **Verdict:** {report['verdict']['team_attributed_construct']}.",
            f"- **Reason:** {report['verdict']['reason']}",
            "- **Aggregate VADER:** retirement stands; no result here reinterprets the prior aggregate audit.",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.extend(
        [
            "",
            "## Negative and inconclusive findings",
            "",
            (
                "All validation hypotheses, including wrong-direction, under-covered, non-significant, and "
                "control-dominated arms, are retained in the compressed JSON artifact. No predictive edge is "
                "claimed unless the separate leak-safe sensitivity is explicitly marked implemented in that artifact."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def write_team_attributed_construct_reports(
    report: dict[str, Any],
    output_dir: str | Path,
    *,
    stem: str,
) -> dict[str, Path]:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / f"{stem}.json"
    md_path = target / f"{stem}.md"
    if json_path.exists() or Path(str(json_path) + ".gz").exists() or md_path.exists():
        raise FileExistsError(f"refusing to overwrite existing experiment artifact/report for stem {stem!r}")
    stored_json = write_artifact_text(
        json_path,
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        force_compress=True,
    )
    md_path.write_text(render_team_attributed_construct_markdown(report), encoding="utf-8")
    return {"json": stored_json, "markdown": md_path}
