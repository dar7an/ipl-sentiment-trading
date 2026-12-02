# Frozen-corpus VADER lead/lag/placebo scan — 2026-12-02

Status: **exploratory and not confirmatory**. This scan measures interval-resolution associations only; it does not identify causality or executable predictive value.

## Method

- Sentiment: offline VADER plus cricket lexicon, team-A mean minus team-B mean, with no retrospective upvote weighting.
- Rows: frozen point-in-time intervals; comments outside their half-open windows are quarantined; pregame and terminal-censored intervals are excluded.
- Targets: same-interval team-A-favorable runs, team-A-favorable wickets, and boundary-stamped de-vigged market revisions.
- Offsets: negative means the target interval precedes sentiment (reaction direction), zero is explicitly simultaneous, and positive means the target follows sentiment (leading direction).
- Effect size: within-match Pearson correlation, averaged over match clusters. Bootstrap intervals resample matches; sign-flip p-values use match-level effects; Holm correction covers the 15 real target/offset arms.
- Placebo: sentiment values use quarter/half/three-quarter circular rotations within each match while in-scope timestamps and targets remain fixed; the placebo-adjusted estimand is the matched real-minus-placebo correlation difference.
- Timestamp uncertainty: adjacent intervals sharing a boundary are counted as contiguous. The nominal scan retains them because the estimand is interval-level; a guarded sensitivity drops them rather than pretending exact boundary ordering.
- Chronological evaluation: expanding train/validation/test walk-forward blocks over whole matches. Because the scan is unfitted, train/validation do not alter coefficients; the pooled test union is a temporal holdout/stability sample, not model confirmation.

## Corpus support

| Quantity | Count |
|---|---:|
| Match files | 71 |
| Structurally usable matches | 67 |
| Walk-forward test matches pooled | 40 |
| Interval rows in usable matches | 3221 |
| In-scope rows after pregame/terminal exclusions | 2988 |
| Terminal intervals censored | 99 |
| Point-in-time comments used in usable matches | 531389 |
| Comments quarantined in usable matches | 24 |
| Raw comments outside windows before match exclusion | 30289/567567 |
| Rows with minimum two-team sentiment volume | 2861 |
| Boundary-exact odds stamps | 2884/3221 (89.5%) |
| Rows with a boundary market revision | 2816 |
| Rows with signed cricket events | 2527 |

Structurally excluded matches: 32, 68, 69, 71. They are not repaired or silently included.

## Results

Effects are mean within-match correlations. Positive market/run/wicket targets are favorable to team A. CIs are match-cluster bootstrap intervals.

| Target | Offset | Direction | Matches | Pairs | Effect [CI] | Holm p | Placebo effect | Real−placebo [CI] | Guarded effect [CI] | Interpretation |
|---|---:|---|---:|---:|---|---:|---:|---:|---|---|
| de-vigged team-A market revision | -2 | lag/reaction | 39 | 1463 | +0.0739 [+0.0197, +0.1308] | 0.1914 | +0.0479 | +0.0260 [-0.0347, +0.0856] | +0.0739 [+0.0168, +0.1284] | association with earlier target intervals, consistent with a reaction pattern if robust |
| de-vigged team-A market revision | -1 | lag/reaction | 39 | 1471 | +0.1627 [+0.1045, +0.2208] | 0.0030 | +0.0576 | +0.1051 [+0.0370, +0.1720] | — [—, —] | association with earlier target intervals, consistent with a reaction pattern if robust |
| de-vigged team-A market revision | +0 | simultaneous | 39 | 1464 | +0.1857 [+0.1359, +0.2378] | 0.0030 | +0.0172 | +0.1685 [+0.1129, +0.2262] | — | same-interval association; ordering is deliberately unresolved |
| de-vigged team-A market revision | +1 | lead/predictive | 39 | 1430 | -0.0552 [-0.1080, -0.0007] | 0.4823 | +0.0303 | -0.0855 [-0.1407, -0.0270] | — [—, —] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |
| de-vigged team-A market revision | +2 | lead/predictive | 38 | 1379 | +0.0022 [-0.0559, +0.0645] | 1.0000 | -0.0261 | +0.0283 [-0.0319, +0.0923] | +0.0022 [-0.0568, +0.0658] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |
| team-A-favorable runs | -2 | lag/reaction | 40 | 1326 | +0.0474 [-0.0222, +0.1130] | 1.0000 | +0.0170 | +0.0304 [-0.0347, +0.0936] | +0.0474 [-0.0200, +0.1164] | association with earlier target intervals, consistent with a reaction pattern if robust |
| team-A-favorable runs | -1 | lag/reaction | 40 | 1356 | +0.0554 [-0.0144, +0.1263] | 0.9420 | +0.0228 | +0.0326 [-0.0291, +0.0962] | — [—, —] | association with earlier target intervals, consistent with a reaction pattern if robust |
| team-A-favorable runs | +0 | simultaneous | 40 | 1383 | +0.0679 [+0.0102, +0.1196] | 0.1914 | +0.0128 | +0.0551 [+0.0048, +0.1024] | — | same-interval association; ordering is deliberately unresolved |
| team-A-favorable runs | +1 | lead/predictive | 40 | 1323 | -0.0307 [-0.0974, +0.0382] | 1.0000 | +0.0168 | -0.0475 [-0.1090, +0.0148] | — [—, —] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |
| team-A-favorable runs | +2 | lead/predictive | 39 | 1271 | -0.0076 [-0.0855, +0.0644] | 1.0000 | -0.0149 | +0.0072 [-0.0588, +0.0779] | -0.0076 [-0.0874, +0.0674] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |
| team-A-favorable wickets | -2 | lag/reaction | 40 | 1326 | +0.0557 [-0.0063, +0.1178] | 0.6367 | +0.0179 | +0.0379 [-0.0212, +0.0959] | +0.0557 [-0.0045, +0.1117] | association with earlier target intervals, consistent with a reaction pattern if robust |
| team-A-favorable wickets | -1 | lag/reaction | 40 | 1356 | +0.0793 [+0.0183, +0.1384] | 0.1896 | +0.0230 | +0.0563 [-0.0055, +0.1154] | — [—, —] | association with earlier target intervals, consistent with a reaction pattern if robust |
| team-A-favorable wickets | +0 | simultaneous | 40 | 1383 | +0.1228 [+0.0788, +0.1683] | 0.0030 | +0.0106 | +0.1122 [+0.0661, +0.1606] | — | same-interval association; ordering is deliberately unresolved |
| team-A-favorable wickets | +1 | lead/predictive | 40 | 1323 | -0.0282 [-0.0851, +0.0302] | 1.0000 | +0.0201 | -0.0483 [-0.1114, +0.0148] | — [—, —] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |
| team-A-favorable wickets | +2 | lead/predictive | 39 | 1271 | -0.0008 [-0.0602, +0.0621] | 1.0000 | -0.0074 | +0.0066 [-0.0435, +0.0600] | -0.0008 [-0.0640, +0.0618] | association with later target intervals, consistent with a leading pattern only if robust and placebo-discordant |

