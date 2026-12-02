# Leak-aware multi-season pregame cricket-strength baseline

Generated: `2026-12-02T21:49:49.831095+00:00`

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
| `team_elo_result` | 1.000 | 1133 | 0.251003 | 0.695600 |
| `player_lagged` | 1.000 | 1133 | 0.250403 | 0.693997 |
| `team_plus_player` | 1.000 | 1133 | 0.251082 | 0.695739 |

Positive paired differences mean the first model is worse than the reference. Intervals are percentile bootstrap intervals over match-level mean differences; p-values use the match-level sign-flip test with Holm correction across the predeclared comparison family.

## Holm-controlled causal comparisons

| comparison | metric | mean diff | 95% CI | raw p | Holm p |
|---|---|---:|---:|---:|---:|
| `team_identity` vs `intercept_prior_frequency` | brier | +0.001246 | [-0.001237, +0.003845] | 0.3405 | 1.0000 |
| `team_identity` vs `intercept_prior_frequency` | log_loss | +0.002645 | [-0.002409, +0.007983] | 0.3217 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | brier | +0.000393 | [-0.001127, +0.002016] | 0.6335 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | log_loss | +0.001232 | [-0.002318, +0.005601] | 0.6005 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | brier | -0.000207 | [-0.001869, +0.001487] | 0.8102 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | log_loss | -0.000371 | [-0.003719, +0.003030] | 0.8302 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | brier | +0.000472 | [-0.001800, +0.002826] | 0.6905 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | log_loss | +0.001371 | [-0.003532, +0.006636] | 0.6071 | 1.0000 |
| `team_plus_player` vs `team_identity` | brier | -0.001302 | [-0.003732, +0.000808] | 0.2675 | 1.0000 |
| `team_plus_player` vs `team_identity` | log_loss | -0.002679 | [-0.007670, +0.001628] | 0.2637 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | brier | +0.000079 | [-0.001272, +0.001410] | 0.9072 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | log_loss | +0.000139 | [-0.002605, +0.002779] | 0.9172 | 1.0000 |

## Negative and null results

- team_identity was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.001246, Holm p=1.0000).
- team_identity was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.002645, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000393, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001232, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference -0.000207, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference -0.000371, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000472, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001371, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on brier after Holm correction (mean paired difference -0.001302, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on log_loss after Holm correction (mean paired difference -0.002679, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on brier after Holm correction (mean paired difference +0.000079, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on log_loss after Holm correction (mean paired difference +0.000139, Holm p=1.0000).

## Non-causal sensitivity scenarios

These are not primary evidence. They condition on target-match roster or toss fields whose publication/revelation times are absent from the archive.

| scenario | coverage | scored decisive matches | Brier | log loss |
|---|---:|---:|---:|---:|
| `noncausal_target_roster_plus_team` | 1.000 | 1133 | 0.250006 | 0.693654 |
| `noncausal_toss_plus_team` | 1.000 | 1133 | 0.250682 | 0.694990 |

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
| `team_elo_result` | [0.4, 0.5) | 556 | 0.478736 | 0.501799 | +0.023063 |
| `team_elo_result` | [0.5, 0.6) | 574 | 0.514910 | 0.505226 | -0.009684 |
| `player_lagged` | [0.3, 0.4) | 4 | 0.364181 | 0.750000 | +0.385819 |
| `player_lagged` | [0.4, 0.5) | 619 | 0.473737 | 0.487884 | +0.014147 |
| `player_lagged` | [0.5, 0.6) | 509 | 0.519460 | 0.522593 | +0.003133 |
| `player_lagged` | [0.6, 0.7) | 1 | 0.625817 | 0.000000 | -0.625817 |
| `team_plus_player` | [0.0, 0.1) | 2 | 0.095427 | 0.500000 | +0.404573 |
| `team_plus_player` | [0.3, 0.4) | 8 | 0.366223 | 0.750000 | +0.383777 |
| `team_plus_player` | [0.4, 0.5) | 574 | 0.470398 | 0.484321 | +0.013923 |
| `team_plus_player` | [0.5, 0.6) | 547 | 0.523893 | 0.522852 | -0.001041 |
| `team_plus_player` | [0.6, 0.7) | 2 | 0.625839 | 0.000000 | -0.625839 |

## Season-level stability

The full causal structural model is compared descriptively with the intercept baseline by season; these slices are small and are not separate Holm-controlled hypotheses.

| season | scored | intercept Brier | full-model Brier | full minus intercept |
|---|---:|---:|---:|---:|
| 2009 | 14 | 0.258350 | 0.272801 | +0.014451 |
| 2009/10 | 60 | 0.251353 | 0.261938 | +0.010585 |
| 2011 | 72 | 0.250500 | 0.250630 | +0.000130 |
| 2012 | 74 | 0.250491 | 0.246890 | -0.003601 |
| 2013 | 76 | 0.248657 | 0.248798 | +0.000141 |
| 2014 | 60 | 0.253455 | 0.252872 | -0.000583 |
| 2015 | 57 | 0.249794 | 0.251305 | +0.001512 |
| 2016 | 60 | 0.251156 | 0.250332 | -0.000825 |
| 2017 | 59 | 0.250150 | 0.251584 | +0.001434 |
| 2018 | 60 | 0.250263 | 0.248577 | -0.001685 |
| 2019 | 59 | 0.251520 | 0.250141 | -0.001379 |
| 2020/21 | 60 | 0.250527 | 0.251660 | +0.001133 |
| 2021 | 60 | 0.249353 | 0.245492 | -0.003860 |
| 2022 | 74 | 0.250221 | 0.255549 | +0.005328 |
| 2023 | 73 | 0.249117 | 0.245514 | -0.003603 |
| 2024 | 71 | 0.249726 | 0.251527 | +0.001800 |
| 2025 | 71 | 0.252286 | 0.251954 | -0.000332 |
| 2026 | 73 | 0.250766 | 0.250334 | -0.000432 |

## Missingness and data-quality notes

- Tie/eliminator outcomes count as decisive match winners; explicit no-results remain preserved in panels but outside binary scoring.
- Unresolved player-list entries: 0; unresolved delivery names: 0; super-over deliveries excluded from performance aggregates: 175.
- Team win/Elo states use decisive matches only; observed no-result deliveries still contribute to team run-rate and player performance states because they are valid pre-target play.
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
