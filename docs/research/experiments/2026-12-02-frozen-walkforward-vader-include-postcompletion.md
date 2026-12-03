# frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=False)

Generated: 2026-12-02T16:28:02.834204+00:00
Schema: `leak-safe-eval/v1`
Split method: `expanding_match_level_walk_forward`

## Scope

This report evaluates probability forecasts only. It contains no simulated-trading performance, so predictive accuracy cannot be conflated with execution, staking, or costs.
Positive paired score differences mean the candidate model is worse than its reference.
A confidence interval crossing zero or a non-significant adjusted p-value is reported as insufficient evidence of a difference, not as proof that two models are equivalent.

## Data quality and quarantine

| Quantity | Count |
|---|---:|
| Matches | 71 |
| Intervals | 3419 |
| Matches missing binary outcome | 0 |
| Intervals missing market | 157 |
| Intervals missing text | 213 |
| Intervals missing cricket state | 217 |
| Point-in-time comments used | 531389 |
| Comments quarantined | 30289 |
| Matches with quarantined comments | 5 |
| Terminal intervals censored | 0 |
| Matches with terminal censoring | 0 |
| Invalid intervals quarantined | 4 |
| Matches with invalid intervals | 4 |

## Pooled out-of-sample predictive results

Scores are computed only on rows where each model did not abstain. `Match-mean` first averages within each match and then gives every match equal weight.

| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | Match-mean log loss | Mean abs calibration gap |
|---|---:|---:|---:|---:|---:|---:|
| Market only | 0.945 | 2054 | 120 | 0.1700 | 0.5080 | 0.0651 (n=2054) |
| Calibrated market only | 0.945 | 2054 | 120 | 0.2106 | 0.6118 | 0.1262 (n=2054) |
| Cricket state only | 0.925 | 2011 | 163 | 0.2466 | 0.6863 | 0.0274 (n=2011) |
| Text only | 0.905 | 1968 | 206 | 0.2548 | 0.7030 | 0.0592 (n=1968) |
| Cricket + market | 0.889 | 1933 | 241 | 0.2045 | 0.5998 | 0.1549 (n=1933) |
| Cricket + market + text | 0.822 | 1786 | 388 | 0.2058 | 0.6020 | 0.1367 (n=1786) |

## Paired statistical comparisons

Differences use common non-abstained intervals, aggregate to one mean difference per match, and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. Holm-adjusted p-values are shown whenever more than one comparison is present.

| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---|---:|---:|---|
| calibrated-market-only vs market-only | brier | 44 | 2054 | 0.0406 | [0.0161, 0.0627] | 0.0034 | 0.0272 | Candidate worse than reference |
| calibrated-market-only vs market-only | log_loss | 44 | 2054 | 0.1038 | [0.0408, 0.1574] | 0.0028 | 0.0260 | Candidate worse than reference |
| cricket-state-only vs market-only | brier | 43 | 1933 | 0.0785 | [0.0417, 0.1129] | 0.0006 | 0.0084 | Candidate worse than reference |
| cricket-state-only vs market-only | log_loss | 43 | 1933 | 0.1831 | [0.0937, 0.2648] | 0.0006 | 0.0084 | Candidate worse than reference |
| text-only vs market-only | brier | 40 | 1848 | 0.0818 | [0.0410, 0.1194] | 0.0010 | 0.0120 | Candidate worse than reference |
| text-only vs market-only | log_loss | 40 | 1848 | 0.1878 | [0.0901, 0.2728] | 0.0012 | 0.0132 | Candidate worse than reference |
| cricket+market vs market-only | brier | 43 | 1933 | 0.0385 | [0.0144, 0.0610] | 0.0040 | 0.0280 | Candidate worse than reference |
| cricket+market vs market-only | log_loss | 43 | 1933 | 0.1008 | [0.0389, 0.1573] | 0.0026 | 0.0260 | Candidate worse than reference |
| cricket+market+text vs market-only | brier | 40 | 1786 | 0.0355 | [0.0104, 0.0600] | 0.0118 | 0.0590 | No statistically defensible difference |
| cricket+market+text vs market-only | log_loss | 40 | 1786 | 0.0924 | [0.0299, 0.1511] | 0.0084 | 0.0504 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | brier | 43 | 1933 | -0.0042 | [-0.0107, 0.0036] | 0.2587 | 1.0000 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | log_loss | 43 | 1933 | -0.0082 | [-0.0218, 0.0081] | 0.2995 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | brier | 40 | 1786 | 0.0011 | [-0.0029, 0.0057] | 0.6331 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | log_loss | 40 | 1786 | 0.0018 | [-0.0064, 0.0116] | 0.6959 | 1.0000 | No statistically defensible difference |

## Walk-forward folds

| Fold | Train matches | Validation matches | Test matches |
|---:|---:|---:|---:|
| 0 | 21 | 5 | 5 |
| 1 | 26 | 5 | 5 |
| 2 | 30 | 5 | 5 |
| 3 | 35 | 5 | 5 |
| 4 | 41 | 5 | 5 |
| 5 | 46 | 5 | 5 |
| 6 | 51 | 5 | 5 |
| 7 | 56 | 5 | 5 |
| 8 | 60 | 5 | 5 |

## Fold-level predictive stability

