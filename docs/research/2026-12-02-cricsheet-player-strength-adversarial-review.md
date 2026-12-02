# Adversarial review: Cricsheet player-list/player-strength sensitivity

Date: 2026-12-02
Base reviewed: `origin/devin/1796187718-research-foundation` at `1a4669d44814e2c56ed773404e6c6b410949be08`
Reviewer role: independent adversarial quantitative review; offline only

## Bottom line

The negative player-strength result survived the audit. I did not find a defect capable of turning the reported player-feature deltas into evidence of predictive improvement: the direct lagged-player deltas are positive, where positive means strictly worse Brier/log-loss, and even a narrower player-only Holm family does not make them significant. Structural joins, target-season exclusion, same-day exclusion, super-over exclusion, delivery aggregation, feature orientation, compressed artifact integrity, and substantive artifact reproduction all checked out.

Two unambiguous correctness defects were fixed: compressed frozen reference artifacts were invisible to baseline reconciliation, and linkage JSON generation bypassed the compressed artifact store, creating a stale-shadowing risk when reproducing into the committed artifact directory. Neither defect altered any model prediction, comparison, fold, or the negative result.

The causal claim is narrower and weaker than a casual reading of "causal player strength" might suggest. The immutable Cricsheet zip is a retrospectively revised 2026 snapshot, not point-in-time 2024 data; the first-ball roster scenario is inherently post-hoc because `info.players` includes replacements; lagged rosters can be very stale across the auction boundary; and the evaluated estimand is incremental in-match predictive value conditional on cricket+market features, not standalone or pregame player-strength value.

## Severity-ranked findings

| Severity | ID | Type | Finding | Effect on result |
|---|---|---|---|---|
| Critical | — | — | None found. | — |
| High | H1 | Construct/causal provenance | The zip is a rolling, retrospectively revised archive. All 1,024 pre-2024 files have `meta.revision` 2-5; all zip member timestamps are 2026-11-03 18:10:28, and no per-revision timestamps are present. Therefore the bytes are not proven to be what was publicly visible before each 2024 target. | Does not by itself invalidate the negative result, but "visible strictly before the target" should be read as "structurally prior rows in this revised immutable snapshot," not strict point-in-time visibility. |
| High | H2 | Estimand/construct validity | The player configurations are evaluated only inside cricket+market model families. Their coverage is exactly the cricket+market coverage (1,888 scored intervals, coverage 0.8893075836081017), so the causal lagged feature is not evaluated as a pregame or standalone player-strength signal. | The null is specifically incremental in-match value conditional on existing cricket/market state. It does not show that player strength has no pregame or standalone value. |
| Medium | M1 | Causal construct | `info.players` is starting XI plus replacements, and replacement/announcement timing is absent. The `player_firstball` configuration is thus inherently non-causal even though the implementation correctly restricts it to rows with visible cricket state. | Because even this information-advantaged scenario is worse/non-significant, it does not rescue player-strength predictive value; it cannot support a causal positive claim either. |
| Medium | M2 | Construct validity | Lagged roster construction can be stale. Across the 142 team-match lagged rosters, source age ranged 2-310 days (mean 25.5); 10/142 were at least 250 days old, concentrated at the 2024 season start after the auction/selection boundary. | Makes the negative result conservative for this proxy but weakens its interpretation as evidence about a real-time player-strength feature. |
| Medium | M3 | Correctness defect, fixed | `reconcile_frozen_reference_results` used plain-path `exists()`/`read_text()`, so compressed frozen reference artifacts were reported missing during reproduction. The original artifact itself had been produced before compression migration and did not exhibit the mismatch. | Validation/reconciliation only; no predictions or comparisons changed. Fixed and regression-tested. |
| Medium | M4 | Reproducibility provenance | The original experiment metadata records commit `1e36c322f6804fb3e3dca9e3fc62c5662895aace` with `git_dirty: true`, while the reviewed integrated commit is `1a4669d`. | Exact substantive reproduction succeeds, so there is no numerical evidence of drift, but the original artifact is not provenance-clean at a single immutable commit. |
| Low | L1 | Conservative eligibility | There were 20 same-date 2024 history candidates across 10 doubleheader dates; 0 were admitted because the terminal-ball proxy was never before the target's first evaluation interval. For the 10 evening targets, the afternoon terminal proxy was 8.27-54.77 minutes after the pregame first evaluation interval even when it preceded the nominal evening start. | Conservative anti-leakage behavior, not leakage. It discards some information that might have been available before first ball and further weakens the lagged proxy. |
| Low | L2 | Player identity limitation | Internal identity resolution is clean (0 unresolved list entries and 0 unresolved delivery names), but it is not externally validated. One display name, Harmeet Singh, maps to two distinct IDs; three IDs carry multiple display names/aliases. | No internal inconsistency was found, but external registry fragmentation or conflation cannot be ruled out offline. |
| Low | L3 | Proxy semantics | Five of 1,024 pre-2024 matches have no winner; involvements in those matches count as non-wins in the win-rate mean. Bowling wickets are parsed but not surfaced; there is no dismissal rate, role, opponent, venue, phase, or recency weighting. | Tiny numerical impact for no-results; broader construct limitation for player strength. Not an unambiguous correctness bug. |
| Low | L4 | Inference-family definition | Holm correction is over all 40 comparisons, including broad market-only and team-strength hypotheses rather than only player-increment hypotheses. The report discloses this. A player-increment-only 8-comparison Holm calculation still leaves all direct player comparisons non-significant. | The broad family is conservative; it does not conceal a player-strength advantage. |
| Low | L5 | Correctness/provenance defect, fixed | `write_linkage_reports` wrote an uncompressed `.json` directly even when large, unlike the experiment artifact writer. Reproducing into the committed directory could create a plain file that shadows the older compressed file while the artifact index still validates the compressed bytes. | Data-integrity footgun, not a model-score defect. Fixed and regression-tested. |

