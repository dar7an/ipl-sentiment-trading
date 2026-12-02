# Simulated execution and research-workbench report

Implemented on branch `devin/1796222421-simulated-execution-workbench` and integrated into `devin/1796187718-research-foundation`.

## What changed

- Added an explicit paper-execution assumptions model in `src/ipl_sentiment_trading/execution/` separating the forecast probability from the executable break-even price. The conservative default applies 20s decision latency, a 120s maximum effective quote age, a 100bp implied-probability execution cost, a 0.5% minimum post-cost edge, and a per-interval liquidity cap of 2% of starting bankroll.
- Execution outcomes are explicit: `filled`, `partially_filled`, `no_fill`, or `not_proposed`. Missing, stale, future, or rejected carried-forward quotes are treated as suspended/unexecutable; no replacement market prices are fabricated.
- Kelly sizing and existing exposure/no-pyramiding constraints still apply, but execution can further reduce stake or reject a proposal. The 2% capacity assumption can create partial fills.
- CLI and API expose `--execution conservative|instant` / `execution=conservative|instant`. `conservative` is now the default; `instant` remains an explicit legacy no-added-cost baseline.
- Added execution summaries to eval output and execution diagnostics to analyze JSON/Markdown. Predictive Brier metrics remain separate from paper-trading economics.
- Added a focused research-workbench panel showing corpus coverage, point-in-time integrity, comment quarantine, unverified quote provenance, missing playing XI, retrospective-upvote limitations, regime/signal-quality uncertainty when present, and current execution status.
- Added `/api/data-quality?match=` using the existing audit implementation.

## Evidence

- Offline synthetic fixtures show the intended separation: the same 68% forecast uses decimal 1.80 under instant assumptions but approximately 1.74 after the conservative 100bp implied-probability cost; in the capacity scenario a requested 50.00 stake is reduced to a 20.00 partial fill (`fill_ratio` 0.40).
- Conservative execution can reject positive raw-edge proposals when post-cost edge is negative or below the uncertainty buffer. Missing and stale quotes produce `no_fill` without inventing prices.
- Frozen-corpus match 74 with offline VADER:
  - conservative execution: ending equity 1000.00, settled PnL 0.00, maximum drawdown 0.0%, 0 fills after strict timestamp and cost gates;
  - instant no-added-cost baseline: ending equity 991.22, settled PnL -8.78, maximum drawdown 1.1%, 2 fills.
- The UI distinguishes predictive probabilities from simulated trading economics and displays the conservative assumptions in the footer. Screenshots attached separately.

## Data-quality observations surfaced

- Match 74 audit reports 29/29 boundary quotes unverified, missing playing XI, and retrospective comment upvotes. These are now visible in the UI rather than only in audit output.
- Match 68 audit reports 27,089 comments outside assigned interval windows, consistent with point-in-time replay quarantining. Corpus-wide integrity limitations remain documented by the foundation audit.

## Validation

- `.venv/bin/ruff check src/ tests/` — passed.
- `.venv/bin/pytest -q` — 58 passed.
- `npm run build --prefix web` — passed.
- Browser check of match 74 with offline VADER and conservative execution — loaded without console errors; predictive-signal, simulated-execution, data-quality, charts, and economics panels rendered.

## Limitations

- Conservative assumptions are explicit scenario assumptions, not empirically calibrated market microstructure estimates. The liquidity cap is not observed market depth.
- Quoted odds already embed observed overround; no separate bid/ask spread was invented because the frozen corpus has only one representative bookmaker quote per snapshot.
- Boundary quote provenance remains unverified by archived data, so quote timing is still uncertain even after execution assumptions.
- Reddit upvotes are retrospective and comments are top-level only; the default analysis therefore ignores upvote weighting unless explicitly requested.
- The instant baseline is a no-added-cost baseline, not a cost-free real market: observed overround remains embedded in quoted decimal odds.
- All execution remains simulated. There is no real-money execution or betting integration.
