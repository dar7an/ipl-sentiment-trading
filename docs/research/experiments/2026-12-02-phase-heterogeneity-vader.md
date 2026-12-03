# frozen IPL 2024 phase-heterogeneity sensitivity analysis (VADER, terminal-censored walk-forward)

Generated: 2026-12-02T19:29:40.778842+00:00
Schema: `phase-heterogeneity/v1`
Source experiment: `frozen IPL 2024 walk-forward predictive baseline comparison (vader, terminal-censored=True)`

## Scope

This artifact asks whether predictive differences are heterogeneous by causal match phase. It evaluates frozen chronological walk-forward probability predictions only; no trading performance is included.
Positive paired score differences mean the candidate model is worse than its reference. Phase filtering happens after the walk-forward predictions are fixed; it does not retrain inside phases or treat intervals as independent.
Joint scoring is conditional on both models not abstaining. Coverage and abstention are therefore reported before the paired comparisons because jointly scored rows can be an informative subset.

## Causal phase labels

End-of-interval causal label: pregame if is_pregame; otherwise innings_break_mixed if is_innings_break; otherwise first_innings when innings is 0 or 1; otherwise second_innings when innings is 2. Innings-0 rows after the pregame flag are retained in first_innings because they are non-pregame rows before any causal ball or innings-break state is visible.

## Phase support in pooled held-out test predictions

| Phase | Matches with phase | Intervals | Team-A loss matches | Team-A win matches | Unknown outcome matches |
|---|---:|---:|---:|---:|---:|
| Pregame | 45 | 86 | 23 | 22 | 0 |
| First innings | 45 | 1064 | 23 | 22 | 0 |
| Innings break / mixed | 44 | 139 | 22 | 22 | 0 |
| Second innings | 44 | 834 | 22 | 22 | 0 |

## Coverage and abstention by phase

Coverage denominators are all pooled held-out prediction occasions in the phase for that model. Abstentions remain visible rather than being imputed.

| Phase | Model | Coverage | Scored intervals | Total intervals | Abstentions | Scored matches | Match-mean Brier | Match-mean log loss |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Pregame | `market-only` | 0.512 | 44 | 86 | 42 | 44 | 0.2486 | 0.6900 |
| Pregame | `calibrated-market-only` | 0.512 | 44 | 86 | 42 | 44 | 0.2512 | 0.6955 |
| Pregame | `cricket-state-only` | 0.000 | 0 | 86 | 86 | 0 | NA | NA |
| Pregame | `text-only` | 0.942 | 81 | 86 | 5 | 41 | 0.2641 | 0.7221 |
| Pregame | `cricket+market` | 0.000 | 0 | 86 | 86 | 0 | NA | NA |
| Pregame | `cricket+market+text` | 0.000 | 0 | 86 | 86 | 0 | NA | NA |
| First innings | `market-only` | 0.978 | 1041 | 1064 | 23 | 44 | 0.2070 | 0.6012 |
| First innings | `calibrated-market-only` | 0.978 | 1041 | 1064 | 23 | 44 | 0.2328 | 0.6581 |
| First innings | `cricket-state-only` | 0.928 | 987 | 1064 | 77 | 44 | 0.2473 | 0.6877 |
| First innings | `text-only` | 0.882 | 938 | 1064 | 126 | 41 | 0.2563 | 0.7060 |
| First innings | `cricket+market` | 0.906 | 964 | 1064 | 100 | 43 | 0.2299 | 0.6524 |
| First innings | `cricket+market+text` | 0.838 | 892 | 1064 | 172 | 40 | 0.2309 | 0.6541 |
| Innings break / mixed | `market-only` | 0.971 | 135 | 139 | 4 | 43 | 0.1816 | 0.5438 |
| Innings break / mixed | `calibrated-market-only` | 0.971 | 135 | 139 | 4 | 43 | 0.2179 | 0.6275 |
| Innings break / mixed | `cricket-state-only` | 1.000 | 139 | 139 | 0 | 44 | 0.2171 | 0.6257 |
| Innings break / mixed | `text-only` | 0.928 | 129 | 139 | 10 | 41 | 0.2537 | 0.7009 |
| Innings break / mixed | `cricket+market` | 0.971 | 135 | 139 | 4 | 43 | 0.1982 | 0.5861 |
| Innings break / mixed | `cricket+market+text` | 0.899 | 125 | 139 | 14 | 40 | 0.2002 | 0.5891 |
| Second innings | `market-only` | 0.946 | 789 | 834 | 45 | 43 | 0.1191 | 0.3796 |
| Second innings | `calibrated-market-only` | 0.946 | 789 | 834 | 45 | 43 | 0.1779 | 0.5430 |
| Second innings | `cricket-state-only` | 1.000 | 834 | 834 | 0 | 44 | 0.2007 | 0.5923 |
| Second innings | `text-only` | 0.926 | 772 | 834 | 62 | 41 | 0.2529 | 0.6994 |
| Second innings | `cricket+market` | 0.946 | 789 | 834 | 45 | 43 | 0.1562 | 0.4940 |
| Second innings | `cricket+market+text` | 0.872 | 727 | 834 | 107 | 40 | 0.1598 | 0.5012 |

