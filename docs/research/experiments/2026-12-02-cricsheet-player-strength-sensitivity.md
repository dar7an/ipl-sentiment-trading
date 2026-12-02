# frozen IPL 2024 walk-forward Cricsheet player-strength sensitivity (vader, terminal-censored=True)

Generated: 2026-12-02T20:14:05.499647+00:00
Schema: `leak-safe-eval/v1`
Split method: `expanding_match_level_walk_forward`
Cricket feature version: `causal-target-context/v3`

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

## Team-strength missingness

Missing prior-rate values remain null in feature construction; they are not zero-filled as observed performance.

| Quantity | Count |
|---|---:|
| Matches with team-strength features | 71 |
| Matches missing team-strength features | 0 |
| Matches with either team's prior rate missing | 5 |
| Matches with both teams' prior rates missing | 5 |
| Matches with exactly one team's prior rate missing | 0 |
| Matches with complete prior rates | 66 |
| Usable completed prior-result observations | 71 |
| Excluded result observations | 0 |
| Matches using availability fallback | 0 |

## Player-list linkage and feature coverage

Cricsheet info.players is an official players list including replacements; these rows are coverage diagnostics, not proof of pure-XI or announcement timing.

| Quantity | Count |
|---|---:|
| Validated target joins | 71 |
| Matches with causal lagged player features | 71 |
| Matches with first-ball scenario features | 71 |
| Unresolved player-list entries | 0 |
| Unresolved delivery names | 0 |
| Super-over deliveries excluded | 175 |

## Pooled out-of-sample predictive results

Scores are computed only on rows where each model did not abstain. `Match-mean` first averages within each match and then gives every match equal weight.

| Model | Coverage | Scored intervals | Abstentions | Match-mean Brier | Match-mean log loss | Mean abs calibration gap |
|---|---:|---:|---:|---:|---:|---:|
| Market only | 0.946 | 2009 | 114 | 0.1728 | 0.5155 | 0.0663 (n=2009) |
| Calibrated market only | 0.946 | 2009 | 114 | 0.2114 | 0.6134 | 0.1180 (n=2009) |
| Cricket + market | 0.889 | 1888 | 235 | 0.1981 | 0.5843 | 0.1455 (n=1888) |
| Cricket + market + text | 0.821 | 1744 | 379 | 0.2002 | 0.5883 | 0.1256 (n=1744) |
| Team strength only | 1.000 | 2123 | 0 | 0.2558 | 0.7055 | 0.1154 (n=2123) |
| Team strength + market | 0.946 | 2009 | 114 | 0.2157 | 0.6200 | 0.1748 (n=2009) |
| Cricket + market + team strength | 0.889 | 1888 | 235 | 0.2037 | 0.5935 | 0.1825 (n=1888) |
| Cricket + market + text + team strength | 0.821 | 1744 | 379 | 0.2063 | 0.5989 | 0.1742 (n=1744) |
| Cricket + market + lagged player strength | 0.889 | 1888 | 235 | 0.2131 | 0.6157 | 0.1067 (n=1888) |
| Cricket + market + first-ball player-list scenario | 0.889 | 1888 | 235 | 0.2078 | 0.6046 | 0.1026 (n=1888) |
| Cricket + market + team strength + lagged player strength | 0.889 | 1888 | 235 | 0.2194 | 0.6264 | 0.1420 (n=1888) |
| Cricket + market + team strength + first-ball player-list scenario | 0.889 | 1888 | 235 | 0.2102 | 0.6083 | 0.1294 (n=1888) |

## Paired statistical comparisons

Differences use common non-abstained intervals, aggregate to one mean difference per match, and then use match-cluster bootstrap intervals plus sign-flip randomization p-values. Holm-adjusted p-values are shown whenever more than one comparison is present.

