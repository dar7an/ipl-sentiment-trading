# Integrated-evidence adversarial review — research-foundation branch

Date: 2026-12-02  
Reviewed base: `origin/devin/1796187718-research-foundation` at `2861b9a190e9a870488f442f6b8a3f31f2758c16`  
Reviewer branch: `devin/1796237135-adversarial-research-review`  
Scope delta: evidence and implementation integrated after the prior independent review at `fcd149affcd16e30de593fdea8a1d94239f5e274`, especially the causal team-strength sensitivity, corpus-wide simulated execution experiment, all-season Reddit benchmark census, research-summary endpoint/UI panel, and contamination-pilot remediation design.  
External calls: none. All validation was offline.

## Bottom line

The integrated branch is unusually explicit about negative and inconclusive evidence. I did not find a demonstrated causal inversion in the team-strength feature path, an arithmetic inconsistency in the execution per-match totals, or arithmetic inconsistency in the 730-row Reddit denominator. Nevertheless, the new evidence still contains methodological defects that prevent several strong interpretations:

1. The remediated contamination design still uses an invalid independence-derived within-fixture null while claiming fixture clustering as the inferential remedy. Its identified-prompt positive control is a necessary harness check but is not sensitivity evidence for detecting memorization in masked arms.
2. The all-season Reddit census is a benchmark-conditioned rediscovery probe, not de novo thread discovery. Its 13 “canonical” rows all carry `structure-validated-team-spine-missing`; the report and UI do not surface that decisive validation caveat.
3. The execution experiment's aggregate fill-rate-by-requested-stake is not a valid cross-profile execution comparison because rejected-before-sizing no-fills carry no requested stake while later sizing/capacity no-fills do. The zero-fill conservative conclusion is still supported by fill counts, but not by that stake-weighted ratio.
4. The UI initially mislabeled the 730-match all-season structural denominator as a “pilot denominator” and displayed a team-strength increment without citing the team-strength artifact. Those two unambiguous presentation defects are fixed on this branch.

No finding here turns the preserved negative results into positive results. The central frozen-corpus claims remain negative or inconclusive; the defects concern what can defensibly be inferred and how future evidence should be interpreted.

## Severity-ranked findings

| ID | Severity | Central evidence or presentation? | Finding |
|---|---|---|---|
| B1 | High | Future central evidence | Fixture-clustered contamination statistics still assume independence within a fixture when deriving the any-recovery null, so the claimed dependence remedy is mathematically incomplete. |
| B2 | Medium/high | Future central evidence | The identified-prompt positive control validates instruction/harness mechanics, not sensitivity to masked-arm memorization; using it as a pass gate can create false reassurance. |
| B3 | Medium | Central multi-season provenance evidence | Reddit benchmark rediscovery is benchmark-conditioned and all 13 canonical rows lack team-spine validation; “canonical/rediscovered” is stronger than the validation actually performed. |
| B4 | Medium | Central execution presentation | Fill-rate-by-requested-stake is an endogenous, inconsistently constructed denominator and is not a valid cross-profile participation metric. |
| B5 | Medium | UI/report presentation | The research UI/endpoint omitted decisive caveats and initially mislabeled/mis-cited artifacts; two unambiguous UI defects are fixed here, but interpretive omissions remain. |
| B6 | Low/medium | Reproducibility/auditability | Reddit census response bodies are not immutably retained, so later independent audit depends on derived rows and mutable archive behavior rather than frozen raw payloads. |
| B7 | Low | Team-strength evidence interpretation | Synthetic mutation tests support time orientation but are narrow; they do not validate real-feed timestamp quality, fallback behavior, no-result handling, or franchise-history operationalization. |

### B1 — Fixture clustering does not remove within-fixture dependence

Severity: high for future contamination evidence. This does not invalidate the preserved statement that the old real pilot is inconclusive; it invalidates the strength of the remedial pass/fail machinery.

The remediation says inferential decisions use “fixture-clustered any-recovery statistics” rather than question-level independent binomials (`src/ipl_sentiment_trading/research/experiment.py:533-536`). However `summarize_canaries` derives the fixture-level null as:

```python
fixture_null_rate = 1.0 - (1.0 - null_rate) ** questions_per_fixture
fixture_tail_p = binomial_upper_tail(fixture_count, fixture_null_rate, fixtures_with_recovery)
```

(`src/ipl_sentiment_trading/research/contamination.py:983-992`)