## Phase-stratified paired comparisons

Differences are interval score differences averaged to one value per match within each phase. Match-cluster bootstrap intervals and sign-flip p-values come from the existing inference machinery; Holm correction is applied across the successful phase/metric comparison family.

| Phase | Comparison | Metric | Matches | Paired intervals | Joint coverage | Mean difference | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Pregame | `cricket+market+text` vs `cricket+market` | brier | NA | 0 | 0.000 | NA | NA | NA | NA | Inconclusive: the two models share no non-abstained predictions in this phase |
| Pregame | `cricket+market+text` vs `cricket+market` | log_loss | NA | 0 | 0.000 | NA | NA | NA | NA | Inconclusive: the two models share no non-abstained predictions in this phase |
| Pregame | `cricket+market` vs `market-only` | brier | NA | 0 | 0.000 | NA | NA | NA | NA | Inconclusive: the two models share no non-abstained predictions in this phase |
| Pregame | `cricket+market` vs `market-only` | log_loss | NA | 0 | 0.000 | NA | NA | NA | NA | Inconclusive: the two models share no non-abstained predictions in this phase |
| First innings | `cricket+market+text` vs `cricket+market` | brier | 40 | 892 | 0.838 | 0.0014 | [-0.0031, 0.0064] | 0.5765 | 1.0000 | No statistically defensible difference |
| First innings | `cricket+market+text` vs `cricket+market` | log_loss | 40 | 892 | 0.838 | 0.0027 | [-0.0065, 0.0128] | 0.6043 | 1.0000 | No statistically defensible difference |
| First innings | `cricket+market` vs `market-only` | brier | 43 | 964 | 0.906 | 0.0236 | [-0.0021, 0.0471] | 0.0652 | 0.6519 | No statistically defensible difference |
| First innings | `cricket+market` vs `market-only` | log_loss | 43 | 964 | 0.906 | 0.0526 | [-0.0075, 0.1067] | 0.0810 | 0.7289 | No statistically defensible difference |
| Innings break / mixed | `cricket+market+text` vs `cricket+market` | brier | 40 | 125 | 0.899 | 0.0026 | [-0.0042, 0.0101] | 0.4621 | 1.0000 | No statistically defensible difference |
| Innings break / mixed | `cricket+market+text` vs `cricket+market` | log_loss | 40 | 125 | 0.899 | 0.0046 | [-0.0095, 0.0200] | 0.5425 | 1.0000 | No statistically defensible difference |
| Innings break / mixed | `cricket+market` vs `market-only` | brier | 43 | 135 | 0.971 | 0.0166 | [-0.0101, 0.0429] | 0.2310 | 1.0000 | No statistically defensible difference |
| Innings break / mixed | `cricket+market` vs `market-only` | log_loss | 43 | 135 | 0.971 | 0.0423 | [-0.0281, 0.1092] | 0.2328 | 1.0000 | No statistically defensible difference |
| Second innings | `cricket+market+text` vs `cricket+market` | brier | 40 | 727 | 0.872 | 0.0014 | [-0.0029, 0.0063] | 0.5589 | 1.0000 | No statistically defensible difference |
| Second innings | `cricket+market+text` vs `cricket+market` | log_loss | 40 | 727 | 0.872 | 0.0028 | [-0.0066, 0.0133] | 0.5925 | 1.0000 | No statistically defensible difference |
| Second innings | `cricket+market` vs `market-only` | brier | 43 | 789 | 0.946 | 0.0371 | [0.0133, 0.0567] | 0.0020 | 0.0220 | Candidate worse than reference |
| Second innings | `cricket+market` vs `market-only` | log_loss | 43 | 789 | 0.946 | 0.1144 | [0.0483, 0.1662] | 0.0006 | 0.0072 | Candidate worse than reference |

