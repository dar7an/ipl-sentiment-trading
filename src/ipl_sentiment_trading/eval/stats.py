"""Predictive scoring and match-clustered statistical comparisons.

All uncertainty estimates in this module treat a match as the independent-ish
cluster. Intervals nested in a match share the same result and many latent
match conditions, so an interval-level normal approximation would overstate the
sample size. The primary paired estimand is the mean of per-match mean score
differences, giving each match equal weight.

Important assumptions and scope:

* Matches are treated as approximately independent after chronological train /
  test separation. Shared teams, venues, tournament stage, and season drift mean
  this is an approximation, not a guarantee.
* Percentile bootstrap intervals resample match-level test statistics. They do
  not refit models inside bootstrap replicates, so they condition on the fitted
  model sequence rather than capturing all model-selection variability.
* The sign-flip p-value is a two-sided randomization test. Under the null it
  assumes that the sign of each match-level mean difference is exchangeable.
* Log loss uses natural logarithms and clips probabilities to
  [1e-6, 1 - 1e-6]. The clipping rule is fixed in advance to prevent infinite
  losses while preserving very strong penalties for overconfidence.
"""

from __future__ import annotations

import random
from itertools import product
from statistics import mean
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LOG_LOSS_EPSILON = 1e-6
BOOTSTRAP_ASSUMPTIONS = [
    "Match-level clusters are approximately independent across the held-out timeline.",
    "Bootstrap intervals resample held-out match statistics without refitting models.",
    "The sign-flip test assumes exchangeable signs of match-level differences under the null.",
    "Paired comparisons condition on jointly scored intervals; coverage selection can be informative.",
]


class PredictionRecord(BaseModel):
    """One model prediction for one interval; ``None`` means abstention."""

    model_config = ConfigDict(extra="forbid")

    model_key: str
    match_id: int
    interval_name: str
    outcome_a: Literal[0, 1]
    probability_a: float | None = Field(default=None, ge=0.0, le=1.0)


class PredictiveScoreSummary(BaseModel):
    """Coverage and proper-score summary, with match-equal and pooled means."""

    model_config = ConfigDict(extra="forbid")

    total_matches: int
    scored_matches: int
    total_intervals: int
    scored_intervals: int
    abstained_intervals: int
    coverage: float
    interval_brier: float | None = None
    interval_log_loss: float | None = None
    match_mean_brier: float | None = None
    match_mean_log_loss: float | None = None


class CalibrationBin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lower: float
    upper: float
    n: int
    mean_predicted: float | None = None
    observed_rate: float | None = None
    calibration_gap: float | None = None


class PairedComparison(BaseModel):
    """Paired proper-score comparison on the intersection of scored intervals."""

    model_config = ConfigDict(extra="forbid")

    model_key: str
    reference_key: str
    metric: Literal["brier", "log_loss"]
    n_matches: int
    n_interval_pairs: int
    mean_difference: float
    ci_lower: float | None
    ci_upper: float | None
    confidence_level: float
    bootstrap_replicates: int
    p_value: float
    p_value_holm: float | None = None
    multiple_comparison_method: str = "none"
    significant_at_0_05: bool
    positive_meaning: str = (
        "positive means the model is worse than the reference on paired intervals"
    )
    assumptions: list[str] = Field(default_factory=lambda: list(BOOTSTRAP_ASSUMPTIONS))


class ClusterInference(BaseModel):
    """Match-cluster inference for a mean of precomputed cluster-level values."""

    model_config = ConfigDict(extra="forbid")

    n_clusters: int
    mean_difference: float
    ci_lower: float | None
    ci_upper: float | None
    confidence_level: float
    bootstrap_replicates: int
    p_value: float
    assumptions: list[str] = Field(default_factory=lambda: list(BOOTSTRAP_ASSUMPTIONS))


def _clip_probability(probability: float) -> float:
    return min(max(probability, LOG_LOSS_EPSILON), 1.0 - LOG_LOSS_EPSILON)


def brier_score(probability_a: float, outcome_a: int) -> float:
    return (probability_a - outcome_a) ** 2


def log_loss(probability_a: float, outcome_a: int) -> float:
    import math

    p = _clip_probability(probability_a)
    return -(outcome_a * math.log(p) + (1 - outcome_a) * math.log(1.0 - p))


