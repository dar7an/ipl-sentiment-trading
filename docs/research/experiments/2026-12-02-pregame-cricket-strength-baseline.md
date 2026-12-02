# Leak-aware multi-season pregame cricket-strength baseline

Generated: `2026-12-02T21:42:49.253487+00:00`

## Primary verdict

**Negative result:** structurally prior cricket-strength statistics did not show robust, statistically significant predictive improvement over the expanding intercept/prior-frequency baseline in this match-level walk-forward evaluation.

This is evidence about simple structural priors only. It is not evidence about market efficiency and uses no odds or sentiment.

## Data integrity and causal construction

- Immutable archive: `research-output/cricsheet-player-xi/ipl_json.zip`
- Offline SHA-256 validated: `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495` (5214168 bytes)
- Archive rows: 1243 matches, 2008-04-18 through 2026-05-31; 1234 decisive and 9 no-result rows preserved.
- Evaluated rows after burn-in: 1142 (1133 decisive; 9 no-result rows preserved but unscored).
- Exact same-day start/end times are absent, so same-day matches are never used in one another's feature history. Same-day Elo changes are batch-applied only for later dates. The archive has 296 multi-match dates.
- Walk-forward burn-in required 100 decisive training matches; logistic coefficients refit every 40 decisive test matches at block starts.
- Primary causal models use no target-match `info.players`, toss, outcome, or target deliveries.
- Target-roster and toss configurations below are explicitly non-causal post-hoc sensitivity scenarios because publication/revelation times are absent.
- Cricsheet is a retrospectively revised rolling snapshot, not point-in-time history; date-causal feature ordering inside the immutable artifact does not prove historical public availability of every revision, correction, player-list representation, or delivery annotation.

## Causal predictive scores

| model | coverage | scored decisive matches | Brier | log loss |
|---|---:|---:|---:|---:|
| `intercept_prior_frequency` | 1.000 | 1133 | 0.250610 | 0.694368 |
| `team_identity` | 0.970 | 1099 | 0.251867 | 0.697035 |
| `team_elo_result` | 1.000 | 1133 | 0.251005 | 0.695604 |
| `player_lagged` | 1.000 | 1133 | 0.250403 | 0.693997 |
| `team_plus_player` | 1.000 | 1133 | 0.251084 | 0.695742 |

Positive paired differences mean the first model is worse than the reference. Intervals are percentile bootstrap intervals over match-level mean differences; p-values use the match-level sign-flip test with Holm correction across the predeclared comparison family.

## Holm-controlled causal comparisons

| comparison | metric | mean diff | 95% CI | raw p | Holm p |
|---|---|---:|---:|---:|---:|
| `team_identity` vs `intercept_prior_frequency` | brier | +0.001246 | [-0.001237, +0.003845] | 0.3405 | 1.0000 |
| `team_identity` vs `intercept_prior_frequency` | log_loss | +0.002645 | [-0.002409, +0.007983] | 0.3217 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | brier | +0.000395 | [-0.001128, +0.002017] | 0.6325 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | log_loss | +0.001236 | [-0.002308, +0.005602] | 0.5971 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | brier | -0.000207 | [-0.001869, +0.001487] | 0.8102 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | log_loss | -0.000371 | [-0.003719, +0.003030] | 0.8302 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | brier | +0.000474 | [-0.001798, +0.002829] | 0.6905 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | log_loss | +0.001374 | [-0.003529, +0.006640] | 0.6059 | 1.0000 |
| `team_plus_player` vs `team_identity` | brier | -0.001301 | [-0.003732, +0.000807] | 0.2675 | 1.0000 |
| `team_plus_player` vs `team_identity` | log_loss | -0.002677 | [-0.007667, +0.001630] | 0.2643 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | brier | +0.000078 | [-0.001273, +0.001407] | 0.9088 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | log_loss | +0.000138 | [-0.002608, +0.002777] | 0.9178 | 1.0000 |

## Negative and null results

