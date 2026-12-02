# Phase-heterogeneity adversarial review — frozen walk-forward panel

Date: 2026-12-02
Reviewed base: `origin/devin/1796187718-research-foundation` at `1e36c322f6804fb3e3dca9e3fc62c5662895aace`
Reviewer branch: `devin/1796240895-adversarial-phase-review`
Scope: `eval/phase_sensitivity.py`, `eval/prediction_artifact.py`, the walk-forward/statistics integration, CLI regeneration commands, tests, the frozen interval prediction panel, and `docs/research/experiments/2026-12-02-phase-heterogeneity-vader.{json,md}`.
External calls: none. All validation was offline.

## Bottom line

I did **not** invalidate the central negative result. The frozen interval panel is exactly reproducible from the raw corpus on this base, phase labels regenerate without a mismatch on all 2,123 held-out rows, the fold split is chronologically consistent under the repository's terminal-ball proxy, and the incremental-text comparisons remain statistically null under the implemented and conservative unified-Holm sensitivity analyses.

The strongest defects are therefore not arithmetic errors that flip the null into a positive. They are scope and provenance defects:

1. The joint-scored text estimand is an informative, data-rich subset: 5 of 45 held-out matches contribute zero incremental-text paired rows, and those excluded matches have an outcome distribution of 4 team-A losses to 1 win versus 19 losses to 21 wins in the included subset.
2. Match 32 is grossly time-misaligned: all 55 retained intervals end before the first visible ball update, 54 are nevertheless non-pregame rows in the operational first-innings bucket, and its result-availability proxy is impossible as a real outcome-availability time. This does not enter the central paired comparisons only because cricket and text are absent.
3. The prediction panel is reconciled to the aggregate experiment, but its embedded experiment object is not the original aggregate run: it is a later rerun with no comparisons/warnings and different provenance metadata. Substantive reproduction is strong; literal provenance wording should not overclaim same-run origin.
4. Holm families are successful-comparison families rather than the full planned families, and phase comparisons and cross-phase contrasts are corrected separately. A conservative unified-Holm sensitivity does not change the central conclusions, so this is a family-definition limitation rather than a demonstrated false positive.

One unambiguous implementation correctness bug was found and fixed on this branch: unrecognized phase labels were silently omitted rather than rejected. No frozen numerical output changes because the frozen labels are all recognized.

## Severity-ranked findings

| ID | Severity | Effect on central null? | Finding |
|---|---|---|---|
| P1 | High interpretation limitation | Does not change the internal null; sharply narrows its population | Incremental-text inference is conditioned on an informative joint-coverage subset, not the full season or all prediction occasions. |
| P2 | High data-integrity limitation | No observed numerical effect because affected rows abstain from central pairs | Match 32 has impossible interval/ball chronology and an invalid result-availability proxy; the causal machinery is more fragile than the fold audit alone suggests. |
| P3 | Medium interpretation limitation | No paired-comparison effect | The operational first-innings phase includes 77 innings-0 non-pregame rows, so phase support/coverage is not a true cricket-state partition even though the report discloses this. |
| P4 | Medium provenance limitation | No numerical effect | The prediction artifact's embedded experiment is a reconciled later rerun, not the original aggregate experiment object; inherited git metadata can be stale after integration. |
| P5 | Medium/low inferential limitation | Does not alter central conclusions | Holm correction is success-only and split across two families; family choice is not fully pre-specified, but a unified sensitivity preserves the qualitative results. |
| P6 | Low/medium inferential limitation | No demonstrated inversion | Match-cluster bootstrap/sign-flip inference relies on approximate independent, symmetric match effects and does not refit models inside resamples. |
| P7 | Low interpretation limitation | No change to null | The sign of tiny incremental-text mean effects is weighting-dependent; “adverse” should not be overread as a stable harmful effect. |
| P8 | Low correctness defect, fixed | No frozen-output effect | Unknown phase labels were silently dropped from analysis; this branch now raises and adds a regression test. |
| P9 | Low auditability limitation | No numerical effect | The compact prediction panel lacks interval end times, fold ids, and raw availability/causality fields, so interval alignment cannot be independently audited from the panel alone. |

### P1 — Joint coverage is informative and excludes five entire held-out matches