## Cross-phase effect contrasts

For each model comparison and metric, a phase effect is first computed as the per-match mean paired proper-score difference within a phase. The contrast subtracts the reference-phase effect from the phase effect within matches supporting both phases. Positive values therefore mean the candidate-relative disadvantage is larger in the first-named phase. Holm correction is applied separately across successful contrasts.

| Phase contrast | Comparison | Metric | Matches A/B/shared | Mean effect contrast | CI | Raw p | Holm p | Interpretation |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Pregame − First innings | `cricket+market+text` vs `cricket+market` | brier | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − First innings | `cricket+market+text` vs `cricket+market` | log_loss | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − First innings | `cricket+market` vs `market-only` | brier | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − First innings | `cricket+market` vs `market-only` | log_loss | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Innings break / mixed | `cricket+market+text` vs `cricket+market` | brier | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Innings break / mixed | `cricket+market+text` vs `cricket+market` | log_loss | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Innings break / mixed | `cricket+market` vs `market-only` | brier | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Innings break / mixed | `cricket+market` vs `market-only` | log_loss | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Second innings | `cricket+market+text` vs `cricket+market` | brier | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Second innings | `cricket+market+text` vs `cricket+market` | log_loss | 0/40/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Second innings | `cricket+market` vs `market-only` | brier | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| Pregame − Second innings | `cricket+market` vs `market-only` | log_loss | 0/43/0 | NA | NA | NA | NA | Inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable |
| First innings − Innings break / mixed | `cricket+market+text` vs `cricket+market` | brier | 40/40/40 | -0.0013 | [-0.0060, 0.0040] | 0.6305 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Innings break / mixed | `cricket+market+text` vs `cricket+market` | log_loss | 40/40/40 | -0.0019 | [-0.0117, 0.0088] | 0.7175 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Innings break / mixed | `cricket+market` vs `market-only` | brier | 43/43/43 | 0.0070 | [-0.0059, 0.0196] | 0.3101 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Innings break / mixed | `cricket+market` vs `market-only` | log_loss | 43/43/43 | 0.0103 | [-0.0190, 0.0383] | 0.4955 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Second innings | `cricket+market+text` vs `cricket+market` | brier | 40/40/40 | -0.0000 | [-0.0039, 0.0036] | 0.9834 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Second innings | `cricket+market+text` vs `cricket+market` | log_loss | 40/40/40 | -0.0001 | [-0.0081, 0.0077] | 0.9734 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Second innings | `cricket+market` vs `market-only` | brier | 43/43/43 | -0.0135 | [-0.0316, 0.0057] | 0.1654 | 1.0000 | No statistically defensible phase heterogeneity |
| First innings − Second innings | `cricket+market` vs `market-only` | log_loss | 43/43/43 | -0.0618 | [-0.1042, -0.0146] | 0.0084 | 0.0924 | No statistically defensible phase heterogeneity |
| Innings break / mixed − Second innings | `cricket+market+text` vs `cricket+market` | brier | 40/40/40 | 0.0012 | [-0.0051, 0.0069] | 0.7065 | 1.0000 | No statistically defensible phase heterogeneity |
| Innings break / mixed − Second innings | `cricket+market+text` vs `cricket+market` | log_loss | 40/40/40 | 0.0018 | [-0.0113, 0.0141] | 0.7954 | 1.0000 | No statistically defensible phase heterogeneity |
| Innings break / mixed − Second innings | `cricket+market` vs `market-only` | brier | 43/43/43 | -0.0205 | [-0.0376, -0.0033] | 0.0370 | 0.3699 | No statistically defensible phase heterogeneity |
| Innings break / mixed − Second innings | `cricket+market` vs `market-only` | log_loss | 43/43/43 | -0.0721 | [-0.1179, -0.0264] | 0.0052 | 0.0624 | No statistically defensible phase heterogeneity |

