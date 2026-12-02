# frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=True)

Generated: 2026-12-02T15:36:23.490139+00:00  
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
| Intervals | 3321 |
| Matches missing binary outcome | 0 |
| Intervals missing market | 83 |
| Intervals missing text | 207 |
| Intervals missing cricket state | 221 |
| Point-in-time comments used | 508340 |
| Comments quarantined | 30285 |
| Matches with quarantined comments | 4 |

## Pooled out-of-sample predictive results

Scores are computed only on rows where each model did not abstain. `Match-mean` first averages within each match and then gives every match equal weight.

| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | Match-mean log loss | Mean abs calibration gap |
|---|---:|---:|---:|---:|---:|---:|
| Market only | 0.963 | 2048 | 79 | 0.1705 | 0.5092 | 0.0651 (n=2048) |
| Calibrated market only | 0.963 | 2048 | 79 | 0.2101 | 0.6107 | 0.1241 (n=2048) |
| Cricket state only | 0.921 | 1960 | 167 | 0.2467 | 0.6865 | 0.0243 (n=1960) |
| Text only | 0.903 | 1920 | 207 | 0.2546 | 0.7026 | 0.0559 (n=1920) |
| Cricket + market | 0.885 | 1883 | 244 | 0.2028 | 0.5962 | 0.1556 (n=1883) |
| Cricket + market + text | 0.818 | 1739 | 388 | 0.2044 | 0.5991 | 0.1463 (n=1739) |

## Paired statistical comparisons

Differences use common non-abstained intervals, aggregate to one mean difference per match, and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. Holm-adjusted p-values are shown whenever more than one comparison is present.

| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---|---:|---:|---|
| calibrated-market-only vs market-only | brier | 44 | 2048 | 0.0396 | [0.0154, 0.0616] | 0.0040 | 0.0320 | Candidate worse than reference |
| calibrated-market-only vs market-only | log_loss | 44 | 2048 | 0.1015 | [0.0392, 0.1554] | 0.0030 | 0.0300 | Candidate worse than reference |
| cricket-state-only vs market-only | brier | 43 | 1883 | 0.0798 | [0.0419, 0.1151] | 0.0006 | 0.0084 | Candidate worse than reference |
| cricket-state-only vs market-only | log_loss | 43 | 1883 | 0.1861 | [0.0943, 0.2696] | 0.0006 | 0.0084 | Candidate worse than reference |
| text-only vs market-only | brier | 40 | 1841 | 0.0811 | [0.0399, 0.1185] | 0.0014 | 0.0168 | Candidate worse than reference |
| text-only vs market-only | log_loss | 40 | 1841 | 0.1860 | [0.0890, 0.2715] | 0.0016 | 0.0176 | Candidate worse than reference |
| cricket+market vs market-only | brier | 43 | 1883 | 0.0381 | [0.0139, 0.0602] | 0.0042 | 0.0320 | Candidate worse than reference |
| cricket+market vs market-only | log_loss | 43 | 1883 | 0.1001 | [0.0372, 0.1571] | 0.0030 | 0.0300 | Candidate worse than reference |
| cricket+market+text vs market-only | brier | 40 | 1739 | 0.0353 | [0.0095, 0.0601] | 0.0126 | 0.0630 | No statistically defensible difference |
| cricket+market+text vs market-only | log_loss | 40 | 1739 | 0.0921 | [0.0292, 0.1520] | 0.0092 | 0.0552 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | brier | 43 | 1883 | -0.0045 | [-0.0110, 0.0034] | 0.2314 | 0.9254 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | log_loss | 43 | 1883 | -0.0088 | [-0.0225, 0.0080] | 0.2715 | 0.9254 | No statistically defensible difference |
| cricket+market+text vs cricket+market | brier | 40 | 1739 | 0.0013 | [-0.0026, 0.0060] | 0.5539 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | log_loss | 40 | 1739 | 0.0023 | [-0.0058, 0.0119] | 0.6153 | 1.0000 | No statistically defensible difference |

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
| 0 | Market only | 0.748 | 0.1187 | 0.3865 | 0 |
| 0 | Calibrated market only | 0.748 | 0.1911 | 0.5706 | 1 |
| 0 | Cricket state only | 0.957 | 0.2653 | 0.7240 | 1 |
| 0 | Text only | 1.000 | 0.2798 | 0.7548 | 0 |
| 0 | Cricket + market | 0.714 | 0.1878 | 0.5638 | 1 |
| 0 | Cricket + market + text | 0.714 | 0.1994 | 0.5857 | 1 |
| 1 | Market only | 1.000 | 0.1459 | 0.4548 | 0 |
| 1 | Calibrated market only | 1.000 | 0.2038 | 0.5990 | 1 |
| 1 | Cricket state only | 0.744 | 0.2325 | 0.6579 | 1 |
| 1 | Text only | 0.776 | 0.2504 | 0.6940 | 0 |
| 1 | Cricket + market | 0.744 | 0.1805 | 0.5508 | 1 |
| 1 | Cricket + market + text | 0.744 | 0.1811 | 0.5519 | 1 |
| 2 | Market only | 0.979 | 0.2309 | 0.6511 | 0 |
| 2 | Calibrated market only | 0.979 | 0.2276 | 0.6467 | 1 |
| 2 | Cricket state only | 0.959 | 0.2389 | 0.6708 | 1 |
| 2 | Text only | 0.971 | 0.2406 | 0.6742 | 0 |
| 2 | Cricket + market | 0.938 | 0.2191 | 0.6291 | 1 |
| 2 | Cricket + market + text | 0.909 | 0.2171 | 0.6243 | 1 |
| 3 | Market only | 1.000 | 0.2588 | 0.7232 | 0 |
| 3 | Calibrated market only | 1.000 | 0.2369 | 0.6662 | 1 |
| 3 | Cricket state only | 0.957 | 0.2568 | 0.7067 | 1 |
| 3 | Text only | 0.996 | 0.2480 | 0.6892 | 1 |
| 3 | Cricket + market | 0.957 | 0.2489 | 0.6923 | 1 |
| 3 | Cricket + market + text | 0.957 | 0.2490 | 0.6916 | 1 |
| 4 | Market only | 0.970 | 0.2136 | 0.6039 | 0 |
| 4 | Calibrated market only | 0.970 | 0.2170 | 0.6238 | 1 |
| 4 | Cricket state only | 0.957 | 0.2547 | 0.7035 | 1 |
| 4 | Text only | 1.000 | 0.2382 | 0.6695 | 1 |
| 4 | Cricket + market | 0.927 | 0.2201 | 0.6309 | 1 |
| 4 | Cricket + market + text | 0.927 | 0.2122 | 0.6144 | 1 |
| 5 | Market only | 0.968 | 0.1454 | 0.4515 | 0 |
| 5 | Calibrated market only | 0.968 | 0.2064 | 0.6034 | 1 |
| 5 | Cricket state only | 0.955 | 0.2355 | 0.6639 | 1 |
| 5 | Text only | 1.000 | 0.2669 | 0.7271 | 1 |
| 5 | Cricket + market | 0.923 | 0.1905 | 0.5709 | 1 |
| 5 | Cricket + market + text | 0.923 | 0.2025 | 0.5956 | 1 |
| 6 | Market only | 1.000 | 0.1329 | 0.4215 | 0 |
| 6 | Calibrated market only | 1.000 | 0.2010 | 0.5921 | 1 |
| 6 | Cricket state only | 0.871 | 0.2376 | 0.6684 | 1 |
| 6 | Text only | 1.000 | 0.2570 | 0.7076 | 1 |
| 6 | Cricket + market | 0.871 | 0.1841 | 0.5580 | 1 |
| 6 | Cricket + market + text | 0.871 | 0.1829 | 0.5553 | 1 |
| 7 | Market only | 0.996 | 0.1428 | 0.4500 | 0 |
| 7 | Calibrated market only | 0.996 | 0.2118 | 0.6153 | 1 |
| 7 | Cricket state only | 0.960 | 0.2494 | 0.6920 | 1 |
| 7 | Text only | 0.779 | 0.2517 | 0.6965 | 1 |
| 7 | Cricket + market | 0.957 | 0.2014 | 0.5941 | 1 |
| 7 | Cricket + market + text | 0.743 | 0.2040 | 0.5992 | 1 |
| 8 | Market only | 1.000 | 0.1352 | 0.4160 | 0 |
| 8 | Calibrated market only | 1.000 | 0.1914 | 0.5714 | 1 |
| 8 | Cricket state only | 0.945 | 0.2464 | 0.6855 | 1 |
| 8 | Text only | 0.605 | 0.2590 | 0.7112 | 1 |
| 8 | Cricket + market | 0.945 | 0.1854 | 0.5602 | 1 |
| 8 | Cricket + market + text | 0.568 | 0.1735 | 0.5367 | 1 |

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