Severity: high for interpretation. This is not evidence that the reported conditional means are arithmetically wrong.

The incremental-text estimand is not “the effect of text in IPL 2024.” It is the effect on intervals/matches where both `cricket+market` and `cricket+market+text` scored. Because the text-augmented model requires every reference input plus text, this subset is selected by market availability, cricket visibility, and comment availability. Comment availability is plausibly endogenous to match importance, excitement, thread engagement, and data-quality failures.

Independent reconstruction from the frozen panel gives:

- 45 distinct held-out matches, all with known outcomes: 23 team-A losses and 22 wins.
- 40 matches with at least one incremental-text paired row: 19 losses and 21 wins.
- 5 matches with zero incremental-text paired rows: 31, 32, 68, 69, 71.
- Those five excluded matches contain 4 team-A losses and 1 win.

The exclusion mechanisms are visible in the panel itself:

- Match 31: 52 rows; `text-only` scores all 52 and `cricket-state-only` scores 50, but all market-dependent models abstain because wrong-pair odds are rejected.
- Match 32: 55 rows; `market-only` scores all 55, but text and cricket are always absent.
- Matches 68, 69, 71: market/cricket rows mostly exist, but `text-only` is always absent; match 68 comments are quarantined by malformed windows, while matches 69 and 71 have no comments in the frozen corpus.

Thus missingness is not random and is outcome-skewed. The report does disclose informative coverage selection, so this is not a hidden implementation defect. The adversarial conclusion is narrower but important: the statistically defensible null is conditional on a data-rich, modality-complete subset and cannot be generalized as a season-wide incremental-text null without a missingness mechanism or sensitivity analysis.

### P2 — Match 32 chronology is impossible and exposes proxy fragility

Severity: high as a data-integrity limitation; no demonstrated effect on the central paired estimates.

Independent raw-corpus audit of terminal-censored evaluation rows for match 32 found:

- first retained interval end: `2024-04-16T19:30:09`;
- last retained interval end: `2024-04-17T00:00:29`;
- first visible ball `updated_at`: `2024-04-17T19:31:34`;
- terminal-ball proxy: `2024-04-17T22:16:43`;
- `result_available_time` proxy: `2024-04-17T00:00:29`;
- terminal intervals censored: 0;
- retained rows: 55, of which 54 are non-pregame and innings 0.

Every retained interval therefore ends at least about 19.5 hours before the first visible ball update. Nevertheless, 54 rows enter the operational first-innings bucket by elimination. The match contributes no central cricket/text paired rows because cricket and text are unavailable throughout, so this corruption does not directly change the paired numbers. It does affect support/coverage denominators and demonstrates why the timing labels cannot be interpreted as true match-state measurements.

More importantly, `result_available_time` is currently derived from the maximum retained interval end. For match 32 that proxy precedes even the first visible ball by nearly a day. It cannot possibly represent when the outcome became available. I did not find an observed train/test violation because match ordering still separates the folds, but the no-leakage audit is only as strong as this proxy. A future fold layout or less extreme corruption could pass the implemented check while retaining outcome contamination.

### P3 — “First innings” is an operational visibility bucket, not a verified innings partition

Severity: medium for interpretation; no paired-comparison numerical effect.

Across all 2,123 pooled held-out rows, exact regeneration of labels from live features gives:

- pregame: 86;
- first innings: 1,064;
- innings break/mixed: 139;
- second innings: 834.

Of the 1,064 first-innings rows, 77 are non-pregame rows with `innings == 0`: 54 in match 32, 21 in match 60, and 2 in match 73. All 77 lack cricket availability. They are correctly disclosed in the artifact as visibility-lag rows and do not prove that the first delivery had occurred.

This is not treated as a hidden labeling bug because the report explicitly describes the rule and its limitation. The adversarial point is that support counts and coverage rates use this operational bucket as if it were a phase denominator. For example, first-innings cricket-state coverage is 987/1,064 (0.928), but 77 denominator rows had no visible innings at all. The paired comparisons are protected by abstention and joint pairing; the descriptive phase partition is not equally protected.

