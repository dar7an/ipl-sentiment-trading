# IPL sentiment research ledger

This file is the running memory of the research project. It records what we believe, what we tested, what failed, and what remains unknown. Update it whenever an experiment, data decision, or architectural decision changes the evidence. The standing analysis plan is in [`EXPERIMENT_PROTOCOL.md`](EXPERIMENT_PROTOCOL.md).

## The question

Does crowd sentiment add useful information after accounting for cricket state, player and team strength, and market prices?

A careful negative answer is a success. A positive answer must survive held-out matches, realistic timing, and independent review.

## Standing rules

1. Frozen source files are evidence, not material to edit. Repairs and exclusions belong in versioned derived data with a visible reason.
2. A replay may use only information verifiably available at the decision time.
3. Missing data is a result. It must not be silently filled with synthetic data.
4. Forecast quality and paper-trading economics are separate questions.
5. Every negative, null, and failed experiment stays in the register.
6. The unit of statistical evidence is the match, not the interval. Intervals inside one match are highly correlated.
7. LLM outputs are not trusted as independent historical evidence until outcome-contamination controls pass.

## Current evidence baseline — frozen IPL 2024 corpus

Measured with `ipl-analyze audit-data` on 2026-12-02:

- 71 match files are present. Ids 63, 66, and 70 have no files because independent denominator validation corroborates them as zero-ball abandonments, not as recoverable ball-by-ball omissions.
- 3,423 intervals, 567,567 comments, 3,122 odds snapshots, and 17,103 ball-feed rows.
- 30,289 stored comments (5.337%) are outside their assigned half-open interval window.
- Matches 32 and 68 are severely malformed: almost all comments are concentrated after the final window boundary. Match 68 has 27,089 excluded comments; match 32 has 3,176.
- Matches 69 and 71 have no comments.
- Every match lacks playing-XI data.
- All 3,122 boundary quotes are defined by bookmaker `last_update` values that the archived capture only observed later. The archive cannot prove those exact prices were visible at the decision boundary. Median archived snapshot lag was 42 seconds; maximum was 882 seconds.
- Archived bookmaker identity is inconsistent: FanDuel for 66 matches, DraftKings for matches 10, 36, 52, 60, and 62.
- Match 31's odds file is for the wrong match: all 51 stored snapshots price Delhi Capitals vs Gujarat Titans rather than Kolkata Knight Riders vs Rajasthan Royals.
- Ball timestamps are not monotonic in the stored feed: 94 adjacent inversions and 5 duplicate timestamps in reconstructed delivery order. Under a conservative causal-prefix reading, 1,975 balls are delayed because an earlier ball in the delivery sequence has a later update time; the maximum such ambiguity is 1,234.2 minutes.
- Timestamps are naive local wall-clock values. Reddit text and upvotes were collected retrospectively, so the upvotes are not point-in-time evidence.

Consequence: the frozen corpus is a development and sabotage-test corpus. It is not yet a confirmatory dataset.

## Decisions already made

### 2026-12-02 — Quarantine impossible comment timing at replay time

Decision: comments outside their assigned half-open interval window are excluded from replay inputs and counted as `excluded_comments`. Raw files remain unchanged.

Reason: using a future-dated comment violates the decision cutoff. Because the cause of the timestamp mismatch is unresolved, silently repairing dates would be worse.

Status: implemented in the replay pipeline and tested on match 68.

### 2026-12-02 — Remove retrospective upvotes from default inference

Decision: candidate selection, Jev prompt text, and aggregation weights ignore upvotes by default. `--use-upvotes` remains only as an explicit legacy replication mode.

Reason: the stored vote counts were fetched after the matches. They encode later attention and outcomes, not what a fan or model could see live.

Status: implemented. This intentionally changes historical outputs.

### 2026-12-02 — Make the Jev trade gate explicit

Decision: the trade gate is off unless `--trade-gate` / `trade_gate=True` is selected.

Reason: the gate is an intervention, not part of the forecasting model. It also used to run implicitly when API keys existed, making VADER runs provider-dependent and compromising controlled comparisons.

Status: implemented. Gate-on/gate-off must be reported as separate configurations in future experiments.


### 2026-12-02 — Preserve ball order with a causal-prefix cutoff

Decision: the replay reconstructs innings and legal-delivery order rather than sorting balls by timestamp or trusting correction-row file position. A ball enters only when every earlier ball in the sequence is available at the decision boundary.

Reason: Sportmonks `updated_at` is an update time, not a proven delivery time, and some corrections arrive hours later or are appended after later overs. Sorting only by that field can reorder innings, while trusting file position can apply later overs before missing earlier deliveries. The conservative rule exposes missingness instead of pretending the alignment is exact.

Status: implemented. Match 74 still uses all 184 balls; match 48 now places the late 18th-over correction rows before over 19 and uses all rows by the final boundary; match 16 uses only 38 of 244 because a single early correction timestamp makes the later causal sequence unavailable at match-time cutoffs.

### 2026-12-02 — Adopt a provenance-first season-panel contract

Decision: multi-season construction must start from explicit denominators, source manifests, immutable raw artifacts, retrieval-versus-event timestamps, field-level temporal provenance, additive quarantine decisions, and typed missingness records. Absence is never zero, and no missing odds/comment/score/statistic may be manufactured.

Reason: the 2024 corpus showed that file presence and later convenience fields are not evidence of point-in-time availability. The first prototype and source feasibility matrix are in [`PROVENANCE_ARCHITECTURE_PROTOTYPE.md`](PROVENANCE_ARCHITECTURE_PROTOTYPE.md).

