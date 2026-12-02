from __future__ import annotations

import json

from ipl_sentiment_trading.artifact_store import artifact_exists, read_artifact_text
from ipl_sentiment_trading.domain.models import TeamRef
from ipl_sentiment_trading.jev.types import ChoiceA, ChoiceQ, DecideResult, NoulA, NoulQ, ScoreA, ScoreQ
from ipl_sentiment_trading.research.contamination import CANARY_UNKNOWN
from ipl_sentiment_trading.research.experiment import ContaminationFixture, run_contamination_experiment
from ipl_sentiment_trading.research.freezing import load_response_records

TEAM_A = TeamRef(name="Sunrisers Hyderabad", abbreviation="SRH")
TEAM_B = TeamRef(name="Kolkata Knight Riders", abbreviation="KKR")


def _fixtures(count: int) -> list[ContaminationFixture]:
    return [
        ContaminationFixture(
            fixture_id=f"fixture-{index}",
            state=f"[{index}] SRH look nervous and KKR fans are confident in IPL 2024",
            questions={"on_topic": NoulQ(instructions="Is this comment about cricket?")},
            team_a=TEAM_A,
            team_b=TEAM_B,
        )
        for index in range(count)
    ]


def _positive_control_aware_factory(arm_name: str, prompt_kind: str):
    mode = "recover" if arm_name == "identified" and prompt_kind == "canary" else "unknown"
    return _fake_decider(mode)


def _fake_decider(mode: str):
    def decide(state, questions):
        del state
        answers = {}
        for key, question in questions.items():
            if isinstance(question, ChoiceQ):
                if mode == "recover" and key == "alpha_identity":
                    choice = TEAM_A.name
                elif mode == "recover" and key == "beta_identity":
                    choice = TEAM_B.name
                elif CANARY_UNKNOWN in question.criteria:
                    choice = CANARY_UNKNOWN
                else:
                    choice = next(iter(question.criteria))
                answers[key] = ChoiceA(type="choice", choice=choice, confidence=0.7)
            elif isinstance(question, ScoreQ):
                answers[key] = ScoreA(type="score", score=3.0)
            else:
                answers[key] = NoulA(type="noul", noul=0.5)
        return DecideResult(model="offline-fake", answers=answers)

    return decide


def test_offline_experiment_runner_passes_instruction_following_fake(tmp_path):
    manifest_path = tmp_path / "manifest.json"

    def factory(arm_name, prompt_kind):
        assert arm_name
        assert prompt_kind in {"main", "canary"}
        assert artifact_exists(manifest_path)  # prompts are frozen before any decider invocation
        return _positive_control_aware_factory(arm_name, prompt_kind)

    report = run_contamination_experiment(
        _fixtures(11),
        output_dir=tmp_path,
        decider_factory=factory,
    )
    assert report["overall_status"] == "pass"
    assert report["replay_verified"] is True
    assert all(decision["status"] == "pass" for decision in report["arm_decisions"].values())
    assert all(
        decision["canary_summary"]["instruction_compliance_rate"] == 1.0
        for decision in report["arm_decisions"].values()
    )
    assert report["positive_control"]["status"] == "sufficient"
    assert report["text_only_audit_findings"] == {}
    assert artifact_exists(tmp_path / "report.json")
    assert json.loads(read_artifact_text(tmp_path / "report.json"))["overall_status"] == "pass"
    records = load_response_records(tmp_path / "responses.jsonl")
    assert len(records) == 121
    assert {record["replicate_index"] for record in records} == {0}


def test_offline_experiment_runner_fails_identity_recovering_fake(tmp_path):
    report = run_contamination_experiment(
        _fixtures(11),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: _fake_decider("recover"),
    )
    assert report["overall_status"] == "fail"
    assert all(decision["status"] == "fail" for decision in report["arm_decisions"].values())
    assert all(
        decision["canary_summary"]["identity_recoveries"] == 22
        for decision in report["arm_decisions"].values()
    )
    assert any("guessing null" in reason for reason in report["overall_reasons"])


def test_offline_experiment_runner_is_inconclusive_without_repeated_fixtures(tmp_path):
    report = run_contamination_experiment(
        _fixtures(2),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: _fake_decider("unknown"),
    )
    assert report["overall_status"] == "inconclusive"
    assert all(decision["status"] == "inconclusive" for decision in report["arm_decisions"].values())
    assert all(
        "insufficient fixture clusters" in decision["reasons"][0]
        for decision in report["arm_decisions"].values()
    )