## Explicit negative audits

| Audit | Result |
|---|---|
| Immutable zip hash | SHA-256 exactly `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`; size 5,214,168 bytes; 1,245 zip entries; 1,243 JSON files; `ZipFile.testzip()` returned `None`. |
| Compressed artifact index | `valid=True entries=40 valid_entries=40 offline_only=True`. |
| Structural joins | 71/71 frozen matches validated; 0 mismatches; 0 missing among frozen matches; 0 duplicate structural keys. Gaps 63, 66, and 70 are absent from both frozen corpus and Cricsheet. |
| Team/date/playoff mapping | Exact structural league number or playoff stage, exact date, and exact canonical two-team set were independently enforced; no mismatches. All four playoff structural keys (qualifier-1, eliminator, qualifier-2, final) validated. |
| Future/target-season data | 2025 and 2026 are present (74 matches each) but excluded from 2024 feature construction. Mutating all post-2024 zip payloads produced zero feature diffs in the offline mutation audit. |
| Same-day eligibility | 20 same-date candidates across 10 doubleheader dates; 0 admitted under the terminal-proxy rule. No same-day feature leakage was found. |
| First-ball modality availability | Across all 71 matches, 0 intervals had `cricket_available=True` before the first visible ball `updated_at`. One early interval had zero legal balls because the first visible delivery was a wide; that is still visible cricket state. |
| Delivery aggregation | Independent recomputation over all 1,243 JSON files exactly matched production per-player batting runs/balls, bowling conceded/legal balls/wickets, and super-over exclusion counts; 0 mismatches. 175 super-over deliveries were excluded. |
| Player registry internal resolution | 0 unresolved official-player-list entries; 0 unresolved delivery names. |
| Feature orientation | Differentials are consistently team A minus team B in code. Bowling economy remains a lower-is-better raw metric, so its favorable sign is opposite to strike rate/win rate; no inversion bug was found. |
| Walk-forward splitting | Whole-match expanding windows; no match appears in both train/validation/test. Training rows are filtered by `result_available_time < evaluation_start`. |
| Reproduction after fixes | `matches=71 folds=9 comparisons=40 validated_joins=71 warnings=1`; models, comparisons, folds, data-quality, linkage rows, linkage validation, and player coverage exactly match the committed artifacts. Only generated timestamps, output paths/CLI metadata, and git reproducibility metadata differ. |
| Frozen baseline reconciliation after fixes | `missing_reference_artifacts=[]`, `matched_rows=12`, `mismatched_rows=0`, `all_available_references_matched=True`. |

