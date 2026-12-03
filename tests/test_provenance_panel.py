"""Unit tests for the provenance architecture using synthetic fixtures only."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ipl_sentiment_trading.provenance.manifests import SOURCE_MANIFESTS
from ipl_sentiment_trading.provenance.panel import (
    CORE_FACETS,
    ExpectedMatch,
    build_season_panel,
    coverage_report_markdown,
    expected_matches_from_denominator,
)
from ipl_sentiment_trading.provenance.schemas import (
    ArtifactRef,
    CoverageState,
    FieldProvenance,
    MatchCoverageDenominator,
    MeasurementTimeRole,
    MissingnessReason,
    MissingnessRecord,
    Mutability,
    ObservationFacet,
    QuarantineReason,
    RawObservation,
    TemporalProvenance,
    TimestampSemantics,
    VerificationStatus,
    automatic_quarantine_decisions,
)

BUILT_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
RETRIEVED_AT = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)


def artifact(name: str = "synthetic-artifact") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=name,
        source_id="synthetic.source",
        uri="test://synthetic-artifact",
        sha256="0" * 64,
        byte_size=10,
        media_type="application/json",
        retrieved_at=RETRIEVED_AT,
    )


def observation(
    observation_id: str,
    match_key: str,
    facets: tuple[ObservationFacet, ...],
    *,
    field_provenance: tuple[FieldProvenance, ...] = (),
) -> RawObservation:
    return RawObservation(
        observation_id=observation_id,
        source_id="synthetic.source",
        artifact=artifact(),
        season=2099,
        match_key=match_key,
        facets=facets,
        temporal=TemporalProvenance(
            event_time=datetime(2099, 4, 1, 14, 0, tzinfo=UTC),
            event_time_semantics=TimestampSemantics.UTC_INSTANT,
        ),
        payload={"synthetic": True, "observation": observation_id},
        field_provenance=field_provenance,
    )


def instant_field(facet: ObservationFacet) -> FieldProvenance:
    return FieldProvenance(
        facet=facet,
        field_path=facet.value,
        timestamp_semantics=TimestampSemantics.UTC_INSTANT,
        measurement_time_role=MeasurementTimeRole.EVENT_TIME,
        mutability=Mutability.IMMUTABLE,
    )


def test_source_manifests_are_valid_and_explicitly_costed():
    assert len(SOURCE_MANIFESTS) == 5
    assert {manifest.access_cost.value for manifest in SOURCE_MANIFESTS} >= {
        "free-public",
        "free-account-or-package",
        "paid",
    }
    assert all(
        manifest.retrieval_time_semantics is TimestampSemantics.RETRIEVAL_INSTANT
        for manifest in SOURCE_MANIFESTS
    )


def test_denominator_requires_exact_unique_match_keys():
    with pytest.raises(ValidationError, match="unique match_keys"):
        MatchCoverageDenominator(
            season=2099,
            expected_match_count=2,
            match_keys=("only-one",),
            denominator_source_id="synthetic.denominator",
            verification_status=VerificationStatus.INFERENCE,
        )


def test_denominator_expansion_requires_explicit_keys():
    denominator = MatchCoverageDenominator(
        season=2099,
        expected_match_count=2,
        match_keys=("m1", "m2"),
        denominator_source_id="synthetic.denominator",
        verification_status=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
    )
    assert [match.match_key for match in expected_matches_from_denominator(denominator)] == ["m1", "m2"]
    keyless = denominator.model_copy(update={"match_keys": ()})
    with pytest.raises(ValueError, match="explicit denominator match keys"):
        expected_matches_from_denominator(keyless)


def test_automatic_quarantine_targets_retrospective_mutable_score_not_text():
    reddit_like = observation(
        "comment-synthetic-1",
        "m1",
        (ObservationFacet.SENTIMENT_TEXT, ObservationFacet.SENTIMENT_SCORE),
        field_provenance=(
            instant_field(ObservationFacet.SENTIMENT_TEXT),
            FieldProvenance(
                facet=ObservationFacet.SENTIMENT_SCORE,
                field_path="score",
                timestamp_semantics=TimestampSemantics.UTC_INSTANT,
                measurement_time_role=MeasurementTimeRole.RETRIEVAL_TIME,
                mutability=Mutability.MUTABLE,
            ),
        ),
    )
    decisions = automatic_quarantine_decisions([reddit_like], decided_at=BUILT_AT)
    assert len(decisions) == 1
    assert decisions[0].target_facet is ObservationFacet.SENTIMENT_SCORE
    assert decisions[0].reason is QuarantineReason.RETROSPECTIVE_MEASUREMENT


def test_panel_leaves_missing_values_absent_and_counts_explicit_denominator():
    expected = [
        ExpectedMatch(season=2099, match_key="m1"),
        ExpectedMatch(season=2099, match_key="m2"),
    ]
    observations = [
        observation("cricket-m1", "m1", (ObservationFacet.CRICKET_STRUCTURE, ObservationFacet.BALL_BY_BALL)),
        observation("odds-m1", "m1", (ObservationFacet.MARKET_ODDS,)),
        observation(
            "comment-m1",
            "m1",
            (ObservationFacet.SENTIMENT_TEXT, ObservationFacet.SENTIMENT_SCORE),
            field_provenance=(
                instant_field(ObservationFacet.SENTIMENT_TEXT),
                FieldProvenance(
                    facet=ObservationFacet.SENTIMENT_SCORE,
                    field_path="score",
                    timestamp_semantics=TimestampSemantics.UTC_INSTANT,
                    measurement_time_role=MeasurementTimeRole.RETRIEVAL_TIME,
                    mutability=Mutability.MUTABLE,
                ),
            ),
        ),
    ]
    decisions = automatic_quarantine_decisions(observations, decided_at=BUILT_AT)
    panel = build_season_panel(
        season=2099,
        expected_matches=expected,
        observations=observations,
        quarantine_decisions=decisions,
        core_sufficiency=dict.fromkeys(CORE_FACETS, 1),
        built_at=BUILT_AT,
    )

    assert panel.match_count == 2
    m1 = panel.matches[0]
    m2 = panel.matches[1]
    assert m1.core_ready is True
    assert m1.has_any_core_evidence is True
    assert m1.weighted_sentiment_ready is False
    assert m1.facets[ObservationFacet.SENTIMENT_SCORE].state is CoverageState.QUARANTINED_ONLY
    assert m2.core_ready is False
    assert m2.facets[ObservationFacet.MARKET_ODDS].state is CoverageState.MISSING
    assert m2.facets[ObservationFacet.MARKET_ODDS].observation_ids == ()
    assert panel.coverage_by_facet[ObservationFacet.MARKET_ODDS].observed_matches == 1
    assert panel.coverage_by_facet[ObservationFacet.MARKET_ODDS].coverage_ratio == 0.5


def test_weighted_sentiment_ready_requires_text_and_weight_score():
    expected = [ExpectedMatch(season=2099, match_key="m1")]
    score_only = build_season_panel(
        season=2099,
        expected_matches=expected,
        observations=[
            observation("score-m1", "m1", (ObservationFacet.SENTIMENT_SCORE,)),
        ],
        built_at=BUILT_AT,
    )
    assert score_only.matches[0].weighted_sentiment_ready is False

    text_and_score = build_season_panel(
        season=2099,
        expected_matches=expected,
        observations=[
            observation("text-m1", "m1", (ObservationFacet.SENTIMENT_TEXT,)),
            observation("score-m1", "m1", (ObservationFacet.SENTIMENT_SCORE,)),
        ],
        built_at=BUILT_AT,
    )
    assert text_and_score.matches[0].weighted_sentiment_ready is True


def test_supplied_missingness_reason_overrides_unexplained_absence():
    supplied = MissingnessRecord(
        missingness_id="missing-odds-m1",
        season=2099,
        match_key="m1",
        facet=ObservationFacet.MARKET_ODDS,
        reason=MissingnessReason.SOURCE_ACCESS_PAID,
        confidence=VerificationStatus.VERIFIED_DOCUMENTATION,
        detail="Historical access requires a paid plan in this synthetic example.",
        observed_at=BUILT_AT,
    )
    panel = build_season_panel(
        season=2099,
        expected_matches=[ExpectedMatch(season=2099, match_key="m1")],
        observations=[],
        missingness_records=[supplied],
        built_at=BUILT_AT,
    )
    coverage = panel.matches[0].facets[ObservationFacet.MARKET_ODDS]
    assert coverage.missingness[0].reason is MissingnessReason.SOURCE_ACCESS_PAID
    assert coverage.observation_ids == ()


def test_out_of_denominator_observations_are_rejected():
    with pytest.raises(ValueError, match="outside the season denominator"):
        build_season_panel(
            season=2099,
            expected_matches=[ExpectedMatch(season=2099, match_key="m1")],
            observations=[observation("stray", "not-in-denominator", (ObservationFacet.MARKET_ODDS,))],
            built_at=BUILT_AT,
        )


def test_panel_lineage_changes_when_quarantine_inputs_change():
    obs = observation(
        "comment-lineage",
        "m1",
        (ObservationFacet.SENTIMENT_TEXT, ObservationFacet.SENTIMENT_SCORE),
        field_provenance=(
            instant_field(ObservationFacet.SENTIMENT_TEXT),
            FieldProvenance(
                facet=ObservationFacet.SENTIMENT_SCORE,
                field_path="score",
                timestamp_semantics=TimestampSemantics.UTC_INSTANT,
                measurement_time_role=MeasurementTimeRole.RETRIEVAL_TIME,
                mutability=Mutability.MUTABLE,
            ),
        ),
    )
    decisions = automatic_quarantine_decisions([obs], decided_at=BUILT_AT)
    kwargs = {
        "season": 2099,
        "expected_matches": [ExpectedMatch(season=2099, match_key="m1")],
        "observations": [obs],
        "built_at": BUILT_AT,
    }
    active_panel = build_season_panel(**kwargs, quarantine_decisions=decisions)
    inactive = [decision.model_copy(update={"active": False}) for decision in decisions]
    inactive_panel = build_season_panel(**kwargs, quarantine_decisions=inactive)
    assert active_panel.derivation.derived_record_id != inactive_panel.derivation.derived_record_id


def test_markdown_report_shows_missingness_not_zero_fill():
    panel = build_season_panel(
        season=2099,
        expected_matches=[ExpectedMatch(season=2099, match_key="m1")],
        observations=[],
        built_at=BUILT_AT,
    )
    text = coverage_report_markdown(panel)
    assert "missing (unexplained-absence)" in text
    match_row = next(line for line in text.splitlines() if line.startswith("| m1 |"))
    assert match_row.count("missing (unexplained-absence)") == 5


def test_instant_event_semantics_require_aware_event_time():
    with pytest.raises(ValidationError, match="instant event semantics"):
        TemporalProvenance(event_time_semantics=TimestampSemantics.UTC_INSTANT)


def test_payload_hash_is_computed_and_retrieval_time_inherited():
    obs = observation("hash-check", "m1", (ObservationFacet.MARKET_ODDS,))
    assert len(obs.payload_sha256) == 64
    assert obs.temporal.retrieval_time == RETRIEVED_AT


def test_core_ready_is_not_claimed_without_explicit_sufficiency_thresholds():
    expected = [ExpectedMatch(season=2099, match_key="m1")]
    observations = [
        observation("cricket-m1", "m1", (ObservationFacet.CRICKET_STRUCTURE, ObservationFacet.BALL_BY_BALL)),
        observation("odds-m1", "m1", (ObservationFacet.MARKET_ODDS,)),
        observation("comment-m1", "m1", (ObservationFacet.SENTIMENT_TEXT,)),
    ]
    panel = build_season_panel(
        season=2099,
        expected_matches=expected,
        observations=observations,
        built_at=BUILT_AT,
    )
    match = panel.matches[0]
    assert match.has_any_core_evidence is True
    assert match.core_ready is False


def test_partial_core_evidence_is_any_evidence_but_not_core_ready():
    panel = build_season_panel(
        season=2099,
        expected_matches=[ExpectedMatch(season=2099, match_key="m1")],
        observations=[
            observation("cricket-m1", "m1", (ObservationFacet.CRICKET_STRUCTURE,))
        ],
        built_at=BUILT_AT,
    )
    row = panel.matches[0]
    assert row.has_any_core_evidence is True
    assert row.core_ready is False
    assert row.facets[ObservationFacet.BALL_BY_BALL].state is CoverageState.MISSING
