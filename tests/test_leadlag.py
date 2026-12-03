from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from ipl_sentiment_trading.research.leadlag import (
    SeriesPoint,
    TimestampUncertainty,
    align_series,
    build_experiment_grid,
    circular_value_placebo,
    parse_resolution,
    point_from_window,
)


def test_parse_resolution_explicit_units():
    assert parse_resolution("30s") == timedelta(seconds=30)
    assert parse_resolution("5min") == timedelta(minutes=5)
    assert parse_resolution("1h") == timedelta(hours=1)
    assert parse_resolution(90) == timedelta(seconds=90)
    with pytest.raises(ValueError):
        parse_resolution("1day")


def test_observation_timestamp_uncertainty_is_resolution_width_not_instant():
    observed = datetime(2024, 5, 26, 20, 0, 30)
    uncertainty = TimestampUncertainty.for_observation(observed, "1min")
    assert uncertainty.nominal == observed
    assert uncertainty.earliest == datetime(2024, 5, 26, 20, 0)
    assert uncertainty.latest == datetime(2024, 5, 26, 20, 1)
    assert uncertainty.resolution == timedelta(minutes=1)
    assert uncertainty.basis == "naive corpus wall clock"
    assert "timezone labels are stripped" in uncertainty.notes[0]


def test_window_uncertainty_preserves_measurement_span():
    point = point_from_window(
        datetime(2024, 5, 26, 20, 0),
        datetime(2024, 5, 26, 20, 5),
        0.4,
        label="sentiment window",
        resolution="5min",
    )
    assert point.time.earliest == datetime(2024, 5, 26, 20, 0)
    assert point.time.latest == datetime(2024, 5, 26, 20, 5)
    assert point.time.nominal == datetime(2024, 5, 26, 20, 5)


def test_experiment_grid_encodes_signed_lead_lag_and_placebo_arms():
    grid = build_experiment_grid("5min", lead_steps=(1,), lag_steps=(1, 2), placebo_steps=(-4, 4))
    by_name = {arm.name: arm for arm in grid}
    assert by_name["simultaneous"].offset == timedelta(0)
    assert by_name["lead_1x"].offset == timedelta(minutes=5)
    assert by_name["lead_1x"].kind == "lead"
    assert by_name["lag_1x"].offset == -timedelta(minutes=5)
    assert by_name["lag_2x"].offset == -timedelta(minutes=10)
    assert by_name["placebo_+4x"].kind == "placebo"
    assert by_name["placebo_-4x"].offset == -timedelta(minutes=20)


def _point(minute: int, second: int, value: float, label: str) -> SeriesPoint:
    return SeriesPoint(
        time=TimestampUncertainty.for_observation(datetime(2024, 5, 26, 20, minute, second), "1min"),
        value=value,
        label=label,
    )


def test_circular_value_placebo_rotates_values_without_moving_timestamps():
    points = [
        _point(0, 0, 0.1, "first"),
        _point(1, 0, 0.2, "second"),
        _point(2, 0, 0.3, "third"),
    ]
    placebo = circular_value_placebo(points, shift=1)
    assert [point.value for point in placebo] == [0.3, 0.1, 0.2]
    assert [point.time.nominal for point in placebo] == [point.time.nominal for point in points]
    assert placebo[0].metadata["placebo"] == "circular_value_shift_1"
    with pytest.raises(ValueError):
        circular_value_placebo(points, shift=3)


def test_strict_lead_alignment_accepts_definitely_ordered_pair():
    sentiment = [_point(0, 30, 0.8, "early crowd")]
    target = [_point(5, 30, 0.2, "later market")]
    arm = build_experiment_grid("1min", lead_steps=(5,), lag_steps=(), placebo_steps=(), include_simultaneous=False)[0]
    result = align_series(sentiment, target, arm, strict=True)
    assert len(result.pairs) == 1
    assert result.pairs[0].ordering == "before"
    assert result.exclusions == ()


def test_strict_alignment_drops_pairs_whose_uncertainty_overlaps():
    sentiment = [
        SeriesPoint(
            time=TimestampUncertainty.for_window(
                datetime(2024, 5, 26, 20, 0),
                datetime(2024, 5, 26, 20, 5),
                "5min",
            ),
            value=0.8,
            label="wide crowd window",
        )
    ]
    target = [_point(5, 30, 0.2, "adjacent market")]
    arm = build_experiment_grid("5min", lead_steps=(), lag_steps=(), placebo_steps=(), include_simultaneous=True)[0]
    result = align_series(sentiment, target, arm, strict=True)
    assert result.pairs == ()
    assert result.exclusions[0].reason == "uncertainty intervals do not overlap at simultaneous alignment"


def test_overlapping_simultaneous_pair_is_explicitly_not_ordered():
    sentiment = [
        SeriesPoint(
            time=TimestampUncertainty.for_window(
                datetime(2024, 5, 26, 20, 0),
                datetime(2024, 5, 26, 20, 4, 30),
                "5min",
            ),
            value=0.8,
            label="crowd window",
        )
    ]
    target = [_point(2, 30, 0.2, "inside market")]
    arm = build_experiment_grid("5min", lead_steps=(), lag_steps=(), placebo_steps=(), include_simultaneous=True)[0]
    result = align_series(sentiment, target, arm, strict=True)
    assert len(result.pairs) == 1
    assert result.pairs[0].ordering == "overlapping"