def summarize_predictions(predictions: list[PredictionRecord]) -> PredictiveScoreSummary:
    """Summarize coverage and predictive scores without any trading metrics."""

    total_matches = len({p.match_id for p in predictions})
    scored = [p for p in predictions if p.probability_a is not None]
    scored_matches = len({p.match_id for p in scored})
    by_match: dict[int, list[PredictionRecord]] = {}
    for prediction in scored:
        by_match.setdefault(prediction.match_id, []).append(prediction)

    def pooled(metric) -> float | None:
        if not scored:
            return None
        return mean(metric(p.probability_a or 0.0, p.outcome_a) for p in scored)

    def match_mean(metric) -> float | None:
        if not by_match:
            return None
        return mean(
            mean(metric(p.probability_a or 0.0, p.outcome_a) for p in rows)
            for rows in by_match.values()
        )

    total = len(predictions)
    return PredictiveScoreSummary(
        total_matches=total_matches,
        scored_matches=scored_matches,
        total_intervals=total,
        scored_intervals=len(scored),
        abstained_intervals=total - len(scored),
        coverage=(len(scored) / total) if total else 0.0,
        interval_brier=pooled(brier_score),
        interval_log_loss=pooled(log_loss),
        match_mean_brier=match_mean(brier_score),
        match_mean_log_loss=match_mean(log_loss),
    )


def calibration_summary(
    predictions: list[PredictionRecord], *, n_bins: int = 10
) -> list[CalibrationBin]:
    """Uniform-bin calibration table for non-abstained predictions.

    This is descriptive calibration. Because rows remain clustered by match,
    no binomial standard errors are attached here.
    """

    if n_bins < 2:
        raise ValueError("n_bins must be at least 2")
    buckets: list[list[PredictionRecord]] = [[] for _ in range(n_bins)]
    for prediction in predictions:
        if prediction.probability_a is None:
            continue
        index = min(int(prediction.probability_a * n_bins), n_bins - 1)
        buckets[index].append(prediction)
    rows = []
    for index, bucket in enumerate(buckets):
        lower = index / n_bins
        upper = (index + 1) / n_bins
        if bucket:
            mean_predicted = mean(p.probability_a or 0.0 for p in bucket)
            observed = mean(float(p.outcome_a) for p in bucket)
            rows.append(
                CalibrationBin(
                    lower=lower,
                    upper=upper,
                    n=len(bucket),
                    mean_predicted=mean_predicted,
                    observed_rate=observed,
                    calibration_gap=observed - mean_predicted,
                )
            )
        else:
            rows.append(CalibrationBin(lower=lower, upper=upper, n=0))
    return rows


def _percentile(sorted_values: list[float], quantile: float) -> float:
    if not sorted_values:
        raise ValueError("cannot take a percentile of an empty sequence")
    position = quantile * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def _sign_flip_pvalue(
    cluster_values: list[float], *, seed: int, replicates: int = 5000
) -> float:
    observed = abs(mean(cluster_values))
    if observed == 0.0:
        return 1.0
    n = len(cluster_values)
    tolerance = 1e-12
    if n <= 12:
        exceedances = 0
        total = 0
        for signs in product((1.0, -1.0), repeat=n):
            total += 1
            permuted = abs(mean(sign * value for sign, value in zip(signs, cluster_values, strict=True)))
            if permuted >= observed - tolerance:
                exceedances += 1
        return exceedances / total
    rng = random.Random(seed)
    exceedances = 0
    for _ in range(replicates):
        permuted = abs(
            mean((1.0 if rng.random() < 0.5 else -1.0) * value for value in cluster_values)
        )
        if permuted >= observed - tolerance:
            exceedances += 1
    return (exceedances + 1) / (replicates + 1)


def cluster_mean_inference(
    cluster_values: list[float],
    *,
    bootstrap_replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 202412,
) -> ClusterInference:
    """Infer the mean of precomputed cluster-level differences.

    The input must already contain one value per approximately independent
    cluster.  This helper is shared by proper-score comparisons and phase
    contrasts so both use the same bootstrap and sign-flip machinery.
    """

    if not cluster_values:
        raise ValueError("cluster_values cannot be empty")
    if bootstrap_replicates < 100:
        raise ValueError("bootstrap_replicates must be at least 100")
    if not 0.5 < confidence_level < 1.0:
        raise ValueError("confidence_level must be in (0.5, 1)")
    estimate = mean(cluster_values)
    rng = random.Random(seed)
    if len(cluster_values) == 1:
        ci_lower = ci_upper = None
    else:
        bootstrapped = []
        for _ in range(bootstrap_replicates):
            sample = [rng.choice(cluster_values) for _ in cluster_values]
            bootstrapped.append(mean(sample))
        bootstrapped.sort()
        alpha = 1.0 - confidence_level
        ci_lower = _percentile(bootstrapped, alpha / 2.0)
        ci_upper = _percentile(bootstrapped, 1.0 - alpha / 2.0)
    p_value = _sign_flip_pvalue(cluster_values, seed=seed + 1)
    return ClusterInference(
        n_clusters=len(cluster_values),
        mean_difference=estimate,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        confidence_level=confidence_level,
        bootstrap_replicates=bootstrap_replicates,
        p_value=p_value,
    )


