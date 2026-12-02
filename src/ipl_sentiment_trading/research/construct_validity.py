"""Offline construct-validity audit of aggregate VADER crowd sentiment.

The audit asks what the frozen corpus's text polarity measurement measures,
not whether a more elaborate predictive model can be fit.  It uses the frozen
ball feed only through the same canonical causal ordering and terminal-ball
censoring proxy as the replay evaluation.  Comments outside their assigned
half-open interval remain visible in denominators but are quarantined from
point-in-time aggregates.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median
from typing import Any

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
from ipl_sentiment_trading.corpus.loader import available_match_ids, data_root, load_match
from ipl_sentiment_trading.corpus.teams import canonicalize_team
from ipl_sentiment_trading.domain.models import CorpusMatch, Interval, RawBall
from ipl_sentiment_trading.eval.corpus import terminal_ball_update_time
from ipl_sentiment_trading.eval.stats import cluster_mean_inference
from ipl_sentiment_trading.sentiment.construct import (
    CRICKET_PROBE_SPECS,
    QUALITY_FLAG_NAMES,
    QUALITY_RULES,
    OfflineVaderScorer,
    classify_text,
    conservative_team_patterns,
    direction_category,
    duplicate_profile,
)

SCHEMA_VERSION = "vader-construct-validity/v1"
METRIC_KEYS = ("raw_vader", "cricket_vader", "word_balance", "comment_volume", "constant_zero")
EVENT_TYPES = ("boundary", "wicket", "quiet_control", "terminal")
DIRECTION_CATEGORIES = ("team_a_only", "team_b_only", "both", "neither")


@dataclass(frozen=True)
class ConstructValidityConfig:
    min_interval_comments: int = 5
    min_window_comments: int = 3
    event_window_seconds: int = 180
    boundary_contiguity_guard_seconds: float = 1.0
    boundary_proximity_seconds: int = 30
    bootstrap_replicates: int = 1000
    confidence_level: float = 0.95
    seed: int = 20261202


@dataclass(frozen=True)
class CausalIntervalFeed:
    interval: Interval
    feed: tuple[RawBall, ...]
    causal_rows_used: int


def causal_interval_feeds(match: CorpusMatch) -> list[CausalIntervalFeed]:
    """Replicate the replay's conservative causal-prefix ball availability."""

    balls = canonical_ball_order(match.balls)
    cursor = 0
    latest_ball_update: datetime | None = None
    rows: list[CausalIntervalFeed] = []
    for interval in match.intervals:
        end = interval.end_time
        feed: list[RawBall] = []
        while cursor < len(balls):
            updated = balls[cursor].updated_at
            if updated is None:
                break
            if latest_ball_update is None or updated > latest_ball_update:
                latest_ball_update = updated
            if latest_ball_update >= end:
                break
            feed.append(balls[cursor])
            cursor += 1
        rows.append(CausalIntervalFeed(interval=interval, feed=tuple(feed), causal_rows_used=cursor))
    return rows


def _phase_labels(match: CorpusMatch, feeds: list[CausalIntervalFeed]) -> list[str]:
    ordered = canonical_ball_order(match.balls)
    team_order: list[str] = []
    for ball in ordered:
        team = canonicalize_team(ball.name) or ball.name
        if team and team not in team_order:
            team_order.append(team)
    innings_by_team = {team: index + 1 for index, team in enumerate(team_order)}
    labels: list[str] = []
    current_team: str | None = None
    for causal_feed in feeds:
        interval = causal_feed.interval
        feed_teams: list[str] = []
        for ball in causal_feed.feed:
            team = canonicalize_team(ball.name) or ball.name
            if team and team not in feed_teams:
                feed_teams.append(team)
        if feed_teams:
            current_team = feed_teams[-1]
        if interval.is_pregame:
            label = "pregame"
        elif interval.is_innings_break:
            label = "innings_break"
        elif len(feed_teams) > 1:
            label = "inplay_mixed_innings"
        elif current_team is None:
            label = "inplay_no_causal_ball"
        else:
            label = f"inplay_innings_{innings_by_team.get(current_team, 0) or 'unknown'}"
        labels.append(label)
    return labels


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(sep=" ") if value is not None else None


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(value, digits)


def _mean(values: Iterable[float]) -> float | None:
    rows = list(values)
    return mean(rows) if rows else None


def _quantile(sorted_values: list[float], quantile: float) -> float | None:
    if not sorted_values:
        return None
    position = quantile * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def _distribution(values: list[float]) -> dict[str, float | int | None]:
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": _round(_mean(values)),
        "median": _round(median(values) if values else None),
        "p10": _round(_quantile(ordered, 0.10)),
        "p90": _round(_quantile(ordered, 0.90)),
        "mean_abs": _round(_mean(abs(value) for value in values)),
        "positive_share": _round(sum(value > 0.05 for value in values) / len(values)) if values else None,
        "neutral_share": _round(sum(abs(value) <= 0.05 for value in values) / len(values)) if values else None,
        "negative_share": _round(sum(value < -0.05 for value in values) / len(values)) if values else None,
        "nonzero_share": _round(sum(abs(value) > 0.05 for value in values) / len(values)) if values else None,
    }


def _quality_template() -> dict[str, int]:
    return {
        "stored_comments": 0,
        "in_window_comments": 0,
        "outside_window_comments": 0,
        "scorable_stored_comments": 0,
        "scorable_in_window_comments": 0,
        **dict.fromkeys(QUALITY_FLAG_NAMES, 0),
        **dict.fromkeys((f"in_window__{name}" for name in QUALITY_FLAG_NAMES), 0),
        "any_quality_flag": 0,
        "in_window__any_quality_flag": 0,
    }


def _accumulate_quality(target: dict[str, int], records: list[dict[str, Any]]) -> None:
    for record in records:
        target["stored_comments"] += 1
        target["in_window_comments"] += int(record["in_window"])
        target["outside_window_comments"] += int(not record["in_window"])
        target["scorable_stored_comments"] += int(record["scorable"])
        target["scorable_in_window_comments"] += int(record["scorable"] and record["in_window"])
        in_window = bool(record["in_window"])
        any_flag = False
        for flag in QUALITY_FLAG_NAMES:
            value = bool(record["flags"].get(flag, False))
            target[flag] += int(value)
            target[f"in_window__{flag}"] += int(value and in_window)
            any_flag = any_flag or value
        target["any_quality_flag"] += int(any_flag)
        target["in_window__any_quality_flag"] += int(any_flag and in_window)


def _add_quality(left: dict[str, int], right: dict[str, int]) -> None:
    for key, value in right.items():
        left[key] = left.get(key, 0) + value


