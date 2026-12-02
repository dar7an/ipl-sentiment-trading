# frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=False)

Generated: 2026-12-02T15:36:23.056607+00:00  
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
| Intervals | 3423 |
| Matches missing binary outcome | 0 |
| Intervals missing market | 97 |
| Intervals missing text | 217 |
| Intervals missing cricket state | 221 |
| Point-in-time comments used | 531389 |
| Comments quarantined | 30289 |
| Matches with quarantined comments | 5 |

## Pooled out-of-sample predictive results

Scores are computed only on rows where each model did not abstain. `Match-mean` first averages within each match and then gives every match equal weight.

| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | Match-mean log loss | Mean abs calibration gap |
|---|---:|---:|---:|---:|---:|---:|
| Market only | 0.961 | 2093 | 85 | 0.1678 | 0.5020 | 0.0639 (n=2093) |
| Calibrated market only | 0.961 | 2093 | 85 | 0.2093 | 0.6091 | 0.1290 (n=2093) |
| Cricket state only | 0.923 | 2011 | 167 | 0.2465 | 0.6862 | 0.0275 (n=2011) |
| Text only | 0.904 | 1968 | 210 | 0.2548 | 0.7030 | 0.0592 (n=1968) |
| Cricket + market | 0.885 | 1928 | 250 | 0.2020 | 0.5945 | 0.1582 (n=1928) |
| Cricket + market + text | 0.818 | 1781 | 397 | 0.2035 | 0.5971 | 0.1442 (n=1781) |

## Paired statistical comparisons

Differences use common non-abstained intervals, aggregate to one mean difference per match, and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. Holm-adjusted p-values are shown whenever more than one comparison is present.

| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---|---:|---:|---|
| calibrated-market-only vs market-only | brier | 44 | 2093 | 0.0415 | [0.0169, 0.0634] | 0.0028 | 0.0216 | Candidate worse than reference |
| calibrated-market-only vs market-only | log_loss | 44 | 2093 | 0.1071 | [0.0449, 0.1605] | 0.0024 | 0.0216 | Candidate worse than reference |
| cricket-state-only vs market-only | brier | 43 | 1928 | 0.0825 | [0.0454, 0.1174] | 0.0006 | 0.0084 | Candidate worse than reference |
| cricket-state-only vs market-only | log_loss | 43 | 1928 | 0.1936 | [0.1013, 0.2757] | 0.0006 | 0.0084 | Candidate worse than reference |
| text-only vs market-only | brier | 40 | 1883 | 0.0841 | [0.0432, 0.1213] | 0.0010 | 0.0120 | Candidate worse than reference |
| text-only vs market-only | log_loss | 40 | 1883 | 0.1939 | [0.0965, 0.2790] | 0.0010 | 0.0120 | Candidate worse than reference |
| cricket+market vs market-only | brier | 43 | 1928 | 0.0402 | [0.0159, 0.0627] | 0.0026 | 0.0216 | Candidate worse than reference |
| cricket+market vs market-only | log_loss | 43 | 1928 | 0.1063 | [0.0441, 0.1641] | 0.0016 | 0.0160 | Candidate worse than reference |
| cricket+market+text vs market-only | brier | 40 | 1781 | 0.0373 | [0.0121, 0.0618] | 0.0084 | 0.0420 | Candidate worse than reference |
| cricket+market+text vs market-only | log_loss | 40 | 1781 | 0.0981 | [0.0351, 0.1582] | 0.0054 | 0.0324 | Candidate worse than reference |
| cricket+market vs calibrated-market-only | brier | 43 | 1928 | -0.0044 | [-0.0108, 0.0034] | 0.2322 | 0.9286 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | log_loss | 43 | 1928 | -0.0087 | [-0.0223, 0.0077] | 0.2663 | 0.9286 | No statistically defensible difference |
| cricket+market+text vs cricket+market | brier | 40 | 1781 | 0.0012 | [-0.0027, 0.0057] | 0.5757 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | log_loss | 40 | 1781 | 0.0021 | [-0.0060, 0.0115] | 0.6429 | 1.0000 | No statistically defensible difference |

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
| 0 | Market only | 0.741 | 0.1179 | 0.3841 | 0 |
| 0 | Calibrated market only | 0.741 | 0.1927 | 0.5740 | 1 |
| 0 | Cricket state only | 0.958 | 0.2656 | 0.7247 | 1 |
| 0 | Text only | 1.000 | 0.2813 | 0.7580 | 1 |
| 0 | Cricket + market | 0.707 | 0.1896 | 0.5676 | 1 |
| 0 | Cricket + market + text | 0.707 | 0.2011 | 0.5894 | 1 |
| 1 | Market only | 1.000 | 0.1449 | 0.4518 | 0 |
| 1 | Calibrated market only | 1.000 | 0.2044 | 0.6001 | 1 |
| 1 | Cricket state only | 0.748 | 0.2296 | 0.6520 | 1 |
| 1 | Text only | 0.780 | 0.2522 | 0.6975 | 1 |
| 1 | Cricket + market | 0.748 | 0.1801 | 0.5500 | 1 |
| 1 | Cricket + market + text | 0.748 | 0.1813 | 0.5523 | 1 |
| 2 | Market only | 0.976 | 0.2294 | 0.6467 | 0 |
| 2 | Calibrated market only | 0.976 | 0.2272 | 0.6459 | 1 |
| 2 | Cricket state only | 0.959 | 0.2383 | 0.6696 | 1 |
| 2 | Text only | 0.972 | 0.2421 | 0.6772 | 1 |
| 2 | Cricket + market | 0.935 | 0.2186 | 0.6280 | 1 |
| 2 | Cricket + market + text | 0.907 | 0.2167 | 0.6235 | 1 |
| 3 | Market only | 1.000 | 0.2512 | 0.7046 | 0 |
| 3 | Calibrated market only | 1.000 | 0.2337 | 0.6595 | 1 |
| 3 | Cricket state only | 0.959 | 0.2557 | 0.7046 | 1 |
| 3 | Text only | 0.996 | 0.2503 | 0.6938 | 1 |
| 3 | Cricket + market | 0.959 | 0.2451 | 0.6845 | 1 |
| 3 | Cricket + market + text | 0.959 | 0.2459 | 0.6852 | 1 |
| 4 | Market only | 0.967 | 0.2120 | 0.5999 | 0 |
| 4 | Calibrated market only | 0.967 | 0.2170 | 0.6240 | 1 |
| 4 | Cricket state only | 0.959 | 0.2549 | 0.7037 | 1 |
| 4 | Text only | 1.000 | 0.2385 | 0.6701 | 1 |
| 4 | Cricket + market | 0.925 | 0.2201 | 0.6310 | 1 |
| 4 | Cricket + market + text | 0.925 | 0.2122 | 0.6145 | 1 |
| 5 | Market only | 0.964 | 0.1436 | 0.4459 | 0 |
| 5 | Calibrated market only | 0.964 | 0.2054 | 0.6013 | 1 |
| 5 | Cricket state only | 0.956 | 0.2356 | 0.6642 | 1 |
| 5 | Text only | 1.000 | 0.2651 | 0.7235 | 1 |
| 5 | Cricket + market | 0.920 | 0.1898 | 0.5693 | 1 |
| 5 | Cricket + market + text | 0.920 | 0.2008 | 0.5919 | 1 |
| 6 | Market only | 1.000 | 0.1293 | 0.4116 | 0 |
| 6 | Calibrated market only | 1.000 | 0.1993 | 0.5887 | 1 |
| 6 | Cricket state only | 0.874 | 0.2379 | 0.6687 | 1 |
| 6 | Text only | 1.000 | 0.2553 | 0.7039 | 1 |
| 6 | Cricket + market | 0.874 | 0.1823 | 0.5543 | 1 |
| 6 | Cricket + market + text | 0.874 | 0.1806 | 0.5507 | 1 |
| 7 | Market only | 0.996 | 0.1399 | 0.4423 | 0 |
| 7 | Calibrated market only | 0.996 | 0.2101 | 0.6118 | 1 |
| 7 | Cricket state only | 0.961 | 0.2498 | 0.6928 | 1 |
| 7 | Text only | 0.780 | 0.2512 | 0.6956 | 1 |
| 7 | Cricket + market | 0.958 | 0.1999 | 0.5910 | 1 |
| 7 | Cricket + market + text | 0.745 | 0.2022 | 0.5954 | 1 |
| 8 | Market only | 1.000 | 0.1324 | 0.4079 | 0 |
| 8 | Calibrated market only | 1.000 | 0.1907 | 0.5700 | 1 |
| 8 | Cricket state only | 0.947 | 0.2479 | 0.6885 | 1 |
| 8 | Text only | 0.604 | 0.2566 | 0.7063 | 1 |
| 8 | Cricket + market | 0.947 | 0.1856 | 0.5608 | 1 |
| 8 | Cricket + market + text | 0.569 | 0.1731 | 0.5360 | 1 |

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
