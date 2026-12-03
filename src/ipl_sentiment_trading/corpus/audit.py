"""Integrity and coverage audit for the frozen corpus.

The audit does not repair or reinterpret source data. It measures whether the
stored timestamps and coverage can support point-in-time research, and reports
limitations explicitly.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

from ipl_sentiment_trading.corpus.ball_order import canonical_ball_order
from ipl_sentiment_trading.corpus.loader import (
    CORPUS_GAPS,
    available_match_ids,
    data_root,
    load_match,
)
from ipl_sentiment_trading.domain.models import CorpusMatch
from ipl_sentiment_trading.market.odds import quote_for_teams


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


_IST = timezone(timedelta(hours=5, minutes=30))


def _z_time_as_naive_ist(value: str) -> datetime:
    return (
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        .astimezone(_IST)
        .replace(tzinfo=None)
    )


def _raw_odds_provenance(match: CorpusMatch, archive_path: Path) -> dict[str, Any]:
    interval_ends = {iv.end_time for iv in match.intervals}
    boundary_quotes = sum(
        1 for snap in match.odds if snap.last_update in interval_ends
    )
    missing_proof = {
        "raw_archive_present": False,
        "boundary_quotes": boundary_quotes,
        "boundary_quotes_unverified": boundary_quotes,
    }
    if not archive_path.is_file():
        return missing_proof
    try:
        rows = json.loads(archive_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return missing_proof | {"raw_archive_error": "unreadable"}

    entries: list[tuple[datetime, datetime, str]] = []
    missing_bookmaker_rows = 0
    bookmakers: set[str] = set()
    for row in rows if isinstance(rows, list) else []:
        odds_payload = row.get("odds", {}) if isinstance(row, dict) else {}
        data = odds_payload.get("data", {})
        books = data.get("bookmakers") or []
        if not books:
            missing_bookmaker_rows += 1
            continue
        book = books[0]
        bookmaker = book.get("key") or "unknown"
        bookmakers.add(bookmaker)
        try:
            entries.append(
                (
                    _z_time_as_naive_ist(book["last_update"]),
                    _z_time_as_naive_ist(odds_payload["timestamp"]),
                    bookmaker,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue

    lags = [(snapshot - update).total_seconds() for update, snapshot, _ in entries]
    by_update = {update: (snapshot, bookmaker) for update, snapshot, bookmaker in entries}
    boundary_unverified = 0
    for snap in match.odds:
        if snap.last_update not in interval_ends:
            continue
        archived = by_update.get(snap.last_update)
        if archived is None or archived[0] > snap.last_update:
            boundary_unverified += 1

    return {
        "raw_archive_present": True,
        "raw_archive_rows": len(rows) if isinstance(rows, list) else 0,
        "raw_archive_missing_bookmaker_rows": missing_bookmaker_rows,
        "bookmakers": sorted(bookmakers),
        "odds_snapshot_lag_seconds_median": _round(median(lags) if lags else None, 1),
        "odds_snapshot_lag_seconds_max": _round(max(lags) if lags else None, 1),
        "boundary_quotes": boundary_quotes,
        "boundary_quotes_unverified": boundary_unverified,
    }


def audit_match(
    match: CorpusMatch, *, archive_odds_path: Path | None = None
) -> dict[str, Any]:
    """Return machine-readable integrity and coverage facts for one match."""
    intervals = list(match.intervals)
    inverted = [iv.name for iv in intervals if iv.end_time <= iv.start_time]

    ordering_issues: list[str] = []
    overlaps = 0
    gaps = 0
    for prev, cur in zip(intervals, intervals[1:], strict=False):
        if cur.start_time < prev.start_time or cur.end_time < prev.end_time:
            ordering_issues.append(cur.name)
        if cur.start_time < prev.end_time:
            overlaps += 1
        elif cur.start_time > prev.end_time:
            gaps += 1

    before_start = 0
    after_end = 0
    total_comments = 0
    zero_comment_intervals = 0
    for iv in intervals:
        total_comments += len(iv.comments)
        if not iv.comments:
            zero_comment_intervals += 1
        for comment in iv.comments:
            if comment.timestamp < iv.start_time:
                before_start += 1
            elif comment.timestamp >= iv.end_time:
                after_end += 1

    ordered_balls = canonical_ball_order(match.balls)
    ball_times = [ball.updated_at for ball in ordered_balls if ball.updated_at is not None]
    ball_timestamp_inversions = sum(
        1 for prev, cur in zip(ball_times, ball_times[1:], strict=False) if cur < prev
    )
    duplicate_ball_timestamps = len(ball_times) - len(set(ball_times))
    missing_ball_timestamps = len(match.balls) - len(ball_times)
    balls_delayed_by_prior_update = 0
    max_causal_delay_seconds = 0.0
    latest_prior_update = None
    for ball in ordered_balls:
        updated = ball.updated_at
        if updated is None:
            continue
        if latest_prior_update is None or updated >= latest_prior_update:
            latest_prior_update = updated
        else:
            balls_delayed_by_prior_update += 1
            max_causal_delay_seconds = max(
                max_causal_delay_seconds,
                (latest_prior_update - updated).total_seconds(),
            )

    odds_times = [snap.last_update for snap in match.odds]
    odds_gaps_minutes = [
        (cur - prev).total_seconds() / 60.0
        for prev, cur in zip(odds_times, odds_times[1:], strict=False)
    ]
    overrounds: list[float] = []
    expected_teams = {match.summary.team_a.name, match.summary.team_b.name}
    odds_team_mismatches = 0
    for snap in match.odds:
        if {price.team for price in snap.prices} != expected_teams:
            odds_team_mismatches += 1
            continue
        quote = quote_for_teams(snap, match.summary.team_a.name, match.summary.team_b.name)
        if quote is not None:
            overrounds.append(quote.overround)

    issues: list[str] = []
    if inverted:
        issues.append("inverted-interval-times")
    if ordering_issues:
        issues.append("nonmonotonic-interval-times")
    if before_start or after_end:
        issues.append("comments-outside-interval-window")
    if total_comments == 0:
        issues.append("no-comments")
    if not match.odds:
        issues.append("no-odds")
    if odds_team_mismatches:
        issues.append("odds-team-mismatch")
    if not match.balls:
        issues.append("no-ball-feed")
    if missing_ball_timestamps:
        issues.append("missing-ball-timestamps")
    if ball_timestamp_inversions:
        issues.append("nonmonotonic-ball-timestamps")
    if balls_delayed_by_prior_update:
        issues.append("ball-causality-delay")
    if not match.summary.winner:
        issues.append("missing-winner")

    limitations: list[str] = []
    if match.summary.missing_xi:
        limitations.append("missing-playing-xi")
    limitations.extend(
        [
            "no-source-provenance-metadata",
            "naive-local-timestamps",
            "retrospective-comment-upvotes",
        ]
    )

    provenance = _raw_odds_provenance(
        match, archive_odds_path or Path("__missing_odds_archive__")
    )
    if provenance.get("boundary_quotes_unverified"):
        limitations.append("odds-availability-unverified")
    bookmakers = provenance.get("bookmakers") or []
    if bookmakers and bookmakers != ["fanduel"]:
        limitations.append("non-fanduel-bookmaker")

    return {
        "match_id": match.summary.match_id,
        "teams": [match.summary.team_a.name, match.summary.team_b.name],
        "date": match.summary.date,
        "round": match.summary.round,
        "winner": match.summary.winner,
        "intervals": len(intervals),
        "comments": total_comments,
        "zero_comment_intervals": zero_comment_intervals,
        "odds_snapshots": len(match.odds),
        "odds_team_mismatches": odds_team_mismatches,
        "ball_feed_rows": len(match.balls),
        "chunk_embedded_ball_rows": sum(len(iv.balls) for iv in intervals),
        "inverted_intervals": inverted,
        "nonmonotonic_intervals": ordering_issues,
        "interval_overlap_count": overlaps,
        "interval_gap_count": gaps,
        "comments_before_interval_start": before_start,
        "comments_after_interval_end": after_end,
        "comments_outside_interval_window": before_start + after_end,
        "missing_ball_timestamps": missing_ball_timestamps,
        "ball_timestamp_inversions": ball_timestamp_inversions,
        "duplicate_ball_timestamps": duplicate_ball_timestamps,
        "balls_delayed_by_prior_update": balls_delayed_by_prior_update,
        "max_causal_delay_minutes": _round(max_causal_delay_seconds / 60.0, 1),
        "max_odds_gap_minutes": _round(max(odds_gaps_minutes) if odds_gaps_minutes else None),
        "overround_min": _round(min(overrounds) if overrounds else None, 6),
        "overround_max": _round(max(overrounds) if overrounds else None, 6),
        "missing_playing_xi": match.summary.missing_xi,
        "odds_provenance": provenance,
        "issues": issues,
        "limitations": limitations,
    }


def audit_corpus(root: Path | str | None = None) -> dict[str, Any]:
    """Audit every loadable match in the frozen corpus."""
    base = data_root(root)
    ids = available_match_ids(base)
    archive_root = base.parent / "archive" / "data_collection" / "the_odds_api" / "2024"
    matches = [
        audit_match(
            load_match(match_id, root=base),
            archive_odds_path=archive_root / f"{match_id}.json",
        )
        for match_id in ids
    ]
    total_comments = sum(m["comments"] for m in matches)
    misplaced = sum(m["comments_outside_interval_window"] for m in matches)
    bookmaker_matches: dict[str, list[int]] = {}
    for audited in matches:
        for bookmaker in audited["odds_provenance"].get("bookmakers") or []:
            bookmaker_matches.setdefault(bookmaker, []).append(audited["match_id"])
    return {
        "schema_version": 1,
        "corpus": "frozen IPL 2024",
        "matches_available": len(matches),
        "matches_missing": list(CORPUS_GAPS),
        "totals": {
            "intervals": sum(m["intervals"] for m in matches),
            "comments": total_comments,
            "comments_outside_interval_window": misplaced,
            "comments_outside_interval_window_pct": round(
                100.0 * misplaced / total_comments, 3
            ) if total_comments else 0.0,
            "odds_snapshots": sum(m["odds_snapshots"] for m in matches),
            "odds_team_mismatches": sum(m["odds_team_mismatches"] for m in matches),
            "ball_feed_rows": sum(m["ball_feed_rows"] for m in matches),
            "ball_timestamp_inversions": sum(m["ball_timestamp_inversions"] for m in matches),
            "duplicate_ball_timestamps": sum(m["duplicate_ball_timestamps"] for m in matches),
            "balls_delayed_by_prior_update": sum(
                m["balls_delayed_by_prior_update"] for m in matches
            ),
            "max_causal_delay_minutes": _round(max(
                (m["max_causal_delay_minutes"] or 0 for m in matches), default=0
            ), 1),
            "boundary_quotes": sum(
                m["odds_provenance"].get("boundary_quotes", 0) for m in matches
            ),
            "boundary_quotes_unverified": sum(
                m["odds_provenance"].get("boundary_quotes_unverified", 0) for m in matches
            ),
        },
        "bookmaker_matches": bookmaker_matches,
        "matches_with_issues": {
            m["match_id"]: m["issues"] for m in matches if m["issues"]
        },
        "matches_without_comments": [m["match_id"] for m in matches if m["comments"] == 0],
        "matches_with_odds_team_mismatch": [
            m["match_id"] for m in matches if m["odds_team_mismatches"]
        ],
        "matches_missing_playing_xi": [
            m["match_id"] for m in matches if m["missing_playing_xi"]
        ],
        "matches": matches,
    }


def audit_markdown(report: dict[str, Any]) -> str:
    """Render the audit as a compact human-readable report."""
    totals = report["totals"]
    lines = [
        "# Frozen corpus integrity audit",
        "",
        "This audit measures the stored files as they are. It does not repair timestamps or infer missing provenance.",
        "",
        "## Summary",
        "",
        f"- Corpus: {report['corpus']}",
        f"- Matches available: {report['matches_available']}",
        f"- Missing match ids: {', '.join(map(str, report['matches_missing']))}",
        f"- Intervals: {totals['intervals']}",
        f"- Comments: {totals['comments']}",
        (
            "- Comments outside their assigned interval window: "
            f"{totals['comments_outside_interval_window']} "
            f"({totals['comments_outside_interval_window_pct']:.2f}%)"
        ),
        f"- Odds snapshots: {totals['odds_snapshots']}",
        f"- Odds snapshots for the wrong pair of teams: {totals['odds_team_mismatches']}",
        f"- Ball rows: {totals['ball_feed_rows']}",
        f"- Ball timestamp inversions: {totals['ball_timestamp_inversions']}",
        f"- Duplicate ball timestamps: {totals['duplicate_ball_timestamps']}",
        (
            "- Balls whose own update time is earlier than a prior ball's update "
            f"(causal-order delay): {totals['balls_delayed_by_prior_update']}; "
            f"maximum {totals['max_causal_delay_minutes']} minutes"
        ),
        (
            "- Boundary quotes without archived proof of availability at the decision "
            f"boundary: {totals['boundary_quotes_unverified']} of {totals['boundary_quotes']}"
        ),
        f"- Matches without comments: {', '.join(map(str, report['matches_without_comments'])) or 'none'}",
        (
            "- Bookmakers in archived source: "
            + "; ".join(
                f"{book} ({len(ids)} matches)"
                for book, ids in sorted(report["bookmaker_matches"].items())
            )
        ),
        "",
        "## Matches requiring quarantine or manual review",
        "",
        "| Match | Teams | Issues | Comments outside window |",
        "|---:|---|---|---:|",
    ]
    for match in report["matches"]:
        if not match["issues"]:
            continue
        teams = " vs ".join(match["teams"])
        issues = ", ".join(match["issues"])
        lines.append(
            f"| {match['match_id']} | {teams} | {issues} | "
            f"{match['comments_outside_interval_window']} |"
        )
    lines.extend(
        [
            "",
            "## Standing limitations",
            "",
            (
                "Every match currently lacks playing-XI data and machine-readable "
                "source provenance. Timestamps are stored as naive local wall times, "
                "and comment upvotes were captured retrospectively rather than as "
                "they appeared at decision time."
            ),
            "",
        ]
    )
    return "\n".join(lines)