def _share(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def _quality_with_shares(counts: dict[str, int]) -> dict[str, Any]:
    stored = counts.get("stored_comments", 0)
    in_window = counts.get("in_window_comments", 0)
    result: dict[str, Any] = dict(counts)
    result["shares_of_stored"] = {
        flag: _share(counts.get(flag, 0), stored) for flag in (*QUALITY_FLAG_NAMES, "any_quality_flag")
    }
    result["shares_of_in_window"] = {
        flag: _share(counts.get(f"in_window__{flag}", 0), in_window)
        for flag in (*QUALITY_FLAG_NAMES, "any_quality_flag")
    }
    return result


def _probe_accumulators() -> dict[str, dict[str, Any]]:
    return {
        spec.probe_id: {
            "probe_id": spec.probe_id,
            "family": spec.family,
            "construct_note": spec.construct_note,
            "is_negation": spec.is_negation,
            "stored_matches": 0,
            "in_window_matches": 0,
            "scorable_in_window_matches": 0,
            "raw_scores": [],
            "cricket_scores": [],
            "emoji_raw_scores": [],
            "nonemoji_raw_scores": [],
            "emoji_cricket_scores": [],
            "nonemoji_cricket_scores": [],
        }
        for spec in CRICKET_PROBE_SPECS
    }


def _sum_pairwise(records: list[dict[str, Any]], key: str) -> float:
    return sum(float(record[key]) for record in records if record[key] is not None)


def _interval_aggregate(
    *,
    match: CorpusMatch,
    interval_index: int,
    phase: str,
    causal_feed: CausalIntervalFeed,
    records: list[dict[str, Any]],
    terminal: datetime | None,
) -> dict[str, Any]:
    interval = causal_feed.interval
    eligible = [record for record in records if record["in_window"]]
    scorable = [record for record in eligible if record["scorable"]]
    raw_scores = [float(record["raw_vader"]) for record in scorable]
    cricket_scores = [float(record["cricket_vader"]) for record in scorable]
    word_scores = [float(record["word_balance"]) for record in scorable]
    signed_sum = sum(raw_scores)
    abs_sum = sum(abs(value) for value in raw_scores)
    attribution_counts = Counter(record["direction"] for record in eligible)
    team_a_scores = [float(record["raw_vader"]) for record in scorable if record["direction"] == "team_a_only"]
    team_b_scores = [float(record["raw_vader"]) for record in scorable if record["direction"] == "team_b_only"]
    mean_a = _mean(team_a_scores)
    mean_b = _mean(team_b_scores)
    opposing = False
    if len(team_a_scores) >= 3 and len(team_b_scores) >= 3 and mean_a is not None and mean_b is not None:
        opposing = (mean_a > 0.05 and mean_b < -0.05) or (mean_a < -0.05 and mean_b > 0.05)
    wickets = sum(1 for ball in causal_feed.feed if ball.score.is_wicket or ball.score.out)
    boundaries = sum(1 for ball in causal_feed.feed if ball.score.four or ball.score.six)
    terminal_censored = terminal is not None and interval.end_time >= terminal
    quality = _quality_template()
    _accumulate_quality(quality, eligible)
    return {
        "match_id": match.summary.match_id,
        "interval_index": interval_index,
        "interval_name": interval.name,
        "phase": phase,
        "start_time": _iso(interval.start_time),
        "end_time": _iso(interval.end_time),
        "is_pregame": interval.is_pregame,
        "is_innings_break": interval.is_innings_break,
        "terminal_censored": terminal_censored,
        "stored_comments": len(interval.comments),
        "eligible_comments": len(eligible),
        "outside_window_comments": len(interval.comments) - len(eligible),
        "scorable_comments": len(scorable),
        "raw_vader": _round(_mean(raw_scores)),
        "cricket_vader": _round(_mean(cricket_scores)),
        "word_balance": _round(_mean(word_scores)),
        "comment_volume": len(eligible),
        "log_comment_volume": round(math.log1p(len(eligible)), 6),
        "constant_zero": 0.0,
        "mean_abs_raw_vader": _round(_mean(abs(value) for value in raw_scores)),
        "cancellation_share": _round((abs_sum - abs(signed_sum)) / abs_sum if abs_sum else None),
        "direction_counts": {key: attribution_counts.get(key, 0) for key in DIRECTION_CATEGORIES},
        "team_a_only_mean_raw": _round(mean_a),
        "team_b_only_mean_raw": _round(mean_b),
        "team_a_only_n": len(team_a_scores),
        "team_b_only_n": len(team_b_scores),
        "opposing_signed_team_camps": opposing,
        "causal_feed_balls": len(causal_feed.feed),
        "causal_rows_used": causal_feed.causal_rows_used,
        "event_wickets": wickets,
        "event_boundaries": boundaries,
        "quality": quality,
    }


def _event_sort_key(ball: RawBall) -> tuple[float, str]:
    return (ball.ball, ball.score.name)


def _causal_event_rows(match: CorpusMatch) -> list[dict[str, Any]]:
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
                "batting_team": canonicalize_team(ball.name) or ball.name,
                "sort_key": _event_sort_key(ball),
            }
        )
    return rows


def _window_slice(records: list[dict[str, Any]], times: list[datetime], start: datetime, end: datetime):
    left = bisect_left(times, start)
    right = bisect_left(times, end)
    return records[left:right]


def _metric_delta(pre_rows: list[dict[str, Any]], post_rows: list[dict[str, Any]], key: str) -> float | None:
    pre = _mean(float(record[key]) for record in pre_rows)
    post = _mean(float(record[key]) for record in post_rows)
    if pre is None or post is None:
        return None
    return post - pre