Status: implemented as an additive architecture prototype. It is not yet an empirical multi-season dataset. Cricsheet structure is verified for all eleven requested seasons, but it lacks ball wall-clock times; Betfair IPL coverage and Reddit thread/provenance mapping remain unresolved.

### 2026-12-02 — Keep predictive evaluation match-level and walk-forward

Decision: the first leak-safe evaluation framework treats the match as the statistical unit, validates outcome-like feature leakage, creates chronological train/validation/test and expanding walk-forward folds, reports paired Brier/log-loss differences with match-cluster uncertainty, tracks coverage/abstention, applies Holm control for multiple comparisons, and keeps calibrated market-only as a distinct control.

Reason: interval rows inside a match are correlated, raw-market improvement can reflect recalibration rather than new information, and economically motivated trading fields must not contaminate predictive evaluation.

Status: implemented as a framework prototype in `ipl_sentiment_trading.eval`; details are in [`LEAK_SAFE_EVALUATION_FRAMEWORK.md`](LEAK_SAFE_EVALUATION_FRAMEWORK.md). No confirmatory IPL experiment has yet been run with it.

### 2026-12-02 — Censor post-completion and not-yet-known outcomes

Decision: terminal intervals ending at or after the terminal canonical delivery's update time are removed from predictive scoring as post-completion prediction occasions, with the count preserved in source notes. Walk-forward training may use a match outcome only when its result was available before the evaluation block began.

Reason: a forecast made after the match has ended is not a prediction, and overlapping matches can otherwise leak future results into fitted coefficients. The terminal timestamp remains a proxy because exact completion time is not stored and correction timestamps can be late.

Status: implemented in the evaluation adapter and walk-forward splitter. Match 44 now censors three terminal intervals rather than retaining post-result rows; matches with irreducibly inconsistent date alignment remain a corpus-quality limitation.

### 2026-12-02 — Separate forecast probability from executable paper price

Decision: simulated execution now has explicit conservative assumptions for decision latency, effective quote age, price cost, minimum post-cost edge, capacity, suspension/missingness, partial fills, and no-fill outcomes. The instant no-added-cost mode remains only as a labeled legacy baseline. No real-money execution exists.

Reason: a forecast probability is not a tradable price. Instant unlimited fills at displayed odds would overstate implementability even if the forecast were correct.

Status: implemented in `ipl_sentiment_trading.execution`; details and limitations are in [`SIMULATED_EXECUTION_WORKBENCH.md`](SIMULATED_EXECUTION_WORKBENCH.md). The assumptions are scenario controls, not calibrated microstructure measurements.

### 2026-12-02 — Treat existing performance numbers as exploratory only

Decision: no Brier improvement, paper PnL, veto example, or final-match narrative from the current corpus may be presented as evidence of predictive advantage.

Reason: point-in-time violations, retrospective metadata, missing provenance, in-sample evaluation, and unrealistic execution assumptions affect the entire measurement chain.

Status: standing decision.

## Hypothesis register

| ID | Hypothesis | Status | Evidence so far |
|---|---|---|---|
| H1 | Market prices already capture most publicly visible match-state information. | Supported descriptively in frozen 2024 sabotage corpus, unresolved generally | Raw market-only outperformed simple cricket/text baselines in terminal-censored walk-forward evaluation, but quote provenance remains unverified. |
| H2 | Crowd sentiment mostly reacts to wickets, boundaries, and score changes rather than leading them. | Tested in frozen 2024; timing inconclusive | Corrected lead/lag scan found same-interval and reaction-direction associations but no statistically defensible evidence that sentiment leads; boundary-contiguous data cannot establish exact ordering. |
| H3 | Text sentiment adds predictive information beyond market + cricket state in specific high-uncertainty situations. | Exploratory null in frozen 2024; unresolved | Incremental VADER-text differences were near zero with intervals including zero; compromised corpus and simple features prevent a general rejection. |
| H4 | Jev is better than VADER at support/stance attribution, especially sarcasm and cricket language. | Untested | Agreement metrics are not accuracy. Needs blinded labels. |
| H5 | Any apparent sentiment edge is strongest when markets are stale or uncertain. | Untested | Requires valid quote age and execution data. |
| H6 | LLM historical-memory contamination materially changes Jev decisions. | Pilot inconclusive; broader effect unresolved | A 70-call frozen-comment Jev pilot produced zero hard-argmax identity recoveries, but independent adversarial review found explicit residual team clues, incomplete/circular residual detection, probability-mass identity signal, dependent canary trials, and no positive control. The pilot neither proves nor rules out memorization. |
| H7 | Upvote-weighted crowd signals outperform unweighted text volume/stance. | Rejected for frozen 2024 as primary evidence | Stored upvotes are retrospective. A future point-in-time dataset could reopen this. |

### 2026-12-02 — Separate text extraction from market/cricket context

Decision: Jev comment attribution defaults to a separated text-only extraction call, with market/cricket judgments isolated in a second context-only call. `text_only` is available for stricter extraction; `legacy_joint` is retained only as an explicitly labeled replication/contamination arm.

Reason: otherwise supposedly incremental text features can circularly reuse the cricket state and market prices they are meant to outperform. Prompt freezing, anonymization, counterfactual identities, canaries, provider metadata, and uncertainty-aware lead/lag utilities are implemented as offline-testable controls.

