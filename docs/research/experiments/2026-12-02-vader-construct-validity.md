# Aggregate VADER construct-validity audit

Offline audit of the frozen IPL 2024 corpus. This is a measurement audit, not a predictive model comparison.

## Bottom line

Retire aggregate VADER as a team/outcome sentiment feature. Retain it only as a sabotage/negative-control input. A future construct must explicitly model fan-camp attribution, quality quarantine, cricket semantics, and event-response validation.

## Corpus denominator

- Matches available: 71
- Stored comments: 567567
- In-window comments used for point-in-time aggregates: 537278
- Outside-window quarantined comments: 30289
- Scorable in-window comments: 529215
- Zero-comment matches: 69, 71

## 1. Directionality and fan-camp cancellation

conservative exact/canonical team-name and official-abbreviation matching only; no player names, nicknames, slogans, or pronoun inference.

| Category | In-window comments | Share |
|---|---:|---:|
| team_a_only | 39449 | 7.3% |
| team_b_only | 37475 | 7.0% |
| both | 6412 | 1.2% |
| neither | 453942 | 84.5% |

- Conservatively team-attributed share (team-only or both): 15.5%.
- Positive/negative lexical cancellation share across analysis intervals: mean 0.784, median 0.808, p90 0.964.
- Opposing signed team camps: 409 of 2208 eligible intervals (18.5%).
- Interpretation: aggregate polarity is dominated by unattributed text and can cancel opposing signed camps; it is not naturally a team-differential construct.

## 2. Text quality and composition

Flags overlap; denominators are preserved rather than silently excluding comments.

| Flag | Stored comments | Share of stored |
|---|---:|---:|
| deletion_marker | 6175 | 1.1% |
| very_short | 57423 | 10.1% |
| non_informative | 2286 | 0.4% |
| contains_url | 2163 | 0.4% |
| stream_spam | 436 | 0.1% |
| bot_text_artifact | 0 | 0.0% |
| emoji_or_emoticon | 38237 | 6.7% |
| all_caps | 8945 | 1.6% |
| non_latin_script | 13 | 0.0% |
| exact_duplicate_member | 18749 | 3.3% |
| exact_duplicate_extra | 13817 | 2.4% |
| near_duplicate_cluster_member | 730 | 0.1% |
| any_quality_flag | 102325 | 18.0% |

| Phase | Stored | In-window | Any quality flag share |
|---|---:|---:|---:|
| innings_break | 17224 | 17224 | 14.0% |
| inplay_innings_1 | 261700 | 261698 | 18.0% |
| inplay_innings_2 | 270124 | 243013 | 18.4% |
| inplay_mixed_innings | 909 | 909 | 15.6% |
| inplay_no_causal_ball | 4008 | 832 | 18.0% |
| pregame | 13602 | 13602 | 14.8% |

## 3. Cricket/language probe suite

Transparent fixed probe suite. Rows may overlap, real-comment distributions are descriptive rather than proof, and synthetic examples are scorer diagnostics rather than corpus evidence.

| Probe | n | Raw mean | Nonzero share | Positive | Neutral | Negative | Emoji abs-delta |
|---|---:|---:|---:|---:|---:|---:|---:|
| wicket_falls | 377 | 0.071 | 66.3% | 40.1% | 33.7% | 26.3% | 0.077 |
| good_length | 78 | 0.391 | 96.2% | 82.1% | 3.8% | 14.1% | 0.096 |
| dead_rubber | 81 | -0.411 | 98.8% | 13.6% | 1.2% | 85.2% | -0.022 |
| attack | 1172 | -0.289 | 97.2% | 21.8% | 2.8% | 75.4% | -0.044 |
| attacking | 257 | -0.147 | 91.8% | 31.9% | 8.2% | 59.9% | -0.054 |
| hit | 7794 | 0.051 | 62.5% | 35.6% | 37.5% | 26.9% | -0.068 |
| holed_out | 2 | 0.363 | 50.0% | 50.0% | 50.0% | 0.0% | — |
| carnage | 350 | 0.061 | 50.6% | 30.9% | 49.4% | 19.7% | -0.065 |
| choke | 2554 | -0.353 | 96.5% | 15.8% | 3.5% | 80.7% | 0.015 |
| queen | 17 | 0.319 | 76.5% | 70.6% | 23.5% | 5.9% | -0.201 |
| king | 1128 | 0.083 | 54.0% | 34.4% | 46.0% | 19.6% | -0.082 |
| not_out | 626 | 0.033 | 54.5% | 29.2% | 45.5% | 25.2% | 0.033 |
| no_ball | 1503 | -0.158 | 91.9% | 29.1% | 8.1% | 62.8% | -0.009 |
| not_good_length | 1 | -0.341 | 100.0% | 0.0% | 0.0% | 100.0% | — |
| not_attacking | 10 | 0.324 | 90.0% | 70.0% | 10.0% | 20.0% | — |
| not_a_wicket | 10 | 0.099 | 40.0% | 40.0% | 60.0% | 0.0% | — |
| bad_ball | 108 | -0.331 | 99.1% | 19.4% | 0.9% | 79.6% | — |
| edge | 771 | 0.039 | 62.6% | 35.7% | 37.4% | 27.0% | 0.016 |
| emoji_amplifier | 14849 | 0.021 | 48.0% | 25.9% | 52.0% | 22.1% | — |