## Negative and inconclusive results

- Pregame, `cricket+market+text` vs `cricket+market` on brier: inconclusive: the two models share no non-abstained predictions in this phase
- Pregame, `cricket+market+text` vs `cricket+market` on log_loss: inconclusive: the two models share no non-abstained predictions in this phase
- Pregame, `cricket+market` vs `market-only` on brier: inconclusive: the two models share no non-abstained predictions in this phase
- Pregame, `cricket+market` vs `market-only` on log_loss: inconclusive: the two models share no non-abstained predictions in this phase
- First innings, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible difference; mean difference 0.0014, Holm p 1.0000
- First innings, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible difference; mean difference 0.0027, Holm p 1.0000
- First innings, `cricket+market` vs `market-only` on brier: no statistically defensible difference; mean difference 0.0236, Holm p 0.6519
- First innings, `cricket+market` vs `market-only` on log_loss: no statistically defensible difference; mean difference 0.0526, Holm p 0.7289
- Innings break / mixed, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible difference; mean difference 0.0026, Holm p 1.0000
- Innings break / mixed, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible difference; mean difference 0.0046, Holm p 1.0000
- Innings break / mixed, `cricket+market` vs `market-only` on brier: no statistically defensible difference; mean difference 0.0166, Holm p 1.0000
- Innings break / mixed, `cricket+market` vs `market-only` on log_loss: no statistically defensible difference; mean difference 0.0423, Holm p 1.0000
- Second innings, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible difference; mean difference 0.0014, Holm p 1.0000
- Second innings, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible difference; mean difference 0.0028, Holm p 1.0000
- Second innings, `cricket+market` vs `market-only` on brier: candidate worse than reference; mean difference 0.0371, Holm p 0.0220
- Second innings, `cricket+market` vs `market-only` on log_loss: candidate worse than reference; mean difference 0.1144, Holm p 0.0072
- Pregame minus First innings, `cricket+market+text` vs `cricket+market` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus First innings, `cricket+market+text` vs `cricket+market` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus First innings, `cricket+market` vs `market-only` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus First innings, `cricket+market` vs `market-only` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Innings break / mixed, `cricket+market+text` vs `cricket+market` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Innings break / mixed, `cricket+market+text` vs `cricket+market` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Innings break / mixed, `cricket+market` vs `market-only` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Innings break / mixed, `cricket+market` vs `market-only` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Second innings, `cricket+market+text` vs `cricket+market` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Second innings, `cricket+market+text` vs `cricket+market` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Second innings, `cricket+market` vs `market-only` on brier: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- Pregame minus Second innings, `cricket+market` vs `market-only` on log_loss: inconclusive: at least one phase-specific effect was inconclusive, so the cross-phase contrast is not estimable
- First innings minus Innings break / mixed, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible phase heterogeneity; mean effect contrast -0.0013, Holm p 1.0000
- First innings minus Innings break / mixed, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast -0.0019, Holm p 1.0000
- First innings minus Innings break / mixed, `cricket+market` vs `market-only` on brier: no statistically defensible phase heterogeneity; mean effect contrast 0.0070, Holm p 1.0000
- First innings minus Innings break / mixed, `cricket+market` vs `market-only` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast 0.0103, Holm p 1.0000
- First innings minus Second innings, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible phase heterogeneity; mean effect contrast -0.0000, Holm p 1.0000
- First innings minus Second innings, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast -0.0001, Holm p 1.0000
- First innings minus Second innings, `cricket+market` vs `market-only` on brier: no statistically defensible phase heterogeneity; mean effect contrast -0.0135, Holm p 1.0000
- First innings minus Second innings, `cricket+market` vs `market-only` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast -0.0618, Holm p 0.0924
- Innings break / mixed minus Second innings, `cricket+market+text` vs `cricket+market` on brier: no statistically defensible phase heterogeneity; mean effect contrast 0.0012, Holm p 1.0000
- Innings break / mixed minus Second innings, `cricket+market+text` vs `cricket+market` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast 0.0018, Holm p 1.0000
- Innings break / mixed minus Second innings, `cricket+market` vs `market-only` on brier: no statistically defensible phase heterogeneity; mean effect contrast -0.0205, Holm p 0.3699
- Innings break / mixed minus Second innings, `cricket+market` vs `market-only` on log_loss: no statistically defensible phase heterogeneity; mean effect contrast -0.0721, Holm p 0.0624

