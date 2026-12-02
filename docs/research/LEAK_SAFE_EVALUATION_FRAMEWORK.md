# Leak-safe evaluation framework prototype

**Branch:** `devin/1796222425-leak-safe-evaluation`  
**Base:** `devin/1796187718-research-foundation`  
**Head commit:** `cd7b5c8` (`Add calibrated market control baseline`)  
**Status:** implemented on branch `devin/1796222425-leak-safe-evaluation` and integrated into `devin/1796187718-research-foundation`.

## Delivered

- `src/ipl_sentiment_trading/eval/leak_safe.py` — evaluation input schema, outcome-leak validation, `AnalysisResult` adapter, chronological match-level train/validation/test splitting, and expanding walk-forward fold construction.
- `src/ipl_sentiment_trading/eval/stats.py` — Brier score, clipped natural-log loss, calibration bins, coverage/abstention summaries, paired score differences, match-cluster bootstrap intervals, sign-flip randomization p-values, and Holm multiple-comparison control.
- `src/ipl_sentiment_trading/eval/baselines.py` — baseline registry for raw market-only, calibrated market-only, cricket-state-only, text-only, cricket+market, and cricket+market+text configurations.
- `src/ipl_sentiment_trading/eval/experiment.py` — schema-validated experiment record and walk-forward orchestration with fold-level missing-data and quarantine counts.
- `src/ipl_sentiment_trading/eval/research_report.py` — Markdown/JSON report generation that keeps null, negative, missing-data, abstention, and fit-failure outcomes visible.
- `tests/test_leak_safe_eval.py` — eleven offline tests using tiny explicit fixtures. The fixtures are test scaffolding only, not empirical IPL evidence.

## Methodological decisions

1. **The match is the statistical unit.** Intervals may be scored, but splitting, cluster inference, and the primary paired estimand operate at match level. Interval rows are never assigned to different folds.
2. **Chronological evaluation only.** Walk-forward folds use an expanding training prefix, then the next validation block, then a later test block. Pooled experiment inference requires non-overlapping test blocks.
3. **Outcomes are labels only.** Result-like feature keys are rejected. Trading fields are excluded from the evaluation adapter and experiment schema.
4. **Missing modalities become abstentions.** A cricket+market+text row without usable text is not silently scored as cricket+market. Coverage and abstention are first-class outputs.
5. **Raw and calibrated market controls are distinct.** The calibrated market-only control was added because improvement over raw market prices could otherwise represent recalibration rather than cricket or text information.
6. **Predictive and trading performance remain separate.** The experiment schema contains no fills, staking, bankroll, drawdown, or simulated return fields.
7. **Negative results are preserved.** Registered models remain in reports even when they do not fit, abstain often, worsen proper scores, or produce null comparisons.

## Statistical interpretation

- Primary paired differences are computed on common non-abstained intervals, averaged within each match, then averaged across matches.
- Positive Brier or log-loss differences mean the candidate is worse than the reference.
- Bootstrap intervals resample match-level differences. They do not refit models inside bootstrap replicates.
- Sign-flip p-values assume exchangeable signs of match-level differences under the null.
- Holm-adjusted p-values are produced when multiple comparisons are run.
- Joint-coverage pairing can select informative or high-activity intervals; therefore coverage must be read beside every paired comparison.

## Validation performed

- `.venv/bin/pytest -q` — **60 passed**
- `.venv/bin/ruff check src/ tests/` — **all checks passed**
- Real replay adapter smoke check on match 74 using offline `sentiment="none"` — conversion succeeded, outcome label constructed, and leak validation produced no warnings.

## Limitations

- No empirical IPL experiment was run in this workstream; this is the evaluation framework prototype, not evidence for or against the sentiment hypothesis.
- The logistic baselines are simple reproducible references, not validated state-of-the-art cricket win-probability models.
- Cricket features currently lack target-oriented chase state such as required runs and balls remaining.
- Registry separation is feature-use separation, not proof of causal independence. If upstream sentiment extraction saw market or cricket context, that circularity must be controlled separately.
- Matches are only approximately independent: teams, venues, tournament stage, and season drift can create residual dependence.
- The frozen 2024 corpus remains a development/sabotage-test corpus, not a confirmatory dataset, because quote provenance, comment timing, retrospective metadata, and missing playing-XI limitations remain unresolved.

## Minimal use

```python
from ipl_sentiment_trading.eval.experiment import run_walk_forward_experiment
from ipl_sentiment_trading.eval.research_report import write_experiment_reports

result = run_walk_forward_experiment(
    evaluation_matches,
    min_train_matches=20,
    validation_matches=5,
    test_matches=5,
)
paths = write_experiment_reports(result, "research-output", stem="walkforward")
```