Every probe row, including zero-support and negation rows, is retained in the compressed JSON artifact with synthetic raw/custom scorer examples.

## 4. Event consistency around causal ball visibility

Pre/post causal-visibility windows around isolated ball events. Windows are descriptive associations, not causal or predictive estimates: ball updated_at is visibility/update time, comments can be delayed, and aggregate polarity mixes opposing fan camps. Polarity windows use scorable comments; comment-volume deltas use all in-window comments.

| Arm | Pairs | Matches | Raw mean Δ | 95% CI | p | Expected-direction share | Volume mean Δ |
|---|---:|---:|---:|---|---:|---:|---:|
| boundary | 476 | 65 | -0.002 | [-0.008, 0.005] | 0.6269 | 50.8% | 0.065 |
| wicket | 247 | 65 | 0.011 | [0.002, 0.020] | 0.0284 | 36.9% | 0.198 |
| quiet_control | 473 | 67 | -0.004 | [-0.011, 0.003] | 0.2651 | — | -0.042 |
| terminal | 65 | 65 | 0.045 | [0.028, 0.064] | 0.0002 | 75.4% | -0.416 |
Naive-direction check: isolated boundaries have mean raw-VADER delta -0.002 versus a positive expectation, while isolated wickets have mean 0.011 and only 36.9% of nonzero match means in the naive negative direction. Because fan camps are mixed, this is evidence against a validated aggregate-direction construct rather than proof that crowds do not react.

Boundary contiguity remains a limitation: 3352 of 3352 adjacent interval pairs (100.0%) are contiguous, and 19.0% of in-window comments are within 30 seconds of a boundary.

## 5. Trivial deterministic baselines

Descriptive measurement comparison only. No outcome model is fit and no predictive edge is claimed. word_balance is positive-minus-negative VADER-lexicon token count divided by alphanumeric token count; comment_volume is log1p(eligible comment count); constant_zero is exactly zero by construction.

| Comparison | Pooled Pearson | Within-match mean | Matches estimable |
|---|---:|---:|---:|
| raw_vader_vs_word_balance | 0.740 | 0.731 | 67 |
| cricket_vader_vs_word_balance | 0.711 | 0.699 | 67 |
| raw_vader_vs_log_comment_volume | -0.275 | -0.264 | 67 |

Strict same-sign/zero agreement between raw VADER and word-count balance: 87.7%. Constant zero has no variation by construction; comment volume measures arousal/attention rather than valence.

## 6. Explicit verdicts

- **Construct actually measured:** Mostly unattributed lexical affect, short-form reaction/attention noise, and post-event crowd response in a mixed crowd; only a minority of comments are conservatively attributable to either team.
- **Potential validity:** At most, aggregate mood/attention among comments that explicitly use team names in sufficiently clean windows; even there, direction must be modeled separately for each fan camp.
- **Invalidity:** Mixed opposing fan camps, unattributed cricket idioms, dismissal/boundary reactions, negated cricket terminology, emoji/emote-dominated text, deletion/duplicate/link/very-short windows, and terminal/post-result windows.
- **Product consequence:** Retire aggregate VADER as a team/outcome sentiment feature. Retain it only as a sabotage/negative-control input. A future construct must explicitly model fan-camp attribution, quality quarantine, cricket semantics, and event-response validation.

## Limitations

- Frozen timestamps are naive local wall-clock values; ball updated_at is update/visibility time, not verified event time.
- Comments are top-level only and author identity/history is absent, so fan-camp membership cannot be inferred beyond explicit text mentions.
- Upvotes are retrospective and are not used anywhere in this audit.
- Comments outside assigned half-open intervals are retained in denominators but excluded from point-in-time aggregates.
- The ball-centered event scan is descriptive reaction evidence around causal visibility windows, not proof of anticipation, causation, or outcome prediction.
- Terminal-window reactions are post-result diagnostics and are never pooled with in-play evidence.
- Probe distributions are associational and may overlap; they expose construct hazards but do not prove any individual comment's intended meaning.
- Non-English measurement is a script proxy rather than language identification; Hinglish in Latin script is not separable by this audit.

## Negative and inconclusive findings

Unsuccessful validation evidence is retained rather than suppressed: low attribution coverage, cancellation, quality contamination, weak/ambiguous probe validity, sparse isolated event support, and the absence of any predictive-edge claim are primary results of this audit.
