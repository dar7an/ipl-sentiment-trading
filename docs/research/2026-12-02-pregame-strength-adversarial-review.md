# Adversarial review: multi-season pregame cricket-strength baseline

Date: 2026-12-02  
Base reviewed: `origin/devin/1796187718-research-foundation` at `f21d6cf5b6007072ab874f505a071849cda8d9cc`  
Reviewer role: independent adversarial quantitative review; offline only

## Bottom line

The claimed empirical scale is reproducible: 1,243 archive matches, 1,234 decisive and 9 no-result rows, 1,142 evaluated rows after burn-in, of which **1,133 are decisive scored rows**. The Holm-null conclusion also survives this audit and the regression fixes: all 12 causal paired comparisons still have Holm-adjusted `p=1.0`.

I did find one genuine causal-ordering defect. Two Cricsheet matches list two dates, but the original implementation assigned them to their first date. In one case (`734043`, 2014-05-27/28) that made the full match outcome and delivery state available to another match on 2014-05-28 even though the archive lacks completion times proving that it had finished. This contradicted the conservative causal labeling, although its numerical effect was minute and did not change the null. I fixed it by making multi-date matches available only on the last listed date.

The artifacts are substantively reproducible offline, but not byte-for-byte reproducible for the JSON artifact because `generated_at` changes. Feature and prediction JSONL gzip payloads reproduced exactly for the pre-fix implementation. After the fixes, all compressed artifacts and all 59 artifact-index entries validate offline.

The negative result should not be read as “pregame cricket strength has no signal.” It is narrower: these particular simple, heavily constrained structural feature packages did not significantly improve on an expanding near-coin-flip intercept in this walk-forward evaluation. Same-day exclusion, stale lagged rosters, untuned fixed model settings, crude player-proxy semantics, and limited power all leave room for a better pregame model.

## Severity-ranked findings

