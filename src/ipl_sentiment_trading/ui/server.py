"""FastAPI backend + static host for the React UI (`ipl-ui`).

Endpoints:
  GET /api/matches                       → [{match_id, label}]
  GET /api/analyze?match=&sentiment=&narrative=&bankroll=&trace=
                                           → AnalysisResult JSON (+ _trace rows)
  GET /*                                 → built web/dist assets (or 501 hint)
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ipl_sentiment_trading.config import TradingParams
from ipl_sentiment_trading.corpus.audit import audit_match
from ipl_sentiment_trading.corpus.loader import available_match_ids, data_root, load_match
from ipl_sentiment_trading.execution import ExecutionAssumptions, analysis_payload
from ipl_sentiment_trading.pipeline.analyze import analyze_match
from ipl_sentiment_trading.research.summary import research_summary

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "web" / "dist"

app = FastAPI(title="ipl-sentiment-trading UI")


def _team_name(v: Any) -> str:
    return v.get("name", "?") if isinstance(v, dict) else str(v)


def _archive_odds_path(base: Path, match: int) -> Path:
    archive_root = base.parent / "archive" / "data_collection" / "the_odds_api"
    candidates = sorted(archive_root.glob(f"*/{match}.json"))
    if candidates:
        return candidates[0]
    return archive_root / "2024" / f"{match}.json"


def _data_quality(match: int) -> dict[str, Any]:
    base = data_root()
    corpus_match = load_match(match, root=base)
    return audit_match(
        corpus_match,
        archive_odds_path=_archive_odds_path(base, match),
    )


@app.get("/api/matches")
def matches() -> list[dict[str, Any]]:
    rows = []
    base = data_root()
    for mid in available_match_ids(base):
        try:
            info = json.loads((base / "chunks" / f"{mid}.json").read_text()).get(
                "match_info", {}
            )
            label = f"{mid} · {_team_name(info.get('team1', '?'))} vs {_team_name(info.get('team2', '?'))}"
        except (OSError, ValueError, KeyError):
            label = str(mid)
        rows.append({"match_id": mid, "label": label})
    return rows


@app.get("/api/data-quality")
def data_quality(match: int) -> dict[str, Any]:
    return _data_quality(match)


@app.get("/api/research-summary")
def research() -> dict[str, Any]:
    return research_summary()


@app.get("/api/analyze")
def analyze(
    match: int,
    sentiment: str = Query("auto", pattern="^(auto|jev|vader|none)$"),
    narrative: bool = False,
    bankroll: float = 1000.0,
    trace: bool = False,
    execution: str = Query("conservative", pattern="^(conservative|instant)$"),
) -> JSONResponse:
    key_present = os.getenv("TYPESAFE_API_KEY") or os.getenv("JEV_API_KEY")
    if sentiment == "jev" and not key_present:
        return JSONResponse(
            {"error": "sentiment='jev' requires TYPESAFE_API_KEY or JEV_API_KEY"},
            status_code=400,
        )
    decide = None
    trace_path: Path | None = None
    if sentiment in {"auto", "jev"} and key_present:
        from ipl_sentiment_trading.jev.client import open_traced_client

        fd, raw = tempfile.mkstemp(prefix=f"jev_trace_{match}_", suffix=".jsonl")
        os.close(fd)
        trace_path = Path(raw)
        decide = open_traced_client(trace_path=trace_path).decide
    result = analyze_match(
        match,
        params=TradingParams(starting_bankroll=bankroll),
        sentiment=sentiment,
        narrate=narrative,
        decide=decide,
        execution=(
            ExecutionAssumptions.instant()
            if execution == "instant"
            else ExecutionAssumptions.conservative()
        ),
    )
    out = analysis_payload(result)
    out["_data_quality"] = _data_quality(match)
    if trace and trace_path and trace_path.exists():
        out["_trace"] = [
            json.loads(line)
            for line in trace_path.read_text().splitlines()
            if line.strip()
        ]
    if trace_path:
        trace_path.unlink(missing_ok=True)
    return JSONResponse(out)


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")


def serve(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn

    if not DIST.exists():
        print(
            f"web/dist not built — run `cd web && npm install && npm run build` "
            f"first; API still available at http://{host}:{port}/api/matches"
        )
    uvicorn.run(app, host=host, port=port)
