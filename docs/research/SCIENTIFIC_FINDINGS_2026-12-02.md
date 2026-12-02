# Scientific findings — 2026-12-02

This report synthesizes the current evidence. It is deliberately conservative: the repository's frozen IPL 2024 corpus is a development and sabotage-test corpus, not a confirmatory multi-season panel. Negative and inconclusive results are reported as findings rather than treated as failures.

## Answer to the central question

**Does crowd sentiment, combined with cricket statistics and market data, currently provide a measurable predictive advantage over the market itself?**

**No such advantage has been demonstrated.** The strongest defensible answer today is narrower: in the frozen, partially compromised IPL 2024 replay corpus, incremental VADER text does not show statistically defensible predictive value over cricket+market features, feature-based models do not beat raw market prices, and neither causal franchise-strength nor conservative player-strength sensitivities add statistically defensible value. A separate 1,133-decisive-match multi-season pregame baseline also found no robust predictive improvement from structurally prior team/player statistics over an expanding intercept after Holm correction. Timing tests suggest sentiment is simultaneous or reactive rather than clearly leading, but coarse boundary-aligned data cannot settle that question. Phase-stratified analysis likewise finds no statistically defensible incremental text effect in any estimable phase.

This is not proof that sentiment can never contain information. It is a defensible null/inconclusive result under the currently available evidence. The limiting factor is often data integrity rather than model sophistication.

## Evidence summary

| Question | Current evidence | Interpretation |
|---|---|---|
| Does incremental text improve match-outcome forecasts? | Overall cricket+market+text versus cricket+market: Brier difference +0.0013 [−0.0027,+0.0058], log-loss difference +0.0024 [−0.0061,+0.0119], Holm p=1.0 | Null in this corpus; no statistically defensible incremental benefit |
| Do feature models beat raw market probabilities? | Cricket+market versus raw market: Brier difference +0.0290 [+0.0058,+0.0501], log-loss difference +0.0772 [+0.0173,+0.1299]. Adding causal franchise strength worsened mean Brier by +0.0056 [−0.0141,+0.0283], Holm p=1.0. In the player-list sensitivity, causal lagged-player features worsened cricket+market by +0.0149 Brier (Holm p=0.5933) and the separated first-ball roster scenario by +0.0097 (Holm p=1.0) | Feature models are descriptively worse or null; no statistically defensible advantage |
| Do structurally prior cricket statistics predict outcomes pregame? | Across 1,133 decisive matches after burn-in (2009–2026 archive history, 29 expanding blocks), no causal team-identity, Elo/result/run-rate, lagged-player, or combined structural model significantly beat the expanding intercept baseline. All 12 predeclared paired comparisons had Holm p=1.0; combined structural vs intercept Brier difference was +0.000471 [−0.001799,+0.002823], and lagged-player vs intercept was −0.000209 [−0.001874,+0.001485] | Null for these simple structural priors. This does not include market prices or sentiment and does not prove richer cricket models cannot work |
| Does sentiment lead later market or cricket movement? | No positive-offset arm passes nominal, placebo, and boundary-ordering criteria. Strongest directed association is reaction-direction market revision at offset −1: mean r +0.1627 [+0.1045,+0.2208], placebo-adjusted +0.1349 [+0.0680,+0.2026], Holm p=0.0030 | Simultaneous/reactive association is plausible; leading behavior is not demonstrated; exact ordering is unknowable because adjacent boundaries are contiguous |
| Can LLM outcome contamination be controlled? | A bounded real-model pilot completed 70/70 planned provider calls at about $0.0066 and recorded zero hard-argmax identity recoveries. Independent adversarial review found explicit residual team clues, circular residual detection, correct-team probability-mass signal, dependent canary trials, and no positive control | Inconclusive. The pilot is a data-generating pilot only and neither proves nor rules out memorization |
| Can the 2016–2026 cricket backbone be reconstructed? | 726 Cricsheet match observations against 730 structural denominator keys. Independent validation corroborated every season shape using immutable hash-pinned IPLT20/BCCI excerpts; the gaps are real zero-ball abandonments | Strong cricket-structure backbone for season shape only, but not a sentiment/odds panel. Cricsheet lacks delivery clock times, so all observations are quarantined for clock-ordered replay; persistent official IDs remain unvalidated |
| Can historical sentiment be reconstructed? | Reddit text provenance is partial but materially better characterized. A benchmark-conditioned census rediscovered 13/22 targets without independent team-spine validation. A bounded de novo metadata scan independently validated 11/22 benchmark IDs after discovery and validated thread containers for 198/730 structural rows. A separate author-era-informed census (not de novo) then validated thread containers for 719/730 structural rows, with 1 ambiguous, 5 unvalidated, 1 missing-no-thread-observed, and 4 not-scanned because fixture-spine rows are absent. All 198 de novo validated rows were validated with the same thread IDs in the author-era scan; benchmark labels were post-hoc only at 22/22 observed and 19/22 validated. No comments were ingested by either census, negative rows are not proof of absence, and the author-era run has a disclosed request-accounting compliance failure: 100 formal requests plus 6 pre-harness operations, exceeding its session-level cap by 6. A separate 25-request one-thread privacy-preserving comment pilot recovered 27 comments through a fallback mirror after 23 Arctic HTTP-429 failures; all 19 frozen rows in successful windows exactly matched clean top-level mirror text by whole-second timestamp + normalized-text hash, with 0 frozen-only rows, but PullPush lacks ingestion-time provenance; independent review also notes that transient archive response bytes make the mixed-endpoint pilot internally consistent but not independently replayable | Thread-container discovery is largely feasible when author-era priors are allowed, but complete point-in-time crowd coverage, comment ingestion quality, and rights-compliant text use remain unestablished |
| Can historical odds be reconstructed? | No verified free/public research-grade in-play **or pregame/closing** odds source covers every 2016–2026 IPL season. Betfair cricket streams are verified as a product since 2016, but IPL-specific coverage remains unverified. A separate 33-request closing-odds audit found BetExplorer has no current IPL section, OddsPortal extraction is robots/terms-blocked, IPLBench lacks reproducible provenance, and Odds1x2 has only partial 2021–2026 best-closing rows without odds timestamps, accessible bookmaker detail, or clear licensing | Multi-season market inference is blocked. No ingestion or purchase is justified before permission/provenance or an explicitly approved zero-price Betfair Basic coverage probe |

