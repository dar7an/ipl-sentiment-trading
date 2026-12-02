"""Offline tests for independently curated IPL structural-denominator validation."""

from datetime import UTC, datetime

from ipl_sentiment_trading.provenance.cricsheet import (
    CricsheetArchiveInspection,
    CricsheetSeasonInspection,
    infer_structural_denominators,
)
from ipl_sentiment_trading.provenance.denominator_validation import (
    INDEPENDENT_DENOMINATORS,
    SOURCES,
    StructuralValidationStatus,
    denominator_validation_markdown,
    denominator_validation_payload,
    independent_match_keys,
    validate_cricsheet_denominators,
)
from ipl_sentiment_trading.provenance.schemas import MatchCoverageDenominator, VerificationStatus


def _inspection(seasons: tuple[tuple[int, int, tuple[int, ...], tuple[str, ...]], ...]):
    return CricsheetArchiveInspection(
        zip_member_count=3,
        json_file_count=1,
        readme_declared_match_count=1,
        readme_member_present=True,
        license_member_present=True,
        data_versions=("1.3.0",),
        delivery_keys=("batter",),
        time_like_delivery_keys=(),
        matches_with_info_missing=0,
        matches_missing_players=0,
        matches_missing_registry=0,
        target_json_file_count=1,
        seasons=tuple(
            CricsheetSeasonInspection(
                season=season,
                cricsheet_season_labels=(str(season),),
                observed_file_count=file_count,
                league_match_numbers_observed=(),
                missing_league_match_numbers=missing,
                playoff_stages_observed=stages,
                delivery_count=0,
                super_over_innings_count=0,
            )
            for season, file_count, missing, stages in seasons
        ),
    )


def test_independent_records_cover_target_shape_and_bounded_sources():
    assert len(INDEPENDENT_DENOMINATORS) == 11
    assert {record.season for record in INDEPENDENT_DENOMINATORS} == set(range(2016, 2027))
    for record in INDEPENDENT_DENOMINATORS:
        assert len(independent_match_keys(record)) == record.total_match_count
        assert record.source_ids
        for source_id in record.source_ids:
            source = SOURCES[source_id]
            assert source.url.startswith("https://")
            assert source.establishes
            assert source.retrieved_on.isoformat() == "2026-12-02"


def test_real_shape_corroborates_zero_ball_cricsheet_gaps():
    inspection = _inspection(
        (
            (2017, 59, (29,), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),
            (2024, 71, (63, 66, 70), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),
        )
    )
    denominators = infer_structural_denominators(inspection)
    rows = validate_cricsheet_denominators(inspection, denominators)
    assert [row.status for row in rows] == [
        StructuralValidationStatus.CORROBORATED,
        StructuralValidationStatus.CORROBORATED,
    ]
    assert rows[0].corroborated_zero_ball_matches == (29,)
    assert rows[1].corroborated_zero_ball_matches == (63, 66, 70)
    assert rows[1].expected_cricsheet_file_count == 71


def test_unexplained_gap_contradicts_structural_validation():
    inspection = _inspection(((2018, 59, (17,), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    rows = validate_cricsheet_denominators(inspection, infer_structural_denominators(inspection))
    assert rows[0].status is StructuralValidationStatus.CONTRADICTED
    assert any("not independently explained" in issue for issue in rows[0].issues)


def test_2016_elimination_final_is_naming_variant_not_contradiction():
    inspection = _inspection(((2016, 60, (), ("Qualifier 1", "Elimination Final", "Qualifier 2", "Final")),))
    rows = validate_cricsheet_denominators(inspection, infer_structural_denominators(inspection))
    assert rows[0].status is StructuralValidationStatus.CORROBORATED


def test_report_is_bounded_and_contains_exact_source_claims():
    inspection = _inspection(((2017, 59, (29,), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    denominators = infer_structural_denominators(inspection)
    report = denominator_validation_markdown(
        inspection,
        denominators,
        generated_at=datetime(2026, 12, 2, tzinfo=UTC),
    )
    assert "does not validate delivery clocks" in report
    assert "https://www.iplt20.com/matches/0c42ae3c-bcfd-4240-bdcf-69f59788eef4" in report
    assert "abandoned without a ball bowled" in report
    assert "Does not state whether a Cricsheet JSON should exist" in report
    payload = denominator_validation_payload(inspection, denominators, generated_at=datetime(2026, 12, 2, tzinfo=UTC))
    assert payload["seasons"][0]["status"] == "corroborated"
    assert "official persistent IDs" in payload["scope"]


def test_prototype_key_mismatch_is_contradicted():
    inspection = _inspection(((2022, 74, (), ("Qualifier 1", "Eliminator", "Qualifier 2", "Final")),))
    bad = MatchCoverageDenominator(
        season=2022,
        expected_match_count=1,
        match_keys=("ipl-2022-league-01",),
        denominator_source_id="synthetic",
        verification_status=VerificationStatus.INFERENCE,
    )
    rows = validate_cricsheet_denominators(inspection, (bad,))
    assert rows[0].status is StructuralValidationStatus.CONTRADICTED
    assert any("Prototype match keys" in issue for issue in rows[0].issues)