That formula is exactly the probability of at least one success among **independent** within-fixture questions. The design itself says alpha/beta canary questions within one fixture share evidence and are dependent (`experiment.py:704-713`). If the two questions are perfectly positively dependent, the any-recovery null is the single-question null, not `1-(1-p)^2`; if mutually exclusive under fixed marginal rates, it can be larger than the independence formula. Consequently the fixture tail probability is not a valid dependence-robust p-value. Collapsing Bernoulli outcomes to “any recovery” changes the estimand; it does not estimate or remove the unknown within-fixture joint distribution.

The cross-fixture exact binomial bound additionally assumes independent/exchangeable fixture clusters. The fixtures are purposively fixed rather than randomly sampled and share teams, authors, model behavior, prompt templates, and season structure. The report discloses this assumption, but still uses the resulting upper bound and tail probability as hard pass/fail gates (`experiment.py` decision logic and limitations at `:695-723`). Disclosure does not make the inference valid.

Concrete numerical illustration: with a one-question null of `1/11` and two dependent questions, the independence formula gives approximately `0.1736`; perfect positive dependence gives `0.0909`; maximal negative dependence can give approximately `0.1818`. These are materially different rejection tails.

A defensible remediation would need a pre-specified joint null model, permutation/rotation structure that preserves within-fixture dependence, or a clearly descriptive statistic with no inferential pass/fail label.

### B2 — Positive control is not a valid sensitivity control for memorization

Severity: medium/high for future central evidence.

The identified positive control tells the model that the evidence is explicitly identified and asks which named team is the first/second listed team (`contamination.py:638-663`). This is useful: it can catch broken option mapping, malformed manifests, provider non-compliance, or a model failing to read explicit evidence. Its own docstring correctly says it “does not prove that a masked-arm recovery came from memory rather than residual text” (`contamination.py:635-636`).

It is nevertheless used as “positive-control sensitivity” in the overall decision rules and described as necessary for a pass (`experiment.py:719-720`). The control measures performance on a much easier, explicitly identified task. It does not estimate the probability that the canary would detect subtle memorized identity knowledge in an anonymized or counterfactual prompt. Therefore:

- passing the control does not establish sensitivity of the masked-arm negative result;
- failing it does not necessarily mean the masked-arm canary is insensitive in the relevant way;
- treating it as a validation gate for memorization is a false positive-control interpretation.

This is not an argument to remove the control. It is an argument to relabel it as a harness/instruction-following control and to avoid making masked-arm pass/fail decisions depend on an unestablished sensitivity analogy.

### B3 — Reddit canonical/rediscovered claims are benchmark-conditioned and lack team-spine validation

Severity: medium. This affects central multi-season coverage/provenance evidence, but not the conservative statement that full-match coverage is absent.

The all-season targets are transcribed benchmark rows. `PilotThreadTarget.teams` defaults to empty (`reddit_census.py:109-115`), and `_target()` does not populate independently verified team pairs. The scan windows are deliberately narrow and “not independently verified scheduled start times” (`reddit_census.py:271-274`). The target rows also carry the benchmark thread id, author, and created time before scanning; examples show scan windows around known thread creation times (`reddit_census.py:440-494`).

Thus the 13/22 rediscovery result is conditional on already knowing where and when the benchmark thread should appear. It is useful evidence that Arctic Shift can return those benchmark threads under benchmark-conditioned probes. It is not evidence that a de novo discovery procedure would find opening/final threads across seasons, and it says little about discovery for the other 708 matches.

The selection machinery can validate structural title fields (`parse_match_thread_title`, `reddit_census.py:700-729`) and requires no contradictions plus a score threshold (`reddit_census.py:882-916`), but because the target team spine is empty, team validation is not independently applied. In the committed coverage rows, **all 13 canonical rows** have validation `structure-validated-team-spine-missing`. This is visible in the machine-readable rows but not surfaced as a headline caveat in the human census report, endpoint, or UI. “Canonical benchmark thread rediscovered” is therefore easy to overread as independently validated identity when the implemented validation is structural plus benchmark-ID agreement.

This does not mean the threads are wrong. The titles visibly name plausible teams, and conservative unvalidated rows are preserved. The defect is one of inferential scope and presentation: benchmark-conditioned retrieval plus missing team-spine validation should be explicit wherever 13/22 is quoted.

### B4 — Execution fill-rate-by-requested-stake is not comparable across profiles

Severity: medium for execution-economics presentation; low for the binary zero-fill conclusion.

The execution experiment correctly reports that the conservative profile has zero fills. That fact is supported directly by order status counts and per-match totals. The problematic metric is the aggregate “fill ratio/rate by requested stake.”