## Numerical robustness of the negative result

Positive differences mean the player model is worse than the reference.

| Comparison | Metric | Mean difference | Raw p | Artifact Holm p (40) | Player-only Holm p (8) |
|---|---:|---:|---:|---:|---:|
| player-lagged vs cricket+market | Brier | +0.014944999086429992 | 0.028194361127774445 | 0.5932813437312537 | 0.21595680863827235 |
| player-lagged vs cricket+market | log loss | +0.03136785256067912 | 0.03079384123175365 | 0.5932813437312537 | 0.21595680863827235 |
| player-firstball vs cricket+market | Brier | +0.009679922690338306 | 0.11597680463907219 | 1.0 | 0.44631073785242953 |
| player-firstball vs cricket+market | log loss | +0.02032086735551942 | 0.11157768446310738 | 1.0 | 0.44631073785242953 |
| team-strength+player-lagged vs team-strength | Brier | +0.015691174990054922 | 0.026994601079784044 | 0.5932813437312537 | 0.21595680863827235 |
| team-strength+player-lagged vs team-strength | log loss | +0.03282397584233265 | 0.02979404119176165 | 0.5932813437312537 | 0.21595680863827235 |
| team-strength+player-firstball vs team-strength | Brier | +0.006490990379573636 | 0.20475904819036192 | 1.0 | 0.44631073785242953 |
| team-strength+player-firstball vs team-strength | log loss | +0.014765122218806236 | 0.17176564687062587 | 1.0 | 0.44631073785242953 |

The occasional raw `p < 0.05` for lagged-player comparisons is in the harmful direction, not evidence of hidden benefit. The firstball scenario is information-advantaged but still non-significant and positive/worse.

## Artifact wording assessment

The artifacts correctly avoid calling `info.players` a pure playing XI, disclose replacement ambiguity, separate the firstball scenario, disclose the terminal-ball proxy, and carry a multiple-comparisons warning. The main overclaim risk is the phrase that historical statistics are "visible strictly before the target match." Given the revised rolling archive, that should be interpreted as a structural eligibility rule over the immutable snapshot, not proof of contemporaneous public visibility. The phrase "causal player_lagged" is accurate for target-roster independence and feature timing, but not evidence of pregame predictive utility because the evaluated models are cricket+market in-match models.

## Regression fixes made

1. `src/ipl_sentiment_trading/eval/player_strength_experiment.py`: baseline reconciliation now resolves and reads plain-or-compressed artifacts through `artifact_exists`/`read_artifact_text`.
2. `src/ipl_sentiment_trading/eval/player_strength.py`: linkage JSON writing now uses `write_artifact_text`, so large linkage artifacts get deterministic gzip storage plus integrity sidecars and do not shadow stale compressed artifacts.
3. `tests/test_player_strength.py`: added offline regression tests for both fixes.

No frozen `data/`, `archive/`, or `examples/` files, `README.md`, or `docs/research/RESEARCH_LEDGER.md` were edited.

## Validation

- `.venv/bin/ruff check src tests`: passed.
- `.venv/bin/pytest -q`: `275 passed in 85.01s`.
- All validation was offline; no external provider or network access was used.

## Remaining limitations

- No external or point-in-time Cricsheet revision history is available offline, so H1 cannot be conclusively resolved.
- No external player-registry authority was used; identity validation is internal only.
- No standalone player-only, player+market, or pregame-only player model was estimated. Such a model would answer a different question and should be a clearly labeled new experiment, not a silent replacement for this sensitivity.
- The experiment uses simple shrinkage/proxy statistics. A richer player model may be useful, but the current null cannot be generalized to all possible player-strength constructions.
- Coverage-selection/inference caveats remain: paired tests use overlapping scored matches, but comparisons have different coverage across model families and the Holm family is broad/post hoc.
