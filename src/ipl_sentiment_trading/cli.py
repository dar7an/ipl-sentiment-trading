from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from ipl_sentiment_trading.artifact_store import artifact_exists, read_artifact_bytes, verify_artifact_index
from ipl_sentiment_trading.config import TradingParams
from ipl_sentiment_trading.corpus.loader import (
    CORPUS_GAPS,
    MissingMatchError,
    available_match_ids,
    load_match,
)
from ipl_sentiment_trading.corpus.loader import (
    data_root as resolve_corpus_data_root,
)
from ipl_sentiment_trading.corpus.schema import MatchLoadError
from ipl_sentiment_trading.execution import (
    ExecutionAssumptions,
    analysis_payload,
    summarize_execution,
)
from ipl_sentiment_trading.pipeline.analyze import analyze_match


def _data_root_from_env() -> Path | None:
    raw = os.getenv("IPL_DATA_DIR")
    return Path(raw) if raw else None


def _jev_key_present() -> bool:
    return bool(os.getenv("TYPESAFE_API_KEY") or os.getenv("JEV_API_KEY"))


def _execution_from_args(args: argparse.Namespace) -> ExecutionAssumptions:
    if getattr(args, "execution", "conservative") == "instant":
        return ExecutionAssumptions.instant()
    return ExecutionAssumptions.conservative()



def _corpus_fingerprint(data_dir: Path | None) -> dict[str, object]:
    if data_dir is None:
        return {"corpus_fingerprint": None, "corpus_fingerprint_error": "data directory unresolved"}
    rows: list[str] = []
    total_bytes = 0
    try:
        for subdir in ("chunks", "balls", "odds"):
            for path in sorted((data_dir / subdir).glob("*.json")):
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
                size = path.stat().st_size
                total_bytes += size
                rows.append(f"{path.relative_to(data_dir).as_posix()}\0{digest.hexdigest()}\0{size}")
    except OSError as exc:
        return {"corpus_fingerprint": None, "corpus_fingerprint_error": str(exc)}
    combined = hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()
    return {
        "corpus_fingerprint": combined,
        "corpus_fingerprint_algorithm": "sha256-over-relative-path-file-sha256-size-v1",
        "corpus_file_count": len(rows),
        "corpus_byte_size": total_bytes,
    }


