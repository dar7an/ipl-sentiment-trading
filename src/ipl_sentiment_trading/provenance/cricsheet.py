"""Cricsheet IPL multi-season ingestion prototype.

The prototype treats the public IPL JSON zip as the immutable raw artifact and
extracts match-level raw observations verbatim in memory. Persisted observation
manifests deliberately point back to the artifact and payload hashes instead of
copying a second large empirical corpus into the repository.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import Field

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.provenance.ingestion import (
    ArtifactStoreError,
    require_aware_datetime,
    sha256_file,
    store_immutable_artifact,
)
from ipl_sentiment_trading.provenance.panel import (
    CORE_FACETS,
    ExpectedMatch,
    SeasonPanel,
    build_season_panel,
)
from ipl_sentiment_trading.provenance.schemas import (
    ArtifactRef,
    DeletionSemantics,
    FieldProvenance,
    MatchCoverageDenominator,
    MeasurementTimeRole,
    MissingnessReason,
    MissingnessRecord,
    Mutability,
    ObservationFacet,
    ProvenanceModel,
    QuarantineDecision,
    QuarantineReason,
    RawObservation,
    TemporalProvenance,
    TimestampSemantics,
    VerificationStatus,
    sha256_text,
)

CRICSHEET_IPL_JSON_URL = "https://cricsheet.org/downloads/ipl_json.zip"
CRICSHEET_SOURCE_ID = "cricsheet.ipl_json"
IPL_EVENT_NAME = "Indian Premier League"
TARGET_SEASONS: tuple[int, ...] = tuple(range(2016, 2027))
EXPECTED_LEAGUE_MATCHES: dict[int, int] = {
    **dict.fromkeys(range(2016, 2022), 56),
    **dict.fromkeys(range(2022, 2027), 70),
}
PLAYOFF_STAGE_KEYS = {
    "qualifier-1": "qualifier-1",
    "eliminator": "eliminator",
    "elimination-final": "eliminator",
    "qualifier-2": "qualifier-2",
    "final": "final",
}
CANONICAL_PLAYOFF_KEYS = ("qualifier-1", "eliminator", "qualifier-2", "final")

DENOMINATOR_NOTE = (
    "Prototype structural denominator inferred inside the immutable Cricsheet artifact: "
    "league numbers are expected through 56 for 2016-2021 and through 70 for 2022-2026, "
    "plus four canonical playoff keys. This is not an independent official "
    "season denominator and must be replaced when one is validated."
)

BALL_CLOCK_QUARANTINE_RATIONALE = (
    "Cricsheet delivery objects contain cricket ordering and outcome fields but no wall-clock "
    "or per-delivery date field. Array order is ordinal structure, not a clock time; the facet "
    "is quarantined for time-ordered replay or joins."
)


class CricsheetAccessError(RuntimeError):
    """Raised when the public access path does not yield a valid zip artifact."""


class CricsheetIngestionError(RuntimeError):
    """Raised when archive contents are inconsistent or cannot be ingested safely."""


class CricsheetSeasonInspection(ProvenanceModel):
    """Structural facts observed in the immutable archive for one IPL season."""

    season: int
    cricsheet_season_labels: tuple[str, ...]
    observed_file_count: int = Field(ge=0)
    first_date: date | None = None
    last_date: date | None = None
    league_match_numbers_observed: tuple[int, ...] = ()
    missing_league_match_numbers: tuple[int, ...] = ()
    playoff_stages_observed: tuple[str, ...] = ()
    delivery_count: int = Field(ge=0)
    super_over_innings_count: int = Field(ge=0)


class CricsheetArchiveInspection(ProvenanceModel):
    """Archive-level facts that affect provenance and coverage interpretation."""

    zip_member_count: int = Field(ge=0)
    json_file_count: int = Field(ge=0)
    readme_declared_match_count: int | None = None
    readme_member_present: bool
    license_member_present: bool
    data_versions: tuple[str, ...]
    delivery_keys: tuple[str, ...]
    time_like_delivery_keys: tuple[str, ...]
    matches_with_info_missing: int = Field(ge=0)
    matches_missing_players: int = Field(ge=0)
    matches_missing_registry: int = Field(ge=0)
    target_json_file_count: int = Field(ge=0)
    seasons: tuple[CricsheetSeasonInspection, ...]


@dataclass(frozen=True)
class CricsheetObservationEnvelope:
    """A raw observation plus its immutable zip-member locator."""

    zip_member: str
    observation: RawObservation


@dataclass(frozen=True)
class CricsheetIngestionResult:
    """In-memory ingestion result; persisted outputs are manifests and reports."""

    artifact: ArtifactRef
    generated_at: datetime
    target_seasons: tuple[int, ...]
    inspection: CricsheetArchiveInspection
    envelopes: tuple[CricsheetObservationEnvelope, ...]
    quarantine_decisions: tuple[QuarantineDecision, ...]
    missingness_records: tuple[MissingnessRecord, ...]
    denominators: tuple[MatchCoverageDenominator, ...]
    panels: tuple[SeasonPanel, ...]
    access_limitations: tuple[str, ...]


def _parse_match_date(value: str, *, zip_member: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CricsheetIngestionError(f"{zip_member}: invalid ISO date {value!r}") from exc


def _slugify_stage(stage: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", stage.lower()).strip("-")
    if not slug:
        raise CricsheetIngestionError("playoff stage is empty after slugification")
    return slug


def structural_match_key(season: int, event: dict[str, Any]) -> str:
    """Return the prototype structural key used for denominator joins.

    League match numbers are stable within a season in the inspected archive.
    Playoff matches do not carry match_number in Cricsheet, so their stage is
    used instead. These keys are prototype join keys, not official IPL IDs.
    """
    match_number = event.get("match_number")
    if isinstance(match_number, int):
        return f"ipl-{season}-league-{match_number:02d}"
    stage = event.get("stage")
    if isinstance(stage, str) and stage.strip():
        stage_slug = _slugify_stage(stage)
        canonical = PLAYOFF_STAGE_KEYS.get(stage_slug)
        if canonical is not None:
            return f"ipl-{season}-playoff-{canonical}"
        raise CricsheetIngestionError(f"unsupported playoff stage for prototype keying: {stage!r}")
    raise CricsheetIngestionError("event has neither an integer match_number nor a non-empty stage")


def validate_cricsheet_zip(path: Path) -> None:
    """Reject non-zip responses before they can be mistaken for data."""
    try:
        with path.open("rb") as handle:
            magic = handle.read(4)
    except OSError as exc:
        raise CricsheetAccessError(f"cannot read artifact {path}: {exc}") from exc
    if magic != b"PK\x03\x04":
        raise CricsheetAccessError(
            f"{path} is not a zip archive (first bytes {magic.hex() or 'empty'}); "
            "an access-verification or error page must not be ingested as data"
        )
    if not zipfile.is_zipfile(path):
        raise CricsheetAccessError(f"{path} has zip magic but is not a readable zip archive")


def download_cricsheet_zip(
    *,
    destination_dir: Path,
    url: str = CRICSHEET_IPL_JSON_URL,
    client: httpx.Client | None = None,
) -> tuple[Path, datetime]:
    """Download the public zip without bypassing source access controls.

    If Cricsheet returns an access-verification interstitial or another non-zip
    response, this function fails closed instead of storing that response as an
    empirical artifact.
    """
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / "ipl_json.download.zip"
    temporary = destination.with_suffix(".tmp")
    close_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=60.0)
    try:
        with http_client.stream("GET", url) as response:
            if response.status_code != 200:
                raise CricsheetAccessError(
                    f"Cricsheet download failed with HTTP {response.status_code} "
                    f"and content-type {response.headers.get('content-type', 'unknown')}"
                )
            with temporary.open("wb") as handle:
                for chunk in response.iter_bytes():
                    handle.write(chunk)
        try:
            validate_cricsheet_zip(temporary)
        except CricsheetAccessError as exc:
            raise CricsheetAccessError(
                "Cricsheet did not return a zip archive to the scripted HTTP client; "
                "this prototype does not bypass access verification. "
                f"Validation detail: {exc}"
            ) from exc
        temporary.replace(destination)
        retrieved_at = datetime.now(UTC)
        return destination, retrieved_at
    finally:
        temporary.unlink(missing_ok=True)
        if close_client:
            http_client.close()


def _readme_declared_count(readme_text: str) -> int | None:
    match = re.search(r"archive contains (\d+) Indian Premier League matches", readme_text)
    return int(match.group(1)) if match else None


def _season_year(info: dict[str, Any], *, zip_member: str) -> int:
    dates = info.get("dates")
    if not isinstance(dates, list) or not dates or not all(isinstance(item, str) for item in dates):
        raise CricsheetIngestionError(f"{zip_member}: info.dates is required as a non-empty string array")
    first = _parse_match_date(dates[0], zip_member=zip_member)
    return first.year


def _match_dates(info: dict[str, Any], *, zip_member: str) -> tuple[date, ...]:
    dates = info.get("dates") or []
    return tuple(_parse_match_date(item, zip_member=zip_member) for item in dates)


def _field_provenance() -> tuple[FieldProvenance, ...]:
    return (
        FieldProvenance(
            facet=ObservationFacet.CRICKET_STRUCTURE,
            field_path="info.dates",
            timestamp_semantics=TimestampSemantics.DATE_ONLY,
            measurement_time_role=MeasurementTimeRole.EVENT_TIME,
            mutability=Mutability.IMMUTABLE,
            deletion_semantics=DeletionSemantics.NOT_APPLICABLE,
            notes="Cricsheet documents dates as YYYY-MM-DD date-only values; no intraday start instant is present.",
        ),
        FieldProvenance(
            facet=ObservationFacet.CRICKET_STRUCTURE,
            field_path="info",
            timestamp_semantics=TimestampSemantics.DATE_ONLY,
            measurement_time_role=MeasurementTimeRole.EVENT_TIME,
            mutability=Mutability.IMMUTABLE,
            deletion_semantics=DeletionSemantics.NOT_APPLICABLE,
            notes=(
                "Match metadata is anchored only to date granularity; meta.created/revision are "
                "file-version metadata."
            ),
        ),
        FieldProvenance(
            facet=ObservationFacet.BALL_BY_BALL,
            field_path="innings[].overs[].deliveries[]",
            timestamp_semantics=TimestampSemantics.NOT_PRESENT,
            measurement_time_role=MeasurementTimeRole.NOT_APPLICABLE,
            mutability=Mutability.IMMUTABLE,
            deletion_semantics=DeletionSemantics.NOT_APPLICABLE,
            notes="Delivery objects have ordinal over/delivery structure but no wall-clock timestamp.",
        ),
    )


def _raw_observation(
    *,
    payload: dict[str, Any],
    payload_sha256: str,
    artifact: ArtifactRef,
    season: int,
    match_key: str,
    zip_member: str,
) -> RawObservation:
    member_stem = Path(zip_member).stem
    return RawObservation(
        observation_id=f"cricsheet-ipl-json-{member_stem}-{payload_sha256[:12]}",
        source_id=CRICSHEET_SOURCE_ID,
        artifact=artifact,
        season=season,
        match_key=match_key,
        facets=(ObservationFacet.CRICKET_STRUCTURE, ObservationFacet.BALL_BY_BALL),
        temporal=TemporalProvenance(
            event_time=None,
            event_time_semantics=TimestampSemantics.DATE_ONLY,
        ),
        payload=payload,
        field_provenance=_field_provenance(),
        payload_sha256=payload_sha256,
    )


def _initialise_season_accumulator() -> dict[str, Any]:
    return {
        "labels": set(),
        "file_count": 0,
        "dates": [],
        "league_numbers": set(),
        "playoff_stages": set(),
        "delivery_count": 0,
        "super_over_innings_count": 0,
    }


def inspect_cricsheet_archive(
    *,
    zip_path: Path,
    artifact: ArtifactRef,
    target_seasons: tuple[int, ...] = TARGET_SEASONS,
) -> tuple[CricsheetArchiveInspection, tuple[CricsheetObservationEnvelope, ...], dict[int, dict[str, Any]]]:
    """Inspect the immutable archive and extract verbatim target-season payloads."""
    validate_cricsheet_zip(zip_path)
    requested_seasons = tuple(sorted(set(target_seasons)))
    accumulators = {season: _initialise_season_accumulator() for season in requested_seasons}
    data_versions: set[str] = set()
    delivery_keys: set[str] = set()
    matches_with_info_missing = 0
    matches_missing_players = 0
    matches_missing_registry = 0
    json_file_count = 0
    zip_member_count = 0
    readme_member_present = False
    license_member_present = False
    readme_declared_match_count: int | None = None
    envelopes: list[CricsheetObservationEnvelope] = []
    seen_keys: dict[tuple[int, str], str] = {}

    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        zip_member_count = len(names)
        if "README.txt" in names:
            readme_member_present = True
            readme_declared_match_count = _readme_declared_count(
                archive.read("README.txt").decode("utf-8", errors="replace")
            )
        license_member_present = "LICENSE.txt" in names
        for member in sorted(name for name in names if name.endswith(".json")):
            json_file_count += 1
            raw = archive.read(member)
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise CricsheetIngestionError(f"{member}: invalid JSON in immutable archive") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("info"), dict):
                raise CricsheetIngestionError(f"{member}: expected top-level object with object info")
            info = payload["info"]
            event = info.get("event") if isinstance(info.get("event"), dict) else {}
            if event.get("name") != IPL_EVENT_NAME:
                raise CricsheetIngestionError(
                    f"{member}: expected event.name {IPL_EVENT_NAME!r}, "
                    f"got {event.get('name')!r}; refusing to count non-IPL matches as IPL coverage"
                )
            meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
            if meta.get("data_version") is not None:
                data_versions.add(str(meta.get("data_version")))
            if info.get("missing"):
                matches_with_info_missing += 1
            if "players" not in info:
                matches_missing_players += 1
            if "registry" not in info:
                matches_missing_registry += 1

            deliveries_in_match = 0
            super_overs_in_match = 0
            for innings in payload.get("innings", []):
                if not isinstance(innings, dict):
                    continue
                if innings.get("super_over"):
                    super_overs_in_match += 1
                for over in innings.get("overs", []):
                    if not isinstance(over, dict):
                        continue
                    for delivery in over.get("deliveries", []):
                        if not isinstance(delivery, dict):
                            continue
                        deliveries_in_match += 1
                        delivery_keys.update(delivery.keys())

            season = _season_year(info, zip_member=member)
            if season not in accumulators:
                continue
            event = info.get("event") if isinstance(info.get("event"), dict) else {}
            match_key = structural_match_key(season, event)
            key_tuple = (season, match_key)
            if key_tuple in seen_keys:
                raise CricsheetIngestionError(
                    f"duplicate structural match key {match_key} for {seen_keys[key_tuple]} and {member}"
                )
            seen_keys[key_tuple] = member

            accumulator = accumulators[season]
            accumulator["labels"].add(str(info.get("season")))
            accumulator["file_count"] += 1
            accumulator["dates"].extend(_match_dates(info, zip_member=member))
            match_number = event.get("match_number")
            if isinstance(match_number, int):
                accumulator["league_numbers"].add(match_number)
            stage = event.get("stage")
            if isinstance(stage, str):
                accumulator["playoff_stages"].add(stage)
            accumulator["delivery_count"] += deliveries_in_match
            accumulator["super_over_innings_count"] += super_overs_in_match
            envelopes.append(
                CricsheetObservationEnvelope(
                    zip_member=member,
                    observation=_raw_observation(
                        payload=payload,
                        payload_sha256=hashlib.sha256(raw).hexdigest(),
                        artifact=artifact,
                        season=season,
                        match_key=match_key,
                        zip_member=member,
                    ),
                )
            )

    season_inspections: list[CricsheetSeasonInspection] = []
    for season in requested_seasons:
        accumulator = accumulators[season]
        expected_league_count = EXPECTED_LEAGUE_MATCHES.get(season)
        if expected_league_count is None:
            raise CricsheetIngestionError(f"no structural league denominator rule is registered for {season}")
        observed_numbers = accumulator["league_numbers"]
        missing_numbers = tuple(
            number for number in range(1, expected_league_count + 1) if number not in observed_numbers
        )
        season_dates = sorted(accumulator["dates"])
        season_inspections.append(
            CricsheetSeasonInspection(
                season=season,
                cricsheet_season_labels=tuple(sorted(accumulator["labels"])),
                observed_file_count=accumulator["file_count"],
                first_date=season_dates[0] if season_dates else None,
                last_date=season_dates[-1] if season_dates else None,
                league_match_numbers_observed=tuple(sorted(observed_numbers)),
                missing_league_match_numbers=missing_numbers,
                playoff_stages_observed=tuple(sorted(accumulator["playoff_stages"])),
                delivery_count=accumulator["delivery_count"],
                super_over_innings_count=accumulator["super_over_innings_count"],
            )
        )

    if not envelopes:
        raise CricsheetIngestionError(
            "archive contains no match JSON for the requested IPL target seasons; "
            "refusing to report zero coverage as observed IPL missingness"
        )

    inspection = CricsheetArchiveInspection(
        zip_member_count=zip_member_count,
        json_file_count=json_file_count,
        readme_declared_match_count=readme_declared_match_count,
        readme_member_present=readme_member_present,
        license_member_present=license_member_present,
        data_versions=tuple(sorted(data_versions)),
        delivery_keys=tuple(sorted(delivery_keys)),
        time_like_delivery_keys=tuple(
            sorted(key for key in delivery_keys if "time" in key.lower() or "date" in key.lower())
        ),
        matches_with_info_missing=matches_with_info_missing,
        matches_missing_players=matches_missing_players,
        matches_missing_registry=matches_missing_registry,
        target_json_file_count=len(envelopes),
        seasons=tuple(season_inspections),
    )
    return inspection, tuple(envelopes), accumulators


def infer_structural_denominators(
    inspection: CricsheetArchiveInspection,
) -> tuple[MatchCoverageDenominator, ...]:
    """Build explicit candidate denominators and label them as inference."""
    denominators: list[MatchCoverageDenominator] = []
    for season_facts in inspection.seasons:
        season = season_facts.season
        expected_league_count = EXPECTED_LEAGUE_MATCHES[season]
        league_keys = tuple(f"ipl-{season}-league-{number:02d}" for number in range(1, expected_league_count + 1))
        playoff_keys = tuple(f"ipl-{season}-playoff-{key}" for key in CANONICAL_PLAYOFF_KEYS)
        keys = league_keys + playoff_keys
        denominators.append(
            MatchCoverageDenominator(
                season=season,
                expected_match_count=len(keys),
                match_keys=keys,
                denominator_source_id=CRICSHEET_SOURCE_ID,
                verification_status=VerificationStatus.INFERENCE,
                notes=DENOMINATOR_NOTE,
            )
        )
    return tuple(denominators)


def ball_clock_quarantine_decisions(
    envelopes: tuple[CricsheetObservationEnvelope, ...],
    *,
    decided_at: datetime,
) -> tuple[QuarantineDecision, ...]:
    """Quarantine clock-dependent use of every ball-by-ball observation."""
    decisions: list[QuarantineDecision] = []
    for envelope in envelopes:
        observation = envelope.observation
        decisions.append(
            QuarantineDecision(
                decision_id=sha256_text(
                    (
                        "cricsheet-ball-clock-quarantine",
                        observation.observation_id,
                        ObservationFacet.BALL_BY_BALL.value,
                    )
                ),
                target_observation_id=observation.observation_id,
                target_facet=ObservationFacet.BALL_BY_BALL,
                target_field_path="innings[].overs[].deliveries[]",
                reason=QuarantineReason.MISSING_EVENT_TIME,
                rationale=BALL_CLOCK_QUARANTINE_RATIONALE,
                decided_at=decided_at,
                evidence={
                    "zip_member": envelope.zip_member,
                    "archive_sha256": observation.artifact.sha256,
                    "time_like_delivery_keys": (),
                    "event_time_semantics": TimestampSemantics.DATE_ONLY.value,
                    "delivery_timestamp_semantics": TimestampSemantics.NOT_PRESENT.value,
                },
            )
        )
    return tuple(decisions)


def _missingness_id(*parts: str) -> str:
    return sha256_text(("cricsheet-ingestion-missingness", *parts))


def structural_gap_missingness(
    *,
    season: int,
    missing_match_keys: tuple[str, ...],
    generated_at: datetime,
) -> tuple[MissingnessRecord, ...]:
    """Explicitly mark structural denominator entries absent from the artifact."""
    records: list[MissingnessRecord] = []
    for match_key in missing_match_keys:
        key_kind = "league match number" if "-league-" in match_key else "canonical playoff key"
        for facet in (ObservationFacet.CRICKET_STRUCTURE, ObservationFacet.BALL_BY_BALL):
            records.append(
                MissingnessRecord(
                    missingness_id=_missingness_id(str(season), match_key, facet.value),
                    season=season,
                    match_key=match_key,
                    facet=facet,
                    reason=MissingnessReason.SOURCE_NOT_FOUND,
                    confidence=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
                    detail=(
                        f"No JSON member for this inferred {key_kind} was present in the inspected "
                        "Cricsheet artifact. The archive contains no info.missing entries for absent matches; "
                        "this does not establish whether the scheduled match occurred."
                    ),
                    source_id=CRICSHEET_SOURCE_ID,
                    observed_at=generated_at,
                )
            )
    return tuple(records)


def not_collected_missingness(
    *,
    season: int,
    match_keys: tuple[str, ...],
    generated_at: datetime,
) -> tuple[MissingnessRecord, ...]:
    """Record non-ingestion of odds and sentiment without implying source absence."""
    details = {
        ObservationFacet.MARKET_ODDS: (
            "Not collected in this free-source prototype. Betfair Basic is documented as free after "
            "authenticated package selection but IPL market coverage and match joining remain unverified; "
            "The Odds API historical endpoint is documented as paid-plan only."
        ),
        ObservationFacet.SENTIMENT_TEXT: (
            "Not collected in this prototype. Season-wide historical Reddit thread discovery, licensing/"
            "retention, retrieval-time semantics, and deletion/edit handling remain unresolved."
        ),
        ObservationFacet.SENTIMENT_SCORE: (
            "Not collected as a point-in-time input. Reddit/Arctic Shift scores are mutable and may be "
            "updated after creation, so a retrospective value is not a historical event-time measurement."
        ),
    }
    records: list[MissingnessRecord] = []
    for match_key in match_keys:
        for facet, detail in details.items():
            records.append(
                MissingnessRecord(
                    missingness_id=_missingness_id(str(season), match_key, facet.value),
                    season=season,
                    match_key=match_key,
                    facet=facet,
                    reason=MissingnessReason.NOT_COLLECTED,
                    confidence=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
                    detail=detail,
                    observed_at=generated_at,
                )
            )
    return tuple(records)


def build_cricsheet_ingestion(
    *,
    zip_path: Path,
    artifact: ArtifactRef,
    generated_at: datetime,
    target_seasons: tuple[int, ...] = TARGET_SEASONS,
) -> CricsheetIngestionResult:
    """Build provenance objects, explicit missingness, quarantine, and panels."""
    require_aware_datetime(generated_at, field_name="generated_at")
    inspection, envelopes, _ = inspect_cricsheet_archive(
        zip_path=zip_path,
        artifact=artifact,
        target_seasons=target_seasons,
    )
    denominators = infer_structural_denominators(inspection)
    quarantine = ball_clock_quarantine_decisions(envelopes, decided_at=generated_at)
    missingness: list[MissingnessRecord] = []
    panels: list[SeasonPanel] = []
    envelopes_by_season: dict[int, list[CricsheetObservationEnvelope]] = {}
    for envelope in envelopes:
        envelopes_by_season.setdefault(envelope.observation.season, []).append(envelope)

    for denominator in denominators:
        season = denominator.season
        observations = [
            envelope.observation for envelope in envelopes_by_season.get(season, [])
        ]
        observed_match_keys = {observation.match_key for observation in observations}
        missing_structural_keys = tuple(
            match_key for match_key in denominator.match_keys if match_key not in observed_match_keys
        )
        season_missingness = list(
            structural_gap_missingness(
                season=season,
                missing_match_keys=missing_structural_keys,
                generated_at=generated_at,
            )
        )
        season_missingness.extend(
            not_collected_missingness(
                season=season,
                match_keys=denominator.match_keys,
                generated_at=generated_at,
            )
        )
        observation_ids = {observation.observation_id for observation in observations}
        season_quarantine = [
            decision for decision in quarantine if decision.target_observation_id in observation_ids
        ]
        panel = build_season_panel(
            season=season,
            expected_matches=[
                ExpectedMatch(season=season, match_key=match_key) for match_key in denominator.match_keys
            ],
            observations=observations,
            quarantine_decisions=season_quarantine,
            missingness_records=season_missingness,
            core_sufficiency=dict.fromkeys(CORE_FACETS, 1),
            built_at=generated_at,
        )
        missingness.extend(season_missingness)
        panels.append(panel)

    access_limitations = (
        (
            "Scripted retrieval can fail closed when Cricsheet returns an access-verification HTML response; "
            "the ingester validates zip bytes and never treats interstitial HTML as data."
        ),
        (
            "Cricsheet supplies date-only match dates and no per-delivery wall-clock times; ball-by-ball use for "
            "clock-ordered replay is quarantined rather than repaired."
        ),
        (
            "Candidate match denominators are inferred structural denominators, not independently verified official "
            "season manifests."
        ),
        "No historical odds or social sentiment are ingested by this prototype.",
    )
    return CricsheetIngestionResult(
        artifact=artifact,
        generated_at=generated_at,
        target_seasons=tuple(sorted(set(target_seasons))),
        inspection=inspection,
        envelopes=envelopes,
        quarantine_decisions=quarantine,
        missingness_records=tuple(missingness),
        denominators=denominators,
        panels=tuple(panels),
        access_limitations=access_limitations,
    )


def _json_default(value: Any) -> str:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> Path:
    text = "".join(
        json.dumps(row, sort_keys=True, default=_json_default, separators=(",", ":")) + "\n"
        for row in rows
    )
    return write_artifact_text(path, text)


def _facet_summary_payload(panel: SeasonPanel) -> dict[str, dict[str, Any]]:
    payload: dict[str, dict[str, Any]] = {}
    for facet, summary in panel.coverage_by_facet.items():
        payload[facet.value] = summary.model_dump(mode="json")
    return payload


def ingestion_summary_payload(result: CricsheetIngestionResult) -> dict[str, Any]:
    """Compact derived artifact summary without copying raw empirical payloads."""
    facts_by_season = {facts.season: facts for facts in result.inspection.seasons}
    seasons: list[dict[str, Any]] = []
    for denominator, panel in zip(result.denominators, result.panels, strict=True):
        facts = facts_by_season[denominator.season]
        seasons.append(
            {
                "season": denominator.season,
                "cricsheet_season_labels": list(facts.cricsheet_season_labels),
                "date_range": [
                    facts.first_date.isoformat() if facts.first_date else None,
                    facts.last_date.isoformat() if facts.last_date else None,
                ],
                "observed_file_count": facts.observed_file_count,
                "delivery_count": facts.delivery_count,
                "super_over_innings_count": facts.super_over_innings_count,
                "league_match_numbers_observed_count": len(facts.league_match_numbers_observed),
                "missing_league_match_numbers": list(facts.missing_league_match_numbers),
                "playoff_stages_observed": list(facts.playoff_stages_observed),
                "denominator": denominator.model_dump(mode="json", exclude={"match_keys"}),
                "denominator_match_keys_count": len(denominator.match_keys),
                "coverage_by_facet": _facet_summary_payload(panel),
                "panel_derivation_id": panel.derivation.derived_record_id,
                "core_ready_matches": sum(match.core_ready for match in panel.matches),
            }
        )
    missingness_groups: dict[tuple[str, str], dict[str, Any]] = {}
    for record in result.missingness_records:
        key = (record.facet.value, record.reason.value)
        group = missingness_groups.setdefault(
            key,
            {
                "facet": record.facet.value,
                "reason": record.reason.value,
                "count": 0,
                "confidence": record.confidence.value,
                "details": set(),
            },
        )
        group["count"] += 1
        group["details"].add(record.detail)
    for group in missingness_groups.values():
        group["details"] = sorted(group["details"])

    quarantine_groups: dict[tuple[str, str], dict[str, Any]] = {}
    for decision in result.quarantine_decisions:
        facet = decision.target_facet.value if decision.target_facet else "observation"
        key = (facet, decision.reason.value)
        group = quarantine_groups.setdefault(
            key,
            {
                "target_facet": facet,
                "reason": decision.reason.value,
                "count": 0,
                "rationale": decision.rationale,
            },
        )
        group["count"] += 1

    return {
        "schema_version": 1,
        "generated_at": result.generated_at.isoformat(),
        "target_seasons": list(result.target_seasons),
        "artifact": result.artifact.model_dump(mode="json"),
        "archive_inspection": result.inspection.model_dump(mode="json", exclude={"seasons"}),
        "counts": {
            "raw_observations": len(result.envelopes),
            "quarantine_decisions": len(result.quarantine_decisions),
            "missingness_records": len(result.missingness_records),
            "season_panels": len(result.panels),
        },
        "missingness_by_facet_reason": sorted(
            missingness_groups.values(), key=lambda item: (item["facet"], item["reason"])
        ),
        "quarantine_by_facet_reason": sorted(
            quarantine_groups.values(), key=lambda item: (item["target_facet"], item["reason"])
        ),
        "seasons": seasons,
        "access_limitations": list(result.access_limitations),
        "attribution": (
            "Match data sourced from Cricsheet under the Open Data Commons Attribution License "
            "(ODC-By); see LICENSE.txt in the immutable source archive and https://cricsheet.org/licensing/."
        ),
    }


def coverage_report_markdown(result: CricsheetIngestionResult) -> str:
    """Render a compact season-level provenance coverage report."""
    payload = ingestion_summary_payload(result)
    artifact = result.artifact
    inspection = result.inspection
    lines = [
        "# Cricsheet IPL provenance ingestion coverage, 2016-2026",
        "",
        "This is a coverage and provenance prototype, not an empirical odds or sentiment dataset.",
        "Missing values remain absent; no ball clock, odds print, comment, timestamp, or match statistic is imputed.",
        "",
        "## Immutable source artifact",
        "",
        f"- Source URL: `{artifact.uri}`",
        f"- Retrieval time: `{artifact.retrieved_at.isoformat()}`",
        f"- SHA-256: `{artifact.sha256}`",
        f"- Bytes: {artifact.byte_size}",
        f"- Zip entries: {inspection.zip_member_count}; JSON match files: {inspection.json_file_count}",
        (
            "- README declaration: "
            f"{inspection.readme_declared_match_count} IPL matches"
            if inspection.readme_declared_match_count is not None
            else "- README declaration: unavailable"
        ),
        f"- Data versions observed: {', '.join(inspection.data_versions) or 'none'}",
        f"- LICENSE.txt present: {'yes' if inspection.license_member_present else 'no'}",
        (
            "- Delivery keys observed: "
            + (", ".join(f"`{key}`" for key in inspection.delivery_keys) or "none")
        ),
        (
            "- Time-like delivery keys observed: "
            + (", ".join(f"`{key}`" for key in inspection.time_like_delivery_keys) or "none")
        ),
        f"- Files with `info.missing`: {inspection.matches_with_info_missing}",
        "",
        "Data attribution: Cricsheet, Open Data Commons Attribution License (ODC-By);",
        "see `LICENSE.txt` in the immutable archive and <https://cricsheet.org/licensing/>.",
        "",
        "## Coverage denominator caveat",
        "",
        DENOMINATOR_NOTE,
        "",
        "## Season coverage summary",
        "",
        (
            "| Season | Label(s) | Dates observed | Denominator | Files | Missing league numbers | "
            "Structure observed | Ball-by-ball clock-quarantined | Odds observed | Sentiment text observed |"
        ),
        "|---:|---|---|---:|---:|---|---:|---:|---:|---:|",
    ]
    facts_by_season = {facts.season: facts for facts in inspection.seasons}
    for season_payload in payload["seasons"]:
        season = season_payload["season"]
        facts = facts_by_season[season]
        coverage = season_payload["coverage_by_facet"]
        structure = coverage[ObservationFacet.CRICKET_STRUCTURE.value]
        ball = coverage[ObservationFacet.BALL_BY_BALL.value]
        odds = coverage[ObservationFacet.MARKET_ODDS.value]
        sentiment = coverage[ObservationFacet.SENTIMENT_TEXT.value]
        missing_numbers = ",".join(str(number) for number in facts.missing_league_match_numbers) or "none"
        labels = ", ".join(facts.cricsheet_season_labels) or "none"
        dates = (
            f"{facts.first_date.isoformat()} to {facts.last_date.isoformat()}"
            if facts.first_date and facts.last_date
            else "none"
        )
        lines.append(
            f"| {season} | {labels} | {dates} | {season_payload['denominator']['expected_match_count']} "
            f"({season_payload['denominator']['verification_status']}) | {facts.observed_file_count} | "
            f"{missing_numbers} | {structure['observed_matches']}/{structure['denominator_matches']} | "
            f"{ball['quarantined_only_matches']}/{ball['denominator_matches']} | "
            f"{odds['observed_matches']}/{odds['denominator_matches']} | "
            f"{sentiment['observed_matches']}/{sentiment['denominator_matches']} |"
        )
    lines.extend(
        [
            "",
            "## Explicit missingness and quarantine",
            "",
            (
                f"- `{len(result.quarantine_decisions)}` ball-by-ball observations carry an active "
                "missing-event-time quarantine for clock-ordered replay because Cricsheet has no delivery clock."
            ),
            (
                f"- `{len(result.missingness_records)}` missingness records are persisted: league-number gaps "
                "visible in the archive are `source-not-found`; odds and sentiment absences are `not-collected`, "
                "not claims that the sources lack data."
            ),
            "- No paid data was ingested.",
            "",
            "## Access limitations",
            "",
        ]
    )
    lines.extend(f"- {note}" for note in result.access_limitations)
    lines.append("")
    return "\n".join(lines)


def write_ingestion_outputs(
    result: CricsheetIngestionResult,
    output_dir: Path,
) -> dict[str, Path]:
    """Write compact provenance manifests, summary JSON, and Markdown report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "observations": output_dir / "cricsheet-ipl-observation-manifest.jsonl",
        "quarantine": output_dir / "cricsheet-ipl-quarantine-decisions.jsonl",
        "missingness": output_dir / "cricsheet-ipl-missingness.jsonl",
        "denominators": output_dir / "cricsheet-ipl-denominators.json",
        "denominator_validation": output_dir / "cricsheet-ipl-denominator-validation.json",
        "denominator_validation_markdown": output_dir / "cricsheet-ipl-denominator-validation.md",
        "summary": output_dir / "cricsheet-ipl-2016-2026-coverage.json",
        "markdown": output_dir / "cricsheet-ipl-2016-2026-coverage.md",
    }
    observation_rows: list[dict[str, Any]] = []
    for envelope in result.envelopes:
        row = envelope.observation.model_dump(mode="json", exclude={"payload"})
        row["zip_member"] = envelope.zip_member
        row["payload_policy"] = (
            "payload omitted from this manifest; immutable bytes remain in the source zip member and "
            "payload_sha256 is the SHA-256 of those unmodified member bytes"
        )
        observation_rows.append(row)
    paths["observations"] = _write_jsonl(paths["observations"], observation_rows)
    paths["quarantine"] = _write_jsonl(
        paths["quarantine"],
        [decision.model_dump(mode="json") for decision in result.quarantine_decisions],
    )
    paths["missingness"] = _write_jsonl(
        paths["missingness"],
        [record.model_dump(mode="json") for record in result.missingness_records],
    )
    paths["denominators"] = write_artifact_text(
        paths["denominators"],
        json.dumps(
            [denominator.model_dump(mode="json") for denominator in result.denominators],
            indent=2,
            default=_json_default,
        )
        + "\n",
    )
    from ipl_sentiment_trading.provenance.denominator_validation import (
        denominator_validation_markdown,
        denominator_validation_payload,
    )

    paths["denominator_validation"] = write_artifact_text(
        paths["denominator_validation"],
        json.dumps(
            denominator_validation_payload(
                result.inspection,
                result.denominators,
                generated_at=result.generated_at,
            ),
            indent=2,
            default=_json_default,
        )
        + "\n",
    )
    paths["denominator_validation_markdown"].write_text(
        denominator_validation_markdown(
            result.inspection,
            result.denominators,
            generated_at=result.generated_at,
        ),
        encoding="utf-8",
    )
    paths["summary"] = write_artifact_text(
        paths["summary"],
        json.dumps(ingestion_summary_payload(result), indent=2, default=_json_default) + "\n",
    )
    paths["markdown"].write_text(coverage_report_markdown(result), encoding="utf-8")
    return paths