## Forecast-quality detail

Phase heterogeneity does not rescue the text hypothesis. Pregame feature models abstain because cricket state is unavailable. In estimable phases, incremental-text Brier/log-loss differences were adverse but statistically null: first innings +0.0014/+0.0027, break/mixed +0.0026/+0.0046, second innings +0.0014/+0.0028, all Holm p=1.0. Cricket+market was significantly worse than market-only in the second innings (+0.0371 Brier, Holm p=0.0220; +0.1144 log loss, Holm p=0.0072), while cross-phase heterogeneity contrasts were not statistically defensible after correction.

Out-of-sample scores reinforce the caution rather than rescue the feature models. Raw market-only had match-mean Brier/log loss 0.1728/0.5155 with mean absolute calibration gap 0.0663 over 2,009 scored intervals. Cricket+market was worse at 0.1981/0.5843 with calibration gap 0.1455 over 1,888 intervals. Adding text gave 0.2002/0.5883 with calibration gap 0.1256 over 1,744 intervals. Coverage declines as modalities are added because missing inputs are abstentions rather than silently imputed values. These are interval-level scores aggregated to equal-weight match means; they are not independent interval samples. In the causal franchise-strength sensitivity, team-strength-only was worse (Brier/log loss 0.2558/0.7055), team-strength+market was worse than raw market (0.2157/0.6200), and cricket+market+team-strength (0.2037/0.5935) did not improve on cricket+market after Holm correction.

The Cricsheet player-list linkage is structurally strong but scientifically unfavorable as a predictive enhancement. All 71 present frozen 2024 matches joined exactly on structural number/stage, date, and teams; gaps 63/66/70 are real zero-ball abandonments. Cricsheet `info.players` is an official players list including replacements, not a validated pure XI, and no publication instant exists. The causal lagged-player configuration avoids the target list entirely but was pointwise worse than cricket+market (Brier 0.2131 versus 0.1981; paired difference +0.0149, Holm p=0.5933). The separated first-ball roster scenario was also worse descriptively (Brier 0.2078; paired difference +0.0097, Holm p=1.0) and is not causal proof because announcement/replacement timing is unvalidated.

