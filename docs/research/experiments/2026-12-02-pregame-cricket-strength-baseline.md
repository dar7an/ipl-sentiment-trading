# Leak-aware multi-season pregame cricket-strength baseline

Generated: `2026-12-02T22:13:40.614331+00:00`

## Primary verdict

**Negative result:** structurally prior cricket-strength statistics did not show robust, statistically significant predictive improvement over the expanding intercept/prior-frequency baseline in this match-level walk-forward evaluation.

This is evidence about simple structural priors only. It is not evidence about market efficiency and uses no odds or sentiment.

## Data integrity and causal construction

- Immutable archive: `research-output/cricsheet-player-xi/ipl_json.zip`
- Offline SHA-256 validated: `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495` (5214168 bytes)
- Archive rows: 1243 matches, 2008-04-18 through 2026-05-31; 1234 decisive and 9 no-result rows preserved.
- Evaluated rows after burn-in: 1142 (1133 decisive; 9 no-result rows preserved but unscored).
- Exact same-day start/end times are absent, so same-availability-date matches are never used in one another's feature history. Same-day Elo changes are batch-applied only for later dates. The archive has 297 multi-match availability dates and 2 multi-date matches.
- Walk-forward burn-in required 100 decisive training matches; logistic coefficients refit every 40 decisive test matches at block starts.
- Primary causal models use no target-match `info.players`, toss, outcome, or target deliveries.
- Target-roster and toss configurations below are explicitly non-causal post-hoc sensitivity scenarios because publication/revelation times are absent.
- Cricsheet is a retrospectively revised rolling snapshot, not point-in-time history; availability-date-causal feature ordering inside the immutable artifact does not prove historical public availability of every revision, correction, player-list representation, or delivery annotation.

## Causal predictive scores

| model | coverage | scored decisive matches | Brier | log loss |
|---|---:|---:|---:|---:|
| `intercept_prior_frequency` | 1.000 | 1133 | 0.250610 | 0.694368 |
| `team_identity` | 0.970 | 1099 | 0.251867 | 0.697035 |
| `team_elo_result` | 1.000 | 1133 | 0.251003 | 0.695600 |
| `player_lagged` | 1.000 | 1133 | 0.250401 | 0.693994 |
| `team_plus_player` | 1.000 | 1133 | 0.251081 | 0.695736 |

Positive paired differences mean the first model is worse than the reference. Intervals are percentile bootstrap intervals over match-level mean differences; p-values use the match-level sign-flip test with Holm correction across the predeclared comparison family.

## Holm-controlled causal comparisons

| comparison | metric | mean diff | 95% CI | raw p | Holm p |
|---|---|---:|---:|---:|---:|
| `team_identity` vs `intercept_prior_frequency` | brier | +0.001246 | [-0.001237, +0.003845] | 0.3405 | 1.0000 |
| `team_identity` vs `intercept_prior_frequency` | log_loss | +0.002645 | [-0.002409, +0.007983] | 0.3217 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | brier | +0.000393 | [-0.001127, +0.002016] | 0.6335 | 1.0000 |
| `team_elo_result` vs `intercept_prior_frequency` | log_loss | +0.001232 | [-0.002318, +0.005601] | 0.6005 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | brier | -0.000209 | [-0.001874, +0.001485] | 0.8080 | 1.0000 |
| `player_lagged` vs `intercept_prior_frequency` | log_loss | -0.000374 | [-0.003730, +0.003025] | 0.8288 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | brier | +0.000471 | [-0.001799, +0.002823] | 0.6913 | 1.0000 |
| `team_plus_player` vs `intercept_prior_frequency` | log_loss | +0.001368 | [-0.003535, +0.006636] | 0.6089 | 1.0000 |
| `team_plus_player` vs `team_identity` | brier | -0.001303 | [-0.003736, +0.000809] | 0.2669 | 1.0000 |
| `team_plus_player` vs `team_identity` | log_loss | -0.002682 | [-0.007680, +0.001621] | 0.2631 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | brier | +0.000077 | [-0.001273, +0.001411] | 0.9092 | 1.0000 |
| `team_plus_player` vs `team_elo_result` | log_loss | +0.000136 | [-0.002605, +0.002771] | 0.9194 | 1.0000 |

## Negative and null results