| Fold | Model | Test coverage | Test match-mean Brier | Test match-mean log loss | Fit warnings |
|---:|---|---:|---:|---:|---:|
| 0 | Market only | 0.732 | 0.1187 | 0.3865 | 0 |
| 0 | Calibrated market only | 0.732 | 0.1930 | 0.5748 | 1 |
| 0 | Cricket state only | 0.958 | 0.2657 | 0.7249 | 1 |
| 0 | Text only | 1.000 | 0.2813 | 0.7580 | 1 |
| 0 | Cricket + market | 0.715 | 0.1921 | 0.5729 | 1 |
| 0 | Cricket + market + text | 0.715 | 0.2039 | 0.5953 | 1 |
| 1 | Market only | 0.984 | 0.1459 | 0.4548 | 0 |
| 1 | Calibrated market only | 0.984 | 0.2050 | 0.6014 | 1 |
| 1 | Cricket state only | 0.751 | 0.2294 | 0.6517 | 1 |
| 1 | Text only | 0.783 | 0.2522 | 0.6975 | 1 |
| 1 | Cricket + market | 0.751 | 0.1817 | 0.5536 | 1 |
| 1 | Cricket + market + text | 0.751 | 0.1831 | 0.5561 | 1 |
| 2 | Market only | 0.959 | 0.2309 | 0.6511 | 0 |
| 2 | Calibrated market only | 0.959 | 0.2282 | 0.6479 | 1 |
| 2 | Cricket state only | 0.959 | 0.2382 | 0.6694 | 1 |
| 2 | Text only | 0.972 | 0.2421 | 0.6772 | 1 |
| 2 | Cricket + market | 0.939 | 0.2200 | 0.6311 | 1 |
| 2 | Cricket + market + text | 0.911 | 0.2177 | 0.6258 | 1 |
| 3 | Market only | 0.979 | 0.2564 | 0.7176 | 0 |
| 3 | Calibrated market only | 0.979 | 0.2361 | 0.6644 | 1 |
| 3 | Cricket state only | 0.959 | 0.2556 | 0.7044 | 1 |
| 3 | Text only | 0.996 | 0.2503 | 0.6938 | 1 |
| 3 | Cricket + market | 0.959 | 0.2477 | 0.6899 | 1 |
| 3 | Cricket + market + text | 0.959 | 0.2484 | 0.6905 | 1 |
| 4 | Market only | 0.950 | 0.2131 | 0.6026 | 0 |
| 4 | Calibrated market only | 0.950 | 0.2174 | 0.6249 | 1 |
| 4 | Cricket state only | 0.959 | 0.2550 | 0.7039 | 1 |
| 4 | Text only | 1.000 | 0.2385 | 0.6701 | 1 |
| 4 | Cricket + market | 0.929 | 0.2220 | 0.6348 | 1 |
| 4 | Cricket + market + text | 0.929 | 0.2136 | 0.6173 | 1 |
| 5 | Market only | 0.947 | 0.1454 | 0.4515 | 0 |
| 5 | Calibrated market only | 0.947 | 0.2069 | 0.6046 | 1 |
| 5 | Cricket state only | 0.956 | 0.2355 | 0.6639 | 1 |
| 5 | Text only | 1.000 | 0.2651 | 0.7235 | 1 |
| 5 | Cricket + market | 0.924 | 0.1923 | 0.5746 | 1 |
| 5 | Cricket + market + text | 0.924 | 0.2033 | 0.5973 | 1 |
| 6 | Market only | 0.980 | 0.1317 | 0.4184 | 0 |
| 6 | Calibrated market only | 0.980 | 0.2009 | 0.5921 | 1 |
| 6 | Cricket state only | 0.874 | 0.2377 | 0.6685 | 1 |
| 6 | Text only | 1.000 | 0.2553 | 0.7039 | 1 |
| 6 | Cricket + market | 0.874 | 0.1855 | 0.5610 | 1 |
| 6 | Cricket + market + text | 0.874 | 0.1834 | 0.5564 | 1 |
| 7 | Market only | 0.981 | 0.1424 | 0.4491 | 0 |
| 7 | Calibrated market only | 0.981 | 0.2118 | 0.6153 | 1 |
| 7 | Cricket state only | 0.965 | 0.2508 | 0.6948 | 1 |
| 7 | Text only | 0.783 | 0.2512 | 0.6956 | 1 |
| 7 | Cricket + market | 0.961 | 0.2034 | 0.5982 | 1 |
| 7 | Cricket + market + text | 0.748 | 0.2053 | 0.6020 | 1 |
| 8 | Market only | 0.987 | 0.1352 | 0.4160 | 0 |
| 8 | Calibrated market only | 0.987 | 0.1923 | 0.5734 | 1 |
| 8 | Cricket state only | 0.955 | 0.2479 | 0.6885 | 1 |
| 8 | Text only | 0.610 | 0.2566 | 0.7063 | 1 |
| 8 | Cricket + market | 0.955 | 0.1890 | 0.5678 | 1 |
| 8 | Cricket + market + text | 0.574 | 0.1765 | 0.5429 | 1 |

## Warnings

- Multiple comparisons warning: 14 paired comparisons were performed; interpret unadjusted p-values cautiously and use the Holm-adjusted values for familywise control.

## Assumptions

- Only whole matches are assigned to train, validation, or test partitions.
- Models are fitted using train rows only within each walk-forward fold.
- Validation rows are reported for model-development diagnostics; the test rows remain chronologically later.
- Rows missing a required modality are abstentions, not silently imputed predictions.
- Proper scores evaluate probability forecasts only; no trading performance is included.
- Match-level clusters are approximately independent across the held-out timeline.
- Bootstrap intervals resample held-out match statistics without refitting models.
- The sign-flip test assumes exchangeable signs of match-level differences under the null.
- Paired comparisons condition on jointly scored intervals; coverage selection can be informative.

## Null and negative-result policy

All registered configurations are shown regardless of whether their scores improve on the market. Models that cannot fit, abstain frequently, or degrade predictive accuracy remain visible in the schema and this report. These outcomes are valid experimental evidence and must not be edited away when the research ledger is updated.