| Severity | ID | Type | Finding | Effect on the empirical conclusion |
|---|---|---|---|---|
| Critical | — | — | None found. | — |
| High | H1 | Correctness/causal ordering, fixed | Multi-date Cricsheet matches were ordered by first listed date rather than conservative completion/availability date. Two archive matches list two dates. For `734043` (2014-05-27/28), the next-day match `734045` was eligible to use state from a match not proven complete. | Could in principle invalidate causal labeling. Actual numerical effect was minute: 6 feature rows changed causal features; player-model probabilities changed in 782 rows through later coefficient refits, with maximum absolute probability change about 0.00154, while model Brier changed only about `1.6e-6`. Scope, folds, and every Holm conclusion were unchanged. Fixed and regression-tested. |
| High | H2 | Construct/causal provenance | The immutable zip is a retrospectively revised rolling snapshot, not point-in-time history. All 1,243 JSON members share zip timestamp `2026-11-03 18:10:28`; revisions are 2-5. The implementation correctly discloses this, but “causal” still means structural ordering inside this snapshot, not proof of contemporaneous public availability. | Does not invalidate the arithmetic null, but sharply limits causal and pregame interpretation. |
| Medium | M1 | Construct/model specification | The evaluated feature packages are simple and fixed, not evidence-optimizing. A post hoc diagnostic univariate lagged batting-strike-rate model using the pre-fix rows/blocks had mean Brier difference `-0.0008888` versus intercept with raw sign-flip `p=0.0756`, compared with fixed-artifact `player_lagged` difference `-0.0002090`, `p=0.8080`. This diagnostic is not significant, but it shows that the published null is sensitive to feature packaging and power. | Does not overturn the Holm-null. It does refute any broader interpretation that structural data demonstrably contain no predictive signal. |
| Medium | M2 | Construct/roster validity | Lagged rosters can be extremely stale: 135 team-match roster references were at least 250 days old, maximum 1,055 days. Official player lists are not pure XIs: 551 team lists had 12 names and 6 had 13; 1,206 of 27,909 roster entries had no parsed batting/bowling performance. Every listed player receives an involvement regardless of actual use. | Makes the player-strength null conservative and narrow; it is not evidence against a real-time squad/availability model. |
| Medium | M3 | Construct/information loss | 592 of 1,243 rows (47.6%) occur on multi-match dates, and same-day matches are never used in one another's history because exact times are absent. | Conservative anti-leakage behavior, but it discards substantial legitimate afternoon-to-evening information and can bias toward null. |
| Medium | M4 | Inference construct | Match-level bootstrap/sign-flip inference assumes approximately independent matches and exchangeable sign symmetry. Shared teams, players, seasons, venues, tournament selection, and a fixed fitted-model sequence violate strict independence. These assumptions are disclosed. | Important uncertainty caveat. It does not appear to hide significance here: raw p-values are far from zero for all predeclared causal comparisons. |
| Low | L1 | Correctness/reporting, fixed | The markdown verdict logic could have masked a statistically significant improvement if another comparison in the family was merely null, because it tested whether the null-results list was non-empty rather than whether any improvement existed. This did not affect the current all-null artifact. | No effect on current conclusions. Fixed and regression-tested. |
| Low | L2 | Franchise construct | Canonicalization consolidates historical renames: Delhi Daredevils→Delhi Capitals, Kings XI Punjab→Punjab Kings, Royal Challengers Bangalore→Bengaluru, and the two Rising Pune spellings. That is a defensible franchise-continuity decision but was not explicit in the experiment report. Treating all 19 raw spellings as separate franchises in a sensitivity still produced Holm `p=1.0` everywhere. | Canonicalization does not explain away the null. |
| Low | L3 | No-result/run-rate construct | Nine no-result rows are preserved and unscored, as claimed, but their partial deliveries affect run-rate/player states. Several are one-innings matches, creating asymmetric exposure for the team that did not bat. This is disclosed as observed prior play but is a noisy proxy rather than official net run rate. | At most nine upstream matches; unlikely to be material. Not leakage because the play is prior. |
| Low | L4 | Super-over construct | Sixteen tie/eliminator rows count as decisive, while 175 super-over deliveries are excluded from performance/team scoring aggregates. Thus outcome includes a tiebreaker whose delivery performance is omitted. | Defensible proxy choice and disclosed in part, but a construct mismatch; too few rows to explain the null. |
| Low | L5 | Reporting transparency | The markdown comparison table omits paired `n`, which matters because `team_identity` covers only 1,099 of 1,133 scored rows. The JSON does contain `n_matches`. | No numerical defect; readers may overinterpret unpaired score tables. |
| Low | L6 | Reproducibility provenance | `generated_at` makes exact byte-level regeneration of the JSON artifact impossible by design. The JSON is otherwise substantively reproducible; feature/prediction payloads reproduced byte-for-byte for the pre-fix implementation. | Minor reproducibility limitation, not numerical drift. |

## Explicit negative audits