## Simulated execution economics

The economics test is separately unfavorable. Under identical point-in-time replay inputs across all 71 frozen matches, the instant zero-added-cost sensitivity baseline produced 120 fills and mean realized PnL of **-0.77 paper units per match**. The conservative latency/quote-age/cost profile produced **zero fills** corpus-wide: 549 stale-or-suspended no-fills and one market-suspended activation cancellation. The paired conservative-minus-instant mean difference was +0.770 units per match with a 95% whole-match bootstrap interval of [-1.348, 2.638], so even the economic difference is inconclusive. There is no executable return stream to evaluate under conservative assumptions.

## What the platform now does differently

1. **Point-in-time replay controls.** Market snapshots and ball updates require strict `< t` availability. Future-dated or structurally impossible comments are quarantined rather than repaired.
2. **Match-level evaluation.** Chronological expanding walk-forward folds use the match as the unit of evidence. Terminal predictions are censored after match completion.
3. **Conservative causal cricket state.** Ball order is reconstructed causally, mixed-innings intervals use per-delivery attribution, started chases remain visible across boundary artifacts, and completed chases have zero playable balls.
4. **Leakage controls.** Sentiment placebos cannot reuse target-interval sentiment, negative-duration intervals are excluded, and retrospective upvotes are disabled by default.
5. **Contamination controls.** Prompt arms, identity canaries, independent residual strata, probability-mass diagnostics, positive controls, self-contained future manifests, frozen invocation provenance, exact offline replay, and bounded-cost pilots are implemented, but independent review shows the current clustered null and positive control are still not valid sensitivity evidence.
6. **Execution separation.** Forecast probability and executable price are distinct. Paper execution accounts for latency, quote age, cost, capacity, partial/no fills, pending orders, and activation-time revalidation.
7. **Provenance-first ingestion.** Multi-season ingestion records explicit denominators, immutable artifacts, retrieval versus event time, missingness, quarantine decisions, and lineage.

## Principal limitations

- Walk-forward predictions are chronological, but feature choices, sensitivity analyses, execution assumptions, and follow-up experiments were iteratively designed using the same IPL 2024 frozen corpus. Holm correction applies within comparison families, not across the entire adaptive research program; results are hypothesis-refining evidence, not a confirmatory multi-season test.
- The frozen corpus is contaminated by timing and provenance defects: 30,289 comments fall outside assigned windows; matches 32 and 68 are severely malformed; matches 69 and 71 have no comments; match 31's odds file is for the wrong match. Cricsheet supplies official player lists including replacements, not validated pure XIs or announcement times.
- Independent phase review narrowed the phase estimand: five held-out matches (31, 32, 68, 69, 71) contribute zero incremental-text paired rows, match 32 has impossible interval/ball chronology, and 77 innings-0 visibility-lag rows sit in the operational first-innings bucket. The central null survived exact refit/regeneration, but it is conditional on an informative joint-coverage subset rather than the full season.
- Boundary quotes are not proven visible at decision boundaries because archived capture times are later than bookmaker `last_update` values.
- Ball timestamps are update times rather than verified event times. Causal-prefix handling avoids some false precision but can discard large portions of a match.
- Official reduced-over/DLS targets are absent. Chase targets and target completion are nominal regulation approximations.
- The contamination pilot is small, purposive, single-replicate, and limited to identity-canary recovery. It cannot measure all forms of outcome-memory use. The remediated design is itself still invalidated as sensitivity evidence because its fixture-clustered null assumes within-fixture independence and its identified-prompt control tests instruction following rather than masked-arm memorization detection.
- The lead/lag data are boundary-contiguous, so even strong adjacent-interval correlations cannot be ordered reliably.
- Multi-season odds and comment-level sentiment are still absent. Cricsheet validates match structure, not timing, market prices, or crowd text. The de novo scan immutably retains thread-metadata response bodies, but the thread census did not ingest comments, left 345/730 rows unscanned and 130 partial-scan, and does not establish licensing/deletion-compliant text use. The bounded comment pilot proves only mirror-surviving exact text in sampled windows, not original point-in-time text or thread completeness.
- Execution order-level rates are descriptive over signal-generated order proposals only (550/profile) and exclude no-proposal intervals. The retained requested-stake fill ratio is explicitly a sizing-conditional diagnostic, not cross-profile participation evidence; execution remains scenario-based without order-book depth or verified receipt times.