A causal-boundary audit did **not** find premature innings-break flags: among all 213 raw frozen chunks flagged `is_innings_break`, zero start before their recorded first-innings end. Sixty-six end after the recorded second-innings start, which is the intended mixed-boundary case rather than evidence of leakage by itself.

### P4 — Artifact provenance is reconciled but not same-run provenance

Severity: medium for provenance wording; no numerical effect.

The frozen aggregate reference and the embedded experiment in the prediction panel differ in provenance and content:

- reference experiment generated at `2026-12-02T17:58:21.993085Z`, git commit `cfee8db585cafbab9e5edcba453a861342e8baa3`, with 14 comparisons and one warning;
- embedded prediction-panel experiment generated at `2026-12-02T19:27:17.961318Z`, git commit `8ab9ee5597d8e2ae4c65c241d6ef42f0191bf0e2`, with zero comparisons and zero warnings because it was produced through the phase-sensitivity refit path;
- the stored source hash is correct for the current reference artifact: `7cccfbc4ec5bd17b1e20f37abae46260c8902a4c2c2bab2d5fdf3ecffba65444`.

The reconciliation logic is therefore doing real work: it establishes substantive equality of experiment identity, match count, data quality, fold membership, model keys, embedded pooled summaries, and score summaries recomputed from interval rows. It should not be described as proof that the compact panel was serialized directly from the original aggregate artifact run.

This distinction matters because the phase artifact inherits reproducibility metadata from the embedded rerun. On the integrated base, `8ab9ee...` is not the current integration commit; a reader could mistakenly interpret the recorded commit as the exact commit of the reviewed branch. Independent refit on the reviewed base did reproduce all 2,123 prediction rows exactly, so this is a presentation/provenance limitation, not a reproducibility failure.

Additional provenance limitations:

- `source_experiment_sha256` is optional in the schema; regeneration with a reference artifact only checks it when present.
- Reconciliation is equality of selected substantive invariants, not a cryptographic proof of the panel. Compensating probability edits could in principle preserve aggregate means while changing interval rows.
- Exact byte regeneration is impossible in principle because timestamps and the output-path-dependent regeneration command change. The meaningful claim is substantive JSON/Markdown equality excluding volatile metadata.

### P5 — Holm families are post hoc successful-comparison families

Severity: medium/low; central conclusions are robust to a conservative sensitivity.

The implementation applies Holm correction separately to:

1. the 12 successful phase-stratified comparisons, excluding the 4 planned pregame comparisons that are structurally inconclusive;
2. the 12 successful cross-phase contrasts, excluding the 12 planned pregame-involving contrasts.

That is defensible if the families were pre-specified as successful/inferential tests only, but the artifact language can also be read as planned-family control. Excluding structural zero-coverage tests is reasonable because they are not random tests; nevertheless, the family definition should be explicit because it changes adjusted p-values.

I recomputed a conservative unified Holm correction over all 24 successful inferential p-values from both families. Results:

- second innings, `cricket+market` vs `market-only`, Brier: raw `0.001999600079984003`, original Holm `0.021995600879824034`, unified Holm `0.04599080183963207`;
- second innings, `cricket+market` vs `market-only`, log loss: raw `0.0005998800239952009`, original Holm `0.007198560287942411`, unified Holm `0.014397120575884822`;
- first-vs-second-innings cricket+market log-loss contrast: raw `0.008398320335932814`, contrast-family Holm `0.09238152369526095`, unified Holm `0.17636472705458908`;
- all incremental-text comparisons remain Holm p `1.0`.

Thus the family-definition critique does not invalidate the central null or even the adverse cricket+market second-innings result. It does further weaken any temptation to interpret the raw cross-phase log-loss contrast as heterogeneity evidence.

### P6 — Match-cluster inference is appropriate but still assumption-heavy

Severity: low/medium; no observed implementation error.

The implementation correctly avoids treating intervals as independent: interval differences are averaged within match, bootstrap resamples match-level means, and sign-flip p-values operate on those match-level effects. This is materially better than interval-level inference and matches the report's claims.

The remaining assumptions are significant:

