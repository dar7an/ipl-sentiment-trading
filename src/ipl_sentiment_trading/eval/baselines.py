"""Leak-safe baseline registry for predictive comparisons.

The registry separates input modalities explicitly. Apart from ``market-only``,
the initial models are deliberately simple logistic baselines implemented in
pure Python. They are not claimed to be state-of-the-art cricket models; they
provide reproducible, trainable reference points that use only point-in-time
features. Rows lacking a required modality are treated as abstentions rather
than silently converting a cricket+market+text model into a smaller model.
``calibrated-market-only`` is included because otherwise a combined model could
appear valuable merely by recalibrating a mis-calibrated market price.

Registry separation is feature-use separation, not proof of causal independence.
If an upstream sentiment extractor was shown market or cricket context, that
contamination must be controlled before interpreting text incremental value.

Training weights each usable match equally in total, regardless of how many
intervals it contributes. This reduces domination by longer matches, although it
does not remove the fundamental dependence of intervals nested within a match.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import mean
from typing import Any

from ipl_sentiment_trading.eval.leak_safe import EvaluationInterval, EvaluationMatch
from ipl_sentiment_trading.eval.stats import PredictionRecord


@dataclass(frozen=True)
class BaselineSpec:
    key: str
    label: str
    feature_groups: tuple[str, ...]
    description: str


BASELINE_REGISTRY: dict[str, BaselineSpec] = {
    "market-only": BaselineSpec(
        key="market-only",
        label="Market only",
        feature_groups=("market",),
        description="De-vigged market probability for team A; no fitted parameters.",
    ),
    "calibrated-market-only": BaselineSpec(
        key="calibrated-market-only",
        label="Calibrated market only",
        feature_groups=("market",),
        description="Ridge logistic recalibration of the market logit using train matches only.",
    ),
    "cricket-state-only": BaselineSpec(
        key="cricket-state-only",
        label="Cricket state only",
        feature_groups=("cricket",),
        description=(
            "Ridge logistic baseline over point-in-time innings, target/chase, resource-bound, "
            "and team-A-oriented window state."
        ),
    ),
    "text-only": BaselineSpec(
        key="text-only",
        label="Text only",
        feature_groups=("text",),
        description="Ridge logistic baseline over comment sentiment and volume features.",
    ),
    "cricket+market": BaselineSpec(
        key="cricket+market",
        label="Cricket + market",
        feature_groups=("cricket", "market"),
        description="Ridge logistic baseline combining cricket state with the market logit.",
    ),
    "cricket+market+text": BaselineSpec(
        key="cricket+market+text",
        label="Cricket + market + text",
        feature_groups=("cricket", "market", "text"),
        description="Ridge logistic baseline combining cricket state, market, and text features.",
    ),
    "team-strength-only": BaselineSpec(
        key="team-strength-only",
        label="Team strength only",
        feature_groups=("team_strength",),
        description=(
            "Ridge logistic baseline over causal expanding prior-result win-rate and "
            "observed-run-rate differentials."
        ),
    ),
    "team-strength+market": BaselineSpec(
        key="team-strength+market",
        label="Team strength + market",
        feature_groups=("team_strength", "market"),
        description="Ridge logistic baseline combining causal team strength with the market logit.",
    ),
    "cricket+market+team-strength": BaselineSpec(
        key="cricket+market+team-strength",
        label="Cricket + market + team strength",
        feature_groups=("cricket", "market", "team_strength"),
        description="Ridge logistic baseline adding causal team strength to cricket state and market.",
    ),
    "cricket+market+text+team-strength": BaselineSpec(
        key="cricket+market+text+team-strength",
        label="Cricket + market + text + team strength",
        feature_groups=("cricket", "market", "text", "team_strength"),
        description="Ridge logistic baseline adding causal team strength to cricket state, market, and text.",
    ),
    "cricket+market+player-lagged": BaselineSpec(
        key="cricket+market+player-lagged",
        label="Cricket + market + lagged player strength",
        feature_groups=("cricket", "market", "player_strength_lagged"),
        description=(
            "Ridge logistic baseline adding causal player statistics for the most recent prior official "
            "players list; the target-match players list is not used."
        ),
    ),
    "cricket+market+player-firstball": BaselineSpec(
        key="cricket+market+player-firstball",
        label="Cricket + market + first-ball player-list scenario",
        feature_groups=("cricket", "market", "player_strength_firstball"),
        description=(
            "Scenario sensitivity adding target-match official players-list strength only on rows with "
            "visible cricket state; announcement/replacement timing remains unvalidated."
        ),
    ),
    "cricket+market+team-strength+player-lagged": BaselineSpec(
        key="cricket+market+team-strength+player-lagged",
        label="Cricket + market + team strength + lagged player strength",
        feature_groups=("cricket", "market", "team_strength", "player_strength_lagged"),
        description=(
            "Ridge logistic baseline adding causal lagged player strength on top of franchise strength, "
            "cricket state, and market."
        ),
    ),
    "cricket+market+team-strength+player-firstball": BaselineSpec(
        key="cricket+market+team-strength+player-firstball",
        label="Cricket + market + team strength + first-ball player-list scenario",
        feature_groups=("cricket", "market", "team_strength", "player_strength_firstball"),
        description=(
            "Separated scenario sensitivity adding target-match official players-list strength on top of "
            "franchise strength, cricket state, and market."
        ),
    ),
}

DEFAULT_MODEL_KEYS = (
    "market-only",
    "calibrated-market-only",
    "cricket-state-only",
    "text-only",
    "cricket+market",
    "cricket+market+text",
)

TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS = (
    "market-only",
    "calibrated-market-only",
    "cricket+market",
    "cricket+market+text",
    "team-strength-only",
    "team-strength+market",
    "cricket+market+team-strength",
    "cricket+market+text+team-strength",
)

PLAYER_STRENGTH_SENSITIVITY_MODEL_KEYS = (
    *TEAM_STRENGTH_SENSITIVITY_MODEL_KEYS,
    "cricket+market+player-lagged",
    "cricket+market+player-firstball",
    "cricket+market+team-strength+player-lagged",
    "cricket+market+team-strength+player-firstball",
)


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(result):
        return None
    return result


def _logit(probability: float) -> float:
    clipped = min(max(probability, 1e-6), 1.0 - 1e-6)
    return math.log(clipped / (1.0 - clipped))


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1.0 / (1.0 + z)
    z = math.exp(value)
    return z / (1.0 + z)


def _bool_number(value: Any) -> float | None:
    if value is None:
        return None
    return 1.0 if bool(value) else 0.0


def extract_baseline_features(
    match: EvaluationMatch,
    interval: EvaluationInterval,
    feature_groups: tuple[str, ...],
) -> dict[str, float | None]:
    """Extract orientation-aware numeric features from leak-guarded live rows."""

    raw = interval.features
    features: dict[str, float | None] = {}
    if "cricket" in feature_groups:
        features.update(
            {
                "cricket_innings": _number(raw.get("innings")),
                "cricket_is_pregame": _bool_number(raw.get("is_pregame")),
                "cricket_is_innings_break": _bool_number(raw.get("is_innings_break")),
                "cricket_legal_balls": _number(raw.get("innings_legal_balls")),
                "cricket_team_a_balls_remaining_signed": _number(
                    raw.get("team_a_current_innings_balls_remaining_signed")
                ),
                "cricket_phase_opening": _bool_number(raw.get("innings_phase_opening")),
                "cricket_phase_middle": _bool_number(raw.get("innings_phase_middle")),
                "cricket_phase_late": _bool_number(raw.get("innings_phase_late")),
                "cricket_team_a_batting": _bool_number(raw.get("team_a_batting")),
                "cricket_team_a_chasing": _bool_number(raw.get("team_a_chasing")),
                "cricket_team_a_innings_runs_signed": _number(raw.get("team_a_innings_runs_signed")),
                "cricket_team_a_run_rate_signed": _number(raw.get("team_a_run_rate_signed")),
                "cricket_team_a_score_differential": _number(raw.get("team_a_score_differential")),
                "cricket_nominal_target_runs": _number(raw.get("nominal_target_runs")),
                "cricket_team_a_nominal_target_differential": _number(raw.get("team_a_nominal_target_differential")),
                "cricket_team_a_chase_balls_remaining_signed": _number(
                    raw.get("team_a_chase_balls_remaining_signed")
                ),
                "cricket_team_a_nominal_required_run_rate_pressure": _number(
                    raw.get("team_a_nominal_required_run_rate_pressure")
                ),
                "cricket_team_a_chasing_wickets_signed": _number(
                    raw.get("team_a_chasing_wickets_signed")
                ),
                "cricket_team_a_window_runs_signed": _number(raw.get("team_a_window_runs_signed")),
                "cricket_team_a_window_wickets_signed": _number(raw.get("team_a_window_wickets_signed")),
            }
        )
    if "team_strength" in feature_groups:
        pregame = match.pregame_features
        prior_matches_a = _number(pregame.get("team_strength_prior_matches_a"))
        prior_matches_b = _number(pregame.get("team_strength_prior_matches_b"))
        features.update(
            {
                "team_strength_prior_matches_min": (
                    None
                    if prior_matches_a is None or prior_matches_b is None
                    else min(prior_matches_a, prior_matches_b)
                ),
                "team_strength_prior_matches_diff": (
                    None
                    if prior_matches_a is None or prior_matches_b is None
                    else prior_matches_a - prior_matches_b
                ),
                "team_strength_prior_win_rate_diff": _number(
                    pregame.get("team_strength_prior_win_rate_diff")
                ),
                "team_strength_prior_net_run_rate_proxy_diff": _number(
                    pregame.get("team_strength_prior_net_run_rate_proxy_diff")
                ),
            }
        )
    for group, prefix in (
        ("player_strength_lagged", "player_lagged"),
        ("player_strength_firstball", "player_firstball"),
    ):
        if group not in feature_groups:
            continue
        pregame = match.pregame_features
        features.update(
            {
                f"{prefix}_prior_involvement_logmean_diff": _number(
                    pregame.get(f"{prefix}_prior_involvement_logmean_diff")
                ),
                f"{prefix}_win_rate_mean_diff": _number(pregame.get(f"{prefix}_win_rate_mean_diff")),
                f"{prefix}_batting_strike_rate_mean_diff": _number(
                    pregame.get(f"{prefix}_batting_strike_rate_mean_diff")
                ),
                f"{prefix}_bowling_economy_mean_diff": _number(
                    pregame.get(f"{prefix}_bowling_economy_mean_diff")
                ),
                f"{prefix}_involvement_coverage_min": _number(
                    pregame.get(f"{prefix}_involvement_coverage_min")
                ),
                f"{prefix}_batting_coverage_min": _number(pregame.get(f"{prefix}_batting_coverage_min")),
                f"{prefix}_bowling_coverage_min": _number(pregame.get(f"{prefix}_bowling_coverage_min")),
            }
        )
    if "market" in feature_groups:
        p_fair_a = _number(raw.get("p_fair_a"))
        features.update(
            {
                "market_logit_a": None if p_fair_a is None else _logit(p_fair_a),
                "market_overround": _number(raw.get("overround")),
                "market_carry_forward": _bool_number(raw.get("market_carry_forward")),
            }
        )
    if "text" in feature_groups:
        mean_a = _number(raw.get("sent_mean_a"))
        mean_b = _number(raw.get("sent_mean_b"))
        volume_a = _number(raw.get("sent_vol_a"))
        volume_b = _number(raw.get("sent_vol_b"))
        effective_a = _number(raw.get("sent_eff_a"))
        effective_b = _number(raw.get("sent_eff_b"))
        comments_used = _number(raw.get("sent_comments_used"))
        if comments_used is None:
            comments_used = float(interval.comments_used)
        features.update(
            {
                "text_sent_mean_diff": (
                    None if mean_a is None or mean_b is None else mean_a - mean_b
                ),
                "text_match_mean": _number(raw.get("sent_match_mean")),
                "text_volume_balance": (
                    None
                    if volume_a is None or volume_b is None
                    else math.log1p(volume_a) - math.log1p(volume_b)
                ),
                "text_effective_volume_balance": (
                    None
                    if effective_a is None or effective_b is None
                    else math.log1p(effective_a) - math.log1p(effective_b)
                ),
                "text_comments_log": math.log1p(max(comments_used, 0.0)),
                "text_signal_quality": _number(raw.get("signal_quality")),
            }
        )
    return features


def modality_available(
    match: EvaluationMatch,
    interval: EvaluationInterval,
    feature_groups: tuple[str, ...],
) -> bool:
    """Return whether every modality required by a configuration is present."""

    for group in feature_groups:
        if group == "market":
            p_fair_a = _number(interval.features.get("p_fair_a"))
            if not interval.market_available or p_fair_a is None:
                return False
        elif group == "text":
            if not interval.text_available or interval.comments_used <= 0:
                return False
        elif group == "cricket":
            if not interval.cricket_available:
                return False
        elif group == "team_strength":
            if not match.pregame_features.get("team_strength_history_available"):
                return False
            if (
                _number(match.pregame_features.get("team_strength_prior_matches_a")) is None
                or _number(match.pregame_features.get("team_strength_prior_matches_b")) is None
            ):
                return False
        elif group == "player_strength_lagged":
            if not match.pregame_features.get("player_lagged_history_available"):
                return False
        elif group == "player_strength_firstball":
            if not match.pregame_features.get("player_firstball_history_available"):
                return False
            if not interval.cricket_available:
                return False
        else:
            raise ValueError(f"unknown feature group {group!r}")
    return True


def _solve_linear_system(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve a small dense system by Gaussian elimination with pivoting."""

    n = len(rhs)
    augmented = [row[:] + [rhs_value] for row, rhs_value in zip(matrix, rhs, strict=True)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            augmented[pivot][column] = 1e-12
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        pivot_value = augmented[column][column]
        for row in range(column + 1, n):
            factor = augmented[row][column] / pivot_value
            for col in range(column, n + 1):
                augmented[row][col] -= factor * augmented[column][col]
    solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        residual = augmented[row][n] - sum(
            augmented[row][col] * solution[col] for col in range(row + 1, n)
        )
        solution[row] = residual / augmented[row][row]
    return solution


class _RidgeLogisticRegression:
    """Small deterministic Newton solver; avoids adding a heavyweight dependency."""

    def __init__(self, *, l2: float, max_iter: int = 40, tolerance: float = 1e-7):
        self.l2 = l2
        self.max_iter = max_iter
        self.tolerance = tolerance
        self.feature_names: list[str] = []
        self.means: dict[str, float] = {}
        self.scales: dict[str, float] = {}
        self.missing_names: list[str] = []
        self.coefficients: list[float] = []
        self.n_iter = 0

    def fit(
        self,
        rows: list[dict[str, float | None]],
        outcomes: list[int],
        weights: list[float],
    ) -> None:
        self.feature_names = sorted({name for row in rows for name in row})
        if not self.feature_names:
            raise ValueError("logistic baseline received no feature columns")
        self.means = {}
        self.scales = {}
        for name in self.feature_names:
            values = [row[name] for row in rows if row.get(name) is not None]
            center = mean(values) if values else 0.0
            variance = (
                mean((value - center) ** 2 for value in values) if values else 0.0
            )
            self.means[name] = center
            self.scales[name] = math.sqrt(variance) if variance > 1e-12 else 1.0
        self.missing_names = [
            name
            for name in self.feature_names
            if any(row.get(name) is None for row in rows)
        ]
        width = 1 + len(self.feature_names) + len(self.missing_names)
        coefficients = [0.0] * width
        total_weight = sum(weights)
        design = [self._transform(row) for row in rows]
        for iteration in range(self.max_iter):
            gradient = [0.0] * width
            hessian = [[0.0] * width for _ in range(width)]
            for x, outcome, weight in zip(design, outcomes, weights, strict=True):
                probability = _sigmoid(sum(c * v for c, v in zip(coefficients, x, strict=True)))
                error = weight * (probability - outcome) / total_weight
                curvature = weight * probability * (1.0 - probability) / total_weight
                for j, xj in enumerate(x):
                    gradient[j] += error * xj
                    for k in range(j, width):
                        hessian[j][k] += curvature * xj * x[k]
            for j in range(width):
                for k in range(j):
                    hessian[j][k] = hessian[k][j]
                if j > 0:
                    gradient[j] += self.l2 * coefficients[j]
                    hessian[j][j] += self.l2
                else:
                    hessian[j][j] += 1e-9
            step = _solve_linear_system(hessian, gradient)
            coefficients = [coef - delta for coef, delta in zip(coefficients, step, strict=True)]
            self.n_iter = iteration + 1
            if max(abs(value) for value in step) < self.tolerance:
                break
        self.coefficients = coefficients

    def _transform(self, row: dict[str, float | None]) -> list[float]:
        transformed = [1.0]
        for name in self.feature_names:
            value = row.get(name)
            if value is None:
                transformed.append(0.0)
            else:
                transformed.append((value - self.means[name]) / self.scales[name])
        for name in self.missing_names:
            transformed.append(1.0 if row.get(name) is None else 0.0)
        return transformed

    def predict(self, row: dict[str, float | None]) -> float:
        x = self._transform(row)
        return _sigmoid(sum(c * v for c, v in zip(self.coefficients, x, strict=True)))


class MarketOnlyBaseline:
    def __init__(self, spec: BaselineSpec):
        self.spec = spec
        self.fit_diagnostics: dict[str, Any] = {}

    def fit(self, matches: list[EvaluationMatch]) -> MarketOnlyBaseline:
        self.fit_diagnostics = {
            "n_matches": len(matches),
            "n_intervals": sum(len(match.intervals) for match in matches),
            "fitted": False,
            "note": "market-only baseline uses frozen de-vigged prices directly",
        }
        return self

    def predict_interval(
        self, match: EvaluationMatch, interval: EvaluationInterval
    ) -> float | None:
        if not modality_available(match, interval, self.spec.feature_groups):
            return None
        return _number(interval.features.get("p_fair_a"))


class LogisticBaseline:
    def __init__(self, spec: BaselineSpec, *, l2: float = 0.5):
        self.spec = spec
        self.l2 = l2
        self.model: _RidgeLogisticRegression | None = None
        self.fit_diagnostics: dict[str, Any] = {}

    def _eligible_rows(self, matches: list[EvaluationMatch]) -> tuple[list, list[int], list[float], dict[str, int]]:
        rows = []
        outcomes = []
        weights = []
        diagnostics = {
            "eligible_intervals": 0,
            "skipped_missing_modality": 0,
            "matches_used": 0,
        }
        for match in matches:
            if match.outcome_a is None:
                continue
            match_rows = []
            for interval in match.intervals:
                if not modality_available(match, interval, self.spec.feature_groups):
                    diagnostics["skipped_missing_modality"] += 1
                    continue
                match_rows.append(
                    (
                        extract_baseline_features(match, interval, self.spec.feature_groups),
                        match.outcome_a,
                    )
                )
            if not match_rows:
                continue
            diagnostics["matches_used"] += 1
            diagnostics["eligible_intervals"] += len(match_rows)
            match_weight = 1.0 / len(match_rows)
            for row, outcome in match_rows:
                rows.append(row)
                outcomes.append(outcome)
                weights.append(match_weight)
        if weights:
            scale = len(weights) / sum(weights)
            weights = [weight * scale for weight in weights]
        return rows, outcomes, weights, diagnostics

    def fit(self, matches: list[EvaluationMatch]) -> LogisticBaseline:
        rows, outcomes, weights, diagnostics = self._eligible_rows(matches)
        unique_outcomes = sorted(set(outcomes))
        self.fit_diagnostics = {
            **diagnostics,
            "fitted": False,
            "l2": self.l2,
            "outcome_counts": {
                str(outcome): outcomes.count(outcome) for outcome in unique_outcomes
            },
        }
        if diagnostics["matches_used"] < 2:
            self.fit_diagnostics["reason_not_fitted"] = "fewer than two usable matches"
            return self
        if len(unique_outcomes) < 2:
            self.fit_diagnostics["reason_not_fitted"] = "training labels contain one class"
            return self
        model = _RidgeLogisticRegression(l2=self.l2)
        model.fit(rows, outcomes, weights)
        self.model = model
        self.fit_diagnostics.update(
            {
                "fitted": True,
                "feature_names": list(model.feature_names),
                "missing_indicator_features": list(model.missing_names),
                "newton_iterations": model.n_iter,
                "match_weighting": "each usable match contributes total weight 1 before normalization",
            }
        )
        return self

    def predict_interval(
        self, match: EvaluationMatch, interval: EvaluationInterval
    ) -> float | None:
        if self.model is None:
            return None
        if not modality_available(match, interval, self.spec.feature_groups):
            return None
        row = extract_baseline_features(match, interval, self.spec.feature_groups)
        return self.model.predict(row)


def make_baseline(key: str) -> MarketOnlyBaseline | LogisticBaseline:
    """Instantiate an unfitted baseline from the registry."""

    if key not in BASELINE_REGISTRY:
        raise KeyError(f"unknown baseline {key!r}; expected one of {sorted(BASELINE_REGISTRY)}")
    spec = BASELINE_REGISTRY[key]
    if key == "market-only":
        return MarketOnlyBaseline(spec)
    return LogisticBaseline(spec)


def predict_matches(
    model: MarketOnlyBaseline | LogisticBaseline,
    matches: list[EvaluationMatch],
) -> list[PredictionRecord]:
    """Generate prediction rows, preserving abstentions as ``None``.

    Matches without a binary frozen outcome cannot contribute proper-score rows,
    so they are omitted here and should be counted in data-quality reporting.
    """

    predictions = []
    for match in matches:
        if match.outcome_a is None:
            continue
        for interval in match.intervals:
            predictions.append(
                PredictionRecord(
                    model_key=model.spec.key,
                    match_id=match.match_id,
                    interval_name=interval.name,
                    outcome_a=match.outcome_a,
                    probability_a=model.predict_interval(match, interval),
                )
            )
    return predictions