def ingest_cricsheet_zip(
    *,
    zip_path: Path,
    output_dir: Path,
    retrieved_at: datetime,
    expected_sha256: str | None = None,
    target_seasons: tuple[int, ...] = TARGET_SEASONS,
    retrieval_notes: str = "",
) -> tuple[CricsheetIngestionResult, dict[str, Path]]:
    """Store an immutable artifact, ingest target seasons, and write reports."""
    validate_cricsheet_zip(zip_path)
    if expected_sha256 is not None:
        actual_sha256 = sha256_file(zip_path)
        pinned_sha256 = expected_sha256.lower()
        if actual_sha256 != pinned_sha256:
            raise ArtifactStoreError(
                f"artifact sha256 {actual_sha256} does not match expected {pinned_sha256}"
            )
    artifact_store_dir = output_dir / "raw" / "artifacts"
    artifact = store_immutable_artifact(
        source_path=zip_path,
        store_dir=artifact_store_dir,
        source_id=CRICSHEET_SOURCE_ID,
        source_uri=CRICSHEET_IPL_JSON_URL,
        retrieved_at=retrieved_at,
        media_type="application/zip",
        artifact_id_prefix="cricsheet-ipl-json",
        retrieval_notes=retrieval_notes,
    )
    stored_zip_path = artifact_store_dir / f"{artifact.sha256}{zip_path.suffix or '.bin'}"
    if sha256_file(stored_zip_path) != artifact.sha256:
        raise ArtifactStoreError(f"stored artifact hash mismatch: {stored_zip_path}")
    generated_at = datetime.now(UTC)
    result = build_cricsheet_ingestion(
        zip_path=stored_zip_path,
        artifact=artifact,
        generated_at=generated_at,
        target_seasons=target_seasons,
    )
    paths = write_ingestion_outputs(result, output_dir)
    return result, paths
