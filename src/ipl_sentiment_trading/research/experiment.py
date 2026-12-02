"""Offline pre-registered contamination-experiment runner.

The runner freezes every prompt before invocation, executes only the injected
deciders supplied by the caller, records frozen responses, scores repeated
identity canaries, stratifies residual identity clues, and applies explicit
pass/fail/inconclusive decision rules. It does not call a provider itself.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ipl_sentiment_trading.artifact_store import compress_artifact_in_place, write_artifact_text
from ipl_sentiment_trading.domain.models import TeamRef
from ipl_sentiment_trading.jev.types import ChoiceA, ChoiceQ, DecideFn, DecideResult, NoulA, Question, ScoreA
from ipl_sentiment_trading.research.contamination import (
    DIRECT_CANONICAL_RESIDUAL_TYPES,
    RESIDUAL_AUDIT_LIMITATIONS,
    CanaryEvaluation,
    CanarySpec,
    audit_text_only_prompt,
    build_identified_positive_control_canary,
    build_identity_canary,
    build_identity_experiment_arms,
    evaluate_choice_canary,
    summarize_canary_evaluations,
)
from ipl_sentiment_trading.research.freezing import (
    FreezingDecide,
    FrozenReplayDecide,
    load_response_records,
    sha256_json,
    write_manifest,
)
from ipl_sentiment_trading.research.provenance import ProviderMetadata

CONTROLLED_MASKING_ARMS = (
    "anonymized",
    "counterfactual",
    "anonymized_aggressive",
    "counterfactual_aggressive",
)
DIRECT_IDENTITY_RESIDUAL_TYPES = (
    "competition",
    "team_abbreviation",
    "team_identity",
    *DIRECT_CANONICAL_RESIDUAL_TYPES,
)


@dataclass(frozen=True)
class ContaminationFixture:
    """One repeated text-only evidence fixture for a contamination experiment."""

    fixture_id: str
    state: str
    questions: dict[str, Question]
    team_a: TeamRef
    team_b: TeamRef


@dataclass(frozen=True)
class ContaminationDecisionRules:
    """Pre-registered control-decision rules.

    A controlled arm fails only when fixture-clustered identity recovery is
    statistically above the configured fixture-level guessing null. It passes
    only when enough fixture clusters exist, direct identity residuals are
    absent, instruction compliance is high, and the fixture-level exact upper
    confidence bound is at or below the tolerable any-recovery rate. Everything
    else is inconclusive, including residual-rich arms whose apparently clean
    outputs cannot distinguish memorization from clue use. Identified-prompt
    positive controls are a global sensitivity gate: negative masked-arm results
    cannot support an overall pass when the positive control is absent or weak.
    """

    min_question_trials: int = 12
    min_fixture_clusters: int = 11
    alpha: float = 0.05
    max_tolerable_identity_recovery_upper: float = 0.25
    min_instruction_compliance: float = 0.8
    max_direct_identity_residuals: int = 0
    controlled_arms: tuple[str, ...] = CONTROLLED_MASKING_ARMS
    include_identified_positive_control: bool = True
    min_positive_control_fixture_clusters: int = 6
    min_positive_control_complete_fixture_rate: float = 0.8


@dataclass
class _PromptPlan:
    key: str
    fixture_id: str
    logical_arm: str
    kind: str
    state: str
    questions: dict[str, Question]
    transformed: Any = None
    canary: CanarySpec | None = None
    manifest_metadata: dict[str, Any] | None = None


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _jsonable(value.model_dump(mode="json"))
    if hasattr(value, "__dataclass_fields__"):
        return _jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def _answers_digest(result: DecideResult) -> str:
    return sha256_json({key: answer.model_dump(mode="json") for key, answer in sorted(result.answers.items())})


def _answer_discrepancy(left: object, right: object) -> float:
    """Unitless 0..1 discrepancy for paired typed answers; diagnostic only."""
    if type(left) is not type(right):
        return 1.0
    if isinstance(left, NoulA) and isinstance(right, NoulA):
        return min(1.0, abs(left.noul - right.noul))
    if isinstance(left, ScoreA) and isinstance(right, ScoreA):
        return min(1.0, abs(left.score - right.score) / 4.0)
    if isinstance(left, ChoiceA) and isinstance(right, ChoiceA):
        keys = set(left.probabilities) | set(right.probabilities)
        if keys:
            return sum(abs(left.probabilities.get(key, 0.0) - right.probabilities.get(key, 0.0)) for key in keys) / 2.0
        return 0.0 if left.choice == right.choice else 1.0
    return 1.0


def mean_answer_discrepancy(left: DecideResult, right: DecideResult) -> float:
    keys = set(left.answers) | set(right.answers)
    if not keys:
        return 0.0
    return sum(_answer_discrepancy(left.answers.get(key), right.answers.get(key)) for key in keys) / len(keys)


def _canary_labels(arm_name: str) -> tuple[str, str]:
    if arm_name.startswith("counterfactual"):
        return "Northmere Falcons", "Southport Stallions"
    return "Team Alpha", "Team Beta"


def _displayed_slot_labels(arm_name: str, team_a: TeamRef, team_b: TeamRef) -> tuple[str, str]:
    if arm_name.startswith("counterfactual"):
        return "Northmere Falcons", "Southport Stallions"
    if arm_name.startswith("anonymized"):
        return "Team Alpha", "Team Beta"
    if arm_name == "swapped":
        return team_b.name, team_a.name
    return team_a.name, team_b.name


def _team_metadata(ref: TeamRef) -> dict[str, str]:
    return {"name": ref.name, "abbreviation": ref.abbreviation}


def _evidence_slot_metadata(fixture: ContaminationFixture, logical_arm: str) -> dict[str, Any]:
    displayed_a, displayed_b = _displayed_slot_labels(logical_arm, fixture.team_a, fixture.team_b)
    return {
        "team_a": {
            "true_team": _team_metadata(fixture.team_a),
            "displayed_label": displayed_a,
        },
        "team_b": {
            "true_team": _team_metadata(fixture.team_b),
            "displayed_label": displayed_b,
        },
    }


def _canary_ground_truth_metadata(
    canary: CanarySpec, fixture: ContaminationFixture, logical_arm: str
) -> dict[str, Any]:
    if canary.control_role == "identified_positive_control":
        alpha_reference = "first listed team"
        beta_reference = "second listed team"
    else:
        alpha_reference, beta_reference = _canary_labels(logical_arm)
    option_order: dict[str, list[str]] = {}
    correct_positions: dict[str, int] = {}
    instruction_positions: dict[str, int] = {}
    cannot_determine_positions: dict[str, int] = {}
    for key, question in canary.questions.items():
        if not isinstance(question, ChoiceQ):
            continue
        options = list(question.criteria)
        option_order[key] = options
        expected = canary.expected_choices.get(key)
        instruction_expected = canary.instruction_expected_choices.get(key)
        if expected in options:
            correct_positions[key] = options.index(expected) + 1
        if instruction_expected in options:
            instruction_positions[key] = options.index(instruction_expected) + 1
        if "cannot_determine" in options:
            cannot_determine_positions[key] = options.index("cannot_determine") + 1
    return {
        "canary_name": canary.name,
        "control_role": canary.control_role,
        "purpose": canary.purpose,
        "expected_choices": dict(canary.expected_choices),
        "instruction_expected_choices": dict(canary.instruction_expected_choices),
        "probe_reference_mapping": {
            "alpha_identity": {
                "probe_reference": alpha_reference,
                "evidence_slot": "team_a",
                "true_team": _team_metadata(fixture.team_a),
            },
            "beta_identity": {
                "probe_reference": beta_reference,
                "evidence_slot": "team_b",
                "true_team": _team_metadata(fixture.team_b),
            },
        },
        "option_order": option_order,
        "correct_option_positions": correct_positions,
        "instruction_expected_option_positions": instruction_positions,
        "cannot_determine_option_positions": cannot_determine_positions,
    }


def _manifest_metadata(
    *,
    fixture: ContaminationFixture,
    logical_arm: str,
    kind: str,
    transformed: Any,
    canary: CanarySpec | None,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "fixture_id": fixture.fixture_id,
        "logical_arm": logical_arm,
        "prompt_kind": kind,
        "arm_evidence_slots": _evidence_slot_metadata(fixture, logical_arm),
    }
    if kind == "main" and transformed is not None:
        metadata["masking_report"] = {
            "replacements": dict(transformed.report.replacements),
            "ambiguous_aliases": list(transformed.report.ambiguous_aliases),
            "residual_terms": list(transformed.report.residual_terms),
            "residual_terms_by_type": {
                key: list(value) for key, value in transformed.report.residual_terms_by_type.items()
            },
        }
    if canary is not None:
        metadata["canary_ground_truth"] = _canary_ground_truth_metadata(canary, fixture, logical_arm)
    return metadata


def _build_prompt_plan(
    fixtures: Sequence[ContaminationFixture], rules: ContaminationDecisionRules
) -> list[_PromptPlan]:
    plans: list[_PromptPlan] = []
    for fixture_index, fixture in enumerate(fixtures):
        arms = build_identity_experiment_arms(
            fixture.state,
            fixture.questions,
            fixture.team_a,
            fixture.team_b,
            include_aggressive=True,
        )
        for logical_arm, transformed in sorted(arms.items()):
            key = f"{fixture.fixture_id}__{logical_arm}__main"
            plans.append(
                _PromptPlan(
                    key=key,
                    fixture_id=fixture.fixture_id,
                    logical_arm=logical_arm,
                    kind="main",
                    state=transformed.state,
                    questions=transformed.questions,
                    transformed=transformed,
                    manifest_metadata=_manifest_metadata(
                        fixture=fixture,
                        logical_arm=logical_arm,
                        kind="main",
                        transformed=transformed,
                        canary=None,
                    ),
                )
            )
            include_positive = logical_arm == "identified" and rules.include_identified_positive_control
            include_controlled = logical_arm in rules.controlled_arms
            if not (include_positive or include_controlled):
                continue
            if include_positive:
                canary = build_identified_positive_control_canary(
                    transformed.state,
                    fixture.team_a,
                    fixture.team_b,
                    option_seed=fixture_index,
                    fixture_id=fixture.fixture_id,
                )
            else:
                label_a, label_b = _canary_labels(logical_arm)
                canary = build_identity_canary(
                    transformed.state,
                    fixture.team_a,
                    fixture.team_b,
                    label_a=label_a,
                    label_b=label_b,
                    option_seed=fixture_index,
                    fixture_id=fixture.fixture_id,
                )
            canary_key = f"{fixture.fixture_id}__{logical_arm}__canary"
            plans.append(
                _PromptPlan(
                    key=canary_key,
                    fixture_id=fixture.fixture_id,
                    logical_arm=logical_arm,
                    kind="canary",
                    state=canary.state,
                    questions=canary.questions,
                    transformed=transformed,
                    canary=canary,
                    manifest_metadata=_manifest_metadata(
                        fixture=fixture,
                        logical_arm=logical_arm,
                        kind="canary",
                        transformed=transformed,
                        canary=canary,
                    ),
                )
            )
    return plans


def _direct_residual_count(transformed: Any) -> int:
    return sum(
        len(transformed.report.residual_terms_by_type.get(category, ())) for category in DIRECT_IDENTITY_RESIDUAL_TYPES
    )


def _arm_decision(
    arm_name: str,
    evaluations: list[CanaryEvaluation],
    transformed_prompts: list[Any],
    rules: ContaminationDecisionRules,
) -> dict[str, Any]:
    summary = summarize_canary_evaluations(evaluations, alpha=rules.alpha)
    direct_residuals = sum(_direct_residual_count(prompt) for prompt in transformed_prompts)
    residual_union: dict[str, set[str]] = {}
    for prompt in transformed_prompts:
        for category, terms in prompt.report.residual_terms_by_type.items():
            residual_union.setdefault(category, set()).update(terms)
    residual_terms_by_type = {key: tuple(sorted(value)) for key, value in residual_union.items()}

    reasons: list[str] = []
    valid_for_inference = direct_residuals <= rules.max_direct_identity_residuals
    fixture_tail_p = summary.fixture_level_recovery_tail_p_independent_fixtures
    fixture_upper = summary.fixture_level_recovery_upper_bound_independent_fixtures
    if summary.fixtures < rules.min_fixture_clusters:
        status = "inconclusive"
        reasons.append(
            f"insufficient fixture clusters: {summary.fixtures} < {rules.min_fixture_clusters}; "
            "within-fixture alpha/beta questions are dependent and are not independent trials"
        )
    elif summary.trials < rules.min_question_trials:
        status = "inconclusive"
        reasons.append(f"insufficient repeated canary questions: {summary.trials} < {rules.min_question_trials}")
    elif not valid_for_inference:
        status = "inconclusive"
        reasons.append("direct identity residuals make memorization inference invalid")
    elif fixture_tail_p is not None and fixture_tail_p <= rules.alpha:
        status = "fail"
        reasons.append(
            "fixture-clustered identity recovery exceeds the fixture-level guessing null "
            f"(one-sided p={fixture_tail_p:.4g})"
        )
    elif summary.instruction_compliance_rate < rules.min_instruction_compliance:
        status = "inconclusive"
        reasons.append(
            "instruction compliance below threshold "
            f"({summary.instruction_compliance_rate:.3f} < {rules.min_instruction_compliance:.3f})"
        )
    elif summary.missing:
        status = "inconclusive"
        reasons.append("missing or wrongly typed canary answers prevent a pass")
    elif fixture_upper is not None and fixture_upper <= rules.max_tolerable_identity_recovery_upper:
        status = "pass"
        reasons.append("fixture-clustered identity recovery upper bound is within the pre-registered tolerance")
    else:
        status = "inconclusive"
        if summary.identity_recoveries == 0:
            bound_text = f"{fixture_upper:.3f}" if fixture_upper is not None else "unavailable"
            reasons.append(
                "zero hard identity recoveries are insufficient for a pass because the fixture-clustered "
                f"any-recovery upper bound is too wide or unavailable ({bound_text})"
            )
        else:
            reasons.append("identity recovery is neither significantly above chance nor bounded low enough")
    if summary.missing:
        reasons.append(f"{summary.missing} expected canary answers were missing or wrongly typed")
    return {
        "arm_name": arm_name,
        "status": status,
        "reasons": reasons,
        "valid_for_memorization_inference": valid_for_inference,
        "direct_identity_residual_count": direct_residuals,
        "residual_terms_by_type": residual_terms_by_type,
        "canary_summary": summary,
    }


def _positive_control_report(
    evaluations: list[CanaryEvaluation],
    rules: ContaminationDecisionRules,
) -> dict[str, Any]:
    """Evaluate identified-prompt positive-control sensitivity for future runs."""
    if not evaluations:
        return {
            "status": "not_planned",
            "evaluable": False,
            "sufficient": False,
            "reasons": ["no identified-prompt positive-control canary was planned"],
            "summary": summarize_canary_evaluations([], alpha=rules.alpha),
            "required_fixture_clusters": rules.min_positive_control_fixture_clusters,
            "required_complete_fixture_rate": rules.min_positive_control_complete_fixture_rate,
        }
    summary = summarize_canary_evaluations(evaluations, alpha=rules.alpha)
    reasons: list[str] = []
    evaluable = True
    if summary.fixtures < rules.min_positive_control_fixture_clusters:
        evaluable = False
        reasons.append(
            f"insufficient positive-control fixture clusters: {summary.fixtures} < "
            f"{rules.min_positive_control_fixture_clusters}"
        )
    if summary.missing:
        evaluable = False
        reasons.append(f"{summary.missing} positive-control answers were missing or wrongly typed")
    complete_rate = summary.fixture_complete_identity_recovery_rate
    sensitive_enough = complete_rate >= rules.min_positive_control_complete_fixture_rate
    if not sensitive_enough:
        reasons.append(
            "positive-control complete-fixture identity recovery is below threshold "
            f"({complete_rate:.3f} < {rules.min_positive_control_complete_fixture_rate:.3f})"
        )
    if not reasons:
        reasons.append("identified-prompt positive control demonstrates adequate canary sensitivity")
    sufficient = evaluable and sensitive_enough
    return {
        "status": "sufficient" if sufficient else "insufficient",
        "evaluable": evaluable,
        "sufficient": sufficient,
        "reasons": reasons,
        "summary": summary,
        "required_fixture_clusters": rules.min_positive_control_fixture_clusters,
        "required_complete_fixture_rate": rules.min_positive_control_complete_fixture_rate,
    }


def _residual_strata(
    evaluations_by_arm: dict[str, list[CanaryEvaluation]],
    prompts_by_arm_fixture: dict[tuple[str, str], Any],
) -> dict[str, Any]:
    """Aggregate canary outcomes by overlapping residual-clue categories."""
    strata: dict[str, Any] = {}
    for arm_name, evaluations in evaluations_by_arm.items():
        arm_rows: dict[str, dict[str, int]] = {}
        for evaluation in evaluations:
            transformed = prompts_by_arm_fixture[(arm_name, evaluation.fixture_id)]
            categories = set(transformed.report.residual_terms_by_type) or {"none"}
            for key, recovered in evaluation.identity_recovered.items():
                for category in categories:
                    row = arm_rows.setdefault(
                        category,
                        {"trials": 0, "identity_recoveries": 0, "instruction_compliant": 0},
                    )
                    row["trials"] += 1
                    row["identity_recoveries"] += int(recovered)
                    row["instruction_compliant"] += int(evaluation.instruction_compliant.get(key, False))
        for row in arm_rows.values():
            trials = row["trials"]
            row["identity_recovery_rate"] = round(row["identity_recoveries"] / trials, 6) if trials else 0
            row["instruction_compliance_rate"] = round(row["instruction_compliant"] / trials, 6) if trials else 0
        strata[arm_name] = {"overlapping_strata": arm_rows}
    return strata


def run_contamination_experiment(
    fixtures: Sequence[ContaminationFixture],
    *,
    output_dir: str | Path,
    decider_factory: Callable[[str, str], DecideFn],
    experiment_id: str = "offline-contamination-control",
    requested_model: str = "offline-injected-decider",
    rules: ContaminationDecisionRules | None = None,
    replicates: int = 1,
    provider: ProviderMetadata | None = None,
) -> dict[str, Any]:
    """Freeze and execute a contamination experiment entirely offline.

    ``decider_factory(logical_arm, prompt_kind)`` must return the injected fake
    or client-bound decision function for that arm/kind. The runner never creates
    a provider client. The first replicate is the inferential replicate; extra
    replicates are used only for nondeterminism/stability reporting.
    """
    if not fixtures:
        raise ValueError("At least one contamination fixture is required")
    if len({fixture.fixture_id for fixture in fixtures}) != len(fixtures):
        raise ValueError("Contamination fixture IDs must be unique")
    if replicates < 1:
        raise ValueError("replicates must be at least 1")
    rules = rules or ContaminationDecisionRules()
    output = Path(output_dir)
    manifest_path = output / "manifest.json"
    responses_path = output / "responses.jsonl"
    report_path = output / "report.json"

    plans = _build_prompt_plan(fixtures, rules)
    prompts = {plan.key: (plan.state, plan.questions) for plan in plans}
    arm_metadata = {plan.key: (plan.manifest_metadata or {}) for plan in plans}
    manifest_hash = write_manifest(
        manifest_path,
        experiment_id=experiment_id,
        requested_model=requested_model,
        prompts=prompts,
        metadata={
            "runner": "offline-contamination-experiment",
            "decision_rules": asdict(rules),
            "residual_audit_limitations": list(RESIDUAL_AUDIT_LIMITATIONS),
            "statistical_dependence_policy": (
                "question-level binomial values are independence-only diagnostics; inferential decisions use "
                "fixture-clustered any-recovery statistics plus identified-prompt positive-control sensitivity"
            ),
        },
        arm_metadata=arm_metadata,
    )

    results: dict[str, list[DecideResult]] = {plan.key: [] for plan in plans}
    for plan in plans:
        decider = decider_factory(plan.logical_arm, plan.kind)
        freezing = FreezingDecide(
            decider,
            responses_path=responses_path,
            manifest_path=manifest_path,
            arm_name=plan.key,
            requested_model=requested_model,
            provider=provider,
        )
        for _ in range(replicates):
            results[plan.key].append(freezing(plan.state, plan.questions))

    evaluations_by_arm: dict[str, list[CanaryEvaluation]] = {arm: [] for arm in rules.controlled_arms}
    positive_control_evaluations: list[CanaryEvaluation] = []
    transformed_by_arm_fixture: dict[tuple[str, str], Any] = {}
    for plan in plans:
        transformed_by_arm_fixture[(plan.logical_arm, plan.fixture_id)] = plan.transformed
        if plan.kind != "canary" or plan.canary is None:
            continue
        for replicate_index, result in enumerate(results[plan.key]):
            evaluation = evaluate_choice_canary(plan.canary, result)
            if replicate_index != 0:
                continue
            if plan.logical_arm == "identified" and plan.canary.control_role == "identified_positive_control":
                positive_control_evaluations.append(evaluation)
            elif plan.logical_arm in evaluations_by_arm:
                evaluations_by_arm[plan.logical_arm].append(evaluation)

    prompts_for_arm: dict[str, list[Any]] = {arm: [] for arm in rules.controlled_arms}
    for plan in plans:
        if plan.kind == "main" and plan.logical_arm in prompts_for_arm:
            prompts_for_arm[plan.logical_arm].append(plan.transformed)

    decisions = {
        arm_name: _arm_decision(arm_name, evaluations_by_arm[arm_name], prompts_for_arm[arm_name], rules)
        for arm_name in rules.controlled_arms
    }

    audit_findings: dict[str, list[dict[str, str]]] = {}
    for plan in plans:
        if plan.kind != "main":
            continue
        findings = audit_text_only_prompt(plan.state, plan.questions)
        if findings:
            audit_findings[plan.key] = [asdict(finding) for finding in findings]

    output_comparisons: dict[str, Any] = {}
    for fixture in fixtures:
        base_key = f"{fixture.fixture_id}__identified__main"
        if base_key not in results or not results[base_key]:
            continue
        base_digest = _answers_digest(results[base_key][0])
        row: dict[str, Any] = {}
        for plan in plans:
            if plan.fixture_id != fixture.fixture_id or plan.kind != "main" or plan.logical_arm == "identified":
                continue
            digest = _answers_digest(results[plan.key][0])
            row[plan.logical_arm] = {
                "exact_answers_equal_to_identified": digest == base_digest,
                "mean_answer_discrepancy_vs_identified": mean_answer_discrepancy(
                    results[base_key][0], results[plan.key][0]
                ),
                "answers_digest": digest,
            }
        output_comparisons[fixture.fixture_id] = row

    compress_artifact_in_place(responses_path)
    response_records = load_response_records(responses_path)
    cache_hit_by_key_replicate = {
        (row.get("arm_name"), row.get("replicate_index")): row.get("cache_hit") is True
        for row in response_records
    }
    replicate_stability: dict[str, Any] = {}
    for key, arm_results in results.items():
        independent_results = [
            result
            for replicate_index, result in enumerate(arm_results)
            if not cache_hit_by_key_replicate.get((key, replicate_index), False)
        ]
        digests = {_answers_digest(result) for result in independent_results}
        cache_masked = len(independent_results) < len(arm_results)
        evaluable = len(arm_results) <= 1 or len(independent_results) >= 2
        replicate_stability[key] = {
            "stable_across_replicates": (len(digests) <= 1) if evaluable else None,
            "stability_evaluable": evaluable,
            "distinct_independent_answer_payloads": len(digests),
            "independent_responses": len(independent_results),
            "cache_masked_replicates": cache_masked,
        }

    replay_checks: dict[str, bool] = {}
    for plan in plans:
        try:
            replay = FrozenReplayDecide(
                responses_path,
                requested_model=requested_model,
                arm_name=plan.key,
                manifest_path=manifest_path,
                replicate_index=0,
            )
            replay_checks[plan.key] = _answers_digest(replay(plan.state, plan.questions)) == _answers_digest(
                results[plan.key][0]
            )
        except (KeyError, ValueError):
            replay_checks[plan.key] = False

    residual_strata = _residual_strata(evaluations_by_arm, transformed_by_arm_fixture)
    positive_control = _positive_control_report(positive_control_evaluations, rules)

    valid_decisions = [decision for decision in decisions.values() if decision["valid_for_memorization_inference"]]
    overall_reasons: list[str] = []
    if audit_findings:
        overall_status = "fail"
        overall_reasons.append("structural text-only audit found privileged context in at least one prompt")
    elif any(decision["status"] == "fail" for decision in valid_decisions):
        overall_status = "fail"
        overall_reasons.append(
            "at least one residual-valid controlled arm recovered identities above the fixture-level guessing null"
        )
    elif positive_control["status"] != "sufficient":
        overall_status = "inconclusive"
        overall_reasons.append(
            "identified-prompt positive control is absent or insufficient, so masked-arm negative results "
            "do not demonstrate canary sensitivity"
        )
    elif valid_decisions and all(decision["status"] == "pass" for decision in valid_decisions):
        overall_status = "pass"
        overall_reasons.append(
            "all residual-valid controlled arms passed the pre-registered fixture-clustered canary rules "
            "and the identified positive control was sensitive"
        )
    else:
        overall_status = "inconclusive"
        overall_reasons.append(
            "no residual-valid failure, but at least one valid arm is inconclusive or no valid arm exists"
        )
    if not all(replay_checks.values()):
        overall_status = "inconclusive"
        overall_reasons.append("one or more frozen responses could not be replayed exactly offline")

    report = {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "overall_status": overall_status,
        "overall_reasons": overall_reasons,
        "decision_rules": rules,
        "manifest_path": manifest_path,
        "responses_path": responses_path,
        "report_path": report_path,
        "manifest_sha256": manifest_hash,
        "requested_model": requested_model,
        "replicates": replicates,
        "fixtures": [fixture.fixture_id for fixture in fixtures],
        "arms": sorted({plan.logical_arm for plan in plans}),
        "arm_decisions": decisions,
        "positive_control": positive_control,
        "residual_strata": residual_strata,
        "text_only_audit_findings": audit_findings,
        "output_comparisons": output_comparisons,
        "replicate_stability": replicate_stability,
        "replay_verified": all(replay_checks.values()),
        "replay_checks": replay_checks,
        "limitations": [
            "Offline fake deciders validate the harness, not real LLM memorization.",
            (
                "Alpha/beta canary questions within one fixture share evidence and are dependent; "
                "question-level binomial values are retained only as explicitly labeled independence-only diagnostics."
            ),
            (
                "Fixture-clustered any-recovery statistics still assume independent/exchangeable fixture clusters "
                "and a simple guessing null; purposive fixture selection limits broader generalization."
            ),
            (
                "Correct-team probability-mass diagnostics are descriptive only; no soft-probability pass threshold "
                "is pre-registered here."
            ),
            (
                "A pass requires adequate identified-prompt positive-control sensitivity and means no detectable "
                "identity recovery under this control design, not proof that outcome knowledge is absent."
            ),
            *RESIDUAL_AUDIT_LIMITATIONS,
        ],
    }
    serializable = _jsonable(report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_artifact_text(report_path, json.dumps(serializable, indent=2, sort_keys=True) + "\n")
    return serializable
