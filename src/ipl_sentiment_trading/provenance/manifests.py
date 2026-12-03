"""Source manifests for the public sources assessed for IPL 2016-2026.

These records encode access and semantics constraints discovered from public
documentation. They are not coverage assertions for individual IPL matches.
"""

from __future__ import annotations

from datetime import UTC, datetime

from ipl_sentiment_trading.provenance.schemas import (
    AccessCost,
    SourceKind,
    SourceManifest,
    TimestampSemantics,
    VerificationStatus,
)

CHECKED_AT = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

CRICSHEET_IPL_JSON = SourceManifest(
    source_id="cricsheet.ipl_json",
    publisher="Cricsheet",
    kind=SourceKind.CRICKET_STRUCTURE,
    locator="https://cricsheet.org/downloads/ipl_json.zip",
    access_cost=AccessCost.FREE_PUBLIC,
    retrieval_mechanism="public zip archive of JSON files",
    license_or_terms="ODC Attribution License (ODC-By), per LICENSE.txt in archive",
    event_time_semantics=TimestampSemantics.DATE_ONLY,
    retrieval_time_semantics=TimestampSemantics.RETRIEVAL_INSTANT,
    verification_status=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
    last_checked_at=CHECKED_AT,
    coverage_claim="Archive inspected on 2026-12-02 contains 1,243 IPL JSON files across all historical IPL seasons.",
    known_limitations=(
        "Delivery records have no wall-clock timestamps; only match dates are present.",
        "meta.created and meta.revision describe the data file, not when the researcher retrieved it.",
        (
            "Coverage gaps must be measured against an explicit season denominator rather than "
            "inferred from files present."
        ),
    ),
)

BETFAIR_HISTORICAL_BASIC = SourceManifest(
    source_id="betfair.historical_stream_basic",
    publisher="Betfair",
    kind=SourceKind.MARKET_ODDS,
    locator="https://historicdata.betfair.com/",
    access_cost=AccessCost.FREE_ACCOUNT_OR_PACKAGE,
    retrieval_mechanism="Historical Data website or Historical Data API after selecting a data package",
    license_or_terms="Betfair historical-data terms; redistribution/use constraints require account-level acceptance",
    event_time_semantics=TimestampSemantics.SOURCE_UPDATE_INSTANT,
    retrieval_time_semantics=TimestampSemantics.RETRIEVAL_INSTANT,
    verification_status=VerificationStatus.VERIFIED_DOCUMENTATION,
    last_checked_at=CHECKED_AT,
    coverage_claim=(
        "Betfair documentation says Stream API market recordings are available since 2016 "
        "and include cricket."
    ),
    known_limitations=(
        "Basic tier samples at one-minute intervals and has no volume data.",
        (
            "Betfair's documentation says Pro-level files are needed for robust simulations/backtesting "
            "over a series of markets."
        ),
        (
            "Stream files do not themselves contain match score, competition id, or race type, "
            "so IPL market joining needs an external key."
        ),
        "IPL-specific per-match coverage was not verified because access requires an authenticated package selection.",
    ),
)

THE_ODDS_API_HISTORICAL = SourceManifest(
    source_id="the_odds_api.historical",
    publisher="The Odds API",
    kind=SourceKind.MARKET_ODDS,
    locator="https://www.the-odds-api.com/historical-odds-data/",
    access_cost=AccessCost.PAID,
    retrieval_mechanism="historical odds API snapshots",
    license_or_terms="The Odds API usage-plan terms",
    event_time_semantics=TimestampSemantics.SOURCE_UPDATE_INSTANT,
    retrieval_time_semantics=TimestampSemantics.RETRIEVAL_INSTANT,
    verification_status=VerificationStatus.VERIFIED_DOCUMENTATION,
    last_checked_at=CHECKED_AT,
    coverage_claim="Documented IPL historical coverage starts at 2020-09-18T11:55:00Z.",
    known_limitations=(
        "Historical odds are only available on paid usage plans.",
        "Featured-market snapshots are 10-minute before September 2022 and 5-minute thereafter.",
        (
            "The API returns the closest snapshot equal to or earlier than the requested timestamp; "
            "request time is not event time."
        ),
        "Actual per-match bookmaker coverage cannot be verified without paid API calls.",
    ),
)

