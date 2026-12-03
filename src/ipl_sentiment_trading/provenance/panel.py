"""Offline season-panel construction from provenance-carrying observations.

The builder counts only evidence that is present and eligible. It never imputes
an odds print, comment, score, timestamp, or match statistic. Absence is
represented as a MissingnessRecord with an explicit confidence level.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from pydantic import AwareDatetime, Field

from ipl_sentiment_trading.provenance.schemas import (
    CoverageState,
    DerivedRecord,
    MatchCoverageDenominator,
    MissingnessReason,
    MissingnessRecord,
    ObservationFacet,
    ProvenanceModel,
    QuarantineDecision,
    RawObservation,
    VerificationStatus,
    sha256_text,
)

CORE_FACETS: tuple[ObservationFacet, ...] = (
    ObservationFacet.CRICKET_STRUCTURE,
    ObservationFacet.BALL_BY_BALL,
    ObservationFacet.MARKET_ODDS,
    ObservationFacet.SENTIMENT_TEXT,
)
ALL_FACETS: tuple[ObservationFacet, ...] = (
    ObservationFacet.CRICKET_STRUCTURE,
    ObservationFacet.BALL_BY_BALL,
    ObservationFacet.MARKET_ODDS,
    ObservationFacet.SENTIMENT_TEXT,
    ObservationFacet.SENTIMENT_SCORE,
)


class ExpectedMatch(ProvenanceModel):
    """One denominator entry supplied by a season manifest."""

    season: int
    match_key: str
    match_date: date | None = None
    teams: tuple[str, ...] = ()


def expected_matches_from_denominator(
    denominator: MatchCoverageDenominator,
) -> tuple[ExpectedMatch, ...]:
    """Expand a verified denominator into per-match expectations.

    A denominator without explicit keys is not enough to build match-level
    coverage; counts alone cannot identify which matches are missing.
    """
    if not denominator.match_keys:
        raise ValueError("match-level coverage requires explicit denominator match keys")
    return tuple(
        ExpectedMatch(season=denominator.season, match_key=match_key)
        for match_key in sorted(denominator.match_keys)
    )


class FacetCoverage(ProvenanceModel):
    facet: ObservationFacet
    state: CoverageState
    observation_ids: tuple[str, ...] = ()
    eligible_observation_ids: tuple[str, ...] = ()
    quarantined_observation_ids: tuple[str, ...] = ()
    missingness: tuple[MissingnessRecord, ...] = ()
    earliest_event_time: AwareDatetime | None = None
    latest_event_time: AwareDatetime | None = None
    earliest_retrieval_time: AwareDatetime | None = None
    latest_retrieval_time: AwareDatetime | None = None


class MatchCoverage(ProvenanceModel):
    season: int
    match_key: str
    facets: dict[ObservationFacet, FacetCoverage]
    core_ready: bool
    has_any_core_evidence: bool
    weighted_sentiment_ready: bool
    blocking_facets: tuple[ObservationFacet, ...] = ()
    insufficient_core_facets: tuple[ObservationFacet, ...] = ()
    quarantined_facets: tuple[ObservationFacet, ...] = ()


class FacetSummary(ProvenanceModel):
    denominator_matches: int = Field(gt=0)
    observed_matches: int
    quarantined_only_matches: int
    missing_matches: int
    coverage_ratio: float = Field(ge=0.0, le=1.0)


class SeasonPanel(ProvenanceModel):
    """A derived, auditable season coverage panel."""

    schema_version: int = 1
    season: int
    built_at: AwareDatetime
    match_count: int
    matches: tuple[MatchCoverage, ...]
    coverage_by_facet: dict[ObservationFacet, FacetSummary]
    input_observation_ids: tuple[str, ...]
    input_quarantine_decision_ids: tuple[str, ...]
    input_missingness_ids: tuple[str, ...]
    derivation: DerivedRecord


def _active_quarantine_index(
    decisions: tuple[QuarantineDecision, ...] | list[QuarantineDecision],
) -> set[tuple[str, ObservationFacet | None]]:
    return {
        (decision.target_observation_id, decision.target_facet)
        for decision in decisions
        if decision.active
    }


def _is_quarantined(
    observation: RawObservation,
    facet: ObservationFacet,
    quarantine_index: set[tuple[str, ObservationFacet | None]],
) -> bool:
    return (observation.observation_id, facet) in quarantine_index or (
        observation.observation_id,
        None,
    ) in quarantine_index


def _unexplained_absence(
    *,
    season: int,
    match_key: str,
    facet: ObservationFacet,
    built_at: datetime,
) -> MissingnessRecord:
    missingness_id = sha256_text(("missingness", str(season), match_key, facet.value, "unexplained"))
    return MissingnessRecord(
        missingness_id=missingness_id,
        season=season,
        match_key=match_key,
        facet=facet,
        reason=MissingnessReason.UNEXPLAINED_ABSENCE,
        confidence=VerificationStatus.UNKNOWN,
        detail=(
            "No raw observation was supplied for this facet. This records absence in the input; "
            "it does not establish that the source never observed the value."
        ),
        observed_at=built_at,
    )


def _times(
    observations: list[RawObservation],
) -> tuple[datetime | None, datetime | None, datetime | None, datetime | None]:
    event_times = [obs.temporal.event_time for obs in observations if obs.temporal.event_time is not None]
    retrieval_times = [
        obs.temporal.retrieval_time for obs in observations if obs.temporal.retrieval_time is not None
    ]
    return (
        min(event_times) if event_times else None,
        max(event_times) if event_times else None,
        min(retrieval_times) if retrieval_times else None,
        max(retrieval_times) if retrieval_times else None,
    )


def build_season_panel(
    *,
    season: int,
    expected_matches: tuple[ExpectedMatch, ...] | list[ExpectedMatch],
    observations: tuple[RawObservation, ...] | list[RawObservation],
    quarantine_decisions: tuple[QuarantineDecision, ...] | list[QuarantineDecision] = (),
    missingness_records: tuple[MissingnessRecord, ...] | list[MissingnessRecord] = (),
    core_sufficiency: dict[ObservationFacet, int] | None = None,
    built_at: datetime,
) -> SeasonPanel:
    """Build per-match coverage without filling or inferring missing values."""
    if not expected_matches:
        raise ValueError("a season panel requires an explicit match denominator")
    keys = [match.match_key for match in expected_matches]
    if len(keys) != len(set(keys)):
        raise ValueError("expected match keys must be unique")
    if any(match.season != season for match in expected_matches):
        raise ValueError("all expected matches must belong to the requested season")
    if any(obs.season != season for obs in observations):
        raise ValueError("all observations must belong to the requested season")

    if core_sufficiency is not None:
        missing_threshold_facets = tuple(facet for facet in CORE_FACETS if facet not in core_sufficiency)
        if missing_threshold_facets:
            raise ValueError(
                "core sufficiency requires explicit thresholds for every core facet: "
                + ",".join(facet.value for facet in missing_threshold_facets)
            )
        if any(count <= 0 for count in core_sufficiency.values()):
            raise ValueError("core sufficiency thresholds must be positive observation counts")
    quarantine_index = _active_quarantine_index(quarantine_decisions)
    observations_by_match: dict[str, list[RawObservation]] = {key: [] for key in keys}
    out_of_denominator: list[str] = []
    for observation in observations:
        if observation.match_key in observations_by_match:
            observations_by_match[observation.match_key].append(observation)
        else:
            out_of_denominator.append(observation.observation_id)
    if out_of_denominator:
        raise ValueError(f"observations outside the season denominator: {sorted(out_of_denominator)}")

    supplied_missingness: dict[tuple[str, ObservationFacet], list[MissingnessRecord]] = {}
    for record in missingness_records:
        supplied_missingness.setdefault((record.match_key, record.facet), []).append(record)

    generated_missingness: list[MissingnessRecord] = []
    match_coverages: list[MatchCoverage] = []
    for expected in sorted(expected_matches, key=lambda item: item.match_key):
        match_observations = observations_by_match[expected.match_key]
        facet_rows: dict[ObservationFacet, FacetCoverage] = {}
        for facet in ALL_FACETS:
            facet_observations = [obs for obs in match_observations if facet in obs.facets]
            eligible = [
                obs for obs in facet_observations if not _is_quarantined(obs, facet, quarantine_index)
            ]
            quarantined = [
                obs for obs in facet_observations if _is_quarantined(obs, facet, quarantine_index)
            ]
            missingness = list(supplied_missingness.get((expected.match_key, facet), ()))
            if not facet_observations and not missingness:
                generated = _unexplained_absence(
                    season=season,
                    match_key=expected.match_key,
                    facet=facet,
                    built_at=built_at,
                )
                generated_missingness.append(generated)
                missingness.append(generated)
            if eligible:
                state = CoverageState.OBSERVED
            elif quarantined:
                state = CoverageState.QUARANTINED_ONLY
            else:
                state = CoverageState.MISSING
            earliest_event, latest_event, earliest_retrieval, latest_retrieval = _times(facet_observations)
            facet_rows[facet] = FacetCoverage(
                facet=facet,
                state=state,
                observation_ids=tuple(obs.observation_id for obs in facet_observations),
                eligible_observation_ids=tuple(obs.observation_id for obs in eligible),
                quarantined_observation_ids=tuple(obs.observation_id for obs in quarantined),
                missingness=tuple(missingness),
                earliest_event_time=earliest_event,
                latest_event_time=latest_event,
                earliest_retrieval_time=earliest_retrieval,
                latest_retrieval_time=latest_retrieval,
            )

        blocking = tuple(
            facet for facet in CORE_FACETS if facet_rows[facet].state is not CoverageState.OBSERVED
        )
        quarantined_facets = tuple(
            facet for facet in ALL_FACETS if facet_rows[facet].state is CoverageState.QUARANTINED_ONLY
        )
        insufficient = ()
        if core_sufficiency is not None:
            insufficient = tuple(
                facet
                for facet in CORE_FACETS
                if len(facet_rows[facet].eligible_observation_ids) < core_sufficiency[facet]
            )
        core_ready = core_sufficiency is not None and not blocking and not insufficient
        match_coverages.append(
            MatchCoverage(
                season=season,
                match_key=expected.match_key,
                facets=facet_rows,
                core_ready=core_ready,
                has_any_core_evidence=any(
                    facet_rows[facet].observation_ids for facet in CORE_FACETS
                ),
                insufficient_core_facets=insufficient,
                weighted_sentiment_ready=(
                    facet_rows[ObservationFacet.SENTIMENT_TEXT].state is CoverageState.OBSERVED
                    and facet_rows[ObservationFacet.SENTIMENT_SCORE].state is CoverageState.OBSERVED
                ),
                blocking_facets=blocking,
                quarantined_facets=quarantined_facets,
            )
        )

    coverage_by_facet: dict[ObservationFacet, FacetSummary] = {}
    denominator = len(expected_matches)
    for facet in ALL_FACETS:
        states = [match.facets[facet].state for match in match_coverages]
        observed = sum(state is CoverageState.OBSERVED for state in states)
        quarantined_only = sum(state is CoverageState.QUARANTINED_ONLY for state in states)
        missing = sum(state is CoverageState.MISSING for state in states)
        coverage_by_facet[facet] = FacetSummary(
            denominator_matches=denominator,
            observed_matches=observed,
            quarantined_only_matches=quarantined_only,
            missing_matches=missing,
            coverage_ratio=observed / denominator,
        )

    all_missingness = tuple(missingness_records) + tuple(generated_missingness)
    core_sufficiency_payload = (
        {facet.value: count for facet, count in sorted(core_sufficiency.items(), key=lambda item: item[0].value)}
        if core_sufficiency is not None
        else None
    )
    summary_payload = {
        "season": season,
        "match_count": denominator,
        "core_sufficiency": core_sufficiency_payload,
        "coverage_by_facet": {
            facet.value: summary.model_dump(mode="json") for facet, summary in coverage_by_facet.items()
        },
    }
    input_fingerprint = json.dumps(
        {
            "observations": sorted(
                obs.model_dump_json() for obs in observations
            ),
            "quarantine_decisions": sorted(
                decision.model_dump_json() for decision in quarantine_decisions
            ),
            "missingness": sorted(
                record.model_dump_json() for record in all_missingness
            ),
            "core_sufficiency": core_sufficiency_payload,
        },
        sort_keys=True,
    )
    derivation_id = sha256_text(
        (
            "season-panel",
            str(season),
            ",".join(sorted(keys)),
            built_at.isoformat(),
            input_fingerprint,
        )
    )
    derivation = DerivedRecord(
        derived_record_id=derivation_id,
        derivation_name="provenance-first-season-panel",
        derivation_version="prototype-1",
        derived_at=built_at,
        input_observation_ids=tuple(sorted(obs.observation_id for obs in observations)),
        input_quarantine_decision_ids=tuple(sorted(decision.decision_id for decision in quarantine_decisions)),
        input_missingness_ids=tuple(sorted(record.missingness_id for record in all_missingness)),
        output_schema="ipl_sentiment_trading.provenance.panel.SeasonPanel/v1",
        payload=summary_payload,
    )
    return SeasonPanel(
        season=season,
        built_at=built_at,
        match_count=denominator,
        matches=tuple(match_coverages),
        coverage_by_facet=coverage_by_facet,
        input_observation_ids=derivation.input_observation_ids,
        input_quarantine_decision_ids=derivation.input_quarantine_decision_ids,
        input_missingness_ids=derivation.input_missingness_ids,
        derivation=derivation,
    )


def _state_text(coverage: FacetCoverage) -> str:
    if coverage.state is CoverageState.OBSERVED:
        return f"observed ({len(coverage.eligible_observation_ids)})"
    if coverage.state is CoverageState.QUARANTINED_ONLY:
        return f"quarantined ({len(coverage.quarantined_observation_ids)})"
    reasons = ",".join(sorted({record.reason.value for record in coverage.missingness}))
    return f"missing ({reasons or 'unexplained-absence'})"


def coverage_report_markdown(panel: SeasonPanel) -> str:
    """Render the season panel as a compact audit table."""
    lines = [
        f"# Season {panel.season} provenance coverage panel",
        "",
        "This table counts supplied evidence only. Missing cells are explicit absences, not zero-valued data.",
        "",
        "| Match | Cricket structure | Ball-by-ball | Odds | Sentiment text | Sentiment score | Core ready |",
        "|---|---|---|---|---|---|---|",
    ]
    for match in panel.matches:
        row = [match.match_key]
        row.extend(_state_text(match.facets[facet]) for facet in ALL_FACETS)
        row.append("yes" if match.core_ready else "no")
        lines.append("| " + " | ".join(row) + " |")
    lines.extend(
        [
            "",
            "## Facet summary",
            "",
            "| Facet | Observed / denominator | Quarantined only | Missing |",
            "|---|---:|---:|---:|",
        ]
    )
    for facet in ALL_FACETS:
        summary = panel.coverage_by_facet[facet]
        lines.append(
            f"| {facet.value} | {summary.observed_matches} / {summary.denominator_matches} "
            f"({summary.coverage_ratio:.1%}) | {summary.quarantined_only_matches} | {summary.missing_matches} |"
        )
    lines.append("")
    return "\n".join(lines)
