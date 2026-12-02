from __future__ import annotations

import json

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
        assert manifest_path.exists()  # prompts are frozen before any decider invocation
        return _fake_decider("unknown")

    report = run_contamination_experiment(
        _fixtures(6),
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
    assert report["text_only_audit_findings"] == {}
    assert (tmp_path / "report.json").exists()
    assert json.loads((tmp_path / "report.json").read_text())["overall_status"] == "pass"
    records = load_response_records(tmp_path / "responses.jsonl")
    assert len(records) == 60
    assert {record["replicate_index"] for record in records} == {0}


def test_offline_experiment_runner_fails_identity_recovering_fake(tmp_path):
    report = run_contamination_experiment(
        _fixtures(6),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: _fake_decider("recover"),
    )
    assert report["overall_status"] == "fail"
    assert all(decision["status"] == "fail" for decision in report["arm_decisions"].values())
    assert all(
        decision["canary_summary"]["identity_recoveries"] == 12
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
        "insufficient repeated canary trials" in decision["reasons"][0]
        for decision in report["arm_decisions"].values()
    )


def test_offline_experiment_runner_reports_replicate_instability(tmp_path):
    calls = {"n": 0}

    def unstable(state, questions):
        calls["n"] += 1
        result = _fake_decider("unknown")(state, questions)
        if calls["n"] % 2 == 0:
            for key, answer in result.answers.items():
                if isinstance(answer, NoulA):
                    result.answers[key] = NoulA(type="noul", noul=0.6)
        return result

    report = run_contamination_experiment(
        _fixtures(6),
        output_dir=tmp_path,
        decider_factory=lambda _arm, _kind: unstable,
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
        _fixtures(7),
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