REDDIT_DATA_API = SourceManifest(
    source_id="reddit.data_api",
    publisher="Reddit",
    kind=SourceKind.SOCIAL_SENTIMENT,
    locator="https://redditinc.com/policies/data-api-terms",
    access_cost=AccessCost.UNKNOWN,
    retrieval_mechanism="official Reddit Data API",
    license_or_terms="Reddit Data API Terms, effective 2023-06-19 and revised 2026-07-20",
    event_time_semantics=TimestampSemantics.UTC_INSTANT,
    retrieval_time_semantics=TimestampSemantics.RETRIEVAL_INSTANT,
    verification_status=VerificationStatus.VERIFIED_DOCUMENTATION,
    last_checked_at=CHECKED_AT,
    coverage_claim="The API can expose current/public content subject to approval, limits, and terms.",
    known_limitations=(
        "User Content is owned by users; Reddit's license is revocable and purpose-limited.",
        "Content cannot be retained beyond the approved use case; unneeded data must be deleted.",
        "Scores are mutable and a retrospective API pull does not reconstruct their historical point-in-time values.",
        "Deleted or edited historical content cannot be assumed recoverable.",
    ),
    retention_constraints=(
        "Use only within an approved use case.",
        "Immediately delete data not required for that use case.",
        "Comply with removals and user-content restrictions.",
    ),
)

ARCTIC_SHIFT_REDDIT_ARCHIVE = SourceManifest(
    source_id="arctic_shift.reddit_archive",
    publisher="Arctic Shift / independent archive",
    kind=SourceKind.SOCIAL_SENTIMENT,
    locator="https://github.com/ArthurHeitmann/arctic_shift",
    access_cost=AccessCost.FREE_PUBLIC,
    retrieval_mechanism="public dumps and limited public API",
    license_or_terms=(
        "No repository license file found during this inspection; underlying Reddit user-content "
        "rights remain constrained"
    ),
    event_time_semantics=TimestampSemantics.UTC_INSTANT,
    retrieval_time_semantics=TimestampSemantics.RETRIEVAL_INSTANT,
    verification_status=VerificationStatus.VERIFIED_SOURCE_INSPECTION,
    last_checked_at=CHECKED_AT,
    coverage_claim=(
        "Documentation says dumps include historical Pushshift data and newer official-API collections; "
        "a small API spot check found a 2024 IPL match thread."
    ),
    known_limitations=(
        "For pre-2023-04 Pushshift-derived records, the documented retrieved_on modification does not apply.",
        "From 2023-11 onward, mutable score/count fields can be updated in a second retrieval about 36 hours later.",
        (
            "Archive documentation says deleted text may be restored and marked, creating licensing/ethics "
            "and representativeness concerns."
        ),
        (
            "The public API offers no uptime or performance guarantee; complete thread coverage per IPL match "
            "is unverified."
        ),
    ),
    retention_constraints=(
        "No blanket redistribution or model-training right is established by the archive documentation.",
        "Deletion/edit metadata must be preserved when present rather than silently using restored text.",
    ),
)

SOURCE_MANIFESTS: tuple[SourceManifest, ...] = (
    CRICSHEET_IPL_JSON,
    BETFAIR_HISTORICAL_BASIC,
    THE_ODDS_API_HISTORICAL,
    REDDIT_DATA_API,
    ARCTIC_SHIFT_REDDIT_ARCHIVE,
)

SOURCE_MANIFEST_BY_ID = {manifest.source_id: manifest for manifest in SOURCE_MANIFESTS}