## Interpretation for the product

The product should remain a research workbench rather than a tip dashboard. Its useful output is not a confident betting signal; it is an auditable chain showing what was known, when it was known, what was missing, what was quarantined, how the forecast was scored, and why an apparent edge may not be executable or causal.

## Primary evidence artifacts

| Evidence | Artifact |
|---|---|
| Walk-forward forecast comparison | `docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json` |
| Team-strength sensitivity | `docs/research/experiments/2026-12-02-frozen-walkforward-vader-team-strength.json` |
| Player-list linkage | `docs/research/experiments/2026-12-02-cricsheet-player-linkage.json` |
| Player-strength sensitivity | `docs/research/experiments/2026-12-02-cricsheet-player-strength-sensitivity.json` |
| Lead/lag and placebo timing scan | `docs/research/experiments/2026-12-02-leadlag-placebo-vader.json` |
| Phase-heterogeneity sensitivity | `docs/research/experiments/2026-12-02-phase-heterogeneity-vader.json` ( regenerated offline from `2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json` ) |
| Phase adversarial review | `docs/research/2026-12-02-phase-heterogeneity-adversarial-review.md` |
| Player-strength adversarial review | `docs/research/2026-12-02-cricsheet-player-strength-adversarial-review.md` |
| Multi-season pregame cricket-strength baseline | `docs/research/experiments/2026-12-02-pregame-cricket-strength-baseline.md` |
| Pregame baseline adversarial review | `docs/research/2026-12-02-pregame-strength-adversarial-review.md` |
| Corpus-wide execution economics | `docs/research/experiments/2026-12-02-simulated-execution-vader.json` |
| First contamination pilot and invalidation context | `docs/research/experiments/2026-12-02-jev-contamination-pilot.md` |
| All-season Reddit benchmark census | `docs/research/reddit-thread-census-all-season-benchmarks/reddit-thread-census-summary.json` |
| De novo Reddit thread-metadata census | `docs/research/2026-12-02-reddit-thread-census-denovo-2016-2026.md` and `docs/research/reddit-thread-census-denovo-2016-2026/` |
| Reddit comment-provenance pilot | `docs/research/2026-12-02-reddit-comment-provenance-pilot.md` and `docs/research/reddit-comment-provenance-pilot-2024-opening/` |
| Author-era Reddit thread-container census | `docs/research/2026-12-02-reddit-thread-census-author-era-2016-2026.md` and `docs/research/reddit-thread-census-author-era-2016-2026/` |
| Reddit provenance adversarial review | `docs/research/2026-12-02-reddit-provenance-adversarial-review.md` |
| Immutable denominator evidence | `research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json` |
| Pregame/closing odds feasibility audit | `docs/research/source_audits/2026-12-02-pregame-closing-odds-feasibility.md` |

## Next scientific milestones

1. Run the smallest zero-price Betfair Basic Cricket one-month IPL probe in a permitted jurisdiction before any paid acquisition; require IPL event attribution and inspect actual files before considering Advanced/Pro.
2. Build a pilot multi-season panel only where market and sentiment provenance are independently defensible; do not synthesize missing seasons.
3. Pre-register a statistically valid contamination design—fixing within-fixture dependence, using a control that actually measures masked-arm memorization sensitivity, reducing residual semantic clues, and adding replicates/outcome-sensitivity analyses—before using LLM-derived sentiment as evidence.
4. Treat execution realism as a binding data requirement: current frozen quotes are too stale for the conservative profile to fill corpus-wide. Future work needs verifiable quote publication/capture times, latency, cancellation, partial fills, market depth, and cost rather than instant mid-quote assumptions.
5. Use genuinely future data or newly collected point-in-time data as a confirmatory test bed once acquisition is defensible.
6. Keep reporting unsuccessful experiments. The current null result is scientifically meaningful precisely because it survives stricter timing and evaluation controls.