| Audit | Result |
|---|---|
| Immutable zip integrity | SHA-256 exactly `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`; 5,214,168 bytes; 1,245 zip members; 1,243 JSON files; `ZipFile.testzip()` returned `None`. |
| Artifact-index integrity after regeneration | `verify_artifact_index`: 59 entries, 59 valid, `valid=True`, 0 errors, offline only. |
| Compressed artifact integrity after regeneration | JSON, feature-panel, and prediction gzip artifacts all validate against sidecars. Post-fix compressed SHA-256 values: JSON `11c69517459aaacfa46ea565ba55750f86271ddc1aa4a71439a731d3e814ccce`; feature panel `fdb730fe27a19e075a68c5a808379462bfacd43ef074aafcb2ffe030696b43c7`; predictions `2d5abc632e54b4ece9468331051bb5444ddf704fe69b154093bd3a7832b56222`. |
| Pre-fix artifact reproduction | The offline runner reproduced the committed feature panel and predictions byte-for-byte, including gzip bytes. JSON differed only in `generated_at`; after removing that field the complete JSON artifact was exactly equal. Report markdown likewise matched except the generated line. |
| Claimed row counts | Reproduced exactly: 1,243 archive rows, 1,234 decisive, 9 no-result, 1,142 evaluated rows, 1,133 decisive scored rows, 9 preserved unscored no-results, 101 burn-in rows, 29 folds. |
| Chronological ordering | Feature rows were unique and nondecreasing by date; lagged roster references had zero same/future-date violations under the reviewed first-date semantics. Fold train counts exactly matched independently recomputed numbers of rows strictly before each block start; all evaluation rows belonged to their assigned blocks. |
| Multi-date parsing | Defect found rather than cleared: `734043` (`2014-05-27`, `2014-05-28`) and `1082648` (`2017-05-17`, `2017-05-18`) were originally assigned to their first dates. Fixed to last-date availability. |
| Target-field leakage | Causal feature keys contain no target-roster or toss fields. Synthetic mutation tests cover target outcome/deliveries/roster/toss invariance. Target metadata remains in the row payload for evaluation but outside `causal_features`; roster and toss use is explicitly confined to noncausal scenarios. |
| Same-day exclusion | The implementation batches all feature construction before any same-date state update. No invented within-day ordering was found. This is conservative, not leaky. |
| Season boundaries | 19 season labels and 18 Elo boundary regressions reproduce. Labels are structurally consistent within dates; split labels such as `2009/10` and `2020/21` are handled by label rather than calendar year. |
| Outcome/no-result handling | Independent direct zip check found 1,234 decisive rows, 9 explicit no-results, and 16 tie/eliminator rows. Team ordering and outcome orientation matched direct payload parsing for every row: 0 errors. |
| Structural delivery/team-total aggregation | Independent recomputation over all payloads matched production per-team runs/legal balls and delivery counts with 0 mismatches. Aggregate non-super-over deliveries: 295,557; super-over deliveries: 175. |
| Team canonicalization | 19 raw team spellings map to 15 canonical franchises. No merging of distinct defunct franchises was found: Deccan Chargers, Kochi Tuskers Kerala, Pune Warriors, Gujarat Lions, and Gujarat Titans remain distinct. |
| Franchise-rename sensitivity | Treating all 19 raw spellings as separate entities still yielded all Holm `p=1.0`. In that sensitivity, `player_lagged` versus intercept Brier difference was `-0.0002789` (raw `p=0.7592`); primary fixed canonical result was `-0.0002090` (raw `p=0.8080`). |
| Player identity internal consistency | 0 unresolved player-list entries and 0 unresolved delivery names. No delivery performer was absent from the official players list. 811 display names mapped to 809 IDs; one display name (`Harmeet Singh`) maps to two IDs and three IDs have multiple display names, so external identity validation remains impossible offline. |
| Logistic implementation | Newton implementation passed a finite-difference stationary check (gradient magnitude about `1e-11`) on a strong monotone synthetic signal and learned the correct orientation. Missingness uses train-fold mean imputation plus missingness indicators; intercept is unpenalized and other coefficients ridge-penalized. No implementation inversion found. |
| Probability orientation | Direct independent winner/team-order audit had 0 errors across all rows. The estimand is consistently “alphabetically first canonical team wins.” |
| Paired comparison alignment | Independent recomputation from the prediction panel exactly reproduced all 12 mean paired differences and paired counts (1,099 or 1,133 as applicable). Outcome mismatches: none. |
| Bootstrap/sign-flip/Holm implementation | Percentile bootstrap resamples match-level values; Monte Carlo sign-flip uses the standard plus-one correction; exact enumeration is used for tiny clusters; Holm adjustment is correct step-down with running maxima. No implementation error found. The assumptions remain approximate as noted in M4. |
| Calibration interpretation | Calibration bins are descriptive, omit empty bins in the report, and carry instability caveats. No overclaim of binomial independence was found. Extreme bins are sparse. |
| Burn-in/fold-refit leakage | No leakage found. Models are fit once per block using strictly earlier availability dates; feature state updating inside the block is itself prior-date causal. First fit used 101 decisive rows because same-day batching prevents stopping exactly at 100. |
| Compressed reproduction after fix | Post-fix output reproduced the fixed implementation exactly in a temporary output directory before committed artifacts were regenerated. |

## Numerical robustness after the availability-date fix