## Bottom line

- No positive-offset arm passes the joint nominal, placebo-discordance, and boundary-guarded criteria. This scan therefore provides no statistically defensible evidence that VADER sentiment leads later market or cricket intervals.
- The strongest directed signal is nominal rather than confirmatory: de-vigged team-A market revision at -1 remains after Holm correction, but adjacent-boundary timing cannot survive the uncertainty guard.
- Same-interval associations are visible, especially for market revision and wickets, but simultaneity is explicitly unordered and cannot distinguish reaction from anticipation.
- Because quote provenance and adjacent-interval ordering are unresolved, the causal lead/lag estimand is inconclusive in this corpus; this is not proof that sentiment is noise.


## Walk-forward stability

Each fold uses an expanding train prefix, the next validation block, and a later non-overlapping test block. Entries below summarize only the sign/count of estimable fold-level mean effects; full fold values are in the JSON artifact.

| Target | Offset | Folds estimable | Positive fold means | Negative fold means | Mean of fold means |
|---|---:|---:|---:|---:|---:|
| de-vigged team-A market revision | -2 | 8/8 | 6 | 2 | +0.0719 |
| de-vigged team-A market revision | -1 | 8/8 | 8 | 0 | +0.1625 |
| de-vigged team-A market revision | +0 | 8/8 | 8 | 0 | +0.1852 |
| de-vigged team-A market revision | +1 | 8/8 | 1 | 7 | -0.0548 |
| de-vigged team-A market revision | +2 | 8/8 | 5 | 3 | +0.0044 |
| team-A-favorable runs | -2 | 8/8 | 4 | 4 | +0.0474 |
| team-A-favorable runs | -1 | 8/8 | 6 | 2 | +0.0554 |
| team-A-favorable runs | +0 | 8/8 | 7 | 1 | +0.0679 |
| team-A-favorable runs | +1 | 8/8 | 2 | 6 | -0.0307 |
| team-A-favorable runs | +2 | 8/8 | 3 | 5 | -0.0057 |
| team-A-favorable wickets | -2 | 8/8 | 6 | 2 | +0.0557 |
| team-A-favorable wickets | -1 | 8/8 | 8 | 0 | +0.0793 |
| team-A-favorable wickets | +0 | 8/8 | 7 | 1 | +0.1228 |
| team-A-favorable wickets | +1 | 8/8 | 2 | 6 | -0.0282 |
| team-A-favorable wickets | +2 | 8/8 | 6 | 2 | -0.0003 |

## Interpretation guardrails

- A positive lag/reaction association is evidence of a reaction pattern only descriptively; it does not prove which event caused which comment.
- A positive lead association is not evidence of causal or tradable foresight unless it is robust, placebo-discordant, and survives market/cricket controls in a provenance-valid dataset.
- Same-interval estimates are simultaneity diagnostics. They must never be described as leading or lagging evidence.
- Wide intervals or insufficient cluster support are inconclusive, not negative proof.

## Warnings

- Most odds prints are exactly synchronized to interval boundaries; exact intra-interval ordering is not identified.
- Structurally invalid matches are excluded rather than repaired.
- The estimator is unfitted; chronological train/validation/test blocks measure temporal stability only.

## Limitations

1. Odds prints are almost always exactly synchronized to interval boundaries and `last_update` is not archived receipt/publication proof, so market timing uncertainty is unbounded rather than merely one resolution bin.
2. Ball `updated_at` is an update/visibility proxy, not a verified event time; late correction rows can distort event alignment and terminal censoring.
3. Timestamps are naive local wall times; matches 32, 68, 69, and 71 have irreconcilable interval-date structure and are excluded rather than repaired. Adjacent-offset guarded estimates additionally collapse because contiguous interval boundaries cannot establish exact ordering.
4. Team attribution is lexical and cannot reliably handle sarcasm, player-team ambiguity, or match-neutral text.
5. The signed run/wicket targets are crude orientations, not win-probability event values; they do not control for chase state, wickets in hand, or innings transitions.
6. Associations are unadjusted for time-varying market and cricket state. This scan is therefore a lead/lag diagnostic, not the incremental predictive estimand in the walk-forward proper-score evaluation.
7. One season, missing matches 63/66/70, no playing-XI data, retrospective Reddit collection artifacts, and possible selection bias remain unresolved.

## Machine-readable output

The complete arm diagnostics, exclusions, fold assignments, and assumptions are stored in the sibling JSON artifact.