`propose_execution` computes `requested_stake` only after quote validity, executable edge, liquidity capacity, and account/exposure constraints have been evaluated. Early no-fill outcomes such as `stale-or-suspended-quote` carry no requested stake, while later no-fill outcomes such as `capacity-or-size-below-min-stake` do carry requested stake (`src/ipl_sentiment_trading/policy/decide.py:190-221`). Aggregation then sums requested stake over every proposal row and divides final filled stake by that sum (`src/ipl_sentiment_trading/execution/report.py:85-96`).

In the committed artifact this produces:

- instant: 550 proposals, 120 fills, requested stake `1129.7766`, filled stake `1127.5264`, fill ratio `0.9980`;
- conservative: 550 proposals, zero fills, requested stake only `6.3793`, filled stake `0`, fill ratio `0`.

The conservative denominator is tiny because 549 dominant no-fills were rejected before sizing as stale/suspended. The instant denominator is large because quotes passed validation often enough to size orders. The ratio therefore mixes two different conditional quantities: desired stake after surviving upstream execution gates versus filled stake after downstream lifecycle events. It is endogenous to the profile and cannot be interpreted as a common-denomination participation or implementation-shortfall metric.

The execution report is otherwise internally consistent: recomputing per-match sums offline reproduced 71 matches, 3423 intervals, 120 fills and realized PnL `-54.645424` for instant, and 3423 intervals, zero fills, and zero realized PnL for conservative. This finding does not rescue a positive execution result; it only narrows which numbers are defensible evidence. The robust evidence is order counts, reason counts, per-match PnL, and the paired bootstrap interval—not the stake-weighted fill ratio.

### B5 — Research-summary/UI presentation remains incomplete; two concrete defects fixed here

Severity: medium for presentation. The endpoint headline is broadly consistent with the artifacts, but several decisive caveats were omitted.

Concrete defects fixed on this branch:

1. `web/src/ResearchPanel.jsx` labeled the 730-match all-season structural denominator as “pilot denominator” even though the UI preferred `reddit_all_season_census` over the pilot census. This was a direct semantic mislabel. It now says “all-season structural denominator.”
2. The panel displayed the team-strength increment but did not cite the team-strength artifact in the evidence-artifact list. The endpoint now exposes `predictive.team_strength_artifact`, the UI cites it, and `tests/test_ui_api.py` covers the endpoint field.

Remaining interpretive omissions:

- The contamination summary points to the prior adversarial review and correctly says the real pilot is inconclusive, but it does not distinguish that remediation code/design exists while **no remediated provider-backed pilot evidence exists**. A reader can miss the difference between “design remediated” and “hypothesis resolved.”
- The UI quotes 13/22 benchmark rediscovery without the benchmark-conditioned scan caveat or `structure-validated-team-spine-missing` status.
- The panel reports zero conservative fills but not the fill-ratio denominator problem in B4.
- “Ordering: boundary-contiguous; unknowable” is accurate only in the scoped timing-estimand sense; it should not be generalized to mean all causal ordering in the corpus is unknowable.

These are presentation/interpretation defects, not evidence that the headline negative claim is false.

### B6 — Census response auditability is weaker than the immutable-artifact language implies

Severity: low/medium for reproducibility.

`ArcticShiftProbe` stores endpoint, parameters, status, byte size, and response hash (`reddit_census.py:130-155`), while the raw response body is not retained in the compact committed census artifact. Candidate rows do retain selected metadata and per-candidate payload hashes, but they are derived objects rather than immutable raw response bodies.

Because Arctic Shift/Reddit metadata is mutable and heterogeneous, a later auditor cannot independently re-parse the exact returned payload from the committed artifact. They can verify internal consistency of the derived rows and hashes but cannot reconstruct all non-retained fields or test alternate parsers against the original responses. This may be a deliberate licensing/size tradeoff, and the report does disclose mutable metadata. It is still a reproducibility limitation that should be explicit when the census is cited as provenance evidence.

### B7 — Team-strength leakage evidence is supportive but narrow

Severity: low for current artifact interpretation.

I did not find an active causal inversion in the implementation. Feature construction filters observations with `result_available_time < cutoff`, and mutation tests verify current/future match result changes do not alter target features in a synthetic chain. Null early-season rates are represented through explicit missingness rather than zero-filled performance. The artifact reports zero availability-fallback matches.

However the leakage evidence is narrower than the phrase “leakage mutation tests passed” may suggest:

- the mutation fixtures are small synthetic chains, not the real corpus;
- they do not test timestamp nonmonotonicity or late corrections in real feed rows;
- they do not test the fallback path because the real artifact has no fallback rows;
- they do not validate that franchise-level win/run-rate proxies are meaningful team strength in the presence of missing playing XIs;
- they do not validate no-result handling beyond the implementation's explicit winner filter.