- only 40 match clusters support incremental-text comparisons and 43 support cricket+market comparisons;
- the percentile bootstrap assumes approximately independent exchangeable match clusters despite shared teams, venues, tournament stage, and temporal drift;
- the sign-flip test assumes symmetrically distributed effects under the null;
- the bootstrap resamples frozen held-out errors and does not refit model parameters, so it measures conditional score variability rather than full pipeline variability;
- random sign-flip p-values for clusters larger than 12 are Monte Carlo quantities with minimum resolution controlled by 5,000 replicates.

These assumptions are mostly disclosed. They mean the exact p-values should not be overinterpreted, especially the small cricket+market second-innings p-values. They do not create a positive incremental-text result.

### P7 — Tiny incremental-text mean signs are weighting-dependent

Severity: low; reinforces rather than undermines the null.

Under the pre-specified match-equal estimand, incremental-text effects are positive (worse) in each estimable phase:

| Phase | Brier mean difference | Log-loss mean difference |
|---|---:|---:|
| First innings | +0.0013936164080450624 | +0.0026614204036361417 |
| Innings break/mixed | +0.0026499217406187442 | +0.00460799582938477 |
| Second innings | +0.001434151466865418 | +0.0028085846427032685 |

Those exact values are internally consistent. However, they are tiny and not robust as a direction claim under other reasonable aggregations. Independent recomputation gives:

| Phase | Metric | Interval-weighted mean | Match-effect median | Positive match effects |
|---|---|---:|---:|---:|
| First innings | Brier | +0.0015685405919338205 | -0.0009140504112953129 | 20/40 |
| First innings | log loss | +0.0030143016531115614 | -0.002021650825236345 | 20/40 |
| Break/mixed | Brier | +0.0027479071125601395 | +0.0016624233453240514 | 22/40 |
| Break/mixed | log loss | +0.004902583864943328 | +0.003330607208938005 | 22/40 |
| Second innings | Brier | +0.00022328497825538853 | -0.0008111246712602452 | 19/40 |
| Second innings | log loss | -0.000014304859401278803 | -0.0014164093364103447 | 19/40 |

The central inferential result is null either way. The lesson is not that text is beneficial; it is that “adverse” is an estimand-specific descriptive sign for near-zero effects, not stable evidence of harm.

### P8 — Unknown phase labels were silently omitted; fixed here

Severity: low correctness defect, fixed. No frozen numerical output changes.

`build_phase_sensitivity_result_from_labels` computed `observed_phases` but only used it to decide whether to append `unclassified`. A label outside the recognized vocabulary was neither included nor rejected, so every row carrying that label would silently vanish from support, coverage, comparisons, and contrasts.

This contradicts the artifact's null/missingness preservation policy. The branch now raises `ValueError("unknown causal phase labels: ...")`, and `tests/test_phase_sensitivity.py::test_unknown_phase_labels_fail_instead_of_silently_dropping_rows` covers the regression. Existing frozen artifacts contain only recognized labels, so all frozen statistics remain unchanged.

### P9 — The compact panel is insufficient for independent causal-alignment audit

Severity: low; auditability limitation.

Each panel row contains match id, interval name, outcome, phase, and per-model probabilities. It intentionally omits interval start/end times, fold id, raw modality flags, market carry-forward status, cricket visibility, comment counts, and censoring provenance. This is compact and sufficient for regeneration of the stratified statistics, but not sufficient to independently audit causal alignment without rerunning the corpus replay.

The strong mitigation is that the corpus and replay code are frozen in the repository and the full refit exactly reproduces the panel. Still, the artifact should not be characterized as self-contained causal provenance. It is a derived prediction panel with reconciliation checks, not a complete point-in-time audit record.

## Negative audit results

These are explicit attempts to invalidate the implementation that did **not** produce a defect in the reviewed scope:

