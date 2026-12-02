# Exploratory frozen-corpus VADER replay — 2026-12-02

Status: **exploratory sabotage test, not confirmatory evidence**. Superseded as a current-code baseline by the later causal-ball-ordering fix; preserved here as the first post-quarantine run.

## Purpose

Measure whether the current fixed VADER sentiment heuristic improves on the market in the frozen IPL 2024 corpus after the point-in-time quarantine controls added in PR #10.

This experiment cannot validate or refute the underlying sentiment hypothesis because the corpus has known timing, provenance, coverage, and execution defects. Its purpose is to establish a reproducible baseline and expose failure modes.

## Method

- Sentiment: offline VADER + cricket lexicon.
- Trade gate: off.
- Retrospective upvotes: off for the primary run.
- Inputs: frozen corpus files, with out-of-window comments quarantined at replay time.
- Score: binary Brier score for team A winning, using the frozen match winner retrospectively.
- Comparison: paired rows where both `p_view_a` and `p_market_a` exist.
- Inference: intervals inside matches are correlated; the only defensible resampling unit here is the match. A simple 10,000-draw match bootstrap with seed 42 is used only as a descriptive uncertainty check, not confirmation.

## Coverage

- 71 frozen match files available.
- 66 matches produced paired sentiment/market rows.
- 5 matches did not produce paired rows and therefore were not silently included:
  - match 31: all 51 odds snapshots are for Delhi Capitals vs Gujarat Titans, not Kolkata Knight Riders vs Rajasthan Royals;
  - matches 32 and 68: zero eligible comments after timestamp quarantine;
  - matches 69 and 71: no comments in the frozen corpus.
- 2,686 paired interval rows across the 66 scored matches. These rows are not independent observations.

## Predictive result

| Measure | Result |
|---|---:|
| Pooled interval market Brier | 0.166157 |
| Pooled interval VADER-view Brier | 0.166285 |
| Pooled interval improvement | **−0.000128** (worse) |
| Mean per-match improvement | **−0.000250** (worse) |
| Median per-match improvement | +0.000469 |
| Matches improved / worsened | 35 / 31 |
| Bootstrap 95% interval for mean per-match improvement | [−0.001922, +0.001489] |

Interpretation: the point estimate is slightly negative and the match-level uncertainty interval includes zero. This is consistent with no demonstrated predictive advantage in this compromised corpus. It is **not** strong evidence that sentiment cannot work; the data and method are not adequate for that conclusion.

## Paper-trading diagnostic

- 110 fills across 66 scored matches.
- Sum of per-match realized PnL, each starting with 1,000 units: **−83.63**.
- 26 profitable matches, 39 losing matches.

This is not an executable-trading result. Fills are instant, use displayed prices, have zero fees/slippage, ignore liquidity and latency, and the trade gate is off.

## Upvote comparison

The legacy `--use-upvotes` run produced identical predictive and trading outputs in this experiment. This is expected for the current code path: the signal uses the unweighted team mean; VADER's upvote-weighted mean is exposed as a diagnostic field but does not enter `compute_view`. Therefore this run is **not** a test of whether point-in-time upvote weighting adds value. It only confirms that enabling the legacy flag does not accidentally change the primary VADER forecast.

## Machine-readable output

The aggregate output is stored beside this file as `2026-12-02-vader-frozen-corpus.json`.

## Limitations

1. In-sample frozen 2024 data; no chronological train/validation/test split.
2. Fixed heuristic parameters, not a validated model.
3. Known timestamp corruption and incomplete provenance.
4. Exact quote availability at decision boundaries is unverified.
5. Intervals are repeated correlated observations within matches.
6. Five matches are absent from paired scoring for structural data-quality reasons.
7. No player availability/playing-XI features.
8. Text attribution is heuristic and may confuse teams, players, sarcasm, and match-level commentary.
9. Market comparison uses the same possibly stale or incorrectly carried-forward quotes as the sentiment view.
10. Economic diagnostics use unrealistic execution.
11. This run used the pre-fix ball ordering path. A later integrity change preserves source delivery order and applies a conservative causal-prefix cutoff, so this output must not be treated as the current pipeline baseline.

## Decision

Do not use this result as evidence for or against the sentiment hypothesis. Use it as a regression baseline for pipeline changes and as a concrete demonstration of why provenance-first data reconstruction must precede confirmatory modeling.