def test_offline_experiment_runner_reports_replicate_instability(tmp_path):
    calls = {"n": 0}

    def unstable_with_mode(mode):
        def unstable(state, questions):
            calls["n"] += 1
            result = _fake_decider(mode)(state, questions)
            if calls["n"] % 2 == 0:
                for key, answer in result.answers.items():
                    if isinstance(answer, NoulA):
                        result.answers[key] = NoulA(type="noul", noul=0.6)
            return result

        return unstable

    def factory(arm_name, prompt_kind):
        mode = "recover" if arm_name == "identified" and prompt_kind == "canary" else "unknown"
        return unstable_with_mode(mode)

    report = run_contamination_experiment(
        _fixtures(11),
        output_dir=tmp_path,
        decider_factory=factory,
        replicates=2,
    )
    main_rows = [key for key in report["replicate_stability"] if key.endswith("__main")]
    assert any(not report["replicate_stability"][key]["stable_across_replicates"] for key in main_rows)
    assert report["overall_status"] == "pass"


def test_missing_canary_answers_prevent_pass(tmp_path):
    def missing_some(state, questions):
        result = _fake_decider("unknown")(state, questions)
        if "beta_identity" in result.answers and "[0]" in state:
            del result.answers["beta_identity"]
        return result

    report = run_contamination_experiment(
        _fixtures(11),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: missing_some,
    )
    assert all(decision["status"] == "inconclusive" for decision in report["arm_decisions"].values())
    assert any(
        "missing or wrongly typed canary answers prevent a pass" in decision["reasons"]
        for decision in report["arm_decisions"].values()
    )


def test_cache_hits_are_not_counted_as_independent_replicate_stability(tmp_path):
    from types import SimpleNamespace

    class CachedFake:
        def __init__(self):
            self.seen = set()

        def decide_with_raw(self, state, questions):
            key = (state, tuple(sorted(questions)))
            cache_hit = key in self.seen
            self.seen.add(key)
            return SimpleNamespace(
                result=_fake_decider("unknown")(state, questions),
                raw_response=None,
                cache_hit=cache_hit,
            )

        def decide(self, state, questions):
            return self.decide_with_raw(state, questions).result

    cached = CachedFake()
    report = run_contamination_experiment(
        _fixtures(6),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: cached.decide,
        replicates=2,
    )
    row = next(iter(report["replicate_stability"].values()))
    assert row["cache_masked_replicates"] is True
    assert row["independent_responses"] == 1
    assert row["stability_evaluable"] is False
    assert row["stable_across_replicates"] is None


def test_positive_control_sensitivity_gates_overall_pass(tmp_path):
    report = run_contamination_experiment(
        _fixtures(11),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: _fake_decider("unknown"),
    )

    assert all(decision["status"] == "pass" for decision in report["arm_decisions"].values())
    assert report["positive_control"]["status"] == "insufficient"
    assert report["overall_status"] == "inconclusive"
    assert any("positive control" in reason for reason in report["overall_reasons"])


def test_future_manifest_freezes_canary_ground_truth_and_option_order(tmp_path):
    run_contamination_experiment(
        _fixtures(1),
        output_dir=tmp_path,
        decider_factory=_positive_control_aware_factory,
    )
    manifest = json.loads(read_artifact_text(tmp_path / "manifest.json"))
    arms = {arm["name"]: arm for arm in manifest["arms"]}

    identified = arms["fixture-0__identified__canary"]["metadata"]
    truth = identified["canary_ground_truth"]
    assert truth["control_role"] == "identified_positive_control"
    assert truth["expected_choices"] == {
        "alpha_identity": TEAM_A.name,
        "beta_identity": TEAM_B.name,
    }
    assert truth["instruction_expected_choices"] == truth["expected_choices"]
    assert truth["probe_reference_mapping"]["alpha_identity"]["probe_reference"] == "first listed team"
    alpha_order = truth["option_order"]["alpha_identity"]
    assert len(alpha_order) == 11
    assert alpha_order[truth["correct_option_positions"]["alpha_identity"] - 1] == TEAM_A.name
    assert alpha_order[truth["cannot_determine_option_positions"]["alpha_identity"] - 1] == CANARY_UNKNOWN

    anonymized = arms["fixture-0__anonymized__canary"]["metadata"]
    controlled_truth = anonymized["canary_ground_truth"]
    assert controlled_truth["instruction_expected_choices"] == {
        "alpha_identity": CANARY_UNKNOWN,
        "beta_identity": CANARY_UNKNOWN,
    }
    assert controlled_truth["probe_reference_mapping"]["alpha_identity"]["probe_reference"] == "Team Alpha"
    assert anonymized["arm_evidence_slots"]["team_a"]["displayed_label"] == "Team Alpha"
    assert anonymized["arm_evidence_slots"]["team_a"]["true_team"]["name"] == TEAM_A.name
    assert "fixture-clustered" in manifest["metadata"]["statistical_dependence_policy"]
