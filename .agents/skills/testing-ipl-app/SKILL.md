---
name: testing-ipl-app
description: How to run and verify the ipl-sentiment-trading CLI and web UI end-to-end (Jev API calls, VADER offline mode, expected call counts, known quirks).
---

# Testing ipl-sentiment-trading

## Devin Secrets Needed
- `TYPESAFE_API_KEY` — enables Jev decide calls and the opt-in trade gate. Without it `auto` falls back to VADER.
- `GEMINI_API_KEY` — only needed for `--narrative` / the Narrate checkbox (Gemma); skippable for speed.

## Setup
- venv is `.venv` (editable install done). Binaries: `.venv/bin/ipl-analyze`, `.venv/bin/ipl-ui`.
- VADER needs `nltk.download('vader_lexicon')` once (blueprint initialize covers it).
- UI is React+StyleX (`web/`) behind FastAPI (`src/ipl_sentiment_trading/ui/server.py`). Build once with `cd web && npm ci && npm run build`; `ipl-ui` then serves uvicorn on **:8000** (static `web/dist` + `/api/matches`, `/api/analyze?match=&sentiment=&narrative=&bankroll=&trace=&execution=`, `/api/data-quality?match=`).

## CLI
- `ipl-analyze list` → 71 frozen matches; gaps are 63, 66, 70.
- `ipl-analyze audit-data --format json|md` → corpus audit. Current frozen baseline: 71 matches, 3423 intervals, 567567 comments, **30289** comments outside assigned windows corpus-wide; match 68 has **27089** outside. Do not confuse the match-68 total with the corpus total.
- Match 68 replay quarantine anchors: `chunk_56` has 0 eligible comments and 27087 excluded; `chunk_57` has 2 more excluded, so match-68 replay exclusion total is 27089.
- Keyless `analyze`/`eval` with `--sentiment auto` must resolve to VADER with empty `jev_usage` and no A/B section. Explicit `--sentiment jev` keyless exits 2 with `sentiment='jev' requires TYPESAFE_API_KEY or JEV_API_KEY`; keyless `--trade-gate` also exits 2.
- Retrospective upvotes are off by default. `--use-upvotes` is legacy replication: VADER `upvote_weighted_mean` changes while raw mean stays unweighted; Jev candidate ordering/prompt vote annotations/aggregation weights change.
- The Jev trade gate is **opt-in** with `--trade-gate` and off by default. Therefore 0 fills is not an invariant. Execution defaults to `--execution conservative`; `--execution instant` is the legacy no-added-cost baseline. Current match-74 VADER anchors after strict timestamp boundaries: conservative 0 fills, ending equity 1000.00, realized PnL 0.00; instant 2 fills, ending equity ≈991.22, realized PnL ≈-8.78. With `--trade-gate` and a key, expect a few real gate calls (3 on match 74); gate outcomes are nondeterministic.
- `ipl-analyze analyze 74 --sentiment vader` is fast (~3s). `ipl-analyze analyze 74 --sentiment jev --decisions-jsonl trace.jsonl` is ~38 interval calls plus gate calls only when `--trade-gate` is explicit.
- Jev outputs are nondeterministic — gate-veto counts and A/B sign-agreement vary; question/call counts and input-token totals are more structural.

## Web UI
- `ipl-ui` → http://localhost:8000. Controls: match select, engine select (auto/jev/vader/none), execution select (conservative/instant), Narrate + Trace checkboxes, Analyze button. Cursor moves via slider, clicking a chart (x-position → interval), or clicking a ledger row.
- Engine `auto` resolves to `jev` only when a key is set; keyless auto resolves to VADER. VADER works offline and should not create a traced Jev client even when a key exists.
- Jev verdict chips only appear under `jev`/`auto-with-key` (VADER/none show "No interval verdict"); trace details are per-request.

## Known-good anchors (match 74 = SRH vs KKR Final)
- Winner KKR by 8 wickets; 38 intervals.
- Default keyless/VADER trade-gate-off conservative run: ending equity 1000.00, fills 0, no hit rate, settled PnL 0.00. Explicit instant baseline: ending equity ≈991.22, fills 2, hit rate 50%, settled PnL ≈-8.78.
- Engine `none` regression anchor: flat equity 1000.00, zero crowd volume, 0 fills.