## Walk-forward structure

- Source matches: 71
- Expanding walk-forward folds: 9
- Distinct pooled test matches: 45
- Test match ids: 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 64, 65, 67, 68, 69, 71, 72, 73, 74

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

## Warnings

- 4 planned phase/metric comparisons were inconclusive before inferential comparison
- Multiple comparisons warning: 12 phase-stratified paired comparisons were performed; interpret unadjusted p-values cautiously and use the Holm-adjusted values for familywise control.
- 12 planned cross-phase effect contrasts were inconclusive before inferential comparison
- Multiple comparisons warning: 12 cross-phase effect contrasts were performed; interpret unadjusted p-values cautiously and use the Holm-adjusted values for familywise control.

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
- Phase labels use only interval-boundary flags and cumulative cricket state already present in live features.
- The innings_break_mixed phase pools pure innings-break rows and boundary rows that span the innings change.
- Phase filtering occurs only after the chronological train/validation/test walk-forward predictions are fixed.
- Paired phase comparisons condition on intervals where both models scored; coverage selection can therefore be informative and is reported separately.
- Cross-phase contrasts condition on matches with estimable paired effects in both phases; match-overlap counts are reported because that intersection can also be informative.

## Limitations

- This is a sensitivity analysis of one 71-match IPL season, not a confirmatory multi-season estimate.
- Phase cells remain small after chronological holdout, so even match-clustered uncertainty is wide.
- A statistically null phase comparison means insufficient evidence in that phase, not proof of no incremental value.
- The frozen feed lacks official reduced-over allocations and exact match-completion timestamps; terminal censoring and phase timing use documented proxies.
- The analysis does not estimate interactions in a single regression model; it stratifies frozen out-of-sample predictions by causal boundary phase.
- Under the frozen modality rule, cricket-based models abstain on pregame rows because cricket availability requires a visible innings; pregame incremental comparisons are therefore structurally inconclusive unless that baseline definition is changed.
- Phases contribute different numbers of intervals and missingness patterns, so per-match phase effects have different precision; the unweighted cross-phase contrast is a match-clustered sensitivity estimand, not a fully efficient interaction regression.
- Innings-0 non-pregame rows reflect ball-feed visibility lag and are grouped with first innings by elimination; they do not prove that the first delivery had already occurred.
- The aggregate frozen walk-forward JSON does not contain interval-level predictions; regeneration without refitting requires the companion frozen prediction-panel artifact, which is reconciled against the aggregate experiment before use.

## Reproducibility

Regenerate this derived artifact without refitting models:

```bash
ipl-analyze phase-sensitivity-from-artifact --input docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json --reference-artifact docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json --output-dir docs/research/experiments --stem 2026-12-02-phase-heterogeneity-vader
```

- `git_commit`: `8ab9ee5597d8e2ae4c65c241d6ef42f0191bf0e2`
- `git_dirty`: `False`
- `corpus_fingerprint`: `fac2eb81f509ba12d2254f0f827379d49dfb36ed54d5ef237286d633a6d4ad6c`
- `corpus_file_count`: `213`
- `corpus_byte_size`: `130832736`

## Null and negative-result policy

All planned phase/model/metric comparisons are represented, including rows that cannot support inference. Missing rows, abstentions, adverse effects, and statistically null effects are evidence and are not edited away.