Status: offline experiment harness operational and a bounded real-model pilot has run. Independent red-team review forced pre-call prompt validation, manifest-bound replay, replicate-aware replay, and unified prompt hashing; operational controls now include evidence-gated context questions, point-in-time context prompts, guessing-aware canary scoring, residual-term stratification, conservative/aggressive anonymization arms, redacted raw-response capture, exact replay, and explicit pass/fail/inconclusive rules. Independent adversarial review invalidated interpreting that pilot as a pass: direct identity leakage remained, residual detection was circular, hard-choice scoring ignored correct-team probability mass, canary trials were dependent, and no positive control measured sensitivity. Remaining gaps therefore include canary validity, residual identity clues, masking meaning loss, underdetermined context-only judgments, provider nondeterminism, and audit coverage limits. See [`LLM_CONTAMINATION_CONTROLS.md`](LLM_CONTAMINATION_CONTROLS.md) and [`LLM_CONTAMINATION_RED_TEAM.md`](LLM_CONTAMINATION_RED_TEAM.md).

### 2026-12-02 — Adversarial remediation of temporal and attribution defects

Decision: strict `< t` availability is now enforced for market snapshots and ball updates; provenance `core_ready` requires explicit sufficiency thresholds rather than mere presence; Jev team attribution uses probability mass; one-match uncertainty intervals are not estimable; sizing uses marked equity; cross-innings correction rows are grouped with their owning innings.

Reason: independent adversarial review showed that simultaneous timestamps dominated the frozen corpus and that several implementation details contradicted the written research protocol.

Status: critical and high-severity findings fixed. Follow-up review also bound frozen prompts to exact model/request structures, preserved choice-option order in hashes, included sufficiency thresholds in provenance lineage, and extended result-token scanning across feature values. Latency-delayed simulated fills now use a pending-order state machine rather than immediate accounting; activation remains quantized to replay boundaries and cannot prove intra-interval executability. Full disposition is in [`ADVERSARIAL_REVIEW_2026-12-02.md`](ADVERSARIAL_REVIEW_2026-12-02.md).

### 2026-12-02 — Quarantine impossible negative-duration intervals

Decision: evaluation conversion now drops interval rows whose `end_time` precedes their `start_time`, records the count in match-level provenance, and excludes the count in experiment data-quality tables. Four such rows were found in matches 32, 68, 69, and 71.

Reason: a negative-duration window cannot define a real point-in-time evidence window. Repairing the dates would require guessing which side of the boundary is wrong, so the defensible action is explicit quarantine rather than silent correction.

Status: implemented and regression-tested. This is row-level sample hygiene only; it does not resolve the underlying date-alignment defect or make the affected matches reliable.

### 2026-12-02 — Correct integrated replay attribution, execution, and placebo hygiene

Decision: independent integration red-team remediation is binding research hygiene, not optional refactoring. Ball rows without printed delivery numbers or batting teams now fail closed; comments without timestamps are quarantined by load failure rather than silently placed at interval starts; team aliases are canonicalized before innings segmentation; mixed-innings run/wicket targets use per-delivery batting attribution; wide/no-ball-only windows retain scored runs; stale or cost-unsupported activation quotes cancel pending paper orders; provenance evidence presence is distinct from core readiness; experiment artifacts carry corpus fingerprints; circular placebos cannot reuse sentiment originating in the target interval; completed/all-out chases have zero playable balls remaining, started chases remain active across mixed break intervals, and completed innings scores retain their causal batting-side orientation.

Reason: each defect could manufacture or destroy evidence without changing raw data: mixed innings could reverse target signs, placebo rotations could subtract genuine simultaneous association, stale quotes could create impossible fills, and incomplete chases could overstate the feasibility of required-run-rate context.

Status: implemented and regression-tested. The first lead/lag artifact was invalidated by the target-signing and placebo corrections and regenerated; only the regenerated artifact is citable.

## Experiment register