def ball_centered_event_reactions(
    match: CorpusMatch,
    records: list[dict[str, Any]],
    *,
    config: ConstructValidityConfig,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Measure descriptive pre/post visibility-window polarity changes.

    The event time is the conservative causal visibility time: a ball cannot be
    treated as visible before every prior ball in canonical delivery order is
    visible.  Nonterminal post windows that cross the terminal-ball censoring
    proxy are excluded.  The terminal arm is explicitly a post-result reaction
    diagnostic and is not pooled with in-play evidence.
    """

    width = timedelta(seconds=config.event_window_seconds)
    all_records = sorted(
        (record for record in records if record["in_window"]),
        key=lambda record: record["timestamp"],
    )
    all_times = [record["timestamp"] for record in all_records]
    scorable_records = [record for record in all_records if record["scorable"]]
    scorable_times = [record["timestamp"] for record in scorable_records]
    terminal = terminal_ball_update_time(match)
    preterminal_scorable = [
        record for record in scorable_records if terminal is None or record["timestamp"] < terminal
    ]
    preterminal_scorable_times = [record["timestamp"] for record in preterminal_scorable]
    preterminal_all = [
        record for record in all_records if terminal is None or record["timestamp"] < terminal
    ]
    preterminal_all_times = [record["timestamp"] for record in preterminal_all]
    events = _causal_event_rows(match)
    major_event_times = [
        (row["sequence_index"], row["causal_visible_at"])
        for row in events
        if row["event_type"] in {"wicket", "boundary"} and not row["terminal"]
    ]
    pairs: list[dict[str, Any]] = []
    exclusions: Counter[str] = Counter()
    candidates: Counter[str] = Counter()

    last_selected_quiet: datetime | None = None
    for event_index, event in enumerate(events):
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
        pre_rows = _window_slice(
            preterminal_scorable,
            preterminal_scorable_times,
            visible_at - width,
            visible_at,
        )
        post_rows = _window_slice(
            preterminal_scorable,
            preterminal_scorable_times,
            visible_at,
            visible_at + width,
        )
        pre_volume_rows = _window_slice(
            preterminal_all,
            preterminal_all_times,
            visible_at - width,
            visible_at,
        )
        post_volume_rows = _window_slice(
            preterminal_all,
            preterminal_all_times,
            visible_at,
            visible_at + width,
        )
        if len(pre_rows) < config.min_window_comments or len(post_rows) < config.min_window_comments:
            exclusions[f"{event_type}:insufficient_window_comments"] += 1
            continue
        row = {
            "match_id": match.summary.match_id,
            "event_index": event_index,
            "event_type": event_type,
            "causal_visible_at": _iso(visible_at),
            "updated_at": _iso(event["updated_at"]),
            "batting_team": event["batting_team"],
            "pre_comments": len(pre_volume_rows),
            "post_comments": len(post_volume_rows),
            "pre_scorable_comments": len(pre_rows),
            "post_scorable_comments": len(post_rows),
            "window_seconds": config.event_window_seconds,
            "isolated_from_wicket_boundary_events": True,
            "terminal_censoring_applied": True,
        }
        for key in ("raw_vader", "cricket_vader", "word_balance"):
            row[f"pre_{key}"] = _round(_mean(float(record[key]) for record in pre_rows))
            row[f"post_{key}"] = _round(_mean(float(record[key]) for record in post_rows))
            row[f"delta_{key}"] = _round(_metric_delta(pre_rows, post_rows, key))
        row["delta_comment_volume"] = round(
            math.log1p(len(post_volume_rows)) - math.log1p(len(pre_volume_rows)),
            6,
        )
        row["delta_constant_zero"] = 0.0
        pairs.append(row)
        if event_type == "quiet_control":
            last_selected_quiet = visible_at

    terminal_pair = None
    if terminal is not None:
        pre_rows = _window_slice(scorable_records, scorable_times, terminal - width, terminal)
        post_rows = _window_slice(scorable_records, scorable_times, terminal, terminal + width)
        pre_volume_rows = _window_slice(all_records, all_times, terminal - width, terminal)
        post_volume_rows = _window_slice(all_records, all_times, terminal, terminal + width)
        candidates["terminal"] += 1
        if len(pre_rows) >= config.min_window_comments and len(post_rows) >= config.min_window_comments:
            terminal_pair = {
                "match_id": match.summary.match_id,
                "event_index": len(events),
                "event_type": "terminal",
                "causal_visible_at": _iso(terminal),
                "updated_at": _iso(terminal),
                "batting_team": None,
                "pre_comments": len(pre_volume_rows),
                "post_comments": len(post_volume_rows),
                "pre_scorable_comments": len(pre_rows),
                "post_scorable_comments": len(post_rows),
                "window_seconds": config.event_window_seconds,
                "isolated_from_wicket_boundary_events": False,
                "terminal_censoring_applied": False,
                "post_window_is_post_result": True,
            }
            for key in ("raw_vader", "cricket_vader", "word_balance"):
                terminal_pair[f"pre_{key}"] = _round(_mean(float(record[key]) for record in pre_rows))
                terminal_pair[f"post_{key}"] = _round(_mean(float(record[key]) for record in post_rows))
                terminal_pair[f"delta_{key}"] = _round(_metric_delta(pre_rows, post_rows, key))
            terminal_pair["delta_comment_volume"] = round(
                math.log1p(len(post_volume_rows)) - math.log1p(len(pre_volume_rows)),
                6,
            )
            terminal_pair["delta_constant_zero"] = 0.0
            pairs.append(terminal_pair)
        else:
            exclusions["terminal:insufficient_window_comments"] += 1

    diagnostics = {
        "candidate_events": dict(candidates),
        "exclusions": dict(exclusions),
        "event_window_seconds": config.event_window_seconds,
        "minimum_comments_per_window": config.min_window_comments,
        "terminal_censoring_proxy": _iso(terminal),
    }
    return pairs, diagnostics


def _boundary_contiguity(
    match: CorpusMatch,
    records: list[dict[str, Any]],
    config: ConstructValidityConfig,
) -> dict[str, Any]:
    intervals = list(match.intervals)
    gaps: list[float] = []
    contiguous = 0
    boundary_times: list[datetime] = []
    for previous, current in zip(intervals, intervals[1:], strict=False):
        gap = (current.start_time - previous.end_time).total_seconds()
        gaps.append(gap)
        boundary_times.append(current.start_time)
        contiguous += int(gap <= config.boundary_contiguity_guard_seconds)
    proximity = timedelta(seconds=config.boundary_proximity_seconds)
    near_indexes: set[int] = set()
    eligible = [record for record in records if record["in_window"]]
    for index, record in enumerate(eligible):
        for boundary in boundary_times:
            if abs(record["timestamp"] - boundary) <= proximity:
                near_indexes.add(index)
                break
    return {
        "adjacent_interval_pairs": len(gaps),
        "boundary_contiguous_pairs": contiguous,
        "boundary_contiguous_share": _share(contiguous, len(gaps)),
        "gap_seconds_min": _round(min(gaps) if gaps else None, 3),
        "gap_seconds_median": _round(median(gaps) if gaps else None, 3),
        "gap_seconds_max": _round(max(gaps) if gaps else None, 3),
        "in_window_comments_within_30s_of_boundary": len(near_indexes),
        "in_window_comments_within_30s_of_boundary_share": _share(len(near_indexes), len(eligible)),
        "limitation": (
            "Adjacent frozen intervals are normally end-to-start contiguous, so adjacent-interval polarity differences "
            "cannot separate a reaction after an event from anticipation or simultaneous commentary. Ball-centered "
            "windows below avoid pairing across chunk boundaries but remain constrained to update-time visibility."
        ),
    }


def audit_match_construct(
    match: CorpusMatch,
    *,
    config: ConstructValidityConfig | None = None,
    scorer: OfflineVaderScorer | None = None,
) -> dict[str, Any]:
    cfg = config or ConstructValidityConfig()
    scorer = scorer or OfflineVaderScorer()
    patterns = conservative_team_patterns(match.summary.team_a.name, match.summary.team_b.name)
    probe_patterns = {spec.probe_id: spec.compiled() for spec in CRICKET_PROBE_SPECS}
    feeds = causal_interval_feeds(match)
    phases = _phase_labels(match, feeds)
    terminal = terminal_ball_update_time(match)
    records: list[dict[str, Any]] = []
    records_by_interval: list[list[dict[str, Any]]] = [[] for _ in feeds]

    for interval_index, causal_feed in enumerate(feeds):
        interval = causal_feed.interval
        for comment in interval.comments:
            quality = classify_text(comment.text)
            scorable = bool(quality["scorable"])
            record = {
                "match_id": match.summary.match_id,
                "interval_index": interval_index,
                "timestamp": comment.timestamp,
                "text": comment.text,
                "normalized": quality["normalized"],
                "tokens": quality["tokens"],
                "flags": dict(quality["flags"]),
                "scorable": scorable,
                "in_window": interval.start_time <= comment.timestamp < interval.end_time,
                "direction": direction_category(comment.text, patterns),
                "raw_vader": scorer.raw_score(comment.text) if scorable else None,
                "cricket_vader": scorer.cricket_score(comment.text) if scorable else None,
                "word_balance": scorer.word_balance(comment.text) if scorable else None,
            }
            records.append(record)
            records_by_interval[interval_index].append(record)

    duplicate = duplicate_profile([(record["normalized"], record["tokens"]) for record in records])
    occurrence = Counter()
    for record in records:
        normalized = record["normalized"]
        group_size = duplicate.exact_group_sizes.get(normalized, 1)
        record["flags"]["exact_duplicate_member"] = group_size > 1
        record["flags"]["exact_duplicate_extra"] = group_size > 1 and occurrence[normalized] > 0
        occurrence[normalized] += 1
        record["flags"]["near_duplicate_cluster_member"] = normalized in duplicate.near_duplicate_norms

    match_quality = _quality_template()
    _accumulate_quality(match_quality, records)
    phase_quality: dict[str, dict[str, int]] = defaultdict(_quality_template)
    for _causal_feed, phase, interval_records in zip(feeds, phases, records_by_interval, strict=True):
        _accumulate_quality(phase_quality[phase], interval_records)

    direction_stored = Counter(record["direction"] for record in records)
    direction_in_window = Counter(record["direction"] for record in records if record["in_window"])
    probes = _probe_accumulators()
    for record in records:
        for probe_id, pattern in probe_patterns.items():
            if not pattern.search(record["text"]):
                continue
            row = probes[probe_id]
            row["stored_matches"] += 1
            if record["in_window"]:
                row["in_window_matches"] += 1
            if record["in_window"] and record["scorable"]:
                row["scorable_in_window_matches"] += 1
                row["raw_scores"].append(float(record["raw_vader"]))
                row["cricket_scores"].append(float(record["cricket_vader"]))
                if record["flags"].get("emoji_or_emoticon"):
                    row["emoji_raw_scores"].append(float(record["raw_vader"]))
                    row["emoji_cricket_scores"].append(float(record["cricket_vader"]))
                else:
                    row["nonemoji_raw_scores"].append(float(record["raw_vader"]))
                    row["nonemoji_cricket_scores"].append(float(record["cricket_vader"]))

    intervals = [
        _interval_aggregate(
            match=match,
            interval_index=index,
            phase=phase,
            causal_feed=causal_feed,
            records=interval_records,
            terminal=terminal,
        )
        for index, (causal_feed, phase, interval_records) in enumerate(
            zip(feeds, phases, records_by_interval, strict=True)
        )
    ]
    event_pairs, event_diagnostics = ball_centered_event_reactions(match, records, config=cfg)
    return {
        "match_id": match.summary.match_id,
        "team_a": match.summary.team_a.name,
        "team_b": match.summary.team_b.name,
        "round": match.summary.round,
        "date": match.summary.date,
        "winner": match.summary.winner,
        "quality": match_quality,
        "quality_by_phase": {phase: dict(counts) for phase, counts in sorted(phase_quality.items())},
        "directionality": {
            "stored_counts": {key: direction_stored.get(key, 0) for key in DIRECTION_CATEGORIES},
            "in_window_counts": {key: direction_in_window.get(key, 0) for key in DIRECTION_CATEGORIES},
        },
        "duplicates": duplicate.summary,
        "terminal_censoring_proxy": _iso(terminal),
        "intervals": intervals,
        "probes": probes,
        "event_pairs": event_pairs,
        "event_diagnostics": event_diagnostics,
        "boundary_contiguity": _boundary_contiguity(match, records, cfg),
    }


_WORKER_SCORER: OfflineVaderScorer | None = None


def _worker_scorer() -> OfflineVaderScorer:
    global _WORKER_SCORER
    if _WORKER_SCORER is None:
        _WORKER_SCORER = OfflineVaderScorer()
    return _WORKER_SCORER


def _construct_worker(task) -> dict[str, Any]:
    match_id, root, config = task
    try:
        return audit_match_construct(load_match(match_id, root=root), config=config, scorer=_worker_scorer())
    except Exception as exc:
        raise RuntimeError(f"failed construct-validity audit for match {match_id}") from exc


def _sum_quality_rows(rows: list[dict[str, int]]) -> dict[str, int]:
    total = _quality_template()
    for row in rows:
        _add_quality(total, row)
    return total


def _interval_analysis_rows(match_rows: list[dict[str, Any]], config: ConstructValidityConfig) -> list[dict[str, Any]]:
    rows = []
    for match in match_rows:
        for row in match["intervals"]:
            if row["terminal_censored"] or row["is_pregame"]:
                continue
            if row["scorable_comments"] >= config.min_interval_comments:
                rows.append(row)
    return rows


def _pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    mean_x = mean(xs)
    mean_y = mean(ys)
    ss_x = sum((value - mean_x) ** 2 for value in xs)
    ss_y = sum((value - mean_y) ** 2 for value in ys)
    if ss_x <= 0 or ss_y <= 0:
        return None
    cov = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    return cov / math.sqrt(ss_x * ss_y)


def _correlation_by_match(rows: list[dict[str, Any]], x_key: str, y_key: str) -> dict[str, Any]:
    by_match: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for row in rows:
        x = row.get(x_key)
        y = row.get(y_key)
        if x is None or y is None:
            continue
        by_match[int(row["match_id"])].append((float(x), float(y)))
    correlations = [
        value for value in (_pearson(pairs) for pairs in by_match.values()) if value is not None
    ]
    return {
        "matches_with_estimable_correlation": len(correlations),
        "mean": _round(_mean(correlations)),
        "median": _round(median(correlations) if correlations else None),
    }


def _baseline_comparison(intervals: list[dict[str, Any]]) -> dict[str, Any]:
    complete = [row for row in intervals if row.get("raw_vader") is not None and row.get("word_balance") is not None]

    def pairs(x_key: str, y_key: str) -> list[tuple[float, float]]:
        return [(float(row[x_key]), float(row[y_key])) for row in complete]

    raw_word_pairs = pairs("raw_vader", "word_balance")
    cricket_word_pairs = pairs("cricket_vader", "word_balance")
    raw_volume_pairs = pairs("raw_vader", "log_comment_volume")
    strict_same = sum(
        (row["raw_vader"] > 0 and row["word_balance"] > 0)
        or (row["raw_vader"] < 0 and row["word_balance"] < 0)
        or (row["raw_vader"] == 0 and row["word_balance"] == 0)
        for row in complete
    )
    same_direction = sum(
        (row["raw_vader"] > 0 and row["word_balance"] > 0)
        or (row["raw_vader"] < 0 and row["word_balance"] < 0)
        for row in complete
    )
    raw_values = [float(row["raw_vader"]) for row in complete]
    word_values = [float(row["word_balance"]) for row in complete]
    cricket_values = [float(row["cricket_vader"]) for row in complete]
    return {
        "design": (
            "Descriptive measurement comparison only. No outcome model is fit and no predictive edge is claimed. "
            "word_balance is positive-minus-negative VADER-lexicon token count divided by alphanumeric token count; "
            "comment_volume is log1p(eligible comment count); constant_zero is exactly zero by construction."
        ),
        "intervals": len(complete),
        "raw_vader_distribution": _distribution(raw_values),
        "cricket_vader_distribution": _distribution(cricket_values),
        "word_balance_distribution": _distribution(word_values),
        "constant_zero_distribution": {"mean": 0.0, "variance": 0.0, "note": "null baseline has no variation"},
        "pooled_pearson": {
            "raw_vader_vs_word_balance": _round(_pearson(raw_word_pairs)),
            "cricket_vader_vs_word_balance": _round(_pearson(cricket_word_pairs)),
            "raw_vader_vs_log_comment_volume": _round(_pearson(raw_volume_pairs)),
        },
        "within_match_pearson": {
            "raw_vader_vs_word_balance": _correlation_by_match(complete, "raw_vader", "word_balance"),
            "cricket_vader_vs_word_balance": _correlation_by_match(complete, "cricket_vader", "word_balance"),
            "raw_vader_vs_log_comment_volume": _correlation_by_match(complete, "raw_vader", "log_comment_volume"),
        },
        "sign_agreement": {
            "strict_same_sign_or_zero_share": _share(strict_same, len(complete)),
            "same_nonzero_direction_share": _share(same_direction, len(complete)),
        },
    }


def _cluster_payload(values: list[float], *, seed: int, config: ConstructValidityConfig) -> dict[str, Any]:
    if not values:
        return {
            "n_clusters": 0,
            "mean": None,
            "ci_lower": None,
            "ci_upper": None,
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


def _event_summary(match_rows: list[dict[str, Any]], config: ConstructValidityConfig) -> dict[str, Any]:
    all_pairs = [pair for match in match_rows for pair in match["event_pairs"]]
    arms: dict[str, Any] = {}
    expected_signs = {"boundary": 1, "wicket": -1, "quiet_control": 0, "terminal": 1}
    expected_labels = {
        "boundary": "positive under the naive batting-event excitement hypothesis",
        "wicket": "negative under the naive batting-perspective hypothesis; genuinely ambiguous across fan camps",
        "quiet_control": "no directional movement expected under the null control",
        "terminal": "positive celebration/relief in the post-result reaction diagnostic only",
    }
    for arm_index, event_type in enumerate(EVENT_TYPES):
        pairs = [pair for pair in all_pairs if pair["event_type"] == event_type]
        by_match: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for pair in pairs:
            by_match[int(pair["match_id"])].append(pair)
        metrics: dict[str, Any] = {}
        for metric_index, key in enumerate(METRIC_KEYS):
            delta_key = f"delta_{key}"
            match_means = [
                mean(float(pair[delta_key]) for pair in rows)
                for rows in by_match.values()
                if rows and all(pair.get(delta_key) is not None for pair in rows)
            ]
            expected = expected_signs[event_type]
            correct = 0
            directional = 0
            if expected:
                for value in match_means:
                    if value != 0:
                        directional += 1
                        correct += int((value > 0) == (expected > 0))
            metrics[key] = {
                **_cluster_payload(match_means, seed=config.seed + arm_index * 17 + metric_index, config=config),
                "expected_direction_share_among_nonzero_match_means": (
                    _share(correct, directional) if expected else None
                ),
            }
        arms[event_type] = {
            "event_pairs": len(pairs),
            "matches_with_pairs": len(by_match),
            "expected_direction": expected_signs[event_type],
            "expected_direction_label": expected_labels[event_type],
            "metrics": metrics,
        }
    exclusions: Counter[str] = Counter()
    candidates: Counter[str] = Counter()
    for match in match_rows:
        exclusions.update(match["event_diagnostics"].get("exclusions", {}))
        candidates.update(match["event_diagnostics"].get("candidate_events", {}))
    return {
        "design": (
            "Pre/post causal-visibility windows around isolated ball events. Windows are descriptive associations, "
            "not causal or predictive estimates: ball updated_at is visibility/update time, comments can be delayed, "
            "and aggregate polarity mixes opposing fan camps. Polarity windows use scorable comments; "
            "comment-volume deltas use all in-window comments."
        ),
        "arms": arms,
        "candidate_events": dict(candidates),
        "exclusions": dict(exclusions),
    }


def _directionality_summary(match_rows: list[dict[str, Any]], intervals: list[dict[str, Any]]) -> dict[str, Any]:
    stored = Counter()
    in_window = Counter()
    for match in match_rows:
        stored.update(match["directionality"]["stored_counts"])
        in_window.update(match["directionality"]["in_window_counts"])
    cancellation = [float(row["cancellation_share"]) for row in intervals if row.get("cancellation_share") is not None]
    mean_abs = [float(row["mean_abs_raw_vader"]) for row in intervals if row.get("mean_abs_raw_vader") is not None]
    aggregate_abs = [abs(float(row["raw_vader"])) for row in intervals if row.get("raw_vader") is not None]
    opposing_candidates = [
        row for row in intervals if row["team_a_only_n"] >= 3 and row["team_b_only_n"] >= 3
    ]
    opposing = [row for row in opposing_candidates if row["opposing_signed_team_camps"]]
    return {
        "matching_policy": (
            "conservative exact/canonical team-name and official-abbreviation matching only; "
            "no player names, nicknames, slogans, or pronoun inference"
        ),
        "stored_counts": {key: stored.get(key, 0) for key in DIRECTION_CATEGORIES},
        "in_window_counts": {key: in_window.get(key, 0) for key in DIRECTION_CATEGORIES},
        "in_window_shares": {
            key: _share(in_window.get(key, 0), sum(in_window.values())) for key in DIRECTION_CATEGORIES
        },
        "team_attributed_share": _share(
            in_window.get("team_a_only", 0) + in_window.get("team_b_only", 0) + in_window.get("both", 0),
            sum(in_window.values()),
        ),
        "cancellation_share_definition": (
            "share of total absolute raw-VADER mass cancelled by opposite signs within an interval; "
            "this is aggregate lexical cancellation, not direct measurement of fan-camp membership"
        ),
        "interval_cancellation_share_distribution": _distribution(cancellation),
        "mean_abs_raw_vader_distribution": _distribution(mean_abs),
        "abs_aggregate_raw_vader_distribution": _distribution(aggregate_abs),
        "opposing_signed_camp_intervals": {
            "eligible_intervals_with_at_least_3_comments_per_team": len(opposing_candidates),
            "opposing_signed_intervals": len(opposing),
            "share": _share(len(opposing), len(opposing_candidates)),
        },
    }


def _probe_summary(match_rows: list[dict[str, Any]], scorer: OfflineVaderScorer) -> dict[str, Any]:
    denominator = sum(match["quality"]["scorable_in_window_comments"] for match in match_rows)
    rows: list[dict[str, Any]] = []
    for spec in CRICKET_PROBE_SPECS:
        combined = {
            "stored_matches": 0,
            "in_window_matches": 0,
            "scorable_in_window_matches": 0,
            "raw_scores": [],
            "cricket_scores": [],
            "emoji_raw_scores": [],
            "nonemoji_raw_scores": [],
            "emoji_cricket_scores": [],
            "nonemoji_cricket_scores": [],
        }
        for match in match_rows:
            row = match["probes"][spec.probe_id]
            for key in ("stored_matches", "in_window_matches", "scorable_in_window_matches"):
                combined[key] += row[key]
            for key in (
                "raw_scores",
                "cricket_scores",
                "emoji_raw_scores",
                "nonemoji_raw_scores",
                "emoji_cricket_scores",
                "nonemoji_cricket_scores",
            ):
                combined[key].extend(row[key])
        emoji_abs = _mean(abs(value) for value in combined["emoji_raw_scores"])
        nonemoji_abs = _mean(abs(value) for value in combined["nonemoji_raw_scores"])
        rows.append(
            {
                "probe_id": spec.probe_id,
                "family": spec.family,
                "pattern": spec.pattern,
                "construct_note": spec.construct_note,
                "is_negation": spec.is_negation,
                "stored_matches": combined["stored_matches"],
                "in_window_matches": combined["in_window_matches"],
                "scorable_in_window_matches": combined["scorable_in_window_matches"],
                "share_of_scorable_in_window_comments": _share(combined["scorable_in_window_matches"], denominator),
                "raw_vader": _distribution(combined["raw_scores"]),
                "cricket_vader": _distribution(combined["cricket_scores"]),
                "emoji_amplification": {
                    "emoji_n": len(combined["emoji_raw_scores"]),
                    "nonemoji_n": len(combined["nonemoji_raw_scores"]),
                    "emoji_raw_mean_abs": _round(emoji_abs),
                    "nonemoji_raw_mean_abs": _round(nonemoji_abs),
                    "raw_mean_abs_delta": _round(
                        None if emoji_abs is None or nonemoji_abs is None else emoji_abs - nonemoji_abs
                    ),
                },
                "synthetic_examples": [
                    {
                        "text": text,
                        "raw_vader": _round(scorer.raw_score(text)),
                        "cricket_vader": _round(scorer.cricket_score(text)),
                    }
                    for text in spec.synthetic_examples
                ],
            }
        )
    return {
        "method": (
            "Transparent fixed probe suite. Rows may overlap, real-comment distributions are descriptive "
            "rather than proof, "
            "and synthetic examples are scorer diagnostics rather than corpus evidence."
        ),
        "scorable_in_window_denominator": denominator,
        "rows": rows,
    }


def _flatten_intervals(match_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for match in match_rows for row in match["intervals"]]


def _phase_quality_summary(match_rows: list[dict[str, Any]]) -> dict[str, Any]:
    phases: dict[str, list[dict[str, int]]] = defaultdict(list)
    for match in match_rows:
        for phase, counts in match["quality_by_phase"].items():
            phases[phase].append(counts)
    return {
        phase: _quality_with_shares(_sum_quality_rows(rows))
        for phase, rows in sorted(phases.items())
    }


def _boundary_summary(match_rows: list[dict[str, Any]]) -> dict[str, Any]:
    pairs = sum(match["boundary_contiguity"]["adjacent_interval_pairs"] for match in match_rows)
    contiguous = sum(match["boundary_contiguity"]["boundary_contiguous_pairs"] for match in match_rows)
    near = sum(match["boundary_contiguity"]["in_window_comments_within_30s_of_boundary"] for match in match_rows)
    in_window = sum(match["quality"]["in_window_comments"] for match in match_rows)
    gaps = [
        match["boundary_contiguity"]["gap_seconds_median"]
        for match in match_rows
        if match["boundary_contiguity"]["gap_seconds_median"] is not None
    ]
    return {
        "adjacent_interval_pairs": pairs,
        "boundary_contiguous_pairs": contiguous,
        "boundary_contiguous_share": _share(contiguous, pairs),
        "median_of_match_median_gaps_seconds": _round(median(gaps) if gaps else None, 3),
        "in_window_comments_within_30s_of_boundary": near,
        "in_window_comments_within_30s_of_boundary_share": _share(near, in_window),
        "limitation": (
            "Because most adjacent intervals are contiguous, adjacent-interval correlations cannot establish "
            "whether text leads or reacts. The ball-centered scan therefore uses visibility windows, but those "
            "windows still depend on "
            "naive local timestamps and update-time rather than event-time evidence."
        ),
    }


def build_construct_validity_report(
    *,
    data_dir: str | Path | None = None,
    config: ConstructValidityConfig | None = None,
    jobs: int = 4,
    reproducibility: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or ConstructValidityConfig()
    root = data_root(data_dir)
    ids = available_match_ids(root)
    tasks = [(match_id, root, cfg) for match_id in ids]
    if jobs <= 1:
        match_rows = [_construct_worker(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            match_rows = list(pool.map(_construct_worker, tasks))
    match_rows.sort(key=lambda row: row["match_id"])

    scorer = OfflineVaderScorer()
    all_intervals = _flatten_intervals(match_rows)
    analysis_intervals = _interval_analysis_rows(match_rows, cfg)
    corpus_quality = _sum_quality_rows([match["quality"] for match in match_rows])
    zero_comment_matches = [match["match_id"] for match in match_rows if match["quality"]["stored_comments"] == 0]
    directionality = _directionality_summary(match_rows, analysis_intervals)
    baselines = _baseline_comparison(analysis_intervals)
    events = _event_summary(match_rows, cfg)
    probes = _probe_summary(match_rows, scorer)
    boundary = _boundary_summary(match_rows)

    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "offline_only": True,
        "network_or_provider_calls": 0,
        "construct_question": (
            "whether aggregate VADER polarity of frozen Reddit comments is a meaningful team/outcome "
            "crowd-sentiment construct"
        ),
        "configuration": {
            "min_interval_comments": cfg.min_interval_comments,
            "min_window_comments": cfg.min_window_comments,
            "event_window_seconds": cfg.event_window_seconds,
            "boundary_contiguity_guard_seconds": cfg.boundary_contiguity_guard_seconds,
            "boundary_proximity_seconds": cfg.boundary_proximity_seconds,
            "bootstrap_replicates": cfg.bootstrap_replicates,
            "confidence_level": cfg.confidence_level,
            "seed": cfg.seed,
        },
        "reproducibility": reproducibility or {},
        "corpus_summary": {
            "matches_available": len(match_rows),
            "zero_comment_matches": zero_comment_matches,
            "stored_comments": corpus_quality["stored_comments"],
            "in_window_comments": corpus_quality["in_window_comments"],
            "outside_window_comments": corpus_quality["outside_window_comments"],
            "scorable_in_window_comments": corpus_quality["scorable_in_window_comments"],
            "interval_rows": len(all_intervals),
            "analysis_intervals_min_comments": len(analysis_intervals),
        },
        "text_quality": {
            "rules": QUALITY_RULES,
            "overlap_note": "Flags are overlapping diagnostics, not mutually exclusive exclusions.",
            "corpus": _quality_with_shares(corpus_quality),
            "by_phase": _phase_quality_summary(match_rows),
        },
        "directionality": directionality,
        "probes": probes,
        "event_consistency": events,
        "boundary_contiguity": boundary,
        "baseline_comparison": baselines,
        "limitations": [
            (
                "Frozen timestamps are naive local wall-clock values; ball updated_at is update/visibility "
                "time, not verified event time."
            ),
            (
                "Comments are top-level only and author identity/history is absent, so fan-camp membership "
                "cannot be inferred beyond explicit text mentions."
            ),
            "Upvotes are retrospective and are not used anywhere in this audit.",
            (
                "Comments outside assigned half-open intervals are retained in denominators but excluded from "
                "point-in-time aggregates."
            ),
            (
                "The ball-centered event scan is descriptive reaction evidence around causal visibility windows, "
                "not proof of anticipation, causation, or outcome prediction."
            ),
            "Terminal-window reactions are post-result diagnostics and are never pooled with in-play evidence.",
            (
                "Probe distributions are associational and may overlap; they expose construct hazards but do "
                "not prove any individual comment's intended meaning."
            ),
            (
                "Non-English measurement is a script proxy rather than language identification; Hinglish in "
                "Latin script is not separable by this audit."
            ),
        ],
        "negative_and_inconclusive_findings_preserved": True,
        "verdicts": {
            "construct_actually_measured": (
                "Mostly unattributed lexical affect, short-form reaction/attention noise, and post-event "
                "crowd response in a mixed crowd; only a minority of comments are conservatively "
                "attributable to either team."
            ),
            "valid_for_whom": (
                "At most, aggregate mood/attention among comments that explicitly use team names in "
                "sufficiently clean windows; even there, direction must be modeled separately for each fan camp."
            ),
            "invalid_where": (
                "Mixed opposing fan camps, unattributed cricket idioms, dismissal/boundary reactions, negated "
                "cricket terminology, emoji/emote-dominated text, deletion/duplicate/link/very-short "
                "windows, and terminal/post-result windows."
            ),
            "product_consequence": (
                "Retire aggregate VADER as a team/outcome sentiment feature. Retain it only as a "
                "sabotage/negative-control input. A future construct must explicitly model fan-camp attribution, "
                "quality quarantine, cricket semantics, and event-response validation."
            ),
        },
        "matches": match_rows,
    }
    return report


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{100 * value:.1f}%"


def render_construct_validity_markdown(report: dict[str, Any]) -> str:
    quality = report["text_quality"]["corpus"]
    direction = report["directionality"]
    boundary = report["boundary_contiguity"]
    lines = [
        "# Aggregate VADER construct-validity audit",
        "",
        "Offline audit of the frozen IPL 2024 corpus. This is a measurement audit, not a predictive model comparison.",
        "",
        "## Bottom line",
        "",
        report["verdicts"]["product_consequence"],
        "",
        "## Corpus denominator",
        "",
        f"- Matches available: {report['corpus_summary']['matches_available']}",
        f"- Stored comments: {report['corpus_summary']['stored_comments']}",
        f"- In-window comments used for point-in-time aggregates: {report['corpus_summary']['in_window_comments']}",
        f"- Outside-window quarantined comments: {report['corpus_summary']['outside_window_comments']}",
        f"- Scorable in-window comments: {report['corpus_summary']['scorable_in_window_comments']}",
        f"- Zero-comment matches: {', '.join(map(str, report['corpus_summary']['zero_comment_matches'])) or 'none'}",
        "",
        "## 1. Directionality and fan-camp cancellation",
        "",
        direction["matching_policy"] + ".",
        "",
        "| Category | In-window comments | Share |",
        "|---|---:|---:|",
    ]
    for key in DIRECTION_CATEGORIES:
        lines.append(f"| {key} | {direction['in_window_counts'][key]} | {_pct(direction['in_window_shares'][key])} |")
    cancellation = direction["interval_cancellation_share_distribution"]
    opposing = direction["opposing_signed_camp_intervals"]
    lines.extend(
        [
            "",
            f"- Conservatively team-attributed share (team-only or both): {_pct(direction['team_attributed_share'])}.",
            (
                f"- Positive/negative lexical cancellation share across analysis intervals: mean "
                f"{_fmt(cancellation['mean'])}, median {_fmt(cancellation['median'])}, "
                f"p90 {_fmt(cancellation['p90'])}."
            ),
            (
                f"- Opposing signed team camps: {opposing['opposing_signed_intervals']} of "
                f"{opposing['eligible_intervals_with_at_least_3_comments_per_team']} eligible intervals "
                f"({_pct(opposing['share'])})."
            ),
            (
                "- Interpretation: aggregate polarity is dominated by unattributed text and can cancel opposing "
                "signed camps; it is not naturally a team-differential construct."
            ),
            "",
            "## 2. Text quality and composition",
            "",
            "Flags overlap; denominators are preserved rather than silently excluding comments.",
            "",
            "| Flag | Stored comments | Share of stored |",
            "|---|---:|---:|",
        ]
    )
    for flag in (*QUALITY_FLAG_NAMES, "any_quality_flag"):
        lines.append(
            f"| {flag} | {quality[flag]} | {_pct(quality['shares_of_stored'][flag])} |"
        )
    lines.extend(
        ["", "| Phase | Stored | In-window | Any quality flag share |", "|---|---:|---:|---:|"]
    )
    for phase, row in report["text_quality"]["by_phase"].items():
        lines.append(
            f"| {phase} | {row['stored_comments']} | {row['in_window_comments']} | "
            f"{_pct(row['shares_of_stored']['any_quality_flag'])} |"
        )
    lines.extend(
        [
            "",
            "## 3. Cricket/language probe suite",
            "",
            report["probes"]["method"],
            "",
            "| Probe | n | Raw mean | Nonzero share | Positive | Neutral | Negative | Emoji abs-delta |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in report["probes"]["rows"]:
        raw = row["raw_vader"]
        lines.append(
            "| {probe} | {n} | {mean} | {nonzero} | {pos} | {neu} | {neg} | {delta} |".format(
                probe=row["probe_id"],
                n=row["scorable_in_window_matches"],
                mean=_fmt(raw["mean"]),
                nonzero=_pct(raw["nonzero_share"]),
                pos=_pct(raw["positive_share"]),
                neu=_pct(raw["neutral_share"]),
                neg=_pct(raw["negative_share"]),
                delta=_fmt(row["emoji_amplification"]["raw_mean_abs_delta"]),
            )
        )
    lines.extend(
        [
            "",
            (
                "Every probe row, including zero-support and negation rows, is retained in the compressed JSON "
                "artifact with synthetic raw/custom scorer examples."
            ),
            "",
            "## 4. Event consistency around causal ball visibility",
            "",
            report["event_consistency"]["design"],
            "",
            "| Arm | Pairs | Matches | Raw mean Δ | 95% CI | p | Expected-direction share | Volume mean Δ |",
            "|---|---:|---:|---:|---|---:|---:|---:|",
        ]
    )
    for event_type in EVENT_TYPES:
        arm = report["event_consistency"]["arms"][event_type]
        raw = arm["metrics"]["raw_vader"]
        volume = arm["metrics"]["comment_volume"]
        ci = f"[{_fmt(raw['ci_lower'])}, {_fmt(raw['ci_upper'])}]"
        lines.append(
            f"| {event_type} | {arm['event_pairs']} | {arm['matches_with_pairs']} | {_fmt(raw['mean'])} | {ci} | "
            f"{_fmt(raw['p_value'], 4)} | "
            f"{_pct(raw['expected_direction_share_among_nonzero_match_means'])} | {_fmt(volume['mean'])} |"
        )
    boundary_raw = report["event_consistency"]["arms"]["boundary"]["metrics"]["raw_vader"]
    wicket_raw = report["event_consistency"]["arms"]["wicket"]["metrics"]["raw_vader"]
    lines.append(
        "Naive-direction check: isolated boundaries have mean raw-VADER delta "
        f"{_fmt(boundary_raw['mean'])} versus a positive expectation, while isolated wickets have mean "
        f"{_fmt(wicket_raw['mean'])} and only "
        f"{_pct(wicket_raw['expected_direction_share_among_nonzero_match_means'])} of nonzero match means in "
        "the naive negative direction. Because fan camps are mixed, this is evidence against a validated "
        "aggregate-direction construct rather than proof that crowds do not react."
    )
    lines.extend(
        [
            "",
            (
                f"Boundary contiguity remains a limitation: {boundary['boundary_contiguous_pairs']} of "
                f"{boundary['adjacent_interval_pairs']} adjacent interval pairs "
                f"({_pct(boundary['boundary_contiguous_share'])}) are contiguous, and "
                f"{_pct(boundary['in_window_comments_within_30s_of_boundary_share'])} of in-window comments are within "
                "30 seconds of a boundary."
            ),
            "",
            "## 5. Trivial deterministic baselines",
            "",
            report["baseline_comparison"]["design"],
            "",
            "| Comparison | Pooled Pearson | Within-match mean | Matches estimable |",
            "|---|---:|---:|---:|",
        ]
    )
    pooled = report["baseline_comparison"]["pooled_pearson"]
    within = report["baseline_comparison"]["within_match_pearson"]
    for key in ("raw_vader_vs_word_balance", "cricket_vader_vs_word_balance", "raw_vader_vs_log_comment_volume"):
        lines.append(
            f"| {key} | {_fmt(pooled[key])} | {_fmt(within[key]['mean'])} | "
            f"{within[key]['matches_with_estimable_correlation']} |"
        )
    lines.extend(
        [
            "",
            (
                "Strict same-sign/zero agreement between raw VADER and word-count balance: "
                + _pct(report["baseline_comparison"]["sign_agreement"]["strict_same_sign_or_zero_share"])
                + ". Constant zero has no variation by construction; comment volume measures "
                + "arousal/attention rather than valence."
            ),
            "",
            "## 6. Explicit verdicts",
            "",
            f"- **Construct actually measured:** {report['verdicts']['construct_actually_measured']}",
            f"- **Potential validity:** {report['verdicts']['valid_for_whom']}",
            f"- **Invalidity:** {report['verdicts']['invalid_where']}",
            f"- **Product consequence:** {report['verdicts']['product_consequence']}",
            "",
            "## Limitations",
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
                "Unsuccessful validation evidence is retained rather than suppressed: low attribution coverage, "
                "cancellation, quality contamination, weak/ambiguous probe validity, sparse isolated event support, "
                "and the absence of any predictive-edge claim are primary results of this audit."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def write_construct_validity_reports(
    report: dict[str, Any],
    output_dir: str | Path,
    *,
    stem: str,
) -> dict[str, Path]:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / f"{stem}.json"
    md_path = target / f"{stem}.md"
    stored_json = write_artifact_text(
        json_path,
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        force_compress=True,
    )
    md_path.write_text(render_construct_validity_markdown(report), encoding="utf-8")
    return {"json": stored_json, "markdown": md_path}
