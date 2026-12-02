# Explicit team-attributed sentiment construct validation

Offline validation in the frozen IPL 2024 corpus. Event responses are descriptive reaction tests, not causal identification.

## Bottom line

- Team-attributed construct verdict: **control-only**.
- No team-aware event arm passed the fixed validation gate. Explicit team-attributed VADER may remain a negative/control measurement, but it is not validated as a predictive team-sentiment construct.
- Aggregate VADER retirement stands: it remains a negative/control input only.
- Predictive sensitivity justified: **False**; implemented: **False**.

## Measurement definitions and denominators

For a comment mentioning exactly one canonical team X, positive VADER affect is treated as affect toward/about X and negative affect as affect against/concerning X. This is only a measurement assumption; it does not prove supporter identity, fan-camp membership, or intent.

Canonical exact team-name/canonical-variant/official-abbreviation matching only. Primary rows mention exactly one team; both-team and unattributed comments are excluded from the primary construct and reported as separate comparison strata. No authors, player names, nicknames, pronouns, slogans, or noncanonical abbreviations are used.

Canonical alphabetical team ordering defines team A and team B for every A−B differential. Event responses are also reported in batting/bowling orientation so signs do not depend on alphabetical order.

- Matches available: 71
- Stored comments: 567567
- In-window comments: 537278
- Outside-window quarantined comments: 30289
- Scorable in-window comments: 529215
- Zero-comment matches: 69, 71

| Attribution stratum | In-window comments | Share |
|---|---:|---:|
| team_a_only | 35830 | 6.7% |
| team_b_only | 41094 | 7.6% |
| both | 6412 | 1.2% |
| neither | 453942 | 84.5% |

| Measurement set | In-window comments | Share |
|---|---:|---:|
| exact-one-team all-attributed | 76915 | 14.3% |
| exact-one-team clean-attributed | 74936 | 13.9% |
| exact-one-team quality-quarantined | 1979 | 0.4% |
| any quality-quarantined scorable text | 50988 | 9.5% |

Clean quarantine flags: deletion_marker, very_short, non_informative, contains_url, stream_spam, exact_duplicate_extra.

| Clean exclusion flag | Stored comments flagged |
|---|---:|
| deletion_marker | 6175 |
| very_short | 57423 |
| non_informative | 2286 |
| contains_url | 2163 |
| stream_spam | 436 |
| exact_duplicate_extra | 13817 |

## Interval coverage

| Variant | In-play nonterminal intervals | Any attributed coverage | Both-side coverage |
|---|---:|---:|---:|
| all_attributed | 3179 | 2970 (93.4%) | 2801 (88.1%) |
| clean_attributed | 3179 | 2970 (93.4%) | 2800 (88.1%) |

## Predeclared event-validation family

Holm correction within the fixed 12-hypothesis team-aware event-validation family. Empty tests are conservatively assigned p=1. Criteria: match-cluster mean response must have the predeclared event-specific sign; Holm-adjusted two-sided sign-flip p-value below 0.05 within the 12-hypothesis event family; at least one valid event-window row, one match cluster, and one relevant window-comment observation; the event-arm mean multiplied by its predeclared expected sign must exceed the corresponding quiet-window and terminal/post-result control means multiplied by that same sign; this is a deterministic descriptive comparison, not a causal test.

| Hypothesis | Events | Matches | Mean Δ | 95% CI | Holm p | Direction | Controls gate | Pass |
|---|---:|---:|---:|---|---:|---|---|---|
| boundary__all_attributed__batting_team | 429 | 65 | 0.041 | [0.002, 0.077] | 0.4499 | yes | quiet yes; terminal no | no |
| boundary__all_attributed__bowling_team | 390 | 65 | 0.005 | [-0.035, 0.044] | 1.0000 | no | quiet no; terminal yes | no |
| boundary__all_attributed__event_differential | 354 | 63 | 0.017 | [-0.038, 0.070] | 1.0000 | yes | quiet no; terminal no | no |
| boundary__clean_attributed__batting_team | 428 | 65 | 0.045 | [0.007, 0.084] | 0.3023 | yes | quiet yes; terminal no | no |
| boundary__clean_attributed__bowling_team | 388 | 65 | 0.003 | [-0.033, 0.039] | 1.0000 | no | quiet no; terminal yes | no |
| boundary__clean_attributed__event_differential | 351 | 62 | 0.025 | [-0.032, 0.081] | 1.0000 | yes | quiet no; terminal no | no |
| wicket__all_attributed__batting_team | 238 | 65 | -0.031 | [-0.071, 0.010] | 0.9238 | yes | quiet yes; terminal yes | no |
| wicket__all_attributed__bowling_team | 228 | 65 | 0.046 | [-0.006, 0.099] | 0.6751 | yes | quiet yes; terminal yes | no |
| wicket__all_attributed__event_differential | 221 | 65 | -0.080 | [-0.156, -0.005] | 0.3827 | yes | quiet yes; terminal yes | no |
| wicket__clean_attributed__batting_team | 236 | 64 | -0.029 | [-0.073, 0.014] | 1.0000 | yes | quiet yes; terminal yes | no |
| wicket__clean_attributed__bowling_team | 228 | 65 | 0.046 | [-0.005, 0.103] | 0.6999 | yes | quiet yes; terminal yes | no |
| wicket__clean_attributed__event_differential | 219 | 64 | -0.073 | [-0.148, 0.009] | 0.5669 | yes | quiet yes; terminal yes | no |