| Date | Experiment | Result | Interpretation | Reuse |
|---|---|---|---|---|
| 2026-12-02 | Independent engineering audit of corpus-wide offline VADER replay | 35 of 68 scorable matches improved Brier, 33 worsened; mean per-match Brier change −0.0006604 | Descriptive in-sample evidence only; not leak-safe and no uncertainty interval | Do not cite as confirmation |
| 2026-12-02 | Independent methodology audit of offline replay | Corpus-wide descriptive Brier change −0.000102, log-loss change +0.000200; paper PnL −83.63 on 1,049.65 staked | Essentially null under compromised data; cannot support either direction | Use as baseline sabotage comparison |
| 2026-12-02 | Comment timestamp census | 30,289 comments outside assigned windows; severe corruption in matches 32 and 68 | Confirmed data-integrity defect | Regression-tested by data audit |
| 2026-12-02 | Point-in-time comment quarantine | Match 68 chunk_56 uses 0 eligible comments instead of 27,087 stored comments | Prevents direct future-comment use without editing raw files | Regression-tested |
| 2026-12-02 | Post-quarantine corpus-wide VADER sabotage replay | 66 of 71 matches produced paired rows; pooled Brier change −0.000128; mean per-match change −0.000250 with match-bootstrap interval [−0.001922, +0.001489]; paper PnL −83.63 | No demonstrated edge; uncertainty includes zero and the corpus is compromised, so neither confirmation nor rejection | Superseded pre-ball-causality baseline; see `experiments/2026-12-02-vader-frozen-corpus.md` |
| 2026-12-02 | Terminal-censored match-level walk-forward baseline comparison | 71 matches, 9 folds. Incremental VADER text over cricket+market: Brier difference +0.0012 [−0.0028, +0.0059], log-loss difference +0.0021 [−0.0061, +0.0119], Holm p=1.0. All fitted non-market configurations were descriptively worse than raw market-only; cricket+market was significantly worse after Holm control. | No statistically defensible incremental text benefit in this compromised development corpus. More importantly, the current simple cricket/text feature set does not yet beat the market benchmark at all; uncertainty is wide and model features are simple, so this is not a season-general rejection | Exploratory evidence; see `experiments/2026-12-02-frozen-walkforward-vader.md` |
| 2026-12-02 | Post-completion inclusion sensitivity | Keeping terminal prediction occasions changed the incremental-text result only slightly: Brier/log-loss remained statistically indefensible after the strict-boundary correction; exact current values are preserved in the linked report | The null incremental result is not created by terminal censoring, but post-completion rows remain invalid and are excluded from the primary run | Sensitivity only; see `experiments/2026-12-02-frozen-walkforward-vader-include-postcompletion.md` |
| 2026-12-02 | Cricsheet provenance ingestion coverage prototype | 726 match observations against 730 inferred structural denominator keys for 2016-2026; missing league numbers are 2017 match 29 and 2024 matches 63/66/70. All 726 ball-by-ball observations are quarantined for clock-ordered replay because Cricsheet has no delivery clock; 2,198 explicit missingness records cover structural gaps and not-collected odds/sentiment facets. | Verifies a strong cricket-structure backbone but not an empirical multi-season panel: no odds or sentiment were ingested | Prototype evidence; see `research-output/provenance-ingestion/cricsheet-ipl-2016-2026-coverage.md` and `.json` |
| 2026-12-02 | Independent structural denominator validation | Every 2016-2026 season shape was corroborated against curated IPL/ESPN evidence. The missing league numbers are real zero-ball abandonments: 2017 match 29 and 2024 matches 63/66/70. Partial-play no-results correctly remain in Cricsheet. Playoff structure is Qualifier 1, Eliminator, Qualifier 2, Final. | Structural cardinality is defensible, but the repository keys remain inference-only prototype keys rather than official persistent IDs. This validates no ball clocks, payload correctness, odds, or sentiment | Validation evidence; see `CRICSHEET_DENOMINATOR_VALIDATION_2026-12-02.md` |
| 2026-12-02 | Causal cricket-context walk-forward sensitivity | Cricket-state-only match Brier/log loss improved from 0.2467/0.6867 to 0.2264/0.6448; cricket+market improved from 0.2054/0.6016 to 0.1981/0.5843. Cricket+market remained worse than raw market (+0.0290 Brier [+0.0058,+0.0501], Holm p=0.075; +0.0772 log loss [+0.0173,+0.1299], Holm p=0.066). Incremental text remained null: +0.0013 Brier [−0.0027,+0.0058], +0.0024 log loss [−0.0061,+0.0119], Holm p=1.0. | Better causal cricket features improve feature-only accuracy but do not overturn the central negative benchmark result or create evidence for incremental text. Chase targets remain nominal because official reduced-over/DLS allocations are absent | Exploratory evidence; see `experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.md` |
| 2026-12-02 | Corrected offline lead/lag/placebo scan of VADER sentiment | No statistically defensible evidence that sentiment leads later market or cricket intervals. The strongest directed association was reaction-direction market revision at offset −1 (mean r +0.1627 [+0.1045,+0.2208], placebo-adjusted +0.1349 [+0.0680,+0.2026], Holm p=0.0030), but every adjacent pair was boundary-contiguous so ordering was unknowable. Same-interval associations were positive but unordered. | Timing estimand is inconclusive in this corpus: sentiment looks simultaneous/reactive rather than robustly leading, but boundary-stamped data cannot prove noise or causality. The first artifact was invalidated by target-signing/placebo corrections and must not be cited | Negative/inconclusive evidence; see `experiments/2026-12-02-leadlag-placebo-vader.md` |
| 2026-12-02 | Phase-heterogeneity sensitivity | Incremental text was adverse but statistically null in every estimable phase (all Holm p=1.0); pregame cricket-model coverage was structurally zero. Cricket+market was significantly worse than market-only in the second innings (Brier +0.0371 Holm p=0.0220; log loss +0.1144 Holm p=0.0072), but cross-phase heterogeneity contrasts were not defensible after correction. | Null incremental-text result is robust across phases; apparent market/feature differences are phase-dependent | Negative evidence preserved in `docs/research/experiments/2026-12-02-phase-heterogeneity-vader.md`; offline regeneration from the frozen interval prediction panel reproduced substantive artifact fields exactly |
| 2026-12-02 | Strict-cost remediated contamination pilot | 121/121 Jev calls completed at measured cost $0.010954398 (combined probes $0.021908796); exact offline replay verified 121/121 records and key scans found no leaks. Hard identity recovery was low (0/22 in three arms, 1/22 aggressive), but correct-team probability mass remained descriptively elevated and the harness was subsequently invalidated for dependence/positive-control interpretation. | Inconclusive data-generating pilot only; neither memorization nor absence of contamination is established | Negative/inconclusive evidence preserved in `docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated-strict-cost.md` |
| 2026-12-02 | Integrated-evidence adversarial review | Central negative/inconclusive results survived adversarial review, but seven defects were recorded: invalid dependence handling and positive-control interpretation in contamination remediation; benchmark-conditioned/team-spine-missing Reddit rediscovery; invalid cross-profile fill-rate-by-requested-stake; incomplete UI caveats; weaker raw census auditability; and narrow team-strength leakage assurance. | Null predictive/execution conclusions are preserved, while contamination controls and Reddit canonical labels must not be overinterpreted. UI artifact citation and denominator labeling defects were corrected | Review confirmed internal arithmetic and found no active team-strength causal inversion; see `docs/research/2026-12-02-integrated-evidence-adversarial-review.md` |
| 2026-12-02 | Immutable denominator corroboration evidence | 46/60 targeted requests captured 27 verified IPLT20/BCCI source excerpts and preserved 19 ESPN HTTP-403 failures as failure evidence. Offline verification reproduces raw-response hashes and exact excerpt byte bindings; all 2016-2026 season structures are corroborated for the narrow structural-denominator scope. | Structural denominator validation is now immutably evidence-bound, but ball clocks, odds, sentiment, score correctness, and persistent official IDs remain outside scope | Positive provenance remediation; see `research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json` |
| 2026-12-02 | Causal team-strength walk-forward sensitivity | Leakage mutation tests passed: current/future winner or net-run mutations did not change target features, while prior-match mutations did. Held-out results remained unfavorable: team-strength-only Brier/log loss 0.2558/0.7055; team-strength+market 0.2157/0.6200; cricket+market+team-strength versus cricket+market mean Brier difference +0.0056 [-0.0141,+0.0283], Holm p=1.0. | No statistically defensible team-strength predictive advantage; playing-XI/player strength remains unavailable and explicit | Negative sensitivity evidence; substantive artifact fields reproduced exactly at integrated HEAD `6b5ec07`; see `experiments/2026-12-02-frozen-walkforward-vader-team-strength.md` |
| 2026-12-02 | Contamination-pilot remediation design | Offline implementation strengthened future pilots: independent canonical city/franchise residual strata, correct-team probability-mass diagnostics, self-contained canary truth/option metadata, identified-prompt positive controls, fixture-clustered dependence diagnostics, and an 11-cluster/130-call default design. Existing frozen pilot remains inconclusive. | Future controls can separate masking failure, canary insensitivity, and contamination evidence more defensibly; residual auditing remains lexical and circularity is reduced rather than eliminated | Design remediation; no new provider evidence |
| 2026-12-02 | Corpus-wide simulated execution economics | 71/71 frozen matches paired with identical replay inputs. Instant zero-added-cost sensitivity baseline: 120 fills, mean PnL -0.77 units/match. Conservative latency/quote-age/cost profile: 0 fills, 549 stale/suspended no-fills and 1 activation cancellation. Paired conservative-minus-instant mean +0.770 [95% match-cluster bootstrap -1.348, 2.638] crosses zero. | No executable return stream exists under conservative assumptions; even the least-friction reference is negative. Economics remain separate from forecast quality | Negative execution evidence; substantive artifact fields reproduced exactly at integrated HEAD `6b5ec07`; see `experiments/2026-12-02-simulated-execution-vader.md` |
| 2026-12-02 | All-season Reddit opening/final benchmark census | 22 targeted Arctic Shift requests across IPL 2016-2026 rediscovered 13/22 canonical benchmark threads, left 7 conservatively unvalidated, and hit 2 HTTP-422 scan failures. Across the 730-match structural denominator, 708 rows remain explicitly unscanned. | Thread-container existence evidence is strongest for 2021-2026 opening/final benchmarks but is not full-match comment coverage or sentiment ingestion | Partial positive coverage evidence; see `2026-12-02-reddit-thread-census-all-season-benchmarks.md` |
| 2026-12-02 | Betfair historical catalog feasibility probe | 24 targeted retrievals verified cricket historical-stream product tiers since 2016 (Basic 1-minute LTP/no volume; Advanced 1-second/top-3/volume; Pro 50-ms/full-ladder/volume) and millisecond/status stream fields. No IPL-specific catalog row, event, market, file, or sample was publicly verified; all IPL seasons 2016-2026 remain plausible but unverified. | No purchase is justified yet. Smallest next probe is zero-price Basic Cricket for one IPL month in a permitted jurisdiction; paid Advanced probing requires prior attribution/coverage justification. Stream files also omit competition id and match score | Negative feasibility evidence; see `source_audits/2026-12-02-betfair-catalog-feasibility.md` |
| 2026-12-02 | Reddit/Arctic Shift thread-census pilot | Six final narrow probes across opening/final targets for 2016, 2021, and 2024 rediscovered three benchmark threads canonically (2021 opening/final, 2024 opening). Two 2016 benchmarks were observed but left unvalidated because legacy titles/duplicates could not be resolved; the 2024 final scan failed with HTTP 422. 188 of 194 denominator rows were explicitly not scanned. | Thread discovery is partially feasible but not a season panel. Retrieval lag, canonical ambiguity, schema heterogeneity, licensing/deletion obligations, and unscanned denominators remain explicit | Pilot evidence; see `2026-12-02-reddit-thread-census-pilot.md` and `reddit-thread-census-pilot/` |
| 2026-12-02 | Bounded real-model Jev contamination pilot | 70/70 planned provider calls completed at estimated cost $0.006574 versus a $5 cap. Zero hard-argmax identity recoveries occurred in 14 canary trials per controlled arm, and exact offline replay/raw-response hashes verified. Independent adversarial review then showed explicit residual team clues, circular residual detection, correct-team probability-mass signal, dependent within-fixture canary trials, and no positive control. | Inconclusive, not a contamination-control pass: the pilot neither proves nor rules out memorization. It remains valuable as a frozen negative/control-design artifact and as a concrete audit target | Inconclusive pilot evidence; see `experiments/2026-12-02-jev-contamination-pilot.md` and `2026-12-02-independent-adversarial-review.md` |
| 2026-12-02 | Execution participation-metric remediation | `fill_rate_by_requested_stake` is now explicitly scoped as a sizing-conditional diagnostic. Comparable order-level rates use a common denominator of 550 signal-generated proposals per profile: instant 120 fills/430 no-fills; conservative 0 fills/549 no-fills/1 cancellation. Regeneration reproduced substantive pre-existing outcomes exactly (0 mismatches). | Conservative zero-fill negative result preserved without invalid cross-profile participation inference. Rates remain descriptive among proposals, not market-opportunity or causal effects | Reporting remediation evidence; schema `simulated-execution-corpus/v2`; see `experiments/2026-12-02-simulated-execution-vader.md` |
| 2026-12-02 | Cricsheet player-list/player-strength sensitivity | All 71 present frozen 2024 rows validated exactly against Cricsheet structural keys, dates, and teams; gaps 63/66/70 are real zero-ball abandonments. Cricsheet `info.players` includes replacements and is not a pure XI; publication time is absent. Causal lagged-player features were pointwise worse than cricket+market (Brier difference +0.0149, Holm p=0.5933), and the separated first-ball roster scenario was also worse descriptively (+0.0097, Holm p=1.0). | No statistically defensible player-strength predictive advantage. The first-ball scenario is not causal proof; player-list win rates measure official-list membership rather than confirmed on-field appearances | Negative sensitivity evidence; immutable source zip preserved at `research-output/cricsheet-player-xi/ipl_json.zip`; see `experiments/2026-12-02-cricsheet-player-strength-sensitivity.md` |
| 2026-12-02 | Player-strength adversarial review | Independent review reproduced the player sensitivity exactly and found no defect capable of reversing the negative result; player-only Holm remains non-significant. It fixed compressed linkage-writing/reconciliation footguns. High caveats: Cricsheet is a revised rolling snapshot rather than point-in-time history; the estimand is incremental in-match value, not standalone/pregame player value; replacement-contaminated firstball rosters are inherently post hoc. | Null predictive result survives with narrower causal interpretation; no hidden player-strength benefit was found | Independent negative audit; see `2026-12-02-cricsheet-player-strength-adversarial-review.md` |
| 2026-12-02 | Phase-heterogeneity adversarial review | Raw-corpus refit reproduced all 2,123 frozen predictions exactly; artifact-only regeneration reproduced substantive phase sections exactly. Central null survived, but review identified informative joint coverage (5/45 held-out matches with zero paired rows), impossible match-32 chronology, 77 innings-0 visibility-lag rows, non-same-run panel provenance, and success-only Holm family limitations. Unknown phase labels now fail closed. | Phase-null interpretation is narrower but not inverted; inference is conditional on a data-rich joint-coverage subset and approximate proxy chronology | Independent negative audit; see `2026-12-02-phase-heterogeneity-adversarial-review.md` |
| 2026-12-02 | Deterministic compressed artifact storage | Large derived JSON/JSONL evidence payloads were replaced by deterministic gzip bytes plus sidecars binding exact uncompressed SHA-256/size; 38 initial compressed artifacts were independently verified byte-for-byte against their pre-compression payloads and the artifact index verifies offline. Diff representation fell from about 230k to 32k lines before subsequent player/report additions. | Immutability and reproducibility are preserved while making the evidence-heavy PR materially more reviewable. Logical `.json` paths remain the citation identity even when storage is `.json.gz` | Engineering/provenance remediation; see `src/ipl_sentiment_trading/artifact_store.py` and `docs/research/artifact-index.jsonl` |
| 2026-12-02 | De novo Reddit thread-metadata discovery census | A bounded fixture-spine/author-scan design used 56 formal retrieval records (58 operation-equivalents including disclosed pre-harness failures) and no comment endpoints. It independently observed and validated 11/22 benchmark IDs after discovery; full-denominator states were 198 validated, 1 ambiguous, 56 unvalidated, 130 partial-scan, and 345 not-scanned. Raw response bodies and derivation lineage are hash-pinned. 2017/2018 probes failed, 2022/2023 opening scans truncated before benchmark creation times, and 2026 was budget-exhausted. | De novo thread-container discovery is feasible but partial and brittle. It is not comment coverage, sentiment evidence, proof of absence, or licensing/deletion clearance | Partial positive provenance evidence with explicit negative scan outcomes; see `2026-12-02-reddit-thread-census-denovo-2016-2026.md` |