def _git_reproducibility_metadata(
    *, output_dir: Path | None = None, data_dir: Path | None = None
) -> dict[str, object]:
    repo = Path(__file__).resolve().parents[2]
    def git(*args: str) -> str | None:
        try:
            result = subprocess.run(
                ["git", *args], cwd=repo, capture_output=True, text=True, timeout=2,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout.strip() if result.returncode == 0 else None

    commit = git("rev-parse", "HEAD")
    status_args = ["status", "--porcelain", "--", "."]
    output_excluded = False
    output_overlaps_data = False
    if output_dir is not None:
        resolved_output = output_dir.resolve()
        if data_dir is not None:
            resolved_data = data_dir.resolve()
            output_overlaps_data = (
                resolved_output == resolved_data
                or resolved_output.is_relative_to(resolved_data)
                or resolved_data.is_relative_to(resolved_output)
            )
        try:
            relative_output = resolved_output.relative_to(repo.resolve())
        except ValueError:
            relative_output = None
        if (
            relative_output is not None
            and str(relative_output) != "."
            and not output_overlaps_data
        ):
            status_args.append(f":(exclude){relative_output.as_posix()}")
            output_excluded = True
    dirty = git(*status_args)
    if output_excluded:
        dirty_scope = "worktree excluding experiment output directory"
    elif output_overlaps_data:
        dirty_scope = "worktree including output directory because it overlaps the corpus"
    else:
        dirty_scope = "worktree"
    return {
        **_corpus_fingerprint(data_dir),
        "git_commit": commit,
        "git_dirty": None if dirty is None else bool(dirty),
        "git_dirty_scope": dirty_scope,
        "cli_argv": sys.argv,
        "data_dir": None if data_dir is None else str(data_dir),
        "data_dir_env": os.getenv("IPL_DATA_DIR"),
        "output_dir": None if output_dir is None else str(output_dir),
    }


def _cmd_audit_data(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.corpus.audit import audit_corpus, audit_markdown

    try:
        report = audit_corpus(args.data_dir or _data_root_from_env())
    except (FileNotFoundError, MatchLoadError) as exc:
        print(exc, file=sys.stderr)
        return 1
    text = (
        audit_markdown(report)
        if args.format == "md"
        else json.dumps(report, indent=2, default=str)
    )
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0


def write_markdown(result, handle) -> None:
    a, b = result.team_a_abbr, result.team_b_abbr
    handle.write(f"# IPL 2024 paper book — match {result.match_id}\n\n")
    handle.write(f"**{result.team_a} vs {result.team_b}**")
    bits = [x for x in (result.round, result.date, result.venue) if x]
    if bits:
        handle.write(" · " + " · ".join(bits))
    handle.write("\n\n")
    handle.write(
        f"Settlement winner (frozen result, not a live feature): {result.winner or 'unknown'}\n\n"
    )
    if result.missing_xi:
        handle.write("Playing XI is not in the corpus.\n\n")
    handle.write("## Book\n\n")
    handle.write(f"- Starting bankroll: {result.starting_bankroll:.2f}\n")
    handle.write(f"- Ending equity: {result.ending_equity:.2f}\n")
    handle.write(f"- Settled PnL: {result.realized_pnl:+.2f}\n")
    handle.write(f"- Max drawdown: {result.max_drawdown:.1%} ({result.max_drawdown_abs:.2f})\n")
    handle.write(f"- Fills: {result.n_fills}\n")
    if result.hit_rate is not None:
        handle.write(f"- Hit rate (settled winners): {result.hit_rate:.1%} ({result.n_hits}/{result.n_fills})\n")
    handle.write(f"- Sentiment engine: {result.sentiment_source}\n")
    handle.write(f"- Narrative: {result.narrative_provider}\n")
    if result.jev_usage:
        u = result.jev_usage
        handle.write(
            f"- Jev decisions: {u.get('calls', 0)} calls "
            f"({u.get('cache_hits', 0)} cached), "
            f"{u.get('questions', 0)} questions, "
            f"~{u.get('input_tokens', 0)} input tokens, "
            f"{u.get('latency_ms', 0):.0f} ms total\n"
        )
    handle.write(f"\n{result.formula_notes.get('execution', 'Execution assumptions unavailable.')}\n")
    handle.write("\n## Intervals\n\n")
    for row in result.intervals:
        handle.write(f"### {row.name} · {row.start_time:%H:%M}–{row.end_time:%H:%M}\n\n")
        phase = "pregame" if row.is_pregame else (
            "innings break" if row.is_innings_break else f"innings {row.cricket.innings}"
        )
        handle.write(f"- Phase: {phase}\n")
        c = row.cricket
        if not row.is_pregame and c.batting_team:
            handle.write(
                f"- Cricket: {c.batting_team} {c.innings_runs}/{c.innings_wickets} "
                f"({c.overs_str()} ov) RR {c.run_rate:.2f}; "
                f"dot {c.dot_ball_pct:.1%}; "
                f"boundary balls {c.boundary_ball_pct:.1%}; "
                f"partnership {c.partnership_runs} ({c.partnership_legal_balls} balls)\n"
            )
        else:
            handle.write("- Cricket: no balls in this interval\n")
        m = row.market
        if m:
            cf = " (carried forward)" if m.is_carry_forward else ""
            handle.write(
                f"- Market as of {m.as_of:%H:%M:%S}{cf}: "
                f"{a} decimal {m.decimal[result.team_a]:.2f} → fair {m.p_fair[result.team_a]:.1%}; "
                f"{b} decimal {m.decimal[result.team_b]:.2f} → fair {m.p_fair[result.team_b]:.1%}; "
                f"overround {m.overround:.2%}\n"
            )
        else:
            handle.write("- Market: no snapshot at or before interval end\n")
        s = row.sentiment
        extra = (
            f" [eff {s.team_a.effective_volume:.0f}/{s.team_b.effective_volume:.0f}]"
            if s.source == "jev" else ""
        )
        excluded = (
            f"; quarantined outside window {s.excluded_comments}"
            if s.excluded_comments
            else ""
        )
        handle.write(
            f"- Sentiment ({s.source}): {a} mean {s.team_a.mean:+.3f} (n={s.team_a.volume}); "
            f"{b} mean {s.team_b.mean:+.3f} (n={s.team_b.volume}); "
            f"match-level {s.match_level.mean:+.3f}; "
            f"eligible comments {s.total_comments}{extra}{excluded}\n"
        )
        v = s.interval_verdict
        if v:
            handle.write(
                f"- Jev: regime={v.regime} signal_quality={v.signal_quality:.1f} "
                f"odds_stale={v.odds_stale:.2f} narrate={v.narrate:.2f}\n"
            )
        sig = row.signal
        handle.write(f"- View: reason `{sig.reason}`")
        if sig.p_view_a is not None and sig.p_market_a is not None:
            handle.write(
                f"; p_market({a})={sig.p_market_a:.3%} p_sent={sig.p_sent_a:.3%} "
                f"p_view={sig.p_view_a:.3%} edge={sig.edge_a:+.2%} alpha={sig.alpha:.2f}"
            )
        handle.write("\n")
        execution_row = row.live_features.get("execution", {})
        if execution_row:
            handle.write(
                f"- Execution ({execution_row.get('assumptions_profile', 'unknown')}): "
                f"{execution_row.get('status', 'unknown')} — {execution_row.get('reason', 'unknown')}"
            )
            if execution_row.get("executable_decimal_odds") is not None:
                handle.write(
                    f"; quoted {execution_row.get('quoted_decimal_odds'):.2f} → executable "
                    f"{execution_row.get('executable_decimal_odds'):.2f}"
                )
            if execution_row.get("effective_quote_age_seconds") is not None:
                handle.write(
                    f"; effective quote age {execution_row.get('effective_quote_age_seconds'):.0f}s"
                )
            handle.write("\n")
        for event in row.live_features.get("execution_events", []):
            handle.write(
                "- Execution event: "
                f"{event.get('status', 'unknown')} — {event.get('reason', 'unknown')} "
                f"for order {event.get('interval_name', 'unknown')} "
                f"(execution {event.get('execution_time', 'unknown')})\n"
            )
        if row.fill:
            f = row.fill
            gate = f" (gate p={f.gate.p_genuine:.2f})" if f.gate else ""
            quoted = getattr(f, "quoted_decimal_odds", None)
            quoted_text = f", quoted {quoted:.2f}" if quoted else ""
            handle.write(
                f"- Fill: back {f.team} @ executable {f.decimal_odds:.2f} stake {f.stake:.2f} "
                f"(Kelly* {f.kelly_raw:.3f}{quoted_text}){gate}\n"
            )
        else:
            handle.write("- Fill: none\n")
        led = row.ledger
        handle.write(
            f"- Ledger: cash {led.cash:.2f}; exposure {led.exposure:.2f}; "
            f"equity {led.equity:.2f}; realized {led.realized_pnl:+.2f}\n"
        )
        if row.narrative:
            handle.write(f"\n> {row.narrative}\n")
        handle.write("\n")
    handle.write("## Formula notes\n\n")
    for key, note in result.formula_notes.items():
        handle.write(f"- **{key}**: {note}\n")


def _parse_aware_datetime_arg(value: str) -> datetime:
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("datetime must include a timezone offset or Z")
    return parsed


def _cmd_ingest_cricsheet(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.provenance.cricsheet import (
        CricsheetAccessError,
        CricsheetIngestionError,
        ingest_cricsheet_zip,
    )
    from ipl_sentiment_trading.provenance.ingestion import ArtifactStoreError

    try:
        result, paths = ingest_cricsheet_zip(
            zip_path=args.zip_path,
            output_dir=args.output_dir,
            retrieved_at=args.retrieved_at,
            expected_sha256=args.expected_sha256,
            retrieval_notes=args.retrieval_notes,
        )
    except (ArtifactStoreError, CricsheetAccessError, CricsheetIngestionError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(
        f"Ingested {len(result.envelopes)} Cricsheet match observations across "
        f"{len(result.panels)} seasons; quarantine={len(result.quarantine_decisions)} "
        f"missingness={len(result.missingness_records)}"
    )
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['summary']}")
    return 0


def _cmd_fetch_cricsheet(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.provenance.cricsheet import (
        CricsheetAccessError,
        CricsheetIngestionError,
        download_cricsheet_zip,
        ingest_cricsheet_zip,
    )
    from ipl_sentiment_trading.provenance.ingestion import ArtifactStoreError

    try:
        zip_path, retrieved_at = download_cricsheet_zip(
            destination_dir=args.output_dir / "raw" / "downloads"
        )
        result, paths = ingest_cricsheet_zip(
            zip_path=zip_path,
            output_dir=args.output_dir,
            retrieved_at=retrieved_at,
            retrieval_notes="downloaded by the ingest-cricsheet fetch command from the public URL",
        )
    except (ArtifactStoreError, CricsheetAccessError, CricsheetIngestionError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(
        f"Ingested {len(result.envelopes)} Cricsheet match observations across "
        f"{len(result.panels)} seasons; quarantine={len(result.quarantine_decisions)} "
        f"missingness={len(result.missingness_records)}"
    )
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['summary']}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    try:
        root = args.data_dir or _data_root_from_env()
        ids = available_match_ids(root)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"{len(ids)} frozen matches in corpus. Missing: {', '.join(map(str, CORPUS_GAPS))}")
    print(" ".join(str(i) for i in ids))
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    params = TradingParams(starting_bankroll=args.bankroll)
    data_root = args.data_dir or _data_root_from_env()

    key_present = _jev_key_present()
    if args.sentiment == "jev" and not key_present:
        print("sentiment='jev' requires TYPESAFE_API_KEY or JEV_API_KEY", file=sys.stderr)
        return 2
    if args.trade_gate and not key_present:
        print("trade-gate requires TYPESAFE_API_KEY or JEV_API_KEY", file=sys.stderr)
        return 2

    decide = None
    if key_present and (args.decisions_jsonl or args.jev_cache):
        from ipl_sentiment_trading.jev.client import open_traced_client

        client = open_traced_client(
            trace_path=args.decisions_jsonl, cache_path=args.jev_cache
        )
        decide = client.decide

    try:
        result = analyze_match(
            args.match,
            data_root=data_root,
            params=params,
            sentiment=args.sentiment,
            narrate=args.narrative,
            sample_k=args.sample_k,
            decide=decide,
            use_upvotes=args.use_upvotes,
            trade_gate=args.trade_gate,
            execution=_execution_from_args(args),
            jev_context=args.jev_context,
        )
    except (MissingMatchError, MatchLoadError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    payload = analysis_payload(result)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        if args.format == "md" or out.suffix.lower() in {".md", ".markdown"}:
            with out.open("w", encoding="utf-8") as handle:
                write_markdown(result, handle)
        else:
            out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {out}")
    else:
        if args.format == "md":
            write_markdown(result, sys.stdout)
        else:
            json.dump(payload, sys.stdout, indent=2)
            sys.stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ipl-analyze",
        description="IPL 2024 sentiment-vs-market paper book; Jev decides, Gemma narrates.",
    )
    parser.add_argument("--data-dir", type=Path, default=None, help="Directory containing chunks/ balls/ odds/")
    sub = parser.add_subparsers(dest="command")

    list_p = sub.add_parser("list", help="List frozen match ids")
    list_p.set_defaults(func=_cmd_list)

    an = sub.add_parser("analyze", help="Analyze one match")
    an.add_argument("match", help="Match id (e.g. 74) or path to a chunks JSON file")
    an.add_argument("-o", "--output", help="Write JSON or Markdown to this path")
    an.add_argument("--format", choices=("json", "md"), default="json")
    an.add_argument("--sentiment", choices=("auto", "jev", "vader", "none"), default="auto")
    an.add_argument("--sample-k", type=int, default=30, help="Candidate comments per interval for Jev")
    an.add_argument("--decisions-jsonl", type=Path, default=None,
                    help="Trace every Jev decide call to this JSONL file")
    an.add_argument("--jev-cache", type=Path, default=None,
                    help="Content-addressed Jev decision cache (makes reruns free)")
    an.add_argument("--narrative", action="store_true",
                    help="Gemma 4 prose on Jev-narrate-gated intervals (needs GEMINI_API_KEY)")
    an.add_argument("--bankroll", type=float, default=1000.0)
    an.add_argument("--use-upvotes", action="store_true",
                    help="Legacy replication only: frozen-corpus upvotes are retrospective")
    an.add_argument("--trade-gate", action="store_true",
                    help="Ask Jev to veto proposed paper fills (disabled by default)")
    an.add_argument("--execution", choices=("conservative", "instant"), default="conservative",
                    help="Paper execution assumptions; instant is the legacy no-added-cost baseline")
    an.add_argument(
        "--jev-context", choices=("text_only", "separate", "legacy_joint"), default="separate",
        help="Jev context handling: text-only sentiment, separate market-aware judgments, or legacy joint prompts",
    )
    an.set_defaults(func=_cmd_analyze)

    ev = sub.add_parser("eval", help="A/B + cost + Brier report for one match")
    ev.add_argument("match", help="Match id or path to chunks JSON")
    ev.add_argument("-o", "--output", help="Write eval JSON to this path")
    ev.add_argument("--sentiment", choices=("auto", "jev", "vader", "none"), default="auto")
    ev.add_argument("--sample-k", type=int, default=30)
    ev.add_argument("--trace", type=Path, default=None,
                    help="Where the Jev decision trace was/should be written")
    ev.add_argument("--bankroll", type=float, default=1000.0)
    ev.add_argument("--use-upvotes", action="store_true",
                    help="Legacy replication only: frozen-corpus upvotes are retrospective")
    ev.add_argument("--trade-gate", action="store_true",
                    help="Ask Jev to veto proposed paper fills (disabled by default)")
    ev.add_argument("--execution", choices=("conservative", "instant"), default="conservative",
                    help="Paper execution assumptions; instant is the legacy no-added-cost baseline")
    ev.add_argument("--jev-context", choices=("text_only", "separate", "legacy_joint"), default="separate",
                    help="Jev context handling for sentiment extraction")
    ev.set_defaults(func=_cmd_eval)

    audit = sub.add_parser("audit-data", help="Audit frozen corpus integrity and coverage")
    audit.add_argument("-o", "--output", help="Write audit output to this path")
    audit.add_argument("--format", choices=("json", "md"), default="json")
    audit.set_defaults(func=_cmd_audit_data)

    ingest = sub.add_parser(
        "ingest-cricsheet",
        help="Ingest a locally downloaded immutable Cricsheet IPL zip with provenance",
    )
    ingest.add_argument("zip_path", type=Path, help="Browser/manually downloaded ipl_json.zip")
    ingest.add_argument(
        "--retrieved-at",
        required=True,
        type=_parse_aware_datetime_arg,
        help="Timezone-aware UTC/ISO instant when the artifact was retrieved",
    )
    ingest.add_argument("--expected-sha256", help="Optional integrity pin for the zip artifact")
    ingest.add_argument(
        "--retrieval-notes",
        default="artifact supplied locally; retrieval instant explicitly provided by the operator",
    )
    ingest.add_argument(
        "--output-dir",
        type=Path,
        default=Path("research-output/provenance-ingestion"),
        help="Output directory for immutable raw store and compact derived reports",
    )
    ingest.set_defaults(func=_cmd_ingest_cricsheet)

    fetch = sub.add_parser(
        "fetch-cricsheet",
        help="Download the public Cricsheet IPL zip without bypassing access controls, then ingest it",
    )
    fetch.add_argument(
        "--output-dir",
        type=Path,
        default=Path("research-output/provenance-ingestion"),
        help="Output directory for immutable raw store and compact derived reports",
    )
    fetch.set_defaults(func=_cmd_fetch_cricsheet)

    wf = sub.add_parser("walkforward", help="Match-level walk-forward predictive experiment")
    wf.add_argument("--output-dir", type=Path, default=Path("research-output"))
    wf.add_argument("--stem", default="walkforward")
    wf.add_argument("--sentiment", choices=("vader", "none"), default="vader")
    wf.add_argument("--jobs", type=int, default=4)
    wf.add_argument("--min-train-matches", type=int, default=20)
    wf.add_argument("--validation-matches", type=int, default=5)
    wf.add_argument("--test-matches", type=int, default=5)
    wf.add_argument("--bootstrap-replicates", type=int, default=1000)
    wf.add_argument("--include-post-completion", action="store_true",
                    help="Legacy sensitivity mode: keep intervals at/after terminal-ball proxy")
    wf.add_argument("--team-strength", action="store_true",
                    help="Sensitivity mode: add causal expanding prior-result team-strength baselines")
    wf.set_defaults(func=_cmd_walkforward)

    pxi = sub.add_parser(
        "player-xi-sensitivity",
        help="Offline Cricsheet player-list linkage and conservative player-strength walk-forward sensitivity",
    )
    pxi.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    pxi.add_argument("--stem", default="2026-12-02-cricsheet-player-strength-sensitivity")
    pxi.add_argument("--linkage-stem", default="2026-12-02-cricsheet-player-linkage")
    pxi.add_argument(
        "--cricsheet-zip",
        type=Path,
        default=Path("research-output/cricsheet-player-xi/ipl_json.zip"),
        help="Local immutable Cricsheet IPL zip; no network access is performed",
    )
    pxi.add_argument(
        "--expected-sha256",
        default="46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495",
        help="Integrity pin for the immutable Cricsheet zip artifact",
    )
    pxi.add_argument("--sentiment", choices=("vader", "none"), default="vader")
    pxi.add_argument("--jobs", type=int, default=4)
    pxi.add_argument("--min-train-matches", type=int, default=20)
    pxi.add_argument("--validation-matches", type=int, default=5)
    pxi.add_argument("--test-matches", type=int, default=5)
    pxi.add_argument("--bootstrap-replicates", type=int, default=1000)
    pxi.set_defaults(func=_cmd_player_xi_sensitivity)

    ll = sub.add_parser("leadlag", help="Offline match-clustered lead/lag/placebo scan")
    ll.add_argument("--output-dir", type=Path, default=Path("research-output"))
    ll.add_argument("--stem", default="leadlag-vader")
    ll.add_argument("--jobs", type=int, default=4)
    ll.add_argument("--bootstrap-replicates", type=int, default=2000)
    ll.add_argument("--min-pairs-per-match", type=int, default=15)
    ll.add_argument("--min-team-volume", type=int, default=5)
    ll.set_defaults(func=_cmd_leadlag)

    cv = sub.add_parser(
        "construct-validity",
        help="Offline construct-validity audit of aggregate VADER sentiment measurement",
    )
    cv.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    cv.add_argument("--stem", default="2026-12-02-vader-construct-validity")
    cv.add_argument("--jobs", type=int, default=4)
    cv.add_argument("--bootstrap-replicates", type=int, default=1000)
    cv.add_argument("--min-interval-comments", type=int, default=5)
    cv.add_argument("--min-window-comments", type=int, default=3)
    cv.add_argument("--event-window-seconds", type=int, default=180)
    cv.set_defaults(func=_cmd_construct_validity)

    tac = sub.add_parser(
        "team-attributed-construct",
        help="Offline validation of explicit team-attributed fan-camp sentiment construct",
    )
    tac.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    tac.add_argument("--stem", default="2026-12-02-team-attributed-sentiment-construct")
    tac.add_argument("--jobs", type=int, default=4)
    tac.add_argument("--bootstrap-replicates", type=int, default=1000)
    tac.add_argument("--min-window-comments", type=int, default=3)
    tac.add_argument("--min-team-window-comments", type=int, default=1)
    tac.add_argument("--event-window-seconds", type=int, default=180)
    tac.set_defaults(func=_cmd_team_attributed_construct)

    phase = sub.add_parser(
        "phase-sensitivity",
        help="Offline causal phase-heterogeneity sensitivity analysis of walk-forward predictions",
    )
    phase.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    phase.add_argument("--stem", default="phase-sensitivity-vader")
    phase.add_argument("--sentiment", choices=("vader", "none"), default="vader")
    phase.add_argument("--jobs", type=int, default=4)
    phase.add_argument("--min-train-matches", type=int, default=20)
    phase.add_argument("--validation-matches", type=int, default=5)
    phase.add_argument("--test-matches", type=int, default=5)
    phase.add_argument("--bootstrap-replicates", type=int, default=1000)
    phase.add_argument("--min-phase-matches", type=int, default=12)
    phase.add_argument(
        "--predictions-output",
        type=Path,
        default=None,
        help="Optional interval-level frozen prediction artifact used for later regeneration",
    )
    phase.add_argument(
        "--reference-artifact",
        type=Path,
        default=Path("docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json"),
        help="Aggregate frozen walk-forward artifact used to reconcile exported predictions",
    )
    phase.set_defaults(func=_cmd_phase_sensitivity)

    phase_frozen = sub.add_parser(
        "phase-sensitivity-from-artifact",
        help="Regenerate phase sensitivity from frozen interval predictions without refitting",
    )
    phase_frozen.add_argument(
        "--input",
        type=Path,
        default=Path(
            "docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json"
        ),
    )
    phase_frozen.add_argument(
        "--reference-artifact",
        type=Path,
        default=Path("docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json"),
        help="Aggregate frozen walk-forward artifact used for reconciliation checks",
    )
    phase_frozen.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    phase_frozen.add_argument("--stem", default="phase-sensitivity-vader")
    phase_frozen.add_argument("--min-phase-matches", type=int, default=12)
    phase_frozen.set_defaults(func=_cmd_phase_sensitivity_from_artifact)

    ex = sub.add_parser(
        "execution-experiment",
        help="Offline corpus-wide comparison of instant-reference and conservative simulated execution",
    )
    ex.add_argument("--output-dir", type=Path, default=Path("docs/research/experiments"))
    ex.add_argument("--stem", default="simulated-execution-vader")
    ex.add_argument("--sentiment", choices=("vader", "none"), default="vader")
    ex.add_argument("--jobs", type=int, default=4)
    ex.add_argument("--bankroll", type=float, default=1000.0)
    ex.add_argument("--bootstrap-replicates", type=int, default=2000)
    ex.add_argument("--seed", type=int, default=20261202)
    ex.set_defaults(func=_cmd_execution_experiment)

    artifact_index = sub.add_parser(
        "verify-artifact-index",
        help="Offline-verify compressed research artifacts and their hash-bound index",
    )
    artifact_index.add_argument(
        "--index",
        type=Path,
        default=Path("docs/research/artifact-index.jsonl"),
        help="Repository-relative compressed artifact index JSONL",
    )
    artifact_index.set_defaults(func=_cmd_verify_artifact_index)

    return parser


def _cmd_verify_artifact_index(args: argparse.Namespace) -> int:
    repo = Path(__file__).resolve().parents[2]
    index_path = args.index if args.index.is_absolute() else repo / args.index
    try:
        result = verify_artifact_index(index_path, root=repo)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(
        f"valid={result['valid']} entries={result['entries']} "
        f"valid_entries={result['valid_entries']} offline_only=True"
    )
    for error in result["errors"][:10]:
        print(f"artifact-index error: {error}", file=sys.stderr)
    if len(result["errors"]) > 10:
        print(f"artifact-index errors truncated: {len(result['errors']) - 10} more", file=sys.stderr)
    return 0 if result["valid"] else 1


def _cmd_walkforward(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.cricket.context import (
        CAUSAL_CRICKET_FEATURE_ASSUMPTION,
        CAUSAL_CRICKET_FEATURE_VERSION,
    )
    from ipl_sentiment_trading.eval.baselines import TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS
    from ipl_sentiment_trading.eval.corpus import evaluation_matches_from_corpus
    from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment
    from ipl_sentiment_trading.eval.research_report import write_experiment_reports
    from ipl_sentiment_trading.eval.team_strength import (
        TEAM_STRENGTH_FEATURE_ASSUMPTION,
        TEAM_STRENGTH_FEATURE_VERSION,
        enrich_evaluation_matches_with_team_strength,
    )

    data_root = args.data_dir or _data_root_from_env()
    resolved_data = resolve_corpus_data_root(data_root)
    matches = evaluation_matches_from_corpus(
        data_root=data_root,
        sentiment=args.sentiment,
        censor_post_completion=not args.include_post_completion,
        jobs=args.jobs,
    )
    model_keys = None
    team_strength_missingness = None
    limitations: list[str] = []
    if args.team_strength:
        corpus_matches = [load_match(match.match_id, root=resolved_data) for match in matches]
        enrichment = enrich_evaluation_matches_with_team_strength(matches, corpus_matches)
        matches = enrichment.matches
        model_keys = list(TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS)
        team_strength_missingness = enrichment.missingness
        limitations = [
            (
                "Playing XIs are absent from the frozen corpus, so team strength is a franchise-level "
                "proxy rather than player strength; injuries, selection, and individual form are unobserved."
            ),
            (
                "The net-run-rate component is a simple observed runs-per-six-legal-balls differential "
                "over balls actually faced or bowled, not official IPL net run rate; official reduced-over "
                "allocations, DLS/revised targets, and all-out completion adjustments are absent."
            ),
            (
                "Prior-result visibility uses the terminal canonical ball updated_at proxy, with exact "
                "official completion time unverified; eligibility is censored at the first evaluated "
                "interval, which is stricter than first-ball time when pregame intervals exist."
            ),
            (
                "Team-strength rows are constant within a match and cannot represent in-match tactical "
                "or personnel information beyond what cricket-state and market features already capture."
            ),
            (
                "The evidence base is one 71-match IPL season with shared teams, venues, tournament stage, "
                "and season drift, so match-cluster independence remains approximate and uncertainty is wide."
            ),
        ]
    experiment_name = (
        "frozen IPL 2024 walk-forward predictive baseline comparison "
        f"({args.sentiment}, terminal-censored={not args.include_post_completion})"
    )
    if args.team_strength:
        experiment_name += " — causal team-strength sensitivity"
    result = run_walk_forward_experiment(
        matches,
        experiment_name=experiment_name,
        model_keys=model_keys,
        min_train_matches=args.min_train_matches,
        validation_matches=args.validation_matches,
        test_matches=args.test_matches,
        bootstrap_replicates=args.bootstrap_replicates,
        limitations=limitations,
    )
    result = result.model_copy(
        update={
            "configuration": result.configuration
            | {
                "sentiment": args.sentiment,
                "terminal_censoring": not args.include_post_completion,
                "terminal_censoring_rule": (
                    "drop intervals ending at or after terminal canonical ball updated_at"
                ),
                "corpus": "frozen IPL 2024 development/sabotage corpus",
                "reproducibility": _git_reproducibility_metadata(
                    output_dir=args.output_dir,
                    data_dir=resolved_data,
                ),
                "cricket_feature_version": CAUSAL_CRICKET_FEATURE_VERSION,
                "cricket_allocation_rule": (
                    "120-ball regulation allocation used only as a causal upper bound; "
                    "official reduced-over allocations are absent"
                ),
                **(
                    {
                        "team_strength_sensitivity": True,
                        "team_strength_feature_version": TEAM_STRENGTH_FEATURE_VERSION,
                        "team_strength_missingness": team_strength_missingness,
                    }
                    if args.team_strength
                    else {}
                ),
            },
            "assumptions": [
                *result.assumptions,
                CAUSAL_CRICKET_FEATURE_ASSUMPTION,
                *([TEAM_STRENGTH_FEATURE_ASSUMPTION] if args.team_strength else []),
            ],
        }
    )
    stem = args.stem
    if args.include_post_completion and args.stem == "walkforward":
        stem = "walkforward-include-postcompletion"
    paths = write_experiment_reports(result, args.output_dir, stem=stem)
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={result.n_matches} folds={len(result.folds)} "
        f"comparisons={len(result.comparisons)} warnings={len(result.warnings)}"
    )
    return 0


def _cmd_player_xi_sensitivity(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.cricket.context import (
        CAUSAL_CRICKET_FEATURE_ASSUMPTION,
        CAUSAL_CRICKET_FEATURE_VERSION,
    )
    from ipl_sentiment_trading.eval.baselines import PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS
    from ipl_sentiment_trading.eval.corpus import evaluation_matches_from_corpus
    from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment
    from ipl_sentiment_trading.eval.player_strength import (
        PLAYER_FIRSTBALL_FEATURE_DEFINITION,
        PLAYER_LAGGED_FEATURE_DEFINITION,
        PLAYER_STRENGTH_ASSUMPTION,
        PLAYER_STRENGTH_FEATURE_VERSION,
        enrich_evaluation_matches_with_player_strength,
        load_cricsheet_player_dataset,
        validate_frozen_cricsheet_joins,
        write_linkage_reports,
    )
    from ipl_sentiment_trading.eval.player_strength_experiment import reconcile_frozen_reference_results
    from ipl_sentiment_trading.eval.research_report import write_experiment_reports
    from ipl_sentiment_trading.eval.team_strength import (
        TEAM_STRENGTH_FEATURE_ASSUMPTION,
        TEAM_STRENGTH_FEATURE_VERSION,
        enrich_evaluation_matches_with_team_strength,
    )

    data_root = args.data_dir or _data_root_from_env()
    resolved_data = resolve_corpus_data_root(data_root)
    matches = evaluation_matches_from_corpus(
        data_root=data_root,
        sentiment=args.sentiment,
        censor_post_completion=True,
        jobs=args.jobs,
    )
    corpus_matches = [load_match(match.match_id, root=resolved_data) for match in matches]
    dataset = load_cricsheet_player_dataset(
        args.cricsheet_zip,
        expected_sha256=args.expected_sha256 or None,
    )
    linkage = validate_frozen_cricsheet_joins(corpus_matches, dataset)
    team_enrichment = enrich_evaluation_matches_with_team_strength(matches, corpus_matches)
    player_enrichment = enrich_evaluation_matches_with_player_strength(
        team_enrichment.matches,
        corpus_matches,
        dataset,
        linkage,
    )
    linkage_paths = write_linkage_reports(
        linkage,
        dataset,
        args.output_dir,
        stem=args.linkage_stem,
        enrichment=player_enrichment,
    )
    limitations = [
        (
            "Cricsheet info.players is an official players list containing starting XIs plus replacements; "
            "the artifact does not identify a pure playing XI or distinguish impact/replacement status."
        ),
        (
            "No XI announcement or replacement-publication instant is present. The first-ball configuration "
            "is therefore a separated scenario, not proof of certainly causal roster visibility."
        ),
        (
            "The causal lagged-player configuration does not use the target players list at all; it is safe "
            "from announcement timing but can be stale because transfers, injuries, selection changes, and "
            "same-day team-sheet updates are unobserved."
        ),
        (
            "Cricsheet dates are date-only. Prior seasons use strict prior-date eligibility; joined 2024 "
            "matches additionally require the frozen terminal-ball updated_at proxy to precede the first "
            "evaluation interval."
        ),
        (
            "Player metrics are transparent proxies over non-super-over deliveries with fixed shrinkage, not "
            "official career ratings; role selection and small-sample noise remain despite coverage features."
        ),
        (
            "The immutable artifact contains 2025 and 2026 matches, but those post-target seasons are excluded "
            "from every 2024 feature construction."
        ),
        (
            "The evidence base remains one 71-match IPL season with shared teams, venues, tournament stage, "
            "and season drift; match-cluster independence is approximate and uncertainty is wide."
        ),
    ]
    result = run_walk_forward_experiment(
        player_enrichment.matches,
        experiment_name=(
            "frozen IPL 2024 walk-forward Cricsheet player-strength sensitivity "
            f"({args.sentiment}, terminal-censored=True)"
        ),
        model_keys=list(PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS),
        min_train_matches=args.min_train_matches,
        validation_matches=args.validation_matches,
        test_matches=args.test_matches,
        bootstrap_replicates=args.bootstrap_replicates,
        limitations=limitations,
    )
    reconciliation = reconcile_frozen_reference_results(result)
    warnings = list(result.warnings)
    if not reconciliation["all_available_references_matched"]:
        warnings.append(
            "shared baselines did not exactly reconcile to frozen reference artifacts; inspect "
            "configuration.baseline_reconciliation before interpreting sensitivity results"
        )
    result = result.model_copy(
        update={
            "configuration": result.configuration
            | {
                "sentiment": args.sentiment,
                "terminal_censoring": True,
                "terminal_censoring_rule": "drop intervals ending at or after terminal canonical ball updated_at",
                "corpus": "frozen IPL 2024 development/sabotage corpus",
                "reproducibility": _git_reproducibility_metadata(
                    output_dir=args.output_dir,
                    data_dir=resolved_data,
                ),
                "cricket_feature_version": CAUSAL_CRICKET_FEATURE_VERSION,
                "team_strength_feature_version": TEAM_STRENGTH_FEATURE_VERSION,
                "team_strength_missingness": team_enrichment.missingness,
                "player_strength_feature_version": PLAYER_STRENGTH_FEATURE_VERSION,
                "player_lagged_feature_definition": PLAYER_LAGGED_FEATURE_DEFINITION,
                "player_firstball_feature_definition": PLAYER_FIRSTBALL_FEATURE_DEFINITION,
                "player_strength_missingness": player_enrichment.missingness,
                "cricsheet_artifact": {
                    "path": str(args.cricsheet_zip),
                    "sha256": dataset.artifact.sha256,
                    "bytes": dataset.artifact.bytes,
                    "source_url": dataset.artifact.source_url,
                    "match_count": dataset.match_count,
                    "seasons": list(dataset.seasons),
                },
                "cricsheet_join_summary": linkage.summary,
                "player_linkage_artifacts": linkage_paths,
                "baseline_reconciliation": reconciliation,
            },
            "assumptions": [
                *result.assumptions,
                CAUSAL_CRICKET_FEATURE_ASSUMPTION,
                TEAM_STRENGTH_FEATURE_ASSUMPTION,
                PLAYER_STRENGTH_ASSUMPTION,
            ],
            "warnings": warnings,
        }
    )
    paths = write_experiment_reports(result, args.output_dir, stem=args.stem)
    print(f"Wrote {linkage_paths['markdown']}")
    print(f"Wrote {linkage_paths['json']}")
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={result.n_matches} folds={len(result.folds)} comparisons={len(result.comparisons)} "
        f"validated_joins={linkage.summary['validated_joins']} warnings={len(result.warnings)}"
    )
    return 0


def _cmd_leadlag(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.research.leadlag_eval import (
        LeadLagConfig,
        build_corpus_panels,
        evaluate_corpus_panels,
        write_leadlag_reports,
    )

    config = LeadLagConfig(
        min_team_volume=args.min_team_volume,
        min_pairs_per_match=args.min_pairs_per_match,
        bootstrap_replicates=args.bootstrap_replicates,
    )
    data_root = args.data_dir or _data_root_from_env()
    panels = build_corpus_panels(data_root=data_root, config=config, jobs=args.jobs)
    evaluation = evaluate_corpus_panels(panels, config=config)
    resolved_data = resolve_corpus_data_root(data_root)
    evaluation = replace(
        evaluation,
        reproducibility=_git_reproducibility_metadata(
            output_dir=args.output_dir,
            data_dir=resolved_data,
        ),
    )
    paths = write_leadlag_reports(evaluation, args.output_dir, stem=args.stem)
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"usable_matches={evaluation.support['usable_matches']} "
        f"test_matches={evaluation.support['walkforward_test_matches']} "
        f"folds={len(evaluation.walk_forward)} warnings={len(evaluation.warnings)}"
    )
    return 0


def _cmd_construct_validity(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.research.construct_validity import (
        ConstructValidityConfig,
        build_construct_validity_report,
        write_construct_validity_reports,
    )

    config = ConstructValidityConfig(
        min_interval_comments=args.min_interval_comments,
        min_window_comments=args.min_window_comments,
        event_window_seconds=args.event_window_seconds,
        bootstrap_replicates=args.bootstrap_replicates,
    )
    data_dir = args.data_dir or _data_root_from_env()
    report = build_construct_validity_report(
        data_dir=data_dir,
        config=config,
        jobs=args.jobs,
    )
    resolved_data = resolve_corpus_data_root(data_dir)
    report["reproducibility"] = _git_reproducibility_metadata(
        output_dir=args.output_dir,
        data_dir=resolved_data,
    )
    paths = write_construct_validity_reports(report, args.output_dir, stem=args.stem)
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={report['corpus_summary']['matches_available']} "
        f"stored_comments={report['corpus_summary']['stored_comments']} "
        f"analysis_intervals={report['corpus_summary']['analysis_intervals_min_comments']} "
        "offline_only=True"
    )
    return 0


def _cmd_team_attributed_construct(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.research.pregame_strength_experiment import refresh_artifact_index
    from ipl_sentiment_trading.research.team_attributed_construct import (
        TeamAttributedConstructConfig,
        build_team_attributed_construct_report,
        write_team_attributed_construct_reports,
    )

    config = TeamAttributedConstructConfig(
        min_window_comments=args.min_window_comments,
        min_team_window_comments=args.min_team_window_comments,
        event_window_seconds=args.event_window_seconds,
        bootstrap_replicates=args.bootstrap_replicates,
    )
    data_dir = args.data_dir or _data_root_from_env()
    report = build_team_attributed_construct_report(
        data_dir=data_dir,
        config=config,
        jobs=args.jobs,
    )
    resolved_data = resolve_corpus_data_root(data_dir)
    report["reproducibility"] = _git_reproducibility_metadata(
        output_dir=args.output_dir,
        data_dir=resolved_data,
    )
    paths = write_team_attributed_construct_reports(report, args.output_dir, stem=args.stem)
    refresh_artifact_index([paths["json"]], repo_root=Path(__file__).resolve().parents[2])
    validation = report["predeclared_event_validation"]
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={report['corpus_summary']['matches_available']} "
        f"stored_comments={report['corpus_summary']['stored_comments']} "
        f"passing_event_arms={len(validation['passing_hypotheses'])} "
        f"verdict={report['verdict']['team_attributed_construct']} offline_only=True"
    )
    return 0


def _cmd_phase_sensitivity(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.cricket.context import (
        CAUSAL_CRICKET_FEATURE_ASSUMPTION,
        CAUSAL_CRICKET_FEATURE_VERSION,
    )
    from ipl_sentiment_trading.eval.baselines import DEFAULT_MODEL_KEYS
    from ipl_sentiment_trading.eval.corpus import evaluation_matches_from_corpus
    from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment_with_predictions
    from ipl_sentiment_trading.eval.phase_sensitivity import (
        PHASE_LABEL_RULE,
        build_phase_sensitivity_result,
        phase_labels_for_matches,
        write_phase_sensitivity_reports,
    )
    from ipl_sentiment_trading.eval.prediction_artifact import (
        build_walkforward_prediction_artifact,
        reconciliation_errors,
        write_walkforward_prediction_artifact,
    )
    from ipl_sentiment_trading.eval.research_report import load_experiment_json

    data_root = args.data_dir or _data_root_from_env()
    matches = evaluation_matches_from_corpus(
        data_root=data_root,
        sentiment=args.sentiment,
        censor_post_completion=True,
        jobs=args.jobs,
    )
    experiment, pooled_predictions = run_walk_forward_experiment_with_predictions(
        matches,
        experiment_name=(
            "frozen IPL 2024 walk-forward predictive baseline comparison "
            f"({args.sentiment}, terminal-censored=True)"
        ),
        model_keys=list(DEFAULT_MODEL_KEYS),
        min_train_matches=args.min_train_matches,
        validation_matches=args.validation_matches,
        test_matches=args.test_matches,
        bootstrap_replicates=args.bootstrap_replicates,
        include_comparisons=False,
    )
    resolved_data = resolve_corpus_data_root(data_root)
    walkforward_config = dict(experiment.configuration)
    walkforward_config.update(
        {
            "sentiment": args.sentiment,
            "terminal_censoring": True,
            "terminal_censoring_rule": "drop intervals ending at or after terminal canonical ball updated_at",
            "corpus": "frozen IPL 2024 development/sabotage corpus",
            "reproducibility": _git_reproducibility_metadata(
                output_dir=args.output_dir,
                data_dir=resolved_data,
            ),
            "cricket_feature_version": CAUSAL_CRICKET_FEATURE_VERSION,
            "cricket_allocation_rule": (
                "120-ball regulation allocation used only as a causal upper bound; "
                "official reduced-over allocations are absent"
            ),
        }
    )
    experiment = experiment.model_copy(
        update={
            "configuration": walkforward_config,
            "assumptions": [*experiment.assumptions, CAUSAL_CRICKET_FEATURE_ASSUMPTION],
        }
    )
    result = build_phase_sensitivity_result(
        experiment,
        pooled_predictions,
        matches,
        min_matches_for_inference=args.min_phase_matches,
        sentiment_label=args.sentiment.upper(),
    )
    prediction_path = None
    if args.predictions_output is not None:
        source_hash = None
        source_name = None
        if args.reference_artifact is not None and artifact_exists(args.reference_artifact):
            source_name = str(args.reference_artifact)
            source_hash = hashlib.sha256(read_artifact_bytes(args.reference_artifact)).hexdigest()
        prediction_artifact = build_walkforward_prediction_artifact(
            experiment,
            pooled_predictions,
            phase_labels_for_matches(matches),
            phase_label_rule=PHASE_LABEL_RULE,
            source_experiment_artifact=source_name,
            source_experiment_sha256=source_hash,
        )
        if args.reference_artifact is not None:
            reference = load_experiment_json(args.reference_artifact)
            errors = reconciliation_errors(prediction_artifact, reference)
            if errors:
                for error in errors:
                    print(f"prediction artifact reconciliation failed: {error}", file=sys.stderr)
                return 1
        prediction_path = write_walkforward_prediction_artifact(
            prediction_artifact,
            args.predictions_output,
        )
    paths = write_phase_sensitivity_reports(result, args.output_dir, stem=args.stem)
    compared = sum(1 for row in result.comparisons if row.status == "compared")
    inconclusive = len(result.comparisons) - compared
    if prediction_path is not None:
        print(f"Wrote {prediction_path}")
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={result.n_matches} folds={result.n_walkforward_folds} "
        f"phase_comparisons={compared} inconclusive={inconclusive}"
    )
    return 0


def _cmd_phase_sensitivity_from_artifact(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.eval.phase_sensitivity import (
        build_phase_sensitivity_from_prediction_artifact,
        write_phase_sensitivity_reports,
    )
    from ipl_sentiment_trading.eval.prediction_artifact import (
        load_walkforward_prediction_artifact,
        reconciliation_errors,
    )
    from ipl_sentiment_trading.eval.research_report import load_experiment_json

    try:
        artifact = load_walkforward_prediction_artifact(args.input)
        reference = load_experiment_json(args.reference_artifact)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    errors = reconciliation_errors(artifact, reference)
    if errors:
        for error in errors:
            print(f"prediction artifact reconciliation failed: {error}", file=sys.stderr)
        return 1
    if artifact.source_experiment_sha256 is not None:
        reference_hash = hashlib.sha256(read_artifact_bytes(args.reference_artifact)).hexdigest()
        if reference_hash != artifact.source_experiment_sha256:
            print(
                "prediction artifact reconciliation failed: source experiment sha256 differs",
                file=sys.stderr,
            )
            return 1
    sentiment_label = str(artifact.experiment.configuration.get("sentiment", "vader")).upper()
    result = build_phase_sensitivity_from_prediction_artifact(
        artifact,
        min_matches_for_inference=args.min_phase_matches,
        sentiment_label=sentiment_label,
    )
    regeneration_command = shlex.join(
        [
            "ipl-analyze",
            "phase-sensitivity-from-artifact",
            "--input",
            str(args.input),
            "--reference-artifact",
            str(args.reference_artifact),
            "--output-dir",
            str(args.output_dir),
            "--stem",
            args.stem,
        ]
    )
    result = result.model_copy(
        update={
            "configuration": {
                **result.configuration,
                "regeneration_method": "frozen interval-level walk-forward predictions; no model refitting",
                "regeneration_command": regeneration_command,
                "input_prediction_artifact": str(args.input),
                "reference_experiment_artifact": str(args.reference_artifact),
                "source_experiment_sha256": artifact.source_experiment_sha256,
            }
        }
    )
    paths = write_phase_sensitivity_reports(result, args.output_dir, stem=args.stem)
    compared = sum(1 for row in result.comparisons if row.status == "compared")
    inconclusive = len(result.comparisons) - compared
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        f"matches={result.n_matches} folds={result.n_walkforward_folds} "
        f"phase_comparisons={compared} inconclusive={inconclusive} regenerated_from_artifact=True"
    )
    return 0


def _cmd_execution_experiment(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.execution.corpus_experiment import (
        build_execution_artifact,
        run_corpus_execution_pairs,
        write_execution_experiment_reports,
    )

    data_root = args.data_dir or _data_root_from_env()
    try:
        run = run_corpus_execution_pairs(
            data_root=data_root,
            sentiment=args.sentiment,
            starting_bankroll=args.bankroll,
            jobs=args.jobs,
        )
        resolved_data = resolve_corpus_data_root(data_root)
    except (FileNotFoundError, MatchLoadError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    artifact = build_execution_artifact(
        run,
        sentiment=args.sentiment,
        starting_bankroll=args.bankroll,
        jobs=args.jobs,
        bootstrap_replicates=args.bootstrap_replicates,
        seed=args.seed,
        reproducibility=_git_reproducibility_metadata(
            output_dir=args.output_dir,
            data_dir=resolved_data,
        ),
    )
    paths = write_execution_experiment_reports(artifact, args.output_dir, stem=args.stem)
    instant = artifact["profiles"]["instant"]
    conservative = artifact["profiles"]["conservative"]
    comparison = artifact["paired_comparison"]
    print(f"Wrote {paths['markdown']}")
    print(f"Wrote {paths['json']}")
    print(
        "instant_reference: "
        f"fills={instant['fills']} mean_pnl={instant['mean_realized_pnl_per_match']:.2f}; "
        "conservative: "
        f"fills={conservative['fills']} mean_pnl={conservative['mean_realized_pnl_per_match']:.2f}; "
        f"paired_delta_mean={comparison['mean_realized_pnl_difference_per_match']:.3f}; "
        f"errors={len(artifact['errors'])}"
    )
    return 0 if not artifact["errors"] else 1


def _cmd_eval(args: argparse.Namespace) -> int:
    from ipl_sentiment_trading.eval.ab import compare_engines
    from ipl_sentiment_trading.eval.report import brier_report, cost_report

    data_root = args.data_dir or _data_root_from_env()
    key_present = _jev_key_present()
    if args.sentiment == "jev" and not key_present:
        print("sentiment='jev' requires TYPESAFE_API_KEY or JEV_API_KEY", file=sys.stderr)
        return 2
    if args.trade_gate and not key_present:
        print("trade-gate requires TYPESAFE_API_KEY or JEV_API_KEY", file=sys.stderr)
        return 2
    decide = None
    if key_present and args.sentiment in {"auto", "jev"}:
        from ipl_sentiment_trading.jev.client import open_traced_client

        client = open_traced_client(
            trace_path=args.trace or Path("decisions.jsonl")
        )
        decide = client.decide
    try:
        result = analyze_match(
            args.match,
            data_root=data_root,
            params=TradingParams(starting_bankroll=args.bankroll),
            sentiment=args.sentiment,
            narrate=False,
            sample_k=args.sample_k,
            decide=decide,
            use_upvotes=args.use_upvotes,
            trade_gate=args.trade_gate,
            execution=_execution_from_args(args),
            jev_context=args.jev_context,
        )
    except (MissingMatchError, MatchLoadError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    payload = {
        "match_id": result.match_id,
        "sentiment_source": result.sentiment_source,
        "book": {
            "ending_equity": result.ending_equity,
            "realized_pnl": result.realized_pnl,
            "n_fills": result.n_fills,
            "hit_rate": result.hit_rate,
            "max_drawdown": result.max_drawdown,
        },
        "execution": summarize_execution(result),
        "brier": brier_report(result),
        "jev_usage": result.jev_usage,
    }
    if decide is not None:
        from ipl_sentiment_trading.corpus.loader import CorpusPaths, load_match

        m = load_match(args.match, root=CorpusPaths(data_root) if data_root else None)
        payload["ab"] = compare_engines(
            m, decide, sample_k=args.sample_k, use_upvotes=args.use_upvotes
        )
    if args.trace and Path(args.trace).exists():
        payload["cost"] = cost_report(args.trace)
    text = json.dumps(payload, indent=2, default=str)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0


def ui_main() -> None:
    load_dotenv()
    from ipl_sentiment_trading.ui.server import serve

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    serve(port=port)


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    if (
        argv
        and argv[0] not in {
            "list", "analyze", "eval", "audit-data", "ingest-cricsheet", "fetch-cricsheet",
            "walkforward", "player-xi-sensitivity", "leadlag", "construct-validity",
            "team-attributed-construct", "phase-sensitivity", "phase-sensitivity-from-artifact", "execution-experiment",
            "verify-artifact-index",
            "-h", "--help",
        }
        and not argv[0].startswith("-")
    ):
        if len(argv) >= 2 and not argv[1].startswith("-") and (
            argv[1].endswith(".md") or argv[1].endswith(".json")
        ):
            argv = [
                "analyze", argv[0], "-o", argv[1], "--format",
                "md" if argv[1].endswith(".md") else "json", *argv[2:],
            ]
        else:
            argv = ["analyze", *argv]
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(2)
    sys.exit(args.func(args))
