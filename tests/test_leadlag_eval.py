from __future__ import annotations

import json
from datetime import datetime, timedelta

from ipl_sentiment_trading.artifact_store import read_artifact_text
from ipl_sentiment_trading.domain.models import (
    CorpusMatch,
    Interval,
    MatchSummary,
    RawBall,
    RawBallScore,
    TeamRef,
)
from ipl_sentiment_trading.research.leadlag_eval import (
    LeadLagConfig,
    LeadLagMatchPanel,
    LeadLagRow,
    _match_arm_effect,
    build_match_panel,
    circular_placebo_maps,
    circularly_rotated_sentiment,
    circularly_rotated_sentiment_with_sources,
    evaluate_arm,
    evaluate_corpus_panels,
    pearson_correlation,
    summarize_cluster_values,
    write_leadlag_reports,
)


def _row(index: int, x: float | None, y: float | None, *, minutes: int = 5) -> LeadLagRow:
    start = datetime(2024, 5, 26, 20, 0) + timedelta(minutes=minutes * index)
    end = start + timedelta(minutes=minutes)
    return LeadLagRow(
        sequence_index=index,
        interval_name=f"chunk_{index + 1}",
        start_time=start,
        end_time=end,
        is_pregame=False,
        is_innings_break=False,
        in_scope=True,
        terminal_censored=False,
        sentiment_balance=x,
        sentiment_volume_a=10 if x is not None else 0,
        sentiment_volume_b=10 if x is not None else 0,
        comments_used=20 if x is not None else 0,
        comments_quarantined=0,
        targets={"market_revision": None, "pro_a_runs": y, "pro_a_wickets": None},
        market_boundary_probability=None,
        market_previous_boundary_probability=None,
        market_boundary_exact=False,
        market_previous_boundary_exact=False,
    )


def _panel(rows: list[LeadLagRow], match_id: int = 1) -> LeadLagMatchPanel:
    return LeadLagMatchPanel(
        match_id=match_id,
        start_time=datetime(2024, 5, 26, 20, 0),
        team_a="Team A",
        team_b="Team B",
        rows=tuple(rows),
    )


def test_pearson_correlation_perfect_and_degenerate():
    assert pearson_correlation([(1, 2), (2, 4), (3, 6)]) == 1.0
    assert pearson_correlation([(1, 2), (1, 4), (1, 6)]) is None


def test_circular_placebo_rotates_only_observed_values_over_fixed_positions():
    rows = [_row(0, 0.1, 0), _row(1, None, 0), _row(2, 0.3, 0), _row(3, 0.4, 0)]
    rotated = circularly_rotated_sentiment(tuple(rows), shift=1)
    assert rotated[0] == 0.4
    assert rotated[1] is None
    assert rotated[2] == 0.1
    assert rotated[3] == 0.3
    assert len(circular_placebo_maps(tuple(rows))) >= 2


def test_reaction_alignment_and_boundary_guard_are_explicit():
    targets = [-4.0, 2.0, 6.0, -2.0, 5.0, -3.0, 1.0, 4.0] * 3
    xs = [0.0] + [value / 20.0 for value in targets[:-1]]
    rows = [_row(index, xs[index], targets[index]) for index in range(24)]
    panel = _panel(rows)
    config = LeadLagConfig(min_pairs_per_match=10, bootstrap_replicates=100)

    nominal = evaluate_arm([panel], target_key="pro_a_runs", offset=-1, config=config)
    assert nominal.mean_effect is not None
    assert nominal.mean_effect > 0.99
    assert nominal.diagnostics.ordering_counts["after_contiguous"] == 23
    assert nominal.guarded_mean_effect is None
    assert nominal.guarded_n_pairs == 0
    assert nominal.diagnostics.boundary_contiguous_excluded == 23

    separated = evaluate_arm([panel], target_key="pro_a_runs", offset=-2, config=config)
    assert separated.diagnostics.ordering_counts["after_separated"] == 22
    assert separated.guarded_mean_effect is not None


def test_simultaneous_alignment_is_overlapping_not_ordered():
    rows = [_row(index, (index % 5) / 10, float(index % 3)) for index in range(20)]
    arm = evaluate_arm(
        [_panel(rows)],
        target_key="pro_a_runs",
        offset=0,
        config=LeadLagConfig(min_pairs_per_match=10, bootstrap_replicates=100),
    )
    assert arm.direction == "simultaneous"
    assert arm.diagnostics.ordering_counts["overlapping"] == 20
    assert arm.interpretation == "inconclusive: too few independent match clusters"


def test_single_cluster_uncertainty_is_not_estimable():
    summary = summarize_cluster_values(
        [0.5], seed=1, bootstrap_replicates=100, confidence_level=0.95
    )
    assert summary.mean == 0.5
    assert summary.ci_lower is None
    assert summary.ci_upper is None
    assert summary.p_value is None


