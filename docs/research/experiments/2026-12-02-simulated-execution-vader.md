# Frozen IPL 2024 corpus-wide simulated-execution experiment

Generated: 2026-12-02T20:36:57.439040+00:00
Schema: `simulated-execution-corpus/v2`

## Scope and interpretation

This experiment compares simulated-trading economics under two execution assumption sets on identical point-in-time replays of the frozen IPL 2024 development corpus.
It is offline-only and uses no Jev or external API calls.
These economics are deliberately separate from forecast quality: no fill, profit, or loss in this artifact validates or refutes predictive edge.
The instant profile is a legacy no-added-cost sensitivity/reference baseline, not executable truth.

## Configuration and reproducibility

| Field | Value |
|---|---|
| Sentiment engine | `vader` |
| Trade gate | off |
| Starting bankroll per match | 1000.00 |
| Explicit fixed fees | 0.00 |
| Matches available | 71 |
| Known corpus gaps | 63, 66, 70 |
| Corpus fingerprint | `fac2eb81f509ba12d2254f0f827379d49dfb36ed54d5ef237286d633a6d4ad6c` |
| Git commit at generation | `bc5ca029b2d3156f78c10fbf6047018f62677cee` |
| Git dirty at generation | `False` (worktree excluding experiment output directory) |

Execution assumptions:

| Profile | Latency | Max effective quote age | Added price cost | Min post-cost edge | Capacity assumption |
|---|---:|---:|---:|---:|---|
| instant | 0s | unlimited | 0bp implied probability | 0.0% | none explicit |
| conservative | 20s | 120s | 100bp implied probability | 0.5% | 2.0% of starting bankroll per interval |

## Replay-input equivalence

Paired matches checked: 71; mismatched matches: 0.
Compared fields: cricket state, window state, market quote, sentiment snapshot, and signal. Economics fields are excluded by design.

## Headline simulated economics

Each match starts with the same bankroll independently. Totals are accounting sums across independent match replays, not a continuously compounded portfolio.

| Metric | Instant sensitivity/reference baseline | Conservative pending-order profile |
|---|---:|---:|
| Matches | 71 | 71 |
| Intervals | 3423 | 3423 |
| Order proposals | 550 | 550 |
| Filled positions | 120 | 0 |
| No-fill dispositions | 430 | 549 |
| Cancellations | 0 | 1 |
| Expirations | 0 | 0 |
| Requested stake | 1129.78 | 6.38 |
| Filled stake | 1127.53 | 0.00 |
| Conditional fill ratio by requested stake | 99.8% | 0.0% |
| Capacity-reduced unfilled stake | 0.00 | 0.00 |
| Total realized PnL | -54.65 | 0.00 |
| Total ending equity | 70945.35 | 71000.00 |
| Mean realized PnL / match | -0.77 | 0.00 |
| Mean ending equity | 999.23 | 1000.00 |
| Mean max drawdown | 0.6% | 0.0% |
| Worst max drawdown | 1.9% | 0.0% |
| Hit rate | 47.5% | — |

The conditional requested-stake ratio is retained only as a sizing-conditional diagnostic. Because upstream no-fills can be rejected before requested stake exists, it is not valid cross-profile participation evidence.

## Order-level outcomes on a common proposal denominator

All signal-generated order proposals, including no-fill outcomes rejected before stake sizing; intervals without a proposal (`not_proposed`) are excluded.

| Metric | Instant | Conservative |
|---|---:|---:|
| Fill participation | 120/550 (21.8%) | 0/550 (0.0%) |
| No-fill orders | 430/550 (78.2%) | 549/550 (99.8%) |
| Cancellations | 0/550 (0.0%) | 1/550 (0.2%) |
| Expirations | 0/550 (0.0%) | 0/550 (0.0%) |

## Final dispositions and friction diagnostics

`not_proposed` rows are intervals where the signal layer did not generate an order candidate; they are not order failures. Order proposals rejected before sizing remain inside the order-proposal denominator.

| Diagnostic | Instant | Conservative |
|---|---:|---:|
| status `cancelled` | 0 | 1 |
| status `filled` | 120 | 0 |
| status `no_fill` | 430 | 549 |
| status `not_proposed` | 2873 | 2873 |
| mean effective quote age (s) | 317.2 | 337.2 |
| max effective quote age (s) | 1500.0 | 1520.0 |
| mean observed market overround | 5.16% | 5.16% |
| max observed market overround | 6.50% | 6.50% |
| represented added price cost (bp) | 0 | 100 |

