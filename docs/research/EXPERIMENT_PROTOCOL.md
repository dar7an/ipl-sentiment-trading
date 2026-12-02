# Experiment protocol

This is the working analysis plan for deciding whether crowd sentiment adds predictive information beyond cricket state and market prices. It is written before the confirmatory dataset exists so that the evidence standard does not drift after results are known.

## 1. Estimand

For a decision time \(t\) in IPL match \(m\), compare probabilistic forecasts

\[
P(\text{team A wins match }m \mid \mathcal{F}_t, C)
\]

under information sets \(C\) that vary only in whether crowd-text features are included. \(\mathcal{F}_t\) contains only information verifiably available at time \(t\).

The primary question is incremental predictive value, not trading profit:

\[
\Delta = \operatorname{Score}(\text{market + cricket + text}) - \operatorname{Score}(\text{market + cricket})
\]

using paired scoring rules. Positive predictive value does not imply executable profit.

## 2. Primary units and populations

- The unit of inference is a **match**, not an interval.
- The target population is all scheduled IPL matches in seasons for which minimum viable provenance is available.
- A season enters confirmatory analysis only if its coverage report defines the full match denominator, including missing, abandoned, and no-result matches.
- Intervals are repeated observations within matches. They are aggregated or clustered by match for uncertainty estimates.

## 3. Minimum viable dataset

A match is eligible only when these fields exist with provenance:

1. scheduled start time, teams, venue, season, and official result;
2. ball-by-ball outcome sequence;
3. timestamped market observations with documented quote publication and capture times;
4. timestamped crowd text observations or an explicit record that none were available;
5. enough clock information to align cricket, market, and text at the declared analysis resolution.

A match failing any requirement is not silently dropped. It remains in the coverage denominator with a machine-readable exclusion reason. A sensitivity analysis reports results with and without borderline-quality matches.

## 4. Time alignment

- All stored times must carry UTC or explicit timezone conversion provenance.
- Every observation records both event time and retrieval/capture time when available.
- Forecast cutoff \(t\) uses a strict information boundary: observations with timestamp `< t` may enter; observations with timestamp `>= t` may not.
- If source precision is coarser than the analysis interval, the analysis interval must be coarsened or the match flagged. Do not pretend second-level precision exists.
- A quote may be used as a contemporaneous input only when its publication time is before the cutoff. Capture time alone does not prove availability.
- Latency-sensitive execution analysis additionally uses the quote age at the simulated decision time.

## 5. Preprocessing rules

- Raw source records are immutable.
- Corrections are derived records linked to raw row IDs, source versions, and human-readable reasons.
- Ambiguous rows are quarantined, not silently repaired.
- Deleted or retracted social content is handled according to source-license requirements; the coverage report records what compliance prevents us from retaining.
- No missing historical odds, comments, timestamps, scores, or match statistics may be fabricated. Synthetic examples are allowed only in unit tests and must never enter empirical analysis.

## 6. Feature sets

The minimum comparisons are:

| Label | Information allowed |
|---|---|
| M | market prices only |
| K | cricket state only |
| T | text/crowd sentiment only |
| MK | market + cricket state |
| MT | market + text |
| MKT | market + cricket state + text |
| Legacy VADER / Jev | existing implementations, clearly labeled |
| Alternative | any new method with a registered reason |

Text-only extraction must not receive the current score, market price, or final outcome. A separate market-aware analysis may exist, but it must not be called text-only sentiment.

## 7. Splits and model selection

- Split chronologically by match.
- Use walk-forward evaluation whenever the sample permits.
- Hyperparameters, prompts, thresholds, candidate-selection rules, and feature transformations may be tuned only on training/validation matches.
- The final test set is evaluated once per preregistered configuration. If it is inspected and changed, that fact is recorded and the result becomes exploratory.
- Season-level holdout is preferred when enough seasons are available; otherwise use calendar-blocked match folds.

## 8. Primary metrics

Primary predictive metrics:

1. paired Brier-score difference versus the matched market+cricket baseline;
2. paired log-loss difference versus the same baseline;
3. calibration curves or calibration-error summaries by phase;
4. coverage/abstention rate.

The primary confirmatory endpoint is the mean paired Brier improvement across held-out matches, with a match-clustered or calendar-block bootstrap confidence interval.

Secondary analyses:

- phase-specific performance: pregame, first innings, innings break, second innings;
- high-volume versus low-volume text windows;
- high-uncertainty versus low-uncertainty market states;
- fresh versus stale quotes;
- lead/lag placebo tests;
- team, venue, season, and playoff heterogeneity.

## 9. Statistical decision rules

A positive result must satisfy all of these:

- paired Brier improvement is positive on genuinely held-out matches;
- the confidence interval excludes zero or a preregistered equivalence margin is ruled out;
- the effect survives sensitivity analyses for quote age, missingness, and borderline matches;
- the same direction appears in log loss or a credible explanation is registered;
- multiple-comparison risk is disclosed;
- independent review cannot identify leakage or timestamp failure;
- the result is stable across at least one temporal subdivision rather than being driven by one match or season.

A result near zero with a narrow interval is a valid negative result. A result with a wide interval is inconclusive, not negative.

## 10. Contamination and placebo tests

Before LLM-derived sentiment is treated as evidence:

1. run identity-only canaries that test whether the model recognizes a historical match from names/season/context without useful text;
2. run anonymized or counterfactual-team variants;
3. freeze provider, model, prompt, and decoding settings for the evaluation batch;
4. log response metadata and retain raw outputs under reproducibility constraints;
5. compare sensitivity to text shuffling and time reversal.

Residual uncertainty remains even if canaries pass. LLM training data cutoffs and memorization behavior are not directly observable.

## 11. Lead-lag tests

The null hypothesis is that crowd text merely reacts to cricket events. Tests include:

- sentiment before versus after wicket/boundary events at defensible time resolution;
- whether lagged cricket state explains current sentiment;
- whether current sentiment predicts future market movement after controlling for current cricket state and market price;
- reverse-time and shuffled-text placebo tests.

Because timestamp precision may be minutes rather than seconds, claims must be made at the supported resolution only.

## 12. Trading simulation gate

Trading economics are secondary and begin only after predictive evidence survives validation.

The simulation must state:

- executable price source and quote age;
- decision latency;
- commission/spread or cost assumptions;
- market suspension and missing-quote handling;
- maximum stake, liquidity/capacity assumption, and partial/no-fill behavior;
- bankroll accounting, drawdown, exposure, and settlement rules.

Zero-cost instant execution may be reported only as an upper-bound diagnostic, never as the primary economic result.

## 13. Reporting standard

Every experiment report includes:

- data version and source manifest hashes or immutable identifiers;
- coverage and exclusion table;
- quarantined-row counts and reasons;
- exact model/configuration version;
- train/validation/test match lists or deterministic split seed/rule;
- successful, null, negative, and failed outcomes;
- uncertainty intervals and multiple-comparison disclosure;
- known limitations and threats to validity;
- commands or code needed to reproduce the result offline where licensing permits.

No result is summarized solely by a profitable equity curve or a single dramatic match.