| 2026-12-02 | Privacy-preserving Reddit comment-provenance pilot | Exactly 25 targeted requests against one validated 2024 thread: 23 Arctic Shift probes failed with HTTP 429; 2 PullPush fallback probes returned 27 comments. All 19 frozen rows in successful windows exactly matched clean top-level mirror text by whole-second UTC timestamp + normalized-text hash (0 frozen-only, 0 ambiguous groups). Raw bodies, authors, comment IDs, and parent IDs were not committed. | Supports mirror-survival overlap for sampled frozen rows but does not prove original point-in-time text, thread completeness, season coverage, or licensing/deletion compliance. PullPush lacks ingestion-time provenance | Limited positive overlap plus negative access/provenance evidence; see `2026-12-02-reddit-comment-provenance-pilot.md` |

| 2026-12-02 | Pregame/closing odds feasibility audit | 33/35 targeted requests found no verified free/public research-grade pregame or closing IPL odds for 2016-2026. BetExplorer has no current cricket/IPL section; OddsPortal historical extraction is robots/terms-blocked; IPLBench lacks raw/license/upstream/timestamp provenance; Odds1x2 is only partial 2021-2026 best-closing evidence with no odds timestamps, blank team cells, inaccessible bookmaker detail, and unclear licensing. | Multi-season market inference remains blocked even for pregame/closing analysis. Odds1x2 is at most manual sanity-check evidence, not an ingestion source; Betfair requires explicit account-based coverage validation | Negative acquisition evidence; see `source_audits/2026-12-02-pregame-closing-odds-feasibility.md` |