Passing hypotheses: none.
Failure counts (overlapping): wrong_direction=2, not_holm_significant=12, zero_coverage=0, not_stronger_than_quiet=4, not_stronger_than_terminal=4.

## Event-arm comparison and negative controls

Pre/post causal-visibility windows around isolated ball events. These are descriptive reaction tests, not causal identification: updated_at is visibility/update time, comments can be delayed, and no supporter intent is inferred. Nonterminal windows crossing the terminal censoring proxy are excluded; terminal windows are separate post-result controls.

| Arm | Metric | Valid rows | Matches | Mean Δ | 95% CI | p | Window-comment observations |
|---|---|---:|---:|---:|---|---:|---:|
| boundary | raw aggregate VADER | 476 | 65 | -0.002 | [-0.008, 0.005] | 0.6269 | 76367 |
| boundary | all-attributed batting-team affect | 429 | 65 | 0.041 | [0.002, 0.077] | 0.0450 | 5765 |
| boundary | all-attributed bowling-team affect | 390 | 65 | 0.005 | [-0.035, 0.044] | 0.7948 | 4884 |
| boundary | all-attributed event differential | 354 | 63 | 0.017 | [-0.038, 0.070] | 0.5353 | 9714 |
| boundary | clean-attributed batting-team affect | 428 | 65 | 0.045 | [0.007, 0.084] | 0.0252 | 5669 |
| boundary | clean-attributed bowling-team affect | 388 | 65 | 0.003 | [-0.033, 0.039] | 0.8622 | 4785 |
| boundary | clean-attributed event differential | 351 | 62 | 0.025 | [-0.032, 0.081] | 0.3915 | 9511 |
| boundary | both-team comments | 134 | 51 | 0.021 | [-0.067, 0.114] | 0.6639 | 571 |
| boundary | unattributed comments | 476 | 65 | -0.003 | [-0.009, 0.004] | 0.4665 | 64585 |
| boundary | quality-quarantined comments | 404 | 64 | -0.004 | [-0.022, 0.014] | 0.6585 | 5831 |
| boundary | quality-quarantined attributed differential | 2 | 1 | -0.096 | [—, —] | 1.0000 | 22 |
| wicket | raw aggregate VADER | 247 | 65 | 0.011 | [0.002, 0.020] | 0.0272 | 60595 |
| wicket | all-attributed batting-team affect | 238 | 65 | -0.031 | [-0.071, 0.010] | 0.1540 | 5249 |
| wicket | all-attributed bowling-team affect | 228 | 65 | 0.046 | [-0.006, 0.099] | 0.0844 | 3433 |
| wicket | all-attributed event differential | 221 | 65 | -0.080 | [-0.156, -0.005] | 0.0348 | 8364 |
| wicket | clean-attributed batting-team affect | 236 | 64 | -0.029 | [-0.073, 0.014] | 0.2010 | 4992 |
| wicket | clean-attributed bowling-team affect | 228 | 65 | 0.046 | [-0.005, 0.103] | 0.1000 | 3351 |
| wicket | clean-attributed event differential | 219 | 64 | -0.073 | [-0.148, 0.009] | 0.0630 | 8028 |
| wicket | both-team comments | 99 | 47 | 0.009 | [-0.132, 0.154] | 0.9094 | 501 |
| wicket | unattributed comments | 247 | 65 | 0.012 | [0.004, 0.021] | 0.0064 | 51168 |
| wicket | quality-quarantined comments | 235 | 65 | -0.002 | [-0.024, 0.020] | 0.8566 | 6404 |
| wicket | quality-quarantined attributed differential | 2 | 2 | -0.409 | [-0.873, 0.055] | 1.0000 | 20 |
| quiet_control | raw aggregate VADER | 473 | 67 | -0.004 | [-0.011, 0.003] | 0.2693 | 76080 |
| quiet_control | all-attributed batting-team affect | 418 | 66 | -0.028 | [-0.065, 0.006] | 0.1350 | 6358 |
| quiet_control | all-attributed bowling-team affect | 403 | 67 | -0.046 | [-0.085, -0.006] | 0.0290 | 4714 |
| quiet_control | all-attributed event differential | 367 | 66 | 0.031 | [-0.020, 0.085] | 0.2725 | 10379 |
| quiet_control | clean-attributed batting-team affect | 418 | 66 | -0.026 | [-0.062, 0.007] | 0.1640 | 6227 |
| quiet_control | clean-attributed bowling-team affect | 400 | 67 | -0.045 | [-0.084, -0.007] | 0.0280 | 4611 |
| quiet_control | clean-attributed event differential | 364 | 66 | 0.039 | [-0.015, 0.095] | 0.1760 | 10102 |
| quiet_control | both-team comments | 162 | 52 | 0.073 | [-0.036, 0.188] | 0.2262 | 695 |
| quiet_control | unattributed comments | 473 | 67 | 0.001 | [-0.006, 0.008] | 0.8314 | 63795 |
| quiet_control | quality-quarantined comments | 372 | 67 | 0.002 | [-0.030, 0.040] | 0.9174 | 5144 |
| quiet_control | quality-quarantined attributed differential | 2 | 2 | -0.293 | [-0.559, -0.027] | 0.5000 | 45 |
| terminal | raw aggregate VADER | 62 | 62 | 0.044 | [0.023, 0.065] | 0.0004 | 21355 |
| terminal | all-attributed batting-team affect | 58 | 58 | 0.095 | [0.043, 0.152] | 0.0010 | 1872 |
| terminal | all-attributed bowling-team affect | 60 | 60 | 0.031 | [-0.032, 0.085] | 0.3157 | 1812 |
| terminal | all-attributed event differential | 57 | 57 | 0.067 | [-0.020, 0.151] | 0.1324 | 3608 |
| terminal | clean-attributed batting-team affect | 58 | 58 | 0.108 | [0.048, 0.170] | 0.0016 | 1790 |
| terminal | clean-attributed bowling-team affect | 60 | 60 | 0.033 | [-0.024, 0.095] | 0.3015 | 1731 |
| terminal | clean-attributed event differential | 57 | 57 | 0.078 | [-0.009, 0.165] | 0.0996 | 3449 |
| terminal | both-team comments | 43 | 43 | 0.083 | [-0.043, 0.215] | 0.2316 | 292 |
| terminal | unattributed comments | 62 | 62 | 0.030 | [0.004, 0.059] | 0.0376 | 17328 |
| terminal | quality-quarantined comments | 56 | 56 | 0.010 | [-0.019, 0.042] | 0.5349 | 2487 |
| terminal | quality-quarantined attributed differential | 2 | 2 | 0.219 | [0.079, 0.358] | 0.5000 | 30 |