Positive differences mean the first model is worse than the reference.

| Comparison | Metric | n | Mean difference | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|
| team_identity vs intercept | Brier | 1,099 | +0.001246 | 0.3405 | 1.0000 |
| team_identity vs intercept | log loss | 1,099 | +0.002645 | 0.3217 | 1.0000 |
| team_elo_result vs intercept | Brier | 1,133 | +0.000393 | 0.6335 | 1.0000 |
| team_elo_result vs intercept | log loss | 1,133 | +0.001232 | 0.6005 | 1.0000 |
| player_lagged vs intercept | Brier | 1,133 | -0.000209 | 0.8080 | 1.0000 |
| player_lagged vs intercept | log loss | 1,133 | -0.000374 | 0.8288 | 1.0000 |
| team_plus_player vs intercept | Brier | 1,133 | +0.000471 | 0.6913 | 1.0000 |
| team_plus_player vs intercept | log loss | 1,133 | +0.001368 | 0.6089 | 1.0000 |
| team_plus_player vs team_identity | Brier | 1,099 | -0.001303 | 0.2669 | 1.0000 |
| team_plus_player vs team_identity | log loss | 1,099 | -0.002682 | 0.2631 | 1.0000 |
| team_plus_player vs team_elo_result | Brier | 1,133 | +0.000077 | 0.9092 | 1.0000 |
| team_plus_player vs team_elo_result | log loss | 1,133 | +0.000136 | 0.9194 | 1.0000 |

The negative sign for `player_lagged` and for `team_plus_player` versus `team_identity` means slight improvement, but uncertainty intervals include material harm and benefit, and the raw p-values are far from significance even before Holm correction.

## Wording assessment

The primary artifact wording is mostly careful: it says the statistics “did not show” robust significant improvement, disclaims market-efficiency implications, labels roster/toss scenarios non-causal, and discloses snapshot revision, same-day, proxy-rating, independence, and structural-baseline limitations. It does **not** overclaim proof of no effect.

Two caveats should nevertheless govern interpretation:

1. “Negative result” is not evidence of absence. Confidence intervals are narrow in absolute proper-score units but the estimand is a tiny incremental predictive difference; the study is not powered/designed to rule out all economically or scientifically useful pregame signal.
2. “Causal” is structural ordering inside an immutable revised snapshot. Even after the availability-date fix, it is not proof of point-in-time public visibility or exact pregame publication time.

## Regression fixes made

1. `src/ipl_sentiment_trading/eval/pregame_strength.py`: multi-date matches now use conservative last-listed-date availability for ordering, feature state, roster recency, fold membership, and evaluation rows. Rows preserve both first listed `date` and derived `availability_date`; structural/player first-date consistency is fail-closed.
2. `tests/test_pregame_strength.py`: added a regression test proving a match spanning two dates is not history for another match on its intermediate/last date.
3. `src/ipl_sentiment_trading/research/pregame_strength_experiment.py`: primary verdict logic now directly detects significant improvements rather than inferring the verdict from a non-empty null-results list.
4. Regenerated the experiment artifacts and artifact index after the causal-ordering fix.

No `README.md`, `docs/research/RESEARCH_LEDGER.md`, frozen `data/`, `archive/`, or `examples/` files were edited. No PR was opened or merged.

## Validation

- `.venv/bin/ruff check src tests`: passed.
- `.venv/bin/pytest -q`: **297 passed in 80.38s**.
- Offline reproduction command run with default settings; no network access used.
- Artifact-index validation: 59/59 entries valid after regeneration.

## Remaining limitations

- Exact start/end and publication times are unavailable offline; the last-listed-date rule is conservative, not a proof of actual completion ordering.
- Cricsheet revision history, player-registry authority, franchise continuity metadata, injury/auction/squad availability, venue/home context, odds, and sentiment are outside the immutable offline evidence.
- The fixed diagnostic sensitivities in this review are post hoc robustness probes, not new predeclared experiments.
- Artifact JSON does not serialize fitted coefficients, so exact coefficient-level audit requires rerunning the implementation rather than inspecting the artifact alone.
