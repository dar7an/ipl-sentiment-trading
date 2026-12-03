"""Independent structural-denominator validation for Cricsheet IPL ingestion.

The records in this module are curated public-source evidence, not scraped or
inferred empirical observations. They validate only season structure: league
number cardinality, playoff stage cardinality/naming, and explicitly evidenced
zero-ball abandonments. They do not validate ball clocks, odds, sentiment,
score correctness, or official persistent match identifiers.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator

from ipl_sentiment_trading.artifact_store import artifact_exists
from ipl_sentiment_trading.provenance.cricsheet import (
    CANONICAL_PLAYOFF_KEYS,
    PLAYOFF_STAGE_KEYS,
    CricsheetArchiveInspection,
)
from ipl_sentiment_trading.provenance.evidence import (
    EvidenceManifest,
    VerifiedSourceEvidence,
    load_evidence_manifest,
    verify_evidence_manifest,
)
from ipl_sentiment_trading.provenance.schemas import MatchCoverageDenominator, ProvenanceModel

RETRIEVED_ON = date(2026, 12, 2)
EVIDENCE_MANIFEST_DISPLAY_PATH = "research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json"


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_evidence_manifest_path() -> Path:
    return _repository_root() / EVIDENCE_MANIFEST_DISPLAY_PATH


@lru_cache(maxsize=1)
def _default_evidence() -> tuple[EvidenceManifest | None, dict[str, VerifiedSourceEvidence]]:
    path = default_evidence_manifest_path()
    if not artifact_exists(path):
        return None, {}
    return load_evidence_manifest(path), verify_evidence_manifest(path)


class ImmutableEvidenceStatus(StrEnum):
    VERIFIED = "verified"
    INSUFFICIENT = "insufficient"
    UNAVAILABLE = "unavailable"


class StructuralValidationStatus(StrEnum):
    CORROBORATED = "corroborated"
    CONTRADICTED = "contradicted"
    UNVALIDATED = "unvalidated"


class SourceEvidence(ProvenanceModel):
    """A bounded claim about what one public source does and does not establish."""

    source_id: str
    publisher: str
    url: str
    retrieved_on: date
    establishes: tuple[str, ...]
    does_not_establish: tuple[str, ...]


class IndependentSeasonDenominator(ProvenanceModel):
    """Independently corroborated structural shape of one IPL season."""

    season: int
    league_match_count: int = Field(gt=0)
    playoff_stages: tuple[str, ...] = CANONICAL_PLAYOFF_KEYS
    zero_ball_matches: tuple[int, ...] = ()
    partial_no_result_matches: tuple[int, ...] = ()
    source_ids: tuple[str, ...]
    uncertainty: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def playoff_stages_are_canonical(self) -> IndependentSeasonDenominator:
        if self.playoff_stages != CANONICAL_PLAYOFF_KEYS:
            raise ValueError("this prototype only models Qualifier 1/Eliminator/Qualifier 2/Final seasons")
        return self

    @property
    def total_match_count(self) -> int:
        return self.league_match_count + len(self.playoff_stages)


def _source(
    source_id: str,
    publisher: str,
    url: str,
    establishes: str | tuple[str, ...],
    does_not_establish: str | tuple[str, ...] = (),
) -> SourceEvidence:
    if isinstance(establishes, str):
        establishes = (establishes,)
    if isinstance(does_not_establish, str):
        does_not_establish = (does_not_establish,)
    return SourceEvidence(
        source_id=source_id,
        publisher=publisher,
        url=url,
        retrieved_on=RETRIEVED_ON,
        establishes=establishes,
        does_not_establish=does_not_establish,
    )


def _espn_schedule(season: int, url: str, league_count: int) -> SourceEvidence:
    return _source(
        f"espn-schedule-{season}",
        "ESPNcricinfo",
        url,
        (
            (
                f"Season schedule/results enumerate league matches numbered through {league_count}, "
                "followed by Qualifier 1, Eliminator, Qualifier 2, and Final."
            ),
        ),
        (
            (
                "Does not assign the repository's prototype match keys, validate Cricsheet payload contents, "
                "or explain source omissions by itself."
            ),
        ),
    )


SOURCES: dict[str, SourceEvidence] = {}


def _add(source: SourceEvidence) -> None:
    SOURCES[source.source_id] = source


# Official IPL/BCCI denominator and playoff evidence.
_add(
    _source(
        "ipl2016-m56-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/preview-m56-dd-vs-rcb-1djq1chj",
        (
            "Calls match 56 the final league fixture of IPL 2016.",
            "Lists the playoff sequence as Qualifier 1, Eliminator, Qualifier 2, and Grand Final.",
        ),
        "Does not enumerate every league fixture or prove the correctness of any ball-by-ball payload.",
    )
)
_add(
    _source(
        "ipl2017-fixtures",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/vivo-indian-premier-league-2017-fixtures-announced",
        "Says each IPL 2017 team was scheduled for 14 matches, seven at home.",
        "Does not by itself enumerate all match numbers or prove which matches were abandoned.",
    )
)
_add(
    _source(
        "ipl2017-60-matches",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world-6lwx3kia",
        "Describes IPL 2017 as a 60-match tournament.",
        "Does not split the total into league and playoff matches.",
    )
)
_add(
    _source(
        "ipl2017-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/venues-for-vivo-ipl-2017-playoff-matches-confirmed",
        "Lists four IPL 2017 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering or total season count.",
    )
)
_add(
    _source(
        "ipl2018-60-matches",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world",
        "Describes IPL 2018 as a 60-match tournament.",
        "Does not split the total into league and playoff matches.",
    )
)
_add(
    _source(
        "ipl2018-m56",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/preview-m56-csk-vs-kxip",
        "Calls match 56 the final league fixture of IPL 2018.",
        "Does not enumerate every league fixture.",
    )
)
_add(
    _source(
        "ipl2018-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/two-playoff-matches-to-be-played-at-eden-gardens-kolkata",
        "Lists four IPL 2018 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering or total season count.",
    )
)
_add(
    _source(
        "ipl2019-league-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-full-schedule-for-league-stage-of-vivo-ipl-2019",
        (
            (
                "Announces the full IPL 2019 league-stage schedule and says each of the eight franchises "
                "would play seven home games in a home-and-away format."
            ),
        ),
        "The article itself does not print the arithmetic result 56 or enumerate playoff matches.",
    )
)
_add(
    _source(
        "ipl2019-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/ipl-announces-venues-for-the-vivo-ipl-2019-playoffs-and-final",
        "Lists four IPL 2019 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering or total season count.",
    )
)
_add(
    _source(
        "ipl2020-league-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-dream11-ipl-2020",
        (
            (
                "Allocates the IPL 2020 league-stage fixtures as 24 matches in Dubai, 20 in Abu Dhabi, "
                "and 12 in Sharjah, totaling 56 league matches."
            ),
        ),
        "Does not itself enumerate playoff stages or prove every fixture was completed.",
    )
)
_add(
    _source(
        "ipl2020-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-playoffs-and-womens-t20-challenge-2020",
        "Lists four IPL 2020 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering or total season count.",
    )
)
_add(
    _source(
        "ipl2021-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-vivo-ipl-2021",
        "Explicitly says IPL 2021 had 56 league matches in the original schedule.",
        "Does not reflect the later UAE resumption or establish actual completion.",
    )
)
_add(
    _source(
        "ipl2021-remainder",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-remainder-of-vivo-ipl-2021-in-uae",
        (
            (
                "Says 31 remaining matches were scheduled after suspension, names the final league game, "
                "and lists Qualifier 1, Eliminator, Qualifier 2, and Final."
            ),
        ),
        "Does not enumerate all 56 league match numbers in the article text.",
    )
)
_add(
    _source(
        "ipl2022-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2022",
        "Explicitly says IPL 2022 would have 70 league matches and 4 playoff games.",
        "At announcement time it did not name all playoff venues or prove actual completion.",
    )
)
_add(
    _source(
        "ipl2022-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-playoffs-and-womens-t20-challenge-2022",
        "Lists four IPL 2022 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering.",
    )
)
_add(
    _source(
        "ipl2023-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2023",
        "Explicitly says IPL 2023 would have 70 league-stage matches.",
        "At announcement time it did not name playoff venues or prove actual completion.",
    )
)
_add(
    _source(
        "ipl2023-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-2023-playoffs-and-final",
        "Lists four IPL 2023 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.",
        "Does not establish league-stage numbering.",
    )
)
_add(
    _source(
        "ipl2024-schedule-pdf",
        "IPLT20/BCCI",
        "https://www.iplt20.com/cms/files/jot2qw8s50z1/5IJ3WQSvV6qNcSdb9SmK80/1eb887bd527570021a74ea2f08123150/1711346895837_TATA_IPL_2024_Schedule_F.pdf",
        (
            (
                "The official schedule table numbers rows 1-70 as league fixtures and rows 71-74 as "
                "Qualifier 1, Eliminator, Qualifier 2, and Final."
            ),
        ),
        "It is a schedule, not proof that every fixture was played; rows may change under BCCI discretion.",
    )
)
_add(
    _source(
        "ipl2025-schedule",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2025",
        "Explicitly describes IPL 2025 as a 74-match season and names the playoff stages.",
        "The original playoff venues/dates were later revised after suspension; the count claim remains separate.",
    )
)
_add(
    _source(
        "ipl2025-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/schedule-for-tata-ipl-2025-playoffs-announced",
        (
            (
                "Says the playoffs followed 70 league-stage matches and lists Qualifier 1, Eliminator, "
                "Qualifier 2, and Final."
            ),
        ),
        "Does not enumerate league match numbers.",
    )
)
_add(
    _source(
        "ipl2026-first-phase",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-first-phase-of-tata-ipl-2026",
        "Says the first IPL 2026 league-schedule phase contained 20 matches.",
        "Does not alone establish the full-season denominator.",
    )
)
_add(
    _source(
        "ipl2026-second-phase",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/bcci-announces-schedule-for-second-phase-of-tata-ipl-2026",
        "Says the remainder of the IPL 2026 league stage comprised 50 matches.",
        "Does not name playoff stages or prove final completion.",
    )
)
_add(
    _source(
        "ipl2026-playoffs",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/schedule-for-tata-ipl-2026-playoffs-announced-ahmedabad-to-host-grand-finale",
        (("Refers to 70 IPL 2026 league-stage matches and lists Qualifier 1, Eliminator, Qualifier 2, and Final."),),
        "Does not enumerate league match numbers.",
    )
)

# Zero-ball abandonment evidence.
_add(
    _source(
        "ipl2017-match29-official",
        "IPLT20/BCCI",
        "https://www.iplt20.com/matches/0c42ae3c-bcfd-4240-bdcf-69f59788eef4/royal-chal-bangalore-vs-sunrisers-hyderabad/match-details",
        (
            "Official match centre identifies RCB vs SRH as Match 29 on 25 Apr 2017 and says it was abandoned "
            "without a ball bowled."
        ),
        "Does not state whether a Cricsheet JSON should exist.",
    )
)
_add(
    _source(
        "ipl2017-match29-espn",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/ipl-2017-1078425/royal-challengers-bangalore-vs-sunrisers-hyderabad-29th-match-1082619/match-report",
        "Independently reports Match 29 as abandoned without a toss after rain.",
        "Does not state whether a Cricsheet JSON should exist.",
    )
)
_add(
    _source(
        "ipl2024-match63-official",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/tata-ipl-2024-match-63-gt-vs-kkr-match-report",
        "Says IPL 2024 Match 63, GT vs KKR, was abandoned without a ball bowled after persistent rain.",
        "Does not state whether a Cricsheet JSON should exist.",
    )
)
_add(
    _source(
        "ipl2024-match66-official",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/tata-ipl-2024-match-66-srh-vs-gt-match-report",
        "Says IPL 2024 Match 66, SRH vs GT, was washed out without a ball bowled and without a toss.",
        "Does not state whether a Cricsheet JSON should exist.",
    )
)
_add(
    _source(
        "ipl2024-match70-official",
        "IPLT20/BCCI",
        "https://www.iplt20.com/news/article/tata-ipl-2024-match-70-rr-vs-kkr-match-report",
        (
            (
                "Says IPL 2024 Match 70, RR vs KKR, was abandoned without a ball bowled; unlike matches 63/66, "
                "a toss occurred and the match had been reduced to seven overs a side."
            ),
        ),
        "Does not state whether a Cricsheet JSON should exist.",
    )
)
_add(
    _source(
        "ipl2024-match70-espn",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/rajasthan-royals-vs-kolkata-knight-riders-70th-match-1426308/match-report",
        "Independently confirms the Match 70 washout, late toss, and no play.",
        "Does not state whether a Cricsheet JSON should exist.",
    )
)

# Partial-play no-result evidence. These establish why a no-result match can still have ball data.
for source_id, publisher, url, fact in (
    (
        "nr2019-49",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/ipl-2019-1165643/royal-challengers-bangalore-vs-rajasthan-royals-49th-match-1178424/full-scorecard",
        "IPL 2019 Match 49 was a no-result after partial play, so ball-by-ball records can exist despite no result.",
    ),
    (
        "nr2023-45",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/lucknow-super-giants-vs-chennai-super-kings-45th-match-1359519/match-report",
        "IPL 2023 Match 45 was a no-result after 19.2 overs of the first innings.",
    ),
    (
        "nr2025-44",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/ipl-2025-1449924/kolkata-knight-riders-vs-punjab-kings-44th-match-1473481/match-report",
        "IPL 2025 Match 44 was a no-result after partial play, so ball-by-ball records can exist despite no result.",
    ),
    (
        "nr2025-55",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/ipl-2025-1449924/sunrisers-hyderabad-vs-delhi-capitals-55th-match-1473492/match-report",
        "IPL 2025 Match 55 was abandoned after the first innings, leaving a no-result with ball data.",
    ),
    (
        "nr2025-58",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/story/ipl-2025-pbks-dc-match-in-dharamsala-abandoned-after-floodlight-failure-1485421",
        "IPL 2025 Match 58 was abandoned after 10.1 overs because of a significant technical/floodlight failure.",
    ),
    (
        "nr2026-12",
        "ESPNcricinfo",
        "https://www.espncricinfo.com/series/ipl-2026-1510719/kolkata-knight-riders-vs-punjab-kings-12th-match-1527685/full-scorecard",
        "IPL 2026 Match 12 was a no-result after 3.4 overs, so ball-by-ball records can exist despite no result.",
    ),
):
    _add(
        _source(
            source_id,
            publisher,
            url,
            fact,
            "Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.",
        )
    )

# Independent season-result schedules.
for season, url, league_count in (
    (2016, "https://www.espncricinfo.com/series/ipl-2016-968923/match-schedule-fixtures-and-results", 56),
    (2017, "https://www.espncricinfo.com/series/ipl-2017-1078425/match-schedule-fixtures-and-results", 56),
    (2018, "https://www.espncricinfo.com/series/ipl-2018-1131611/match-schedule-fixtures-and-results", 56),
    (2019, "https://www.espncricinfo.com/series/ipl-2019-1165643/match-schedule-fixtures-and-results", 56),
    (2020, "https://www.espncricinfo.com/series/ipl-2020-21-1210595/match-schedule-fixtures-and-results", 56),
    (2021, "https://www.espncricinfo.com/series/ipl-2021-1249214/match-schedule-fixtures-and-results", 56),
    (
        2022,
        "https://www.espncricinfo.com/series/indian-premier-league-2022-1298423/match-schedule-fixtures-and-results",
        70,
    ),
    (
        2023,
        "https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/match-schedule-fixtures-and-results",
        70,
    ),
    (
        2024,
        "https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/match-schedule-fixtures-and-results",
        70,
    ),
    (2025, "https://www.espncricinfo.com/series/ipl-2025-1449924/match-schedule-fixtures-and-results", 70),
    (2026, "https://www.espncricinfo.com/series/ipl-2026-1510719/match-schedule-fixtures-and-results", 70),
):
    _add(_espn_schedule(season, url, league_count))


def _season_record(
    season: int,
    league_count: int,
    source_ids: tuple[str, ...],
    *,
    zero_ball: tuple[int, ...] = (),
    partial_no_result: tuple[int, ...] = (),
    uncertainty: tuple[str, ...] = (),
    notes: tuple[str, ...] = (),
) -> IndependentSeasonDenominator:
    return IndependentSeasonDenominator(
        season=season,
        league_match_count=league_count,
        zero_ball_matches=zero_ball,
        partial_no_result_matches=partial_no_result,
        source_ids=source_ids + (f"espn-schedule-{season}",),
        uncertainty=uncertainty,
        notes=notes,
    )


INDEPENDENT_DENOMINATORS: tuple[IndependentSeasonDenominator, ...] = (
    _season_record(
        2016,
        56,
        ("ipl2016-m56-playoffs",),
        notes=("Cricsheet's 'Elimination Final' label is treated as the official Eliminator stage.",),
    ),
    _season_record(
        2017,
        56,
        (
            "ipl2017-fixtures",
            "ipl2017-60-matches",
            "ipl2017-playoffs",
            "ipl2017-match29-official",
            "ipl2017-match29-espn",
        ),
        zero_ball=(29,),
    ),
    _season_record(2018, 56, ("ipl2018-60-matches", "ipl2018-m56", "ipl2018-playoffs")),
    _season_record(
        2019,
        56,
        ("ipl2019-league-schedule", "ipl2019-playoffs", "nr2019-49"),
        partial_no_result=(49,),
        uncertainty=(
            (
                "The official article supports the 56-match league denominator through eight teams in home-and-away "
                "format; ESPNcricinfo's enumeration is the direct independent numbering cross-check."
            ),
        ),
    ),
    _season_record(2020, 56, ("ipl2020-league-schedule", "ipl2020-playoffs")),
    _season_record(2021, 56, ("ipl2021-schedule", "ipl2021-remainder")),
    _season_record(2022, 70, ("ipl2022-schedule", "ipl2022-playoffs")),
    _season_record(
        2023,
        70,
        ("ipl2023-schedule", "ipl2023-playoffs", "nr2023-45"),
        partial_no_result=(45,),
    ),
    _season_record(
        2024,
        70,
        (
            "ipl2024-schedule-pdf",
            "ipl2024-match63-official",
            "ipl2024-match66-official",
            "ipl2024-match70-official",
            "ipl2024-match70-espn",
        ),
        zero_ball=(63, 66, 70),
        notes=(
            (
                "Match 70 had a toss and a revised playing condition before abandonment; matches 63 and 66 did not "
                "reach the toss. All three had zero balls bowled."
            ),
        ),
    ),
    _season_record(
        2025,
        70,
        ("ipl2025-schedule", "ipl2025-playoffs", "nr2025-44", "nr2025-55", "nr2025-58"),
        partial_no_result=(44, 55, 58),
    ),
    _season_record(
        2026,
        70,
        ("ipl2026-first-phase", "ipl2026-second-phase", "ipl2026-playoffs", "nr2026-12"),
        partial_no_result=(12,),
    ),
)


def independent_match_keys(record: IndependentSeasonDenominator) -> tuple[str, ...]:
    league = tuple(f"ipl-{record.season}-league-{number:02d}" for number in range(1, record.league_match_count + 1))
    playoffs = tuple(f"ipl-{record.season}-playoff-{stage}" for stage in record.playoff_stages)
    return league + playoffs


def _canonical_stage(stage: str) -> str | None:
    slug = re.sub(r"[^a-z0-9]+", "-", stage.lower()).strip("-")
    return PLAYOFF_STAGE_KEYS.get(slug)


class SeasonDenominatorValidation(ProvenanceModel):
    season: int
    status: StructuralValidationStatus
    independent_match_count: int | None = None
    prototype_match_count: int
    cricsheet_file_count: int
    expected_cricsheet_file_count: int | None = None
    missing_league_match_numbers: tuple[int, ...] = ()
    corroborated_zero_ball_matches: tuple[int, ...] = ()
    partial_no_result_matches: tuple[int, ...] = ()
    playoff_stages_observed: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    uncertainty: tuple[str, ...] = ()
    immutable_evidence_status: ImmutableEvidenceStatus = ImmutableEvidenceStatus.UNAVAILABLE
    evidence_manifest_path: str | None = None
    evidence_verified_source_ids: tuple[str, ...] = ()
    evidence_failed_source_ids: tuple[str, ...] = ()
    evidence_issues: tuple[str, ...] = ()
    evidence_limitations: tuple[str, ...] = ()


def _assess_immutable_evidence(
    record: IndependentSeasonDenominator,
    evidence: dict[str, VerifiedSourceEvidence],
) -> tuple[
    ImmutableEvidenceStatus,
    tuple[str, ...],
    tuple[str, ...],
    tuple[str, ...],
    tuple[str, ...],
]:
    """Assess whether verified immutable excerpts support only structural claims."""
    verified_ids: list[str] = []
    failed_ids: list[str] = []
    missing_ids: list[str] = []
    claims: set[str] = set()
    for source_id in record.source_ids:
        item = evidence.get(source_id)
        if item is None:
            missing_ids.append(source_id)
        elif item.verified:
            verified_ids.append(source_id)
            claims.update(item.claim_keys)
        else:
            failed_ids.append(source_id)

    issues: list[str] = []
    limitations: list[str] = []
    if not evidence:
        issues.append("No immutable source-evidence manifest verification was supplied.")
    else:
        playoff_claims = tuple(f"playoff-stage:{stage}" for stage in record.playoff_stages)
        league_direct = f"league-count:{record.league_match_count}" in claims
        league_from_total = (
            f"season-total:{record.total_match_count}" in claims
            and "playoff-count:4" in claims
        )
        if not (league_direct or league_from_total):
            issues.append(
                f"No verified immutable excerpt establishes league-count:{record.league_match_count} "
                "directly or by explicit season-total minus four playoffs."
            )
        missing_playoff = [claim for claim in playoff_claims if claim not in claims]
        if missing_playoff:
            issues.append("Verified immutable excerpts do not cover playoff stages: " + ",".join(missing_playoff))
        missing_zero = [number for number in record.zero_ball_matches if f"zero-ball:{number}" not in claims]
        if missing_zero:
            issues.append(
                "Verified immutable excerpts do not cover zero-ball matches: " + ",".join(map(str, missing_zero))
            )

    if failed_ids:
        reasons = sorted(
            {
                evidence[source_id].failure_reason
                for source_id in failed_ids
                if evidence[source_id].failure_reason
            }
        )
        detail = f" Reasons recorded: {'; '.join(reasons)}" if reasons else ""
        limitations.append(
            "Registered source evidence that failed immutable retrieval/excerpt verification was not used "
            f"for corroboration: {','.join(failed_ids)}.{detail}"
        )
    if missing_ids:
        limitations.append(
            "Registered source evidence absent from the immutable manifest was not used for corroboration: "
            + ",".join(missing_ids)
        )
    unverified_partial = [
        number for number in record.partial_no_result_matches if f"partial-no-result:{number}" not in claims
    ]
    if unverified_partial:
        limitations.append(
            "Partial-play no-result explanatory evidence remains unverified for matches "
            + ",".join(map(str, unverified_partial))
            + "; those matches do not reduce the structural denominator."
        )

    status = ImmutableEvidenceStatus.VERIFIED if evidence and not issues else ImmutableEvidenceStatus.INSUFFICIENT
    if not evidence:
        status = ImmutableEvidenceStatus.UNAVAILABLE
    return status, tuple(verified_ids), tuple(failed_ids), tuple(issues), tuple(limitations)


def validate_cricsheet_denominators(
    inspection: CricsheetArchiveInspection,
    denominators: tuple[MatchCoverageDenominator, ...],
    independent_records: tuple[IndependentSeasonDenominator, ...] = INDEPENDENT_DENOMINATORS,
    evidence_verification: dict[str, VerifiedSourceEvidence] | None = None,
) -> tuple[SeasonDenominatorValidation, ...]:
    """Compare archive structure and prototype keys against independent records.

    A corroborated result means the structural denominator is a defensible
    inference-only scaffold. It does not make the prototype keys official IDs.
    """
    if evidence_verification is None:
        _, evidence_verification = _default_evidence()
    facts_by_season = {facts.season: facts for facts in inspection.seasons}
    records_by_season = {record.season: record for record in independent_records}
    validations: list[SeasonDenominatorValidation] = []
    for denominator in denominators:
        season = denominator.season
        facts = facts_by_season.get(season)
        record = records_by_season.get(season)
        if facts is None:
            validations.append(
                SeasonDenominatorValidation(
                    season=season,
                    status=StructuralValidationStatus.UNVALIDATED,
                    prototype_match_count=len(denominator.match_keys),
                    cricsheet_file_count=0,
                    issues=("No Cricsheet season inspection was supplied.",),
                    source_ids=record.source_ids if record else (),
                )
            )
            continue
        if record is None:
            validations.append(
                SeasonDenominatorValidation(
                    season=season,
                    status=StructuralValidationStatus.UNVALIDATED,
                    prototype_match_count=len(denominator.match_keys),
                    cricsheet_file_count=facts.observed_file_count,
                    missing_league_match_numbers=facts.missing_league_match_numbers,
                    playoff_stages_observed=facts.playoff_stages_observed,
                    issues=("No independent denominator record is registered for this season.",),
                )
            )
            continue

        issues: list[str] = []
        expected_keys = set(independent_match_keys(record))
        prototype_keys = set(denominator.match_keys)
        if prototype_keys != expected_keys:
            issues.append(
                "Prototype match keys do not match the independently corroborated league-number/playoff-stage shape."
            )
        missing_numbers = set(facts.missing_league_match_numbers)
        zero_ball = set(record.zero_ball_matches)
        if missing_numbers != zero_ball:
            unexplained = sorted(missing_numbers - zero_ball)
            not_missing = sorted(zero_ball - missing_numbers)
            if unexplained:
                issues.append(
                    f"Cricsheet league-number gaps are not independently explained as zero-ball matches: {unexplained}"
                )
            if not_missing:
                issues.append(f"Independently evidenced zero-ball matches are not Cricsheet gaps: {not_missing}")
        canonical_stages = {
            canonical for stage in facts.playoff_stages_observed if (canonical := _canonical_stage(stage)) is not None
        }
        if canonical_stages != set(record.playoff_stages):
            issues.append(
                "Observed playoff stages do not canonicalize to Qualifier 1, Eliminator, Qualifier 2, and Final."
            )
        expected_file_count = record.total_match_count - len(record.zero_ball_matches)
        if facts.observed_file_count != expected_file_count:
            issues.append(
                f"Cricsheet file count {facts.observed_file_count} does not equal expected count "
                f"{expected_file_count} after zero-ball abandonments."
            )
        (
            immutable_status,
            evidence_verified_ids,
            evidence_failed_ids,
            evidence_issues,
            evidence_limitations,
        ) = _assess_immutable_evidence(record, evidence_verification)
        if issues:
            status = StructuralValidationStatus.CONTRADICTED
        elif evidence_issues:
            status = StructuralValidationStatus.UNVALIDATED
        else:
            status = StructuralValidationStatus.CORROBORATED
        validations.append(
            SeasonDenominatorValidation(
                season=season,
                status=status,
                independent_match_count=record.total_match_count,
                prototype_match_count=len(denominator.match_keys),
                cricsheet_file_count=facts.observed_file_count,
                expected_cricsheet_file_count=expected_file_count,
                missing_league_match_numbers=facts.missing_league_match_numbers,
                corroborated_zero_ball_matches=record.zero_ball_matches,
                partial_no_result_matches=record.partial_no_result_matches,
                playoff_stages_observed=facts.playoff_stages_observed,
                issues=tuple(issues),
                source_ids=record.source_ids,
                uncertainty=record.uncertainty,
                immutable_evidence_status=immutable_status,
                evidence_manifest_path=EVIDENCE_MANIFEST_DISPLAY_PATH if evidence_verification else None,
                evidence_verified_source_ids=evidence_verified_ids,
                evidence_failed_source_ids=evidence_failed_ids,
                evidence_issues=evidence_issues,
                evidence_limitations=evidence_limitations,
            )
        )
    return tuple(validations)


def denominator_validation_payload(
    inspection: CricsheetArchiveInspection,
    denominators: tuple[MatchCoverageDenominator, ...],
    *,
    generated_at: datetime,
) -> dict[str, object]:
    evidence_manifest, evidence_verification = _default_evidence()
    validations = validate_cricsheet_denominators(
        inspection,
        denominators,
        evidence_verification=evidence_verification,
    )
    immutable_evidence: dict[str, object]
    if evidence_manifest is None:
        immutable_evidence = {
            "status": "unavailable",
            "manifest_path": EVIDENCE_MANIFEST_DISPLAY_PATH,
            "corroboration_policy": "no immutable retrieval evidence means no structural corroboration",
        }
    else:
        immutable_evidence = {
            "status": "offline-verified",
            "manifest_path": EVIDENCE_MANIFEST_DISPLAY_PATH,
            "capture_id": evidence_manifest.capture_id,
            "generated_at": evidence_manifest.generated_at.isoformat(),
            "request_count": evidence_manifest.request_count,
            "max_requests": evidence_manifest.max_requests,
            "request_count_note": evidence_manifest.request_count_note,
            "sources_payload_sha256": evidence_manifest.sources_payload_sha256,
            "verification_scope": (
                "Offline hash and exact excerpt byte-range verification only. Semantic claim assignment remains "
                "reviewable curation, and no ball clocks, odds, sentiment, scores, or persistent IDs are validated."
            ),
            "source_verification": [row.model_dump(mode="json") for row in evidence_verification.values()],
        }
    return {
        "schema_version": 1,
        "generated_at": generated_at.astimezone(UTC).isoformat(),
        "scope": (
            "Structural season denominators only: match counts, league-number cardinality, playoff stages, "
            "and explicitly evidenced zero-ball or partial-play no-results. Not ball clocks, score correctness, "
            "odds, sentiment, or official persistent IDs."
        ),
        "seasons": [row.model_dump(mode="json") for row in validations],
        "sources": [source.model_dump(mode="json") for source in SOURCES.values()],
        "immutable_evidence": immutable_evidence,
    }


def denominator_validation_markdown(
    inspection: CricsheetArchiveInspection,
    denominators: tuple[MatchCoverageDenominator, ...],
    *,
    generated_at: datetime,
) -> str:
    """Render an offline provenance validation report with bounded source claims."""
    evidence_manifest, evidence_verification = _default_evidence()
    validations = validate_cricsheet_denominators(
        inspection,
        denominators,
        evidence_verification=evidence_verification,
    )
    retrieval_records = (
        {source.source_id: source for source in evidence_manifest.sources} if evidence_manifest is not None else {}
    )
    evidence_summary = (
        f"immutable manifest `{EVIDENCE_MANIFEST_DISPLAY_PATH}` "
        f"({evidence_manifest.request_count}/{evidence_manifest.max_requests} targeted requests)"
        if evidence_manifest is not None
        else "no immutable evidence manifest available"
    )
    lines = [
        "# Independent validation of Cricsheet IPL structural denominators",
        "",
        f"Generated: `{generated_at.astimezone(UTC).isoformat()}`",
        f"Public-source retrieval evidence: {evidence_summary}",
        f"Curated claim-inventory date retained for traceability: `{RETRIEVED_ON.isoformat()}`",
        "",
        (
            "Scope: scheduled-match structure only. This report does not validate delivery clocks, score correctness, "
            "historical odds, social sentiment, or official persistent match IDs. The repository keys remain prototype "
            "join keys, even when their cardinality and shape are corroborated."
        ),
        "",
        "## Season-level result",
        "",
        (
            "| Season | Status | Independent denominator | Prototype denominator | "
            "Cricsheet files / expected files | League gaps | Zero-ball evidence | Partial-play no-results |"
        ),
        "|---:|---|---:|---:|---:|---|---|---|",
    ]
    for row in validations:
        gaps = ",".join(map(str, row.missing_league_match_numbers)) or "none"
        zero = ",".join(map(str, row.corroborated_zero_ball_matches)) or "none"
        partial = ",".join(map(str, row.partial_no_result_matches)) or "none"
        expected_files = (
            row.expected_cricsheet_file_count if row.expected_cricsheet_file_count is not None else "unknown"
        )
        independent_count = row.independent_match_count if row.independent_match_count is not None else "unknown"
        lines.append(
            f"| {row.season} | {row.status.value} | {independent_count} | {row.prototype_match_count} | "
            f"{row.cricsheet_file_count}/{expected_files} | {gaps} | {zero} | {partial} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            (
                "- A zero-ball abandonment is a real scheduled match but has no deliveries for a ball-by-ball "
                "artifact to contain. Its absence from Cricsheet is therefore consistent with a real scheduling/"
                "cancellation artifact rather than an unexplained Cricsheet omission."
            ),
            (
                "- A partial-play no-result can still have deliveries. Such matches should remain present in "
                "Cricsheet and do not reduce the structural denominator."
            ),
            (
                "- The canonical playoff shape is Qualifier 1, Eliminator, Qualifier 2, Final in every validated "
                "season. Cricsheet's 2016 `Elimination Final` label is a naming variant normalized to `Eliminator`; "
                "official IPL copy sometimes says `Grand Final` rather than `Final`."
            ),
            (
                "- Official IPL schedule tables may number playoff rows (for example 71-74 in 2024), while Cricsheet "
                "playoff events omit `event.match_number`; stage keys are therefore prototype structural keys, "
                "not official IDs."
            ),
            "",
            "## Contradictions and unresolved uncertainty",
            "",
        ]
    )
    for row in validations:
        for issue in row.issues:
            lines.append(f"- {row.season}: contradiction — {issue}")
        for issue in row.evidence_issues:
            lines.append(f"- {row.season}: immutable-evidence insufficiency — {issue}")
        for uncertainty in row.uncertainty:
            lines.append(f"- {row.season}: uncertainty — {uncertainty}")
        for limitation in row.evidence_limitations:
            lines.append(f"- {row.season}: immutable-evidence limitation — {limitation}")
    if not any(row.issues or row.evidence_issues or row.uncertainty or row.evidence_limitations for row in validations):
        lines.append(
            "- No contradiction or season-specific unresolved uncertainty was identified within this narrow "
            "structural scope."
        )
    lines.extend(["", "## Source evidence", ""])
    for row in validations:
        lines.append(f"### {row.season}")
        for source_id in row.source_ids:
            source = SOURCES[source_id]
            lines.extend(
                [
                    (
                        f"- `{source.source_id}` — {source.publisher}, retrieved {source.retrieved_on.isoformat()}: "
                        f"<{source.url}>"
                    ),
                    f"  - Establishes: {' '.join(source.establishes)}",
                ]
            )
            if source.does_not_establish:
                lines.append(f"  - Does not establish: {' '.join(source.does_not_establish)}")
            retrieval = retrieval_records.get(source_id)
            verification = evidence_verification.get(source_id)
            if retrieval is not None:
                lines.append(
                    "  - Immutable retrieval: "
                    f"`{retrieval.raw_artifact_path}`; retrieved `{retrieval.retrieved_at.isoformat()}`; "
                    f"HTTP `{retrieval.http_status}`; response sha256 `{retrieval.response_sha256}`"
                )
                if retrieval.excerpts:
                    for excerpt in retrieval.excerpts:
                        lines.append(
                            f"  - Exact excerpt `{excerpt.excerpt_id}` "
                            f"(claims: {', '.join(excerpt.claim_keys)}; "
                            f"text sha256 `{excerpt.text_sha256}`; bytes {excerpt.start_byte}-{excerpt.end_byte}):"
                        )
                        lines.extend(f"    > {quote_line}" for quote_line in excerpt.quote.splitlines())
                        if excerpt.support_note:
                            lines.append(f"    - Interpretation note: {excerpt.support_note}")
                elif retrieval.failure_reason:
                    lines.append(f"  - Retrieval/extraction failure recorded: {retrieval.failure_reason}")
            elif verification is not None and verification.failure_reason:
                lines.append(f"  - Retrieval/extraction failure recorded: {verification.failure_reason}")
        lines.append("")
    return "\n".join(lines)