- team_identity was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.001246, Holm p=1.0000).
- team_identity was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.002645, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000393, Holm p=1.0000).
- team_elo_result was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001232, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference -0.000209, Holm p=1.0000).
- player_lagged was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference -0.000374, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on brier after Holm correction (mean paired difference +0.000471, Holm p=1.0000).
- team_plus_player was not significantly different from intercept_prior_frequency on log_loss after Holm correction (mean paired difference +0.001368, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on brier after Holm correction (mean paired difference -0.001303, Holm p=1.0000).
- team_plus_player was not significantly different from team_identity on log_loss after Holm correction (mean paired difference -0.002682, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on brier after Holm correction (mean paired difference +0.000077, Holm p=1.0000).
- team_plus_player was not significantly different from team_elo_result on log_loss after Holm correction (mean paired difference +0.000136, Holm p=1.0000).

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
| `player_lagged` | [0.4, 0.5) | 619 | 0.473730 | 0.487884 | +0.014154 |
| `player_lagged` | [0.5, 0.6) | 509 | 0.519456 | 0.522593 | +0.003138 |
| `player_lagged` | [0.6, 0.7) | 1 | 0.625817 | 0.000000 | -0.625817 |
| `team_plus_player` | [0.0, 0.1) | 2 | 0.095427 | 0.500000 | +0.404573 |
| `team_plus_player` | [0.3, 0.4) | 8 | 0.366223 | 0.750000 | +0.383777 |
| `team_plus_player` | [0.4, 0.5) | 573 | 0.470337 | 0.483421 | +0.013083 |
| `team_plus_player` | [0.5, 0.6) | 548 | 0.523847 | 0.523723 | -0.000124 |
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
| 2014 | 60 | 0.253455 | 0.252827 | -0.000628 |
| 2015 | 57 | 0.249794 | 0.251319 | +0.001526 |
| 2016 | 60 | 0.251156 | 0.250325 | -0.000831 |
| 2017 | 59 | 0.250150 | 0.251596 | +0.001446 |
| 2018 | 60 | 0.250263 | 0.248556 | -0.001707 |
| 2019 | 59 | 0.251520 | 0.250146 | -0.001374 |
| 2020/21 | 60 | 0.250527 | 0.251665 | +0.001137 |
| 2021 | 60 | 0.249353 | 0.245494 | -0.003859 |
| 2022 | 74 | 0.250221 | 0.255551 | +0.005330 |
| 2023 | 73 | 0.249117 | 0.245516 | -0.003601 |
| 2024 | 71 | 0.249726 | 0.251531 | +0.001805 |
| 2025 | 71 | 0.252286 | 0.251949 | -0.000337 |
| 2026 | 73 | 0.250766 | 0.250335 | -0.000431 |

## Missingness and data-quality notes

- Tie/eliminator outcomes count as decisive match winners; explicit no-results remain preserved in panels but outside binary scoring.
- Unresolved player-list entries: 0; unresolved delivery names: 0; super-over deliveries excluded from performance aggregates: 175.
- Team win/Elo states use decisive matches only; observed no-result deliveries still contribute to team run-rate and player performance states because they are valid pre-target play.
- Null feature values are preserved at construction and represented inside ridge logistic models by train-fold missingness indicators rather than silently treating absent history as zero performance.
- Team-identity coverage below 1.0 reflects abstention when either franchise had never appeared in the training history.

## Limitations

- Cricsheet is a retrospectively revised rolling snapshot, not point-in-time history; availability-date-causal feature ordering inside the immutable artifact does not prove historical public availability of every revision, correction, player-list representation, or delivery annotation.
- Dates are the finest reliable time resolution in the archive; same-availability-date matches are excluded from one another's history, which is conservative but discards information from completed first matches on doubleheader days. Multi-date matches are available only on their last listed date.
- The binary estimand is alphabetically first canonical team win versus loss among decisive matches; it is not a market outcome, home/away outcome, or probability of a decisive match occurring.
- Team run-rate proxies are observed scoring-rate differentials, not official IPL net run rate, because reduced-over allocations and all-out adjustments are outside this structural calculation.
- Elo uses fixed K=32, no home advantage, simultaneous same-day updates, and 75% between-season retention; these fixed choices are simple ratings rather than optimized hyperparameters.
- Official players lists include replacements/substitutes and are not validated pure starting XIs; lagged rosters are prior structural proxies rather than confirmed target lineups.
- Logistic coefficients are refit only at chronological block boundaries to keep the multi-season evaluation tractable; pregame feature state still updates using strictly prior availability dates inside each block.
- Match-level bootstrap and sign-flip inference treat matches as approximately independent despite shared teams, players, venues, season drift, and tournament structure.
- No odds, sentiment, venue, home advantage, injury, auction, or point-in-time availability data are included; this is a lower-bound structural baseline, not a best possible cricket model.

## Reproduction

Offline command:

```bash
.venv/bin/python -m ipl_sentiment_trading.research.pregame_strength_experiment
```

The JSON artifact contains exact configuration, fold membership, model summaries, calibration bins, match-cluster inference, missingness, negative results, and limitations. JSONL artifacts contain the compressed feature and prediction panels.