| Comparison | Metric | Matches | Paired intervals | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---|---:|---:|---|
| calibrated-market-only vs market-only | brier | 44 | 2009 | 0.0386 | [0.0140, 0.0608] | 0.0058 | 0.1740 | No statistically defensible difference |
| calibrated-market-only vs market-only | log_loss | 44 | 2009 | 0.0979 | [0.0354, 0.1516] | 0.0048 | 0.1536 | No statistically defensible difference |
| cricket+market vs market-only | brier | 43 | 1888 | 0.0290 | [0.0058, 0.0501] | 0.0150 | 0.3899 | No statistically defensible difference |
| cricket+market vs market-only | log_loss | 43 | 1888 | 0.0772 | [0.0173, 0.1299] | 0.0110 | 0.3079 | No statistically defensible difference |
| cricket+market+text vs market-only | brier | 40 | 1744 | 0.0268 | [0.0031, 0.0501] | 0.0424 | 0.6359 | No statistically defensible difference |
| cricket+market+text vs market-only | log_loss | 40 | 1744 | 0.0705 | [0.0096, 0.1273] | 0.0330 | 0.5933 | No statistically defensible difference |
| team-strength-only vs market-only | brier | 44 | 2009 | 0.0801 | [0.0295, 0.1280] | 0.0032 | 0.1120 | No statistically defensible difference |
| team-strength-only vs market-only | log_loss | 44 | 2009 | 0.1839 | [0.0709, 0.2908] | 0.0030 | 0.1080 | No statistically defensible difference |
| team-strength+market vs market-only | brier | 44 | 2009 | 0.0429 | [0.0052, 0.0782] | 0.0262 | 0.5933 | No statistically defensible difference |
| team-strength+market vs market-only | log_loss | 44 | 2009 | 0.1045 | [0.0173, 0.1860] | 0.0196 | 0.4899 | No statistically defensible difference |
| cricket+market+team-strength vs market-only | brier | 43 | 1888 | 0.0346 | [0.0039, 0.0625] | 0.0388 | 0.6207 | No statistically defensible difference |
| cricket+market+team-strength vs market-only | log_loss | 43 | 1888 | 0.0864 | [0.0136, 0.1523] | 0.0258 | 0.5933 | No statistically defensible difference |
| cricket+market+text+team-strength vs market-only | brier | 40 | 1744 | 0.0329 | [0.0000, 0.0642] | 0.0696 | 0.9046 | No statistically defensible difference |
| cricket+market+text+team-strength vs market-only | log_loss | 40 | 1744 | 0.0811 | [0.0024, 0.1546] | 0.0502 | 0.7027 | No statistically defensible difference |
| cricket+market+player-lagged vs market-only | brier | 43 | 1888 | 0.0440 | [0.0233, 0.0640] | 0.0012 | 0.0480 | Candidate worse than reference |
| cricket+market+player-lagged vs market-only | log_loss | 43 | 1888 | 0.1085 | [0.0567, 0.1588] | 0.0012 | 0.0480 | Candidate worse than reference |
| cricket+market+player-firstball vs market-only | brier | 43 | 1888 | 0.0387 | [0.0128, 0.0643] | 0.0058 | 0.1740 | No statistically defensible difference |
| cricket+market+player-firstball vs market-only | log_loss | 43 | 1888 | 0.0975 | [0.0314, 0.1567] | 0.0042 | 0.1428 | No statistically defensible difference |
| cricket+market+team-strength+player-lagged vs market-only | brier | 43 | 1888 | 0.0503 | [0.0217, 0.0804] | 0.0056 | 0.1736 | No statistically defensible difference |
| cricket+market+team-strength+player-lagged vs market-only | log_loss | 43 | 1888 | 0.1192 | [0.0504, 0.1873] | 0.0046 | 0.1518 | No statistically defensible difference |
| cricket+market+team-strength+player-firstball vs market-only | brier | 43 | 1888 | 0.0411 | [0.0086, 0.0722] | 0.0220 | 0.5279 | No statistically defensible difference |
| cricket+market+team-strength+player-firstball vs market-only | log_loss | 43 | 1888 | 0.1011 | [0.0238, 0.1717] | 0.0142 | 0.3833 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | brier | 43 | 1888 | -0.0116 | [-0.0177, -0.0043] | 0.0016 | 0.0592 | No statistically defensible difference |
| cricket+market vs calibrated-market-only | log_loss | 43 | 1888 | -0.0255 | [-0.0392, -0.0099] | 0.0012 | 0.0480 | Candidate better than reference |
| cricket+market+text vs cricket+market | brier | 40 | 1744 | 0.0013 | [-0.0027, 0.0058] | 0.5529 | 1.0000 | No statistically defensible difference |
| cricket+market+text vs cricket+market | log_loss | 40 | 1744 | 0.0024 | [-0.0061, 0.0119] | 0.6065 | 1.0000 | No statistically defensible difference |
| team-strength+market vs calibrated-market-only | brier | 44 | 2009 | 0.0043 | [-0.0207, 0.0282] | 0.7307 | 1.0000 | No statistically defensible difference |
| team-strength+market vs calibrated-market-only | log_loss | 44 | 2009 | 0.0066 | [-0.0452, 0.0564] | 0.8052 | 1.0000 | No statistically defensible difference |
| cricket+market+team-strength vs cricket+market | brier | 43 | 1888 | 0.0056 | [-0.0141, 0.0283] | 0.6325 | 1.0000 | No statistically defensible difference |
| cricket+market+team-strength vs cricket+market | log_loss | 43 | 1888 | 0.0092 | [-0.0321, 0.0575] | 0.7105 | 1.0000 | No statistically defensible difference |
| cricket+market+text+team-strength vs cricket+market+text | brier | 40 | 1744 | 0.0061 | [-0.0159, 0.0297] | 0.6227 | 1.0000 | No statistically defensible difference |
| cricket+market+text+team-strength vs cricket+market+text | log_loss | 40 | 1744 | 0.0106 | [-0.0355, 0.0601] | 0.6901 | 1.0000 | No statistically defensible difference |
| cricket+market+player-lagged vs cricket+market | brier | 43 | 1888 | 0.0149 | [0.0028, 0.0278] | 0.0282 | 0.5933 | No statistically defensible difference |
| cricket+market+player-lagged vs cricket+market | log_loss | 43 | 1888 | 0.0314 | [0.0053, 0.0587] | 0.0308 | 0.5933 | No statistically defensible difference |
| cricket+market+player-firstball vs cricket+market | brier | 43 | 1888 | 0.0097 | [-0.0013, 0.0217] | 0.1160 | 1.0000 | No statistically defensible difference |
| cricket+market+player-firstball vs cricket+market | log_loss | 43 | 1888 | 0.0203 | [-0.0025, 0.0451] | 0.1116 | 1.0000 | No statistically defensible difference |
| cricket+market+team-strength+player-lagged vs cricket+market+team-strength | brier | 43 | 1888 | 0.0157 | [0.0029, 0.0297] | 0.0270 | 0.5933 | No statistically defensible difference |
| cricket+market+team-strength+player-lagged vs cricket+market+team-strength | log_loss | 43 | 1888 | 0.0328 | [0.0056, 0.0624] | 0.0298 | 0.5933 | No statistically defensible difference |
| cricket+market+team-strength+player-firstball vs cricket+market+team-strength | brier | 43 | 1888 | 0.0065 | [-0.0028, 0.0167] | 0.2048 | 1.0000 | No statistically defensible difference |
| cricket+market+team-strength+player-firstball vs cricket+market+team-strength | log_loss | 43 | 1888 | 0.0148 | [-0.0048, 0.0363] | 0.1718 | 1.0000 | No statistically defensible difference |