Quiet-window, terminal/post-result, both-team, unattributed, and quality-quarantined rows are negative/comparison controls. If responses are present only in terminal windows or contaminated strata, the construct is not validated; the exact rows above preserve those failures.

## Verdict and limitations

- **Verdict:** control-only.
- **Reason:** No team-aware event arm passed the fixed validation gate. Explicit team-attributed VADER may remain a negative/control measurement, but it is not validated as a predictive team-sentiment construct.
- **Aggregate VADER:** retirement stands; no result here reinterprets the prior aggregate audit.

- Frozen timestamps are naive local wall-clock values; ball updated_at is update/visibility time, not verified event time.
- Comments are top-level only and author identity/history is absent, so explicit team mention is not proof of supporter intent.
- VADER is a lexical affect scorer and can misread cricket terminology, sarcasm, negation, emoji, and Hinglish.
- Comments outside assigned half-open intervals are retained in denominators but excluded from point-in-time windows.
- Event reactions are descriptive associations around causal visibility, not causal identification or evidence of anticipation.
- Terminal-window reactions are post-result diagnostics and are never pooled with in-play validation evidence.
- Window-comment observation denominators count observations within event windows and can overlap across nearby event rows.

## Negative and inconclusive findings

All validation hypotheses, including wrong-direction, under-covered, non-significant, and control-dominated arms, are retained in the compressed JSON artifact. No predictive edge is claimed unless the separate leak-safe sensitivity is explicitly marked implemented in that artifact.