def test_structurally_inverted_match_is_excluded_before_replay():
    team = TeamRef(name="Team A", abbreviation="TA")
    other = TeamRef(name="Team B", abbreviation="TB")
    start = datetime(2024, 5, 26, 20, 0)
    intervals = [
        Interval(name="bad", start_time=start + timedelta(hours=1), end_time=start),
        Interval(name="ok", start_time=start, end_time=start + timedelta(minutes=5)),
    ]
    match = CorpusMatch(
        summary=MatchSummary(match_id=999, team_a=team, team_b=other),
        intervals=intervals,
        odds=[],
        balls=[],
    )
    panel = build_match_panel(match)
    assert not panel.usable
    assert "inverted interval time" in panel.exclusion_reasons[0]


def test_empty_support_evaluation_writes_machine_readable_reports(tmp_path):
    panel = _panel([_row(index, 0.1, 1.0) for index in range(3)])
    config = LeadLagConfig(
        min_pairs_per_match=2,
        min_train_matches=10,
        validation_matches=2,
        test_matches=2,
        bootstrap_replicates=100,
    )
    evaluation = evaluate_corpus_panels([panel], config=config)
    paths = write_leadlag_reports(evaluation, tmp_path, stem="toy")
    payload = json.loads(read_artifact_text(paths["json"]))
    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert payload["schema_version"] == "leadlag-eval/v1"
    assert payload["support"]["usable_matches"] == 1
    assert len(payload["effects"]) == 15
    assert "\n\n## Bottom line\n" in markdown
    assert "not confirmatory" in markdown
    assert "chronological train/validation/test blocks measure temporal stability" in markdown


def test_mixed_innings_window_targets_use_per_ball_attribution():
    team_a = TeamRef(name="Team A", abbreviation="TA")
    team_b = TeamRef(name="Team B", abbreviation="TB")
    start = datetime(2024, 5, 26, 20, 0)
    intervals = [
        Interval(name="chunk_1", start_time=start, end_time=start + timedelta(minutes=5)),
        Interval(
            name="chunk_2",
            start_time=start + timedelta(minutes=5),
            end_time=start + timedelta(minutes=10),
        ),
    ]
    balls = [
        RawBall(
            ball=1.0,
            updated_at=start + timedelta(minutes=6),
            name="Team A",
            score=RawBallScore(runs=4, four=True, ball=True),
        ),
        RawBall(
            ball=1.0,
            updated_at=start + timedelta(minutes=7),
            name="Team B",
            score=RawBallScore(runs=1, ball=True),
        ),
    ]
    match = CorpusMatch(
        summary=MatchSummary(match_id=998, team_a=team_a, team_b=team_b),
        intervals=intervals,
        odds=[],
        balls=balls,
    )
    panel = build_match_panel(match)
    assert panel.usable
    row = panel.rows[1]
    assert row.targets["pro_a_runs"] == 3.0
    assert row.targets["pro_a_wickets"] == 0.0


def test_placebo_excludes_pairs_where_target_interval_supplies_rotated_sentiment():
    rows = [_row(index, (index % 4) / 10, float(index % 2)) for index in range(24)]
    effect, n_pairs, diagnostics = _match_arm_effect(
        _panel(rows),
        target_key="pro_a_runs",
        offset=1,
        min_pairs=1,
        ordering_guard_seconds=1.0,
        sentiment_values={row.sequence_index: row.sentiment_balance for row in rows},
        sentiment_source_indices={row.sequence_index: row.sequence_index + 1 for row in rows},
    )
    assert diagnostics.placebo_self_pair_excluded == 23
    assert n_pairs == 0
    assert effect is None


def test_wide_only_window_retains_scored_runs_as_target():
    team_a = TeamRef(name="Team A", abbreviation="TA")
    team_b = TeamRef(name="Team B", abbreviation="TB")
    start = datetime(2024, 5, 26, 20, 0)
    intervals = [Interval(name="chunk_1", start_time=start, end_time=start + timedelta(minutes=5))]
    balls = [
        RawBall(
            ball=1.0,
            updated_at=start + timedelta(minutes=1),
            name="Team A",
            score=RawBallScore(name="Wide", runs=1, ball=False),
        )
    ]
    match = CorpusMatch(
        summary=MatchSummary(match_id=997, team_a=team_a, team_b=team_b),
        intervals=intervals,
        odds=[],
        balls=balls,
    )
    panel = build_match_panel(match)
    assert panel.rows[0].targets["pro_a_runs"] == 1.0
    assert panel.rows[0].targets["pro_a_wickets"] == 0.0



def test_unit_rotation_shift_minus_one_self_pairs_adjacent_lead_targets():
    rows = [_row(index, (index % 4) / 10, float(index % 2)) for index in range(24)]
    values, sources = circularly_rotated_sentiment_with_sources(tuple(rows), shift=23)
    assert sources[0] == 1
    _effect, n_pairs, diagnostics = _match_arm_effect(
        _panel(rows),
        target_key="pro_a_runs",
        offset=1,
        min_pairs=1,
        ordering_guard_seconds=1.0,
        sentiment_values=values,
        sentiment_source_indices=sources,
    )
    assert diagnostics.placebo_self_pair_excluded == 23
    assert n_pairs == 0
