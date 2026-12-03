from __future__ import annotations

from ipl_sentiment_trading.corpus.audit import audit_corpus, audit_markdown, audit_match
from ipl_sentiment_trading.corpus.loader import load_match


def test_match_68_timestamp_integrity_flags():
    audit = audit_match(load_match(68))
    assert audit["inverted_intervals"] == ["chunk_1"]
    assert "comments-outside-interval-window" in audit["issues"]
    assert audit["comments_after_interval_end"] == 27089
    assert audit["zero_comment_intervals"] == 55


def test_match_74_has_aligned_comment_windows():
    audit = audit_match(load_match(74))
    assert audit["comments_outside_interval_window"] == 0
    assert "inverted-interval-times" not in audit["issues"]


def test_match_31_odds_are_for_the_wrong_teams():
    audit = audit_match(load_match(31))
    assert audit["odds_team_mismatches"] == 51
    assert "odds-team-mismatch" in audit["issues"]


def test_corpus_audit_summary_documents_frozen_coverage():
    report = audit_corpus()
    assert report["matches_available"] == 71
    assert report["matches_missing"] == [63, 66, 70]
    assert report["totals"]["comments"] == 567567
    assert report["totals"]["comments_outside_interval_window"] == 30289
    assert report["matches_without_comments"] == [69, 71]
    assert len(report["matches_missing_playing_xi"]) == 71


def test_audit_markdown_names_quarantine_candidates():
    text = audit_markdown(audit_corpus())
    assert "Comments outside their assigned interval window" in text
    assert "| 68 |" in text
    assert "no-source-provenance" not in text  # prose limitation, not a per-match issue tag


def test_match_48_late_correction_rows_create_causal_delay():
    audit = audit_match(load_match(48))
    assert audit["balls_delayed_by_prior_update"] == 6
    assert audit["max_causal_delay_minutes"] == 16.2
    assert "ball-causality-delay" in audit["issues"]


def test_empty_corpus_audit_returns_zero_match_report(tmp_path):
    (tmp_path / "chunks").mkdir()
    report = audit_corpus(tmp_path)
    assert report["matches_available"] == 0
    assert report["totals"]["comments"] == 0
    assert report["totals"]["max_causal_delay_minutes"] == 0.0


def test_missing_archive_still_counts_boundary_quotes_as_unverified():
    audit = audit_match(load_match(74))
    provenance = audit["odds_provenance"]
    assert provenance["raw_archive_present"] is False
    assert provenance["boundary_quotes"] > 0
    assert provenance["boundary_quotes_unverified"] == provenance["boundary_quotes"]