| 2026-12-02 | Multi-season pregame cricket-strength baseline | 1,133 decisive matches after burn-in were scored across 29 expanding walk-forward blocks; same-day matches never entered one another’s history and no target roster/toss/outcome/delivery fields were used causally. No team-identity, Elo/result/run-rate, lagged-player, or combined structural model significantly beat the expanding intercept: all 12 predeclared comparisons had Holm p=1.0. Combined structural vs intercept Brier difference after the adversarial availability-date fix is +0.000471 [−0.001799,+0.002823]. | No predictive advantage from these simple structurally prior cricket statistics. This is not market-relative evidence and does not rule out richer models; the archive is a revised rolling snapshot rather than point-in-time history | Negative multi-season baseline evidence; see `experiments/2026-12-02-pregame-cricket-strength-baseline.md` |

| 2026-12-02 | Author-era Reddit thread-container census | An author-era-informed scan validated thread containers for 719/730 structural rows (98.49%), with 1 ambiguous, 5 unvalidated, 1 missing-no-thread-observed, and 4 not-scanned because fixture-spine rows are absent. All 198 de novo validated rows matched the same thread IDs; 521 additional rows were validated. Benchmark labels were post-hoc only: 22/22 observed, 19/22 validated. Formal harness usage was exactly 100/100 metadata-only post-scan requests, but six pre-harness operations make the honest session total 106 and exceed the cap by six; this is disclosed rather than hidden. | Strong thread-container coverage evidence, but explicitly not de novo discovery, comment coverage, sentiment evidence, proof of absence, or licensing/deletion clearance. The request-accounting noncompliance remains a process caveat | Positive provenance coverage with explicit process failure; see `2026-12-02-reddit-thread-census-author-era-2016-2026.md` |