## Negative and null results

- `calibrated-market-only` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0386, Holm p 0.1740)
- `calibrated-market-only` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0979, Holm p 0.1536)
- `cricket+market` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0290, Holm p 0.3899)
- `cricket+market` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0772, Holm p 0.3079)
- `cricket+market+text` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0268, Holm p 0.6359)
- `cricket+market+text` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0705, Holm p 0.5933)
- `team-strength-only` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0801, Holm p 0.1120)
- `team-strength-only` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.1839, Holm p 0.1080)
- `team-strength+market` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0429, Holm p 0.5933)
- `team-strength+market` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.1045, Holm p 0.4899)
- `cricket+market+team-strength` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0346, Holm p 0.6207)
- `cricket+market+team-strength` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0864, Holm p 0.5933)
- `cricket+market+text+team-strength` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0329, Holm p 0.9046)
- `cricket+market+text+team-strength` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0811, Holm p 0.7027)
- `cricket+market+player-lagged` vs `market-only` on brier: candidate worse than reference (mean difference 0.0440, Holm p 0.0480)
- `cricket+market+player-lagged` vs `market-only` on log_loss: candidate worse than reference (mean difference 0.1085, Holm p 0.0480)
- `cricket+market+player-firstball` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0387, Holm p 0.1740)
- `cricket+market+player-firstball` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.0975, Holm p 0.1428)
- `cricket+market+team-strength+player-lagged` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0503, Holm p 0.1736)
- `cricket+market+team-strength+player-lagged` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.1192, Holm p 0.1518)
- `cricket+market+team-strength+player-firstball` vs `market-only` on brier: no statistically defensible difference (mean difference 0.0411, Holm p 0.5279)
- `cricket+market+team-strength+player-firstball` vs `market-only` on log_loss: no statistically defensible difference (mean difference 0.1011, Holm p 0.3833)
- `cricket+market` vs `calibrated-market-only` on brier: no statistically defensible difference (mean difference -0.0116, Holm p 0.0592)
- `cricket+market+text` vs `cricket+market` on brier: no statistically defensible difference (mean difference 0.0013, Holm p 1.0000)
- `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible difference (mean difference 0.0024, Holm p 1.0000)
- `team-strength+market` vs `calibrated-market-only` on brier: no statistically defensible difference (mean difference 0.0043, Holm p 1.0000)
- `team-strength+market` vs `calibrated-market-only` on log_loss: no statistically defensible difference (mean difference 0.0066, Holm p 1.0000)
- `cricket+market+team-strength` vs `cricket+market` on brier: no statistically defensible difference (mean difference 0.0056, Holm p 1.0000)
- `cricket+market+team-strength` vs `cricket+market` on log_loss: no statistically defensible difference (mean difference 0.0092, Holm p 1.0000)
- `cricket+market+text+team-strength` vs `cricket+market+text` on brier: no statistically defensible difference (mean difference 0.0061, Holm p 1.0000)
- `cricket+market+text+team-strength` vs `cricket+market+text` on log_loss: no statistically defensible difference (mean difference 0.0106, Holm p 1.0000)
- `cricket+market+player-lagged` vs `cricket+market` on brier: no statistically defensible difference (mean difference 0.0149, Holm p 0.5933)
- `cricket+market+player-lagged` vs `cricket+market` on log_loss: no statistically defensible difference (mean difference 0.0314, Holm p 0.5933)
- `cricket+market+player-firstball` vs `cricket+market` on brier: no statistically defensible difference (mean difference 0.0097, Holm p 1.0000)
- `cricket+market+player-firstball` vs `cricket+market` on log_loss: no statistically defensible difference (mean difference 0.0203, Holm p 1.0000)
- `cricket+market+team-strength+player-lagged` vs `cricket+market+team-strength` on brier: no statistically defensible difference (mean difference 0.0157, Holm p 0.5933)
- `cricket+market+team-strength+player-lagged` vs `cricket+market+team-strength` on log_loss: no statistically defensible difference (mean difference 0.0328, Holm p 0.5933)
- `cricket+market+team-strength+player-firstball` vs `cricket+market+team-strength` on brier: no statistically defensible difference (mean difference 0.0065, Holm p 1.0000)
- `cricket+market+team-strength+player-firstball` vs `cricket+market+team-strength` on log_loss: no statistically defensible difference (mean difference 0.0148, Holm p 1.0000)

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
| 0 | Cricket + market | 0.722 | 0.1734 | 0.5295 | 1 |
| 0 | Cricket + market + text | 0.722 | 0.1858 | 0.5537 | 1 |
| 0 | Team strength only | 1.000 | 0.2256 | 0.6418 | 0 |
| 0 | Team strength + market | 0.739 | 0.1521 | 0.4843 | 1 |
| 0 | Cricket + market + team strength | 0.722 | 0.1379 | 0.4482 | 1 |
| 0 | Cricket + market + text + team strength | 0.722 | 0.1401 | 0.4538 | 1 |
| 0 | Cricket + market + lagged player strength | 0.722 | 0.2007 | 0.5898 | 1 |
| 0 | Cricket + market + first-ball player-list scenario | 0.722 | 0.2033 | 0.5922 | 1 |
| 0 | Cricket + market + team strength + lagged player strength | 0.722 | 0.1841 | 0.5498 | 1 |
| 0 | Cricket + market + team strength + first-ball player-list scenario | 0.722 | 0.1676 | 0.5124 | 1 |
| 1 | Market only | 0.984 | 0.1469 | 0.4579 | 0 |
| 1 | Calibrated market only | 0.984 | 0.2043 | 0.5999 | 1 |
| 1 | Cricket + market | 0.747 | 0.1724 | 0.5320 | 1 |
| 1 | Cricket + market + text | 0.747 | 0.1740 | 0.5350 | 1 |
| 1 | Team strength only | 1.000 | 0.2719 | 0.7369 | 0 |
| 1 | Team strength + market | 0.984 | 0.2266 | 0.6421 | 1 |
| 1 | Cricket + market + team strength | 0.747 | 0.2285 | 0.6444 | 1 |
| 1 | Cricket + market + text + team strength | 0.747 | 0.2300 | 0.6474 | 1 |
| 1 | Cricket + market + lagged player strength | 0.747 | 0.2358 | 0.6638 | 1 |
| 1 | Cricket + market + first-ball player-list scenario | 0.747 | 0.2086 | 0.6063 | 1 |
| 1 | Cricket + market + team strength + lagged player strength | 0.747 | 0.2899 | 0.7745 | 1 |
| 1 | Cricket + market + team strength + first-ball player-list scenario | 0.747 | 0.2471 | 0.6892 | 1 |
| 2 | Market only | 0.963 | 0.2325 | 0.6556 | 0 |
| 2 | Calibrated market only | 0.963 | 0.2286 | 0.6488 | 1 |
| 2 | Cricket + market | 0.942 | 0.2155 | 0.6210 | 1 |
| 2 | Cricket + market + text | 0.913 | 0.2130 | 0.6151 | 1 |
| 2 | Team strength only | 1.000 | 0.2680 | 0.7348 | 0 |
| 2 | Team strength + market | 0.963 | 0.2447 | 0.6817 | 1 |
| 2 | Cricket + market + team strength | 0.942 | 0.2305 | 0.6490 | 1 |
| 2 | Cricket + market + text + team strength | 0.913 | 0.2318 | 0.6507 | 1 |
| 2 | Cricket + market + lagged player strength | 0.942 | 0.2148 | 0.6189 | 1 |
| 2 | Cricket + market + first-ball player-list scenario | 0.942 | 0.2393 | 0.6703 | 1 |
| 2 | Cricket + market + team strength + lagged player strength | 0.942 | 0.2248 | 0.6298 | 1 |
| 2 | Cricket + market + team strength + first-ball player-list scenario | 0.942 | 0.2459 | 0.6829 | 1 |
| 3 | Market only | 0.979 | 0.2643 | 0.7370 | 0 |
| 3 | Calibrated market only | 0.979 | 0.2396 | 0.6717 | 1 |
| 3 | Cricket + market | 0.957 | 0.2439 | 0.6808 | 1 |
| 3 | Cricket + market + text | 0.957 | 0.2441 | 0.6805 | 1 |
| 3 | Team strength only | 1.000 | 0.2785 | 0.7552 | 0 |
| 3 | Team strength + market | 0.979 | 0.2628 | 0.7194 | 1 |
| 3 | Cricket + market + team strength | 0.957 | 0.2571 | 0.7104 | 1 |
| 3 | Cricket + market + text + team strength | 0.957 | 0.2548 | 0.7056 | 1 |
| 3 | Cricket + market + lagged player strength | 0.957 | 0.2553 | 0.7049 | 1 |
| 3 | Cricket + market + first-ball player-list scenario | 0.957 | 0.2711 | 0.7385 | 1 |
| 3 | Cricket + market + team strength + lagged player strength | 0.957 | 0.2639 | 0.7252 | 1 |
| 3 | Cricket + market + team strength + first-ball player-list scenario | 0.957 | 0.2745 | 0.7474 | 1 |
| 4 | Market only | 0.953 | 0.2147 | 0.6069 | 0 |
| 4 | Calibrated market only | 0.953 | 0.2174 | 0.6246 | 1 |
| 4 | Cricket + market | 0.932 | 0.2055 | 0.5982 | 1 |
| 4 | Cricket + market + text | 0.932 | 0.1979 | 0.5821 | 1 |
| 4 | Team strength only | 1.000 | 0.2050 | 0.5996 | 0 |
| 4 | Team strength + market | 0.953 | 0.1904 | 0.5617 | 1 |
| 4 | Cricket + market + team strength | 0.932 | 0.1801 | 0.5394 | 1 |
| 4 | Cricket + market + text + team strength | 0.932 | 0.1730 | 0.5245 | 1 |
| 4 | Cricket + market + lagged player strength | 0.932 | 0.2302 | 0.6482 | 1 |
| 4 | Cricket + market + first-ball player-list scenario | 0.932 | 0.1922 | 0.5703 | 1 |
| 4 | Cricket + market + team strength + lagged player strength | 0.932 | 0.2080 | 0.5952 | 1 |
| 4 | Cricket + market + team strength + first-ball player-list scenario | 0.932 | 0.1703 | 0.5185 | 1 |
| 5 | Market only | 0.950 | 0.1473 | 0.4573 | 0 |
| 5 | Calibrated market only | 0.950 | 0.2080 | 0.6069 | 1 |
| 5 | Cricket + market | 0.927 | 0.1934 | 0.5754 | 1 |
| 5 | Cricket + market + text | 0.927 | 0.2051 | 0.5997 | 1 |
| 5 | Team strength only | 1.000 | 0.2906 | 0.7757 | 0 |
| 5 | Team strength + market | 0.950 | 0.2422 | 0.6759 | 1 |
| 5 | Cricket + market + team strength | 0.927 | 0.2237 | 0.6368 | 1 |
| 5 | Cricket + market + text + team strength | 0.927 | 0.2355 | 0.6617 | 1 |
| 5 | Cricket + market + lagged player strength | 0.927 | 0.2071 | 0.6034 | 1 |
| 5 | Cricket + market + first-ball player-list scenario | 0.927 | 0.2066 | 0.6028 | 1 |
| 5 | Cricket + market + team strength + lagged player strength | 0.927 | 0.2409 | 0.6737 | 1 |
| 5 | Cricket + market + team strength + first-ball player-list scenario | 0.927 | 0.2392 | 0.6691 | 1 |
| 6 | Market only | 0.979 | 0.1354 | 0.4287 | 0 |
| 6 | Calibrated market only | 0.979 | 0.2027 | 0.5957 | 1 |
| 6 | Cricket + market | 0.871 | 0.1870 | 0.5612 | 1 |
| 6 | Cricket + market + text | 0.871 | 0.1846 | 0.5560 | 1 |
| 6 | Team strength only | 1.000 | 0.2688 | 0.7310 | 0 |
| 6 | Team strength + market | 0.979 | 0.2131 | 0.6166 | 1 |
| 6 | Cricket + market + team strength | 0.871 | 0.1951 | 0.5780 | 1 |
| 6 | Cricket + market + text + team strength | 0.871 | 0.1920 | 0.5718 | 1 |
| 6 | Cricket + market + lagged player strength | 0.871 | 0.1977 | 0.5839 | 1 |
| 6 | Cricket + market + first-ball player-list scenario | 0.871 | 0.1856 | 0.5579 | 1 |
| 6 | Cricket + market + team strength + lagged player strength | 0.871 | 0.2064 | 0.6021 | 1 |
| 6 | Cricket + market + team strength + first-ball player-list scenario | 0.871 | 0.1948 | 0.5771 | 1 |
| 7 | Market only | 0.980 | 0.1454 | 0.4572 | 0 |
| 7 | Calibrated market only | 0.980 | 0.2136 | 0.6190 | 1 |
| 7 | Cricket + market | 0.960 | 0.1924 | 0.5748 | 1 |
| 7 | Cricket + market + text | 0.746 | 0.1967 | 0.5838 | 1 |
| 7 | Team strength only | 1.000 | 0.2863 | 0.7662 | 0 |
| 7 | Team strength + market | 0.980 | 0.2320 | 0.6562 | 1 |
| 7 | Cricket + market + team strength | 0.960 | 0.2093 | 0.6095 | 1 |
| 7 | Cricket + market + text + team strength | 0.746 | 0.2137 | 0.6182 | 1 |
| 7 | Cricket + market + lagged player strength | 0.960 | 0.1820 | 0.5532 | 1 |
| 7 | Cricket + market + first-ball player-list scenario | 0.960 | 0.1696 | 0.5274 | 1 |
| 7 | Cricket + market + team strength + lagged player strength | 0.960 | 0.1982 | 0.5865 | 1 |
| 7 | Cricket + market + team strength + first-ball player-list scenario | 0.960 | 0.1868 | 0.5627 | 1 |
| 8 | Market only | 0.986 | 0.1382 | 0.4245 | 0 |
| 8 | Calibrated market only | 0.986 | 0.1930 | 0.5746 | 1 |
| 8 | Cricket + market | 0.954 | 0.1893 | 0.5646 | 1 |
| 8 | Cricket + market + text | 0.573 | 0.1864 | 0.5587 | 1 |
| 8 | Team strength only | 1.000 | 0.2080 | 0.6086 | 0 |
| 8 | Team strength + market | 0.986 | 0.1648 | 0.5148 | 1 |
| 8 | Cricket + market + team strength | 0.954 | 0.1628 | 0.5072 | 1 |
| 8 | Cricket + market + text + team strength | 0.573 | 0.1603 | 0.5022 | 1 |
| 8 | Cricket + market + lagged player strength | 0.954 | 0.1959 | 0.5795 | 1 |
| 8 | Cricket + market + first-ball player-list scenario | 0.954 | 0.1931 | 0.5738 | 1 |
| 8 | Cricket + market + team strength + lagged player strength | 0.954 | 0.1653 | 0.5148 | 1 |
| 8 | Cricket + market + team strength + first-ball player-list scenario | 0.954 | 0.1642 | 0.5126 | 1 |

## Warnings

- Multiple comparisons warning: 40 paired comparisons were performed; interpret unadjusted p-values cautiously and use the Holm-adjusted values for familywise control.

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
- Cricket target and chase features use only cumulative state visible at the interval boundary; because official reduced-over allocations are absent from the frozen feed, legal balls remaining is a regulation upper bound; targets are nominal first-innings-plus-one because official DLS/revised targets are absent, and required run rate is a nominal lower bound under regulation continuation. Team-A-signed features are positive when favorable to team A, except required-run-rate pressure, which is positive when adverse. Opening/middle/late phases are fixed ball-count phases (<36, 36-89, >=90 legal balls), not official reduced-over phase allocations.
- Team-strength features are fixed before the first evaluated interval and use only usable completed matches whose terminal-ball updated_at proxy is strictly before that interval. They are expanding franchise-level result and observed-run-rate proxies, not player-strength estimates; playing XIs are absent from the frozen corpus. Net run rate is a simple observed runs-per-six-legal-balls differential over balls actually faced/bowled, not official IPL NRR, because official reduced-over allocations and all-out innings adjustments are absent. Null early-season rates remain null at feature construction and are represented in logistic models by explicit missing-indicator coefficients rather than zero-filled performance; prior-match counts are observed counts.
- Cricsheet info.players is an official players list containing the starting eleven plus replacements, not a validated pure playing XI. The causal player_lagged sensitivity uses only prior-match official players lists and player statistics visible strictly before the target match. The player_firstball configuration is a separated scenario that conditions target-match roster use on visible in-match cricket rows; because announcement/replacement timing is absent, it is not evidence that the full players list was certainly public at the first ball. Non-super-over delivery statistics are shrunk toward causal league means using fixed prior strengths of 5 match involvements or 30 balls.

## Limitations

- Cricsheet info.players is an official players list containing starting XIs plus replacements; the artifact does not identify a pure playing XI or distinguish impact/replacement status.
- No XI announcement or replacement-publication instant is present. The first-ball configuration is therefore a separated scenario, not proof of certainly causal roster visibility.
- The causal lagged-player configuration does not use the target players list at all; it is safe from announcement timing but can be stale because transfers, injuries, selection changes, and same-day team-sheet updates are unobserved.
- Cricsheet dates are date-only. Prior seasons use strict prior-date eligibility; joined 2024 matches additionally require the frozen terminal-ball updated_at proxy to precede the first evaluation interval.
- Player metrics are transparent proxies over non-super-over deliveries with fixed shrinkage, not official career ratings; role selection and small-sample noise remain despite coverage features.
- The immutable artifact contains 2025 and 2026 matches, but those post-target seasons are excluded from every 2024 feature construction.
- The evidence base remains one 71-match IPL season with shared teams, venues, tournament stage, and season drift; match-cluster independence is approximate and uncertainty is wide.

## Null and negative-result policy

All registered configurations are shown regardless of whether their scores improve on the market. Models that cannot fit, abstain frequently, or degrade predictive accuracy remain visible in the schema and this report. These outcomes are valid experimental evidence and must not be edited away when the research ledger is updated.
