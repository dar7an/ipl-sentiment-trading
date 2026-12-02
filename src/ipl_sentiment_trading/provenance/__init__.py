"""Provenance-first multi-season data architecture prototype."""

from ipl_sentiment_trading.provenance.cricsheet import (
    build_cricsheet_ingestion,
    download_cricsheet_zip,
    ingest_cricsheet_zip,
    write_ingestion_outputs,
)
from ipl_sentiment_trading.provenance.cricsheet import (
    coverage_report_markdown as cricsheet_coverage_report_markdown,
)
from ipl_sentiment_trading.provenance.ingestion import store_immutable_artifact
from ipl_sentiment_trading.provenance.panel import (
    ExpectedMatch,
    SeasonPanel,
    build_season_panel,
    coverage_report_markdown,
    expected_matches_from_denominator,
)
from ipl_sentiment_trading.provenance.schemas import (
    ArtifactRef,
    FieldProvenance,
    MissingnessRecord,
    QuarantineDecision,
    RawObservation,
    SourceManifest,
    TemporalProvenance,
    automatic_quarantine_decisions,
)

__all__ = [
    "ArtifactRef",
    "ExpectedMatch",
    "FieldProvenance",
    "MissingnessRecord",
    "QuarantineDecision",
    "RawObservation",
    "SeasonPanel",
    "SourceManifest",
    "TemporalProvenance",
    "automatic_quarantine_decisions",
    "build_cricsheet_ingestion",
    "build_season_panel",
    "coverage_report_markdown",
    "cricsheet_coverage_report_markdown",
    "download_cricsheet_zip",
    "expected_matches_from_denominator",
    "ingest_cricsheet_zip",
    "store_immutable_artifact",
    "write_ingestion_outputs",
]