| 2026-12-02 | Reddit provenance adversarial review | Independent review did not invalidate the internally reported de novo counts (200 validated assessments across 198 fixture rows) or the 19/19 comment-overlap count. It fixed derivation-lineage joins, failure-path pacing, out-of-window filtering, and endpoint-kind metadata. High caveat: because raw comment responses were transient and the mixed-endpoint artifact lacks an invocation/assembly manifest, overlap evidence is internally consistent but not independently replayable. Additional caveats include precedence-label scan states, mixed request-accounting units, and limited privacy guarantees from unkeyed low-entropy text hashes. | Positive Reddit provenance survives with narrower audit strength; comment overlap is normalized mirror-survival evidence, not independently reproducible point-in-time proof | Independent negative audit; see `2026-12-02-reddit-provenance-adversarial-review.md` |

| 2026-12-02 | Pregame baseline adversarial review | Independent review reproduced the 1,133-decisive-row scale and all-Holm-p=1.0 null, but found and fixed a genuine causal-ordering defect: two multi-date matches were assigned to first rather than conservative last availability date. Numerical effect was minute and the null survived. Remaining high caveats: Cricsheet is a revised rolling snapshot, lagged rosters are often stale/impure, same-day exclusion discards information, and match-independence inference is approximate. | Negative pregame structural baseline survives with narrower causal meaning; it is not evidence that richer pregame cricket models lack signal | Independent negative audit; see `2026-12-02-pregame-strength-adversarial-review.md` |

| 2026-12-02 | Aggregate VADER construct-validity audit | Across 537,278 in-window frozen comments, only 15.5% were conservatively team-attributed (84.5% neither, 1.2% both). Mean lexical cancellation was 0.784, opposing signed camps occurred in 409/2,208 eligible intervals, and 102,325 stored comments (18.0%) carried at least one quality flag. Event reactions were construct-inconsistent: isolated boundaries had mean raw delta −0.002 against a positive naive expectation, while wickets had mean +0.011 and only 36.9% of nonzero match means in the naive negative direction. Raw VADER correlated 0.740 with trivial positive-minus-negative word balance. | Retire aggregate VADER as a team/outcome sentiment feature; retain only as sabotage/negative control. This invalidates the measurement construct, not every possible fan-camp or event-response signal | Measurement invalidation; see `experiments/2026-12-02-vader-construct-validity.md` |