1. **Exact raw-corpus refit:** an offline `phase-sensitivity` refit on the reviewed base completed with `matches=71 folds=9 phase_comparisons=12 inconclusive=4`. All 2,123 `interval_predictions` rows exactly matched the frozen panel, and experiment-level `data_quality`, `folds`, `models`, `n_matches`, `warnings`, and `comparisons` matched exactly.
2. **Artifact-only regeneration:** `phase-sensitivity-from-artifact` completed successfully. Substantive phase JSON sections (`phase_support`, `coverage`, `comparisons`, `effect_contrasts`, `folds`, `data_quality`, `warnings`) matched the frozen phase artifact exactly; volatile timestamps/output paths differed as expected.
3. **Phase-label regeneration:** reconstructing evaluation matches from the raw corpus reproduced all artifact phase labels exactly. There were zero mismatches, zero artifact rows missing from evaluation, and zero evaluation rows missing from the artifact; total counts were exactly 86 pregame, 1,064 first innings, 139 break/mixed, and 834 second innings.
4. **Innings-break leakage check:** no raw flagged break chunk started before its recorded first-innings end. Mixed rows extending into the second innings are explicitly intended and are not evidence that future information was used before the interval boundary.
5. **Fold membership:** the 9 folds have 45 distinct, non-overlapping held-out test match ids. Reconstructed validation/test membership matched the embedded fold metadata exactly.
6. **Chronological contamination check under the declared proxy:** no train match had a terminal-ball/result-availability proxy at or after the evaluation-block start in any fold. This negative result is conditional on the proxy and does not overcome P2.
7. **Abstention semantics:** null probabilities are preserved in the artifact; paired comparisons intersect non-null model rows rather than imputing. Outcome mismatches in paired rows are explicitly rejected.
8. **Pooled reconciliation:** production reconciliation passed with zero errors. A deliberate +0.01 mutation to one `cricket+market` probability produced reconciliation errors in the recomputed pooled Brier/log-loss summaries, so the check is not vacuous.
9. **Central null robustness:** the six incremental-text inferential comparisons have raw p-values from `0.4621` to `0.6043` and Holm p `1.0`; no multiple-comparison sensitivity performed here makes them significant.
10. **Heterogeneity-null robustness:** after correction, no cross-phase effect contrast is significant in the implemented family or in the unified 24-test sensitivity.

## Numerical findings most relevant to interpretation

| Quantity | Value |
|---|---:|
| Pooled held-out prediction rows | 2,123 |
| Distinct held-out matches | 45 |
| Walk-forward folds | 9 |
| Incremental-text paired matches per estimable phase | 40 |
| Incremental-text paired intervals: first/break/second | 892 / 125 / 727 |
| Incremental-text joint coverage: first/break/second | 0.8383 / 0.8993 / 0.8717 |
| Cricket+market vs market second-innings Brier difference | +0.03714257182626181 |
| Cricket+market vs market second-innings log-loss difference | +0.11437320092825964 |
| Matches with zero incremental-text paired rows | 31, 32, 68, 69, 71 |
| Outcomes in excluded/included matches | 4 losses+1 win / 19 losses+21 wins |
| Innings-0 non-pregame rows in first-innings bucket | 77 (54 match 32, 21 match 60, 2 match 73) |

## Small regression fix included

- `src/ipl_sentiment_trading/eval/phase_sensitivity.py`: reject unrecognized causal phase labels instead of silently omitting rows.
- `tests/test_phase_sensitivity.py`: regression coverage for that failure mode.

No other source changes were made. No frozen `data/`, `archive/`, or `examples/` files were edited.

## Validation performed

Targeted validation before the full suite:

```text
.venv/bin/ruff check src/ipl_sentiment_trading/eval/phase_sensitivity.py tests/test_phase_sensitivity.py
All checks passed!

.venv/bin/pytest -q tests/test_phase_sensitivity.py -x
10 passed in 18.04s
```

Final offline validation:

```text
.venv/bin/ruff check src tests
All checks passed!

env -u TYPESAFE_API_KEY -u OPENAI_API_KEY -u ANTHROPIC_API_KEY PYTHON_DOTENV_DISABLED=1 .venv/bin/pytest -q
257 passed in 104.78s (0:01:44)
```

## Limits of this review

- I did not use external providers, live documentation, or network validation.
- I did not independently verify real-world match start times, bookmaker quote availability, or Reddit collection completeness; those remain frozen-corpus provenance limitations.
- The chronological fold audit uses the repository's documented terminal-ball/result-availability proxies. P2 shows why that is necessary but not sufficient evidence of real-world causal availability.
- The review validates internal reproducibility at the reviewed base. It does not prove that artifacts produced on earlier commits were generated under exactly the same code path, although the independent refit reproduced their substantive predictions exactly.