- team_identity was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.001246, Holm p=1.0000).
- team_identity was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.002645, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000395, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001236, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference -0.000207, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference -0.000371, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000474, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001374, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on brier after Holm correction (mean paired difference -0.001301, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on log_loss after Holm correction (mean paired difference -0.002677, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on brier after Holm correction (mean paired difference +0.000078, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on log_loss after Holm correction (mean paired difference +0.000138, Holm p=1.0000).

## Non-causal sensitivity scenarios

These are not primary evidence. They condition on target-match roster or toss fields whose publication/revelation times are absent from the archive.

| scenario | coverage | scored decisive matches | Brier | log loss |
|---|---:|---:|---:|---:|
| `noncausal_target_roster_plus_team` | 1.000 | 1133 | 0.250007 | 0.693657 |
| `noncausal_toss_plus_team` | 1.000 | 1133 | 0.250684 | 0.694994 |

## Calibration among scored causal predictions

Empty uniform bins are omitted. Small extreme bins are unstable and are descriptive rather than independent binomial evidence.

| model | bin | n | mean predicted | observed | observed - predicted |
|---|---:|---:|---:|---:|---:|
| `intercept_prior_frequency` | [0.4, 0.5) | 605 | 0.484424 | 0.523967 | +0.039543 |
| `intercept_prior_frequency` | [0.5, 0.6) | 528 | 0.506062 | 0.481061 | -0.025002 |
| `team_identity` | [0.1, 0.2) | 1 | 0.179960 | 0.000000 | -0.179960 |
| `team_identity` | [0.2, 0.3) | 2 | 0.293108 | 0.500000 | +0.206892 |
| `team_identity` | [0.3, 0.4) | 24 | 0.360214 | 0.625000 | +0.264786 |
| `team_identity` | [0.4, 0.5) | 531 | 0.471334 | 0.482109 | +0.010775 |
| `team_identity` | [0.5, 0.6) | 528 | 0.528929 | 0.518939 | -0.009990 |
| `team_identity` | [0.6, 0.7) | 13 | 0.628110 | 0.538462 | -0.089648 |
| `team_elo_result` | [0.0, 0.1) | 2 | 0.081848 | 0.500000 | +0.418152 |
| `team_elo_result` | [0.3, 0.4) | 1 | 0.364530 | 1.000000 | +0.635470 |
| `team_elo_result` | [0.4, 0.5) | 556 | 0.478721 | 0.503597 | +0.024876 |
| `team_elo_result` | [0.5, 0.6) | 574 | 0.514912 | 0.503484 | -0.011428 |
| `player_lagged` | [0.3, 0.4) | 4 | 0.364181 | 0.750000 | +0.385819 |
| `player_lagged` | [0.4, 0.5) | 619 | 0.473737 | 0.487884 | +0.014147 |
| `player_lagged` | [0.5, 0.6) | 509 | 0.519460 | 0.522593 | +0.003133 |
| `player_lagged` | [0.6, 0.7) | 1 | 0.625817 | 0.000000 | -0.625817 |
| `team_plus_player` | [0.0, 0.1) | 2 | 0.095427 | 0.500000 | +0.404573 |
| `team_plus_player` | [0.3, 0.4) | 8 | 0.366178 | 0.750000 | +0.383822 |
| `team_plus_player` | [0.4, 0.5) | 574 | 0.470392 | 0.484321 | +0.013929 |
| `team_plus_player` | [0.5, 0.6) | 547 | 0.523890 | 0.522852 | -0.001038 |
| `team_plus_player` | [0.6, 0.7) | 2 | 0.626042 | 0.000000 | -0.626042 |

## Season-level stability

The full causal structural model is compared descriptively with the intercept baseline by season; these slices are small and are not separate Holm-controlled hypotheses.

| season | scored | intercept Brier | full-model Brier | full minus intercept |
|---|---:|---:|---:|---:|
| 2009 | 14 | 0.258350 | 0.272801 | +0.014451 |
| 2009/10 | 60 | 0.251353 | 0.261938 | +0.010585 |
| 2011 | 72 | 0.250500 | 0.250630 | +0.000130 |
| 2012 | 74 | 0.250491 | 0.246861 | -0.003630 |
| 2013 | 76 | 0.248657 | 0.248794 | +0.000137 |
| 2014 | 60 | 0.253455 | 0.252907 | -0.000548 |
| 2015 | 57 | 0.249794 | 0.251303 | +0.001509 |
| 2016 | 60 | 0.251156 | 0.250341 | -0.000816 |
| 2017 | 59 | 0.250150 | 0.251580 | +0.001430 |
| 2018 | 60 | 0.250263 | 0.248573 | -0.001690 |
| 2019 | 59 | 0.251520 | 0.250147 | -0.001373 |
| 2020/21 | 60 | 0.250527 | 0.251662 | +0.001135 |
| 2021 | 60 | 0.249353 | 0.245499 | -0.003854 |
| 2022 | 74 | 0.250221 | 0.255546 | +0.005325 |
| 2023 | 73 | 0.249117 | 0.245510 | -0.003607 |
| 2024 | 71 | 0.249726 | 0.251522 | +0.001796 |
| 2025 | 71 | 0.252286 | 0.251966 | -0.000320 |
| 2026 | 73 | 0.250766 | 0.250349 | -0.000418 |

## Missingness and data-quality notes

- Tie/eliminator outcomes count as decisive match winners; explicit no-results remain preserved in panels but outside binary scoring.
- Unresolved player-list entries: 0; unresolved delivery names: 0; super-over deliveries excluded from performance aggregates: 175.
- Null feature values are preserved at construction and represented inside ridge logistic models by train-fold missingness indicators rather than silently treating absent history as zero performance.
- Team-identity coverage below 1.0 reflects abstention when either franchise had never appeared in the training history.

## Limitations

- Cricsheet is a retrospectively revised rolling snapshot, not point-in-time history; date-causal feature ordering inside the immutable artifact does not prove historical public availability of every revision, correction, player-list representation, or delivery annotation.
- Dates are the finest reliable time resolution in the archive; same-day matches are excluded from one another's history, which is conservative but discards information from completed first matches on doubleheader days.
- The binary estimand is alphabetically first canonical team win versus loss among decisive matches; it is not a market outcome, home/away outcome, or probability of a decisive match occurring.
- Team run-rate proxies are observed scoring-rate differentials, not official IPL net run rate, because reduced-over allocations and all-out adjustments are outside this structural calculation.
- Elo uses fixed K=32, no home advantage, simultaneous same-day updates, and 75% between-season retention; these fixed choices are simple ratings rather than optimized hyperparameters.
- Official players lists include replacements/substitutes and are not validated pure starting XIs; lagged rosters are prior structural proxies rather than confirmed target lineups.
- Logistic coefficients are refit only at chronological block boundaries to keep the multi-season evaluation tractable; pregame feature state still updates using strictly prior dates inside each block.
- Match-level bootstrap and sign-flip inference treat matches as approximately independent despite shared teams, players, venues, season drift, and tournament structure.
- No odds, sentiment, venue, home advantage, injury, auction, or point-in-time availability data are included; this is a lower-bound structural baseline, not a best possible cricket model.

## Reproduction

Offline command:

```bash
.venv/bin/python -m ipl_sentiment_trading.research.pregame_strength_experiment
```

The JSON artifact contains exact configuration, fold membership, model summaries, calibration bins, match-cluster inference, missingness, negative results, and limitations. JSONL artifacts contain the compressed feature and prediction panels.