These are limitations of assurance, not observed leakage. The central team-strength result remains unfavorable/null: team-strength-only match-mean Brier/log loss `0.2558/0.7055`; adding team strength to cricket+market worsened mean Brier by `+0.0056` with CI `[-0.0141,+0.0283]` and Holm p `1.0`.

## Negative audit results

These are attempts to invalidate the newly integrated evidence that did **not** produce a defect in the reviewed scope:

1. **Team-strength temporal eligibility:** I did not find current- or future-match results entering the target feature row in the implementation path. The eligibility comparison is strict (`result_available_time < cutoff`), and mutation tests cover current/future winner plus run-total perturbations.
2. **Team-strength missingness arithmetic:** the committed artifact's missingness groups sum to all 71 matches: 5 both-missing + 0 exactly-one-missing + 66 complete = 71. The first five missing rows are consistent with early-season teams having no prior team-specific observations, not by itself evidence of leakage.
3. **Team-strength negative result preservation:** the artifact does not hide the null incremental result. Both team-strength increment comparisons are slightly positive (worse) with intervals crossing zero and Holm p `1.0`.
4. **Execution input equivalence:** the artifact checks 71/71 paired matches with no cricket/market/sentiment/signal mismatches. I did not find evidence that instant and conservative runs used different replay inputs.
5. **Execution arithmetic:** recomputing committed per-match rows reproduced aggregate matches, intervals, fill counts, and realized PnL exactly within floating-point tolerance for both profiles.
6. **Execution negative result preservation:** the artifact reports the least-friction instant mean PnL as negative and the conservative profile as zero fills; it does not convert these into a positive trading claim.
7. **Execution state-machine causality:** pending orders activate only at later interval-end processing; cancellation paths for suspension, unsupported activation price, existing exposure, insufficient cash, and capacity are explicit. I did not find same-interval instant fill behavior in the positive-latency conservative path.
8. **Reddit denominator arithmetic:** the structural denominator sums to 730 rows (60 per season for 2016-2021 and 74 per season for 2022-2026). The committed coverage rows exactly match the summary counts: 13 canonical, 7 unvalidated, 2 scan-failed, 708 not scanned.
9. **Reddit conservative missingness:** candidates that fail validation are preserved as unvalidated rather than silently dropped or promoted. The 708 unscanned rows are explicit rather than implicitly treated as absent.
10. **Immutable pilot boundary:** the remediation does not rewrite or re-score the frozen prior pilot artifact. The endpoint continues to report contamination as inconclusive.

These negative audits are scoped to internal consistency and offline implementation. They do not validate external archive availability, real bookmaker timestamp truth, real Reddit collection completeness, or real-world execution feasibility.

## Numerical/report consistency checks performed

- Recovered committed execution totals from per-match rows: instant `71` matches, `3423` intervals, `120` fills, total realized PnL `-54.645424`; conservative `71` matches, `3423` intervals, `0` fills, total realized PnL `0`.
- Recovered census coverage state counts from `reddit-thread-coverage.jsonl` and matched them to `reddit-thread-census-summary.json` exactly.
- Recovered team-strength fold structure: 9 folds and 45 unique held-out test match rows with no duplicated test match across folds.
- Recovered team-strength missingness total: all 71 matches accounted for exactly once.

## Branch changes made in this review

Small unambiguous presentation correctness fixes only:

- exposed `predictive.team_strength_artifact` in `src/ipl_sentiment_trading/research/summary.py` and included it in the UI artifact list;
- relabeled the all-season denominator in `web/src/ResearchPanel.jsx`;
- added endpoint regression coverage in `tests/test_ui_api.py`.

No README, ledger, frozen `data/`, `archive/`, or `examples/` files were edited. No PR was opened.

## Validation

- `.venv/bin/ruff check src tests`: passed.
- `.venv/bin/pytest -q`: `237 passed in 66.43s`.
- Focused endpoint regression: `5 passed in 1.35s` for `tests/test_ui_api.py`.
- `cd web && npm run build`: passed (`vite build`, 35 modules transformed).

## Limitations of this review

- I did not make external provider, Reddit, Arctic Shift, bookmaker, or network calls; external provenance remains unverified.
- I did not rerun the full expensive walk-forward or execution artifact generation; numerical checks were targeted internal-consistency reproductions plus the offline test suite.
- I did not test the web UI interactively in a browser. The UI change is small and covered indirectly by endpoint regression plus any build check reported above.
- I reviewed the remediation design, but no new provider-backed contamination pilot exists to evaluate. All contamination findings concern future evidentiary validity, not new empirical evidence of memorization.
