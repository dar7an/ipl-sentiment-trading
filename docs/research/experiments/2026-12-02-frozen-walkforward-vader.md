# frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=True)

Generated: 2026-12-02T16:27:32.249912+00:00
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
| Intervals | 3317 |
| Matches missing binary outcome | 0 |
| Intervals missing market | 143 |
| Intervals missing text | 203 |
| Intervals missing cricket state | 217 |
| Point-in-time comments used | 508340 |
| Comments quarantined | 30285 |
| Matches with quarantined comments | 4 |
| Terminal intervals censored | 102 |
| Matches with terminal censoring | 70 |
| Invalid intervals quarantined | 4 |
| Matches with invalid intervals | 4 |

## Pooled out-of-sample predictive results

Scores are computed only on rows where each model did not abstain. `Match-mean` first averages within each match and then gives every match equal weight.

| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | Match-mean log loss | Mean abs calibration gap |
|---|---:|---:|---:|---:|---:|---:|
| Market only | 0.946 | 2009 | 114 | 0.1728 | 0.5155 | 0.0663 (n=2009) |
| Calibrated market only | 0.946 | 2009 | 114 | 0.2114 | 0.6134 | 0.1180 (n=2009) |
| Cricket state only | 0.923 | 1960 | 163 | 0.2467 | 0.6867 | 0.0257 (n=1960) |
| Text only | 0.904 | 1920 | 203 | 0.2546 | 0.7026 | 0.0559 (n=1920) |
| Cricket + market | 0.889 | 1888 | 235 | 0.2054 | 0.6016 | 0.1518 (n=1888) |
| Cricket + market + text | 0.821 | 1744 | 379 | 0.2068 | 0.6041 | 0.1407 (n=1744) |

## Paired statistical comparisons

Differences use common non-abstained intervals, aggregate to one mean difference per match, and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. Holm-adjusted p-values are shown whenever more than one comparison is present.

| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---|---:|---:|---|
| calibrated-market-only vs market-only | brier | 44 | 2009 | 0.0386 | [0.0140, 0.0608] | 0.0058 | 0.0414 | Candidate worse than reference |
| calibrated-market-only vs market-only | log_loss | 44 | 2009 | 0.0979 | [0.0354, 0.1516] | 0.0048 | 0.0414 | Candidate worse than reference |
| cricket-state-only vs market-only | brier | 43 | 1888 | 0.0756 | [0.0384, 0.1107] | 0.0008 | 0.0112 | Candidate worse than reference |
| cricket-state-only vs market-only | log_loss | 43 | 1888 | 0.1754 | [0.0864, 0.2587] | 0.0010 | 0.0130 | Candidate worse than reference |
| text-only vs market-only | brier | 40 | 1806 | 0.0787 | [0.0371, 0.1163] | 0.0018 | 0.0216 | Candidate worse than reference |
| text-only vs market-only | log_loss | 40 | 1806 | 0.1795 | [0.0816, 0.2650] | 0.0020 | 0.0220 | Candidate worse than reference |
| cricket+market vs market-only | brier | 43 | 1888 | 0.0364 | [0.0126, 0.0585] | 0.0046 | 0.0414 | Candidate worse than reference |
| cricket+market vs market-only | log_loss | 43 | 1888 | 0.0945 | [0.0327, 0.1504] | 0.0038 | 0.0380 | Candidate worse than reference |
| cricket+market+text vs market-only | brier | 40 | 1744 | 0.0334 | [0.0082, 0.0581] | 0.0162 | 0.0810 | No statistically defensible difference |
| cricket+market+text vs market-only | log_loss | 40 | 1744 | 0.0863 | [0.0242, 0.1463] | 0.0122 | 0.0732 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | brier | 43 | 1888 | -0.0042 | [-0.0108, 0.0037] | 0.2653 | 1.0000 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | log_loss | 43 | 1888 | -0.0082 | [-0.0220, 0.0085] | 0.3075 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | brier | 40 | 1744 | 0.0012 | [-0.0028, 0.0059] | 0.6015 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | log_loss | 40 | 1744 | 0.0021 | [-0.0061, 0.0119] | 0.6581 | 1.0000 | No statistically defensible difference |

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
| 0 | Market only | 0.739 | 0.1196 | 0.3889 | 0 |
| 0 | Calibrated market only | 0.739 | 0.1913 | 0.5709 | 1 |
| 0 | Cricket state only | 0.957 | 0.2654 | 0.7241 | 1 |
| 0 | Text only | 1.000 | 0.2798 | 0.7548 | 0 |
| 0 | Cricket + market | 0.722 | 0.1904 | 0.5690 | 1 |
| 0 | Cricket + market + text | 0.722 | 0.2022 | 0.5917 | 1 |
| 1 | Market only | 0.984 | 0.1469 | 0.4579 | 0 |
| 1 | Calibrated market only | 0.984 | 0.2043 | 0.5999 | 1 |
| 1 | Cricket state only | 0.747 | 0.2324 | 0.6576 | 1 |
| 1 | Text only | 0.779 | 0.2504 | 0.6940 | 0 |
| 1 | Cricket + market | 0.747 | 0.1821 | 0.5542 | 1 |
| 1 | Cricket + market + text | 0.747 | 0.1828 | 0.5557 | 1 |
| 2 | Market only | 0.963 | 0.2325 | 0.6556 | 0 |
| 2 | Calibrated market only | 0.963 | 0.2286 | 0.6488 | 1 |
| 2 | Cricket state only | 0.959 | 0.2388 | 0.6707 | 1 |
| 2 | Text only | 0.971 | 0.2406 | 0.6742 | 0 |
| 2 | Cricket + market | 0.942 | 0.2206 | 0.6323 | 1 |
| 2 | Cricket + market + text | 0.913 | 0.2182 | 0.6267 | 1 |
| 3 | Market only | 0.979 | 0.2643 | 0.7370 | 0 |
| 3 | Calibrated market only | 0.979 | 0.2396 | 0.6717 | 1 |
| 3 | Cricket state only | 0.957 | 0.2567 | 0.7066 | 1 |
| 3 | Text only | 0.996 | 0.2480 | 0.6892 | 1 |
| 3 | Cricket + market | 0.957 | 0.2518 | 0.6984 | 1 |
| 3 | Cricket + market + text | 0.957 | 0.2519 | 0.6977 | 1 |
| 4 | Market only | 0.953 | 0.2147 | 0.6069 | 0 |
| 4 | Calibrated market only | 0.953 | 0.2174 | 0.6246 | 1 |
| 4 | Cricket state only | 0.957 | 0.2548 | 0.7037 | 1 |
| 4 | Text only | 1.000 | 0.2382 | 0.6695 | 1 |
| 4 | Cricket + market | 0.932 | 0.2221 | 0.6347 | 1 |
| 4 | Cricket + market + text | 0.932 | 0.2137 | 0.6174 | 1 |
| 5 | Market only | 0.950 | 0.1473 | 0.4573 | 0 |
| 5 | Calibrated market only | 0.950 | 0.2080 | 0.6069 | 1 |
| 5 | Cricket state only | 0.955 | 0.2354 | 0.6637 | 1 |
| 5 | Text only | 1.000 | 0.2669 | 0.7271 | 1 |
| 5 | Cricket + market | 0.927 | 0.1931 | 0.5763 | 1 |
| 5 | Cricket + market + text | 0.927 | 0.2051 | 0.6011 | 1 |
| 6 | Market only | 0.979 | 0.1354 | 0.4287 | 0 |
| 6 | Calibrated market only | 0.979 | 0.2027 | 0.5957 | 1 |
| 6 | Cricket state only | 0.871 | 0.2375 | 0.6681 | 1 |
| 6 | Text only | 1.000 | 0.2570 | 0.7076 | 1 |
| 6 | Cricket + market | 0.871 | 0.1875 | 0.5650 | 1 |
| 6 | Cricket + market + text | 0.871 | 0.1857 | 0.5613 | 1 |
| 7 | Market only | 0.980 | 0.1454 | 0.4572 | 0 |
| 7 | Calibrated market only | 0.980 | 0.2136 | 0.6190 | 1 |
| 7 | Cricket state only | 0.964 | 0.2504 | 0.6941 | 1 |
| 7 | Text only | 0.782 | 0.2517 | 0.6965 | 1 |
| 7 | Cricket + market | 0.960 | 0.2051 | 0.6017 | 1 |
| 7 | Cricket + market + text | 0.746 | 0.2073 | 0.6061 | 1 |
| 8 | Market only | 0.986 | 0.1382 | 0.4245 | 0 |
| 8 | Calibrated market only | 0.986 | 0.1930 | 0.5746 | 1 |
| 8 | Cricket state only | 0.954 | 0.2464 | 0.6855 | 1 |
| 8 | Text only | 0.610 | 0.2590 | 0.7112 | 1 |
| 8 | Cricket + market | 0.954 | 0.1887 | 0.5672 | 1 |
| 8 | Cricket + market + text | 0.573 | 0.1768 | 0.5437 | 1 |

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