def paired_score_differences_by_match(
    model_predictions: list[PredictionRecord],
    reference_predictions: list[PredictionRecord],
    *,
    metric: Literal["brier", "log_loss"] = "brier",
) -> tuple[dict[int, float], int]:
    """Return one mean proper-score difference per match and the paired-row count."""

    score = brier_score if metric == "brier" else log_loss
    model_map = {
        (p.match_id, p.interval_name): p
        for p in model_predictions
        if p.probability_a is not None
    }
    reference_map = {
        (p.match_id, p.interval_name): p
        for p in reference_predictions
        if p.probability_a is not None
    }
    common_keys = sorted(set(model_map) & set(reference_map))
    if not common_keys:
        raise ValueError("models have no paired non-abstained predictions")
    differences_by_match: dict[int, list[float]] = {}
    for key in common_keys:
        model_prediction = model_map[key]
        reference_prediction = reference_map[key]
        if model_prediction.outcome_a != reference_prediction.outcome_a:
            raise ValueError(f"outcome mismatch for paired row {key}")
        difference = score(
            model_prediction.probability_a or 0.0, model_prediction.outcome_a
        ) - score(
            reference_prediction.probability_a or 0.0, reference_prediction.outcome_a
        )
        differences_by_match.setdefault(key[0], []).append(difference)
    return (
        {
            match_id: mean(differences_by_match[match_id])
            for match_id in sorted(differences_by_match)
        },
        len(common_keys),
    )


def paired_comparison(
    model_predictions: list[PredictionRecord],
    reference_predictions: list[PredictionRecord],
    *,
    metric: Literal["brier", "log_loss"] = "brier",
    bootstrap_replicates: int = 2000,
    confidence_level: float = 0.95,
    seed: int = 202412,
) -> PairedComparison:
    """Compare two models on their common scored intervals.

    Differences are first computed interval-by-interval, then averaged within
    each match. Inference resamples or sign-flips those match-level means. This
    pairing preserves honest coverage differences: intervals where either model
    abstains are excluded and counted through ``n_interval_pairs``.
    """

    cluster_map, n_interval_pairs = paired_score_differences_by_match(
        model_predictions,
        reference_predictions,
        metric=metric,
    )
    cluster_values = [cluster_map[match_id] for match_id in sorted(cluster_map)]
    inference = cluster_mean_inference(
        cluster_values,
        bootstrap_replicates=bootstrap_replicates,
        confidence_level=confidence_level,
        seed=seed,
    )
    model_key = next(iter(model_predictions)).model_key if model_predictions else "model"
    reference_key = (
        next(iter(reference_predictions)).model_key if reference_predictions else "reference"
    )
    return PairedComparison(
        model_key=model_key,
        reference_key=reference_key,
        metric=metric,
        n_matches=inference.n_clusters,
        n_interval_pairs=n_interval_pairs,
        mean_difference=inference.mean_difference,
        ci_lower=inference.ci_lower,
        ci_upper=inference.ci_upper,
        confidence_level=inference.confidence_level,
        bootstrap_replicates=inference.bootstrap_replicates,
        p_value=inference.p_value,
        significant_at_0_05=inference.p_value < 0.05,
    )


def holm_adjusted_pvalues(p_values: list[float]) -> list[float]:
    """Return Holm-adjusted p-values in the original order."""

    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    m = len(p_values)
    adjusted_sorted: list[tuple[int, float]] = []
    running_max = 0.0
    for rank, (original_index, p_value) in enumerate(indexed):
        adjusted = min(1.0, (m - rank) * p_value)
        running_max = max(running_max, adjusted)
        adjusted_sorted.append((original_index, running_max))
    return [value for _, value in sorted(adjusted_sorted)]


def apply_holm_correction(comparisons: list[PairedComparison]) -> list[PairedComparison]:
    """Attach Holm-adjusted p-values and refresh the 0.05 significance flag."""

    if not comparisons:
        return []
    adjusted = holm_adjusted_pvalues([comparison.p_value for comparison in comparisons])
    method = "holm" if len(comparisons) > 1 else "none"
    return [
        comparison.model_copy(
            update={
                "p_value_holm": adjusted_p,
                "multiple_comparison_method": method,
                "significant_at_0_05": adjusted_p < 0.05 if method == "holm" else comparison.p_value < 0.05,
            }
        )
        for comparison, adjusted_p in zip(comparisons, adjusted, strict=True)
    ]


def multiple_comparison_warning(n_comparisons: int) -> str | None:
    if n_comparisons <= 1:
        return None
    return (
        f"Multiple comparisons warning: {n_comparisons} paired comparisons were performed; "
        "interpret unadjusted p-values cautiously and use the Holm-adjusted values "
        "for familywise control."
    )