| 2026-12-02 | Cross-era Reddit comment-provenance pilot | The pilot selected 20/22 opening/final validated thread slots (2017 and 2023 finals excluded by census state), attempted 17/20 planned Arctic requests before a consecutive-timeout circuit stopped the run, and derived 80 bounded surviving comments. Retrieval-time metadata existed for 80/80 but median lag was 3,711,073 seconds (~43 days); second retrieval metadata existed for 0/80. Eight targets had endpoint/response failures, three were never requested because the circuit opened, and one successful fixed window was zero-payload. | Archived comments are not adequate for causal point-in-time sentiment research across the full 2016-2026 panel. They are bounded surviving-text diagnostics only; endpoint failure is not comment absence | Negative provenance evidence; see `2026-12-02-reddit-comment-era-provenance-pilot.md` |

| 2026-12-02 | Team-attributed sentiment construct validation | The narrower exact-one-team construct had 76,915 all-attributed and 74,936 clean-attributed in-window comments, but 0/12 predeclared team-aware event hypotheses passed the fixed gate. Boundary clean batting-team response was directionally correct (+0.045, Holm p=0.3023) yet weaker than terminal control; wicket clean differential response was directionally correct (−0.073, Holm p=0.5669). Predictive sensitivity was therefore not justified or run. | Control-only. Aggregate VADER retirement stands; explicit team attribution is not validated as a predictive team-sentiment construct in this corpus | Negative construct evidence; see `experiments/2026-12-02-team-attributed-sentiment-construct.md` |

## Methodological threats under active investigation

1. **Quote availability.** Bookmaker `last_update` is not archived receipt time. Need provider publication, snapshot, request, and revision timestamps. Independent source audit found no verified free/public research-grade in-play odds source for all 2016-2026 seasons. A 24-request Betfair probe verified cricket historical-stream product tiers since 2016 but no IPL-specific catalog/event/market/file coverage; every IPL season remains plausible but unverified, stream files omit competition id and match score, and no purchase is currently justified. See [`source_audits/2026-12-02-historical-odds-audit.md`](source_audits/2026-12-02-historical-odds-audit.md) and [`source_audits/2026-12-02-betfair-catalog-feasibility.md`](source_audits/2026-12-02-betfair-catalog-feasibility.md).
2. **Comment timing.** Corrupted dates may be date-labeling errors rather than truly future comments, but either way the rows are not reliable causal inputs. Independent Reddit provenance audit found only partial/uneven reconstructability: 2024-2026 have the strongest creation/retrieval metadata, while 2016-2023 archival retrieval was often days or months later; upvotes are retrospective in every season and are unsafe as point-in-time weights. The six-probe thread census rediscovered three benchmark threads but left two 2016 benchmarks unvalidated and one scan failed, so even thread denominators are not yet complete. See [`source_audits/2026-12-02-reddit-sentiment-provenance-audit.md`](source_audits/2026-12-02-reddit-sentiment-provenance-audit.md) and [`2026-12-02-reddit-thread-census-pilot.md`](2026-12-02-reddit-thread-census-pilot.md).
3. **Retrospective text and votes.** Comment edits, deletions, and vote histories are unavailable.
4. **LLM outcome memory.** Team names, IPL 2024, players, and distinctive scorelines may identify historical matches.
5. **Market circularity.** Jev currently sees score and market probabilities while labeling sentiment; this can contaminate sentiment extraction with market state.
6. **Execution realism.** Instant fills at displayed prices are not executable trades.
7. **Selection bias.** Missing matches, empty threads, high-engagement windows, and complete-case collection may correlate with outcomes or liquidity.
8. **Multiple comparisons.** Existing thresholds and prompts were not preregistered; trial history is incomplete.

## Next experiments in priority order

1. Rebuild a season panel with explicit source timestamps, provenance, coverage, and immutable row IDs.
2. Create a data-quality report for every scheduled match, including missing/no-result matches in the denominator.
3. Build matched baselines: market-only, calibrated market-only, cricket-state-only, cricket+market, text-only, and cricket+market+text.
4. Use chronological match-level train/validation/test splits or walk-forward evaluation. Never tune on final holdout.
5. Score paired Brier and log loss with match-clustered or calendar-block bootstrap intervals. Report coverage/abstention separately.
6. Run sentiment lead/lag and placebo tests only at the time resolution the data can defend.
7. Evaluate LLM contamination with identity-only canaries, anonymized prompts, counterfactual identities, and provider/output freezing. Keep narration outside research.
8. Only after predictive value survives, test economics with executable quote age, latency, suspensions, costs, capacity, and settlement rules.

## Data acquisition position from the first feasibility audit

- Cricsheet is verified as a strong cricket-structure backbone for 2016–2026 coverage: 726 files were ingested against 730 structural denominator keys whose season shape is independently corroborated, but it lacks per-delivery wall-clock timestamps and the keys remain prototype structural identifiers rather than official persistent IDs.
- Sportmonks `updated_at` is currently the only known per-ball timestamp source; whether older-season values were captured live is unverified.
- Betfair historical exchange data is the most plausible 2016–2019 odds source, but IPL coverage is unverified; a zero-price Basic Cricket one-month probe in a permitted jurisdiction is the smallest next step, not an immediate purchase.
- The Odds API begins in 2020 and is too coarse for ball-level in-play claims.
- Reddit archives can supply timestamps and replies, but licensing, deletion compliance, thread matching, and retrospective metadata remain unresolved.
- X full-archive acquisition is currently cost-prohibitive.
- No trustworthy structured source was found for timestamped pre-toss injury/availability news.

## Product direction

Build an offline-first research workbench, not a betting tip dashboard. The product must show coverage, missingness, quarantined rows, quote age, model abstentions, failed experiments, formulas, and uncertainty beside every visually impressive result.