Non-fill/cancellation/expiry reasons:

| Reason | Instant | Conservative |
|---|---:|---:|
| `capacity-or-size-below-min-stake` | 7 | 0 |
| `existing-open-position` | 403 | 0 |
| `market-suspended-at-activation` | 0 | 1 |
| `negative-ev-after-execution-costs` | 20 | 0 |
| `stale-or-suspended-quote` | 0 | 549 |

## Paired match-cluster uncertainty

The paired estimand is the mean per-match realized-PnL difference, conservative minus instant. Whole matches are resampled; intervals within matches are not treated as independent.

| Estimand | Mean | 95% match-cluster bootstrap interval | Positive / negative / zero matches |
|---|---:|---:|---:|
| Conservative − instant realized PnL | 0.770 | [-1.348, 2.638] | 36 / 30 / 5 |

Per-match paired difference dispersion: median 0.505, IQR [-2.122, 7.138], range [-43.929, 14.512].
Bootstrap uncertainty resamples whole matches, but matches are only approximately independent because teams, venues, season state, and data provenance are shared. A positive conservative-minus-instant difference can reflect avoided exposure; it is not evidence of profitable executable edge.

## Per-match dispersion

| Profile | PnL mean | PnL median | PnL IQR | PnL range | Profitable / losing / flat matches |
|---|---:|---:|---:|---:|---:|
| instant | -0.77 | -0.50 | [-7.14, 2.12] | [-14.51, 43.93] | 30 / 36 / 5 |
| conservative | 0.00 | 0.00 | [0.00, 0.00] | [0.00, 0.00] | 0 / 0 / 71 |

## Negative and null results preserved

- The instant/no-added-cost sensitivity baseline had negative mean per-match realized PnL (-0.77 paper units), so even the least-friction reference does not show a positive economic result.
- The conservative profile produced zero filled orders corpus-wide; there is no simulated execution return stream to evaluate beyond flat equity.
- The match-cluster bootstrap interval for the conservative-minus-instant per-match PnL difference crosses zero; the paired economic difference is inconclusive.

## Warnings

- The instant profile is a sensitivity/reference baseline, not executable truth: it assumes immediate accounting and adds no explicit latency, cost, or capacity constraint.
- The requested-stake fill ratio is conditional on profile-specific upstream gates and is not comparable as cross-profile participation; use order-level rates over the explicit order-proposal denominator for participation, no-fill, cancellation, and expiry comparisons.

## Limitations

1. This artifact evaluates simulated trading economics only. It does not evaluate forecast quality and profitable or unprofitable execution must not be interpreted as predictive edge.
2. The instant profile is a reference sensitivity case, not a historically executable market order. Conservative assumptions are scenario assumptions, not calibrated microstructure measurements.
3. Odds timestamps are bookmaker last_update values, not verified receipt/publication times; exact quote availability at decision and activation boundaries remains unverified.
4. The frozen corpus has no order-book depth, bid/ask spread, explicit market-suspension state, or observed fill/queue model. The liquidity cap is a paper-capacity assumption and no intra-interval fill path is invented.
5. Quoted decimal odds already embed observed overround; the additional conservative price cost is an explicit scenario friction rather than separately observed spread.
6. No explicit commission or fee schedule is calibrated; configured fixed fees are zero, so the 100bp implied-probability price cost is the only added conservative execution-cost scenario.
7. Match-level bootstrap uncertainty treats matches as approximately independent. Shared teams, venues, tournament stage, season drift, and common data provenance weaken that approximation; only one season is available.
8. Matches 63, 66, and 70 are absent from the frozen corpus. Some matches have missing comments, retrospective/mutable Reddit metadata, misaligned comment timestamps, and unverified playing-XI/provenance limitations documented in the foundation audit.
9. Terminal settlement uses frozen match winners after replay. No real-money order routing or betting integration exists.

## Machine-readable artifact

The sibling JSON file contains the complete configuration, corpus fingerprint, git metadata, per-match rows, warnings, negative results, and limitations.
