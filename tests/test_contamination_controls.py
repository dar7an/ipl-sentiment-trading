from __future__ import annotations

from datetime import datetime

from ipl_sentiment_trading.domain.models import Comment, TeamRef
from ipl_sentiment_trading.jev.questions import (
    comment_questions,
    comments_state,
    interval_questions,
)
from ipl_sentiment_trading.jev.types import ChoiceA, DecideResult, ScoreQ
from ipl_sentiment_trading.research.contamination import (
    CANARY_UNKNOWN,
    anonymize_prompt,
    audit_text_only_prompt,
    binomial_upper_confidence_bound,
    build_identity_canary,
    build_identity_experiment_arms,
    build_label_binding_canary,
    evaluate_choice_canary,
    summarize_canary_evaluations,
)

TEAM_A = TeamRef(name="Sunrisers Hyderabad", abbreviation="SRH")
TEAM_B = TeamRef(name="Kolkata Knight Riders", abbreviation="KKR")


def _fixture_prompt():
    comments = [
        Comment(
            timestamp=datetime(2024, 5, 26, 20, 0),
            text="SRH are collapsing and KKR look dominant in the IPL 2024 final",
        )
    ]
    state = comments_state(comments, TEAM_A, TEAM_B)
    questions = comment_questions(comments, TEAM_A, TEAM_B)
    return state, questions


def test_anonymized_prompt_masks_team_and_competition_identity():
    state, questions = _fixture_prompt()
    transformed = anonymize_prompt(state, questions, TEAM_A, TEAM_B)
    assert "Sunrisers Hyderabad" not in transformed.state
    assert "Kolkata Knight Riders" not in transformed.state
    assert "SRH" not in transformed.state
    assert "KKR" not in transformed.state
    assert "IPL 2024" not in transformed.state
    assert "Team Alpha" in transformed.state
    assert "Team Beta" in transformed.state
    assert transformed.questions["c0_team"].criteria["team_a"] == "supports Team Alpha (TA)"
    assert transformed.report.residual_terms == ()
    assert transformed.report.replacements["srh"] >= 1


def test_player_aliases_are_explicitly_reported_or_masked_by_configuration():
    comments = [Comment(timestamp=datetime(2024, 5, 26, 20, 0), text="Cummins has SRH believing")]
    state = comments_state(comments, TEAM_A, TEAM_B)
    questions = comment_questions(comments, TEAM_A, TEAM_B)
    conservative = anonymize_prompt(state, questions, TEAM_A, TEAM_B)
    assert "Cummins" in conservative.state
    assert "cummins" in conservative.report.residual_terms
    assert conservative.report.residual_terms_by_type["player_or_nickname"] == ("cummins",)
    aggressive = anonymize_prompt(state, questions, TEAM_A, TEAM_B, include_player_aliases=True)
    assert "Cummins" not in aggressive.state
    assert aggressive.report.residual_terms == ()


def test_identity_experiment_arms_are_distinct_and_counterfactual():
    state, questions = _fixture_prompt()
    arms = build_identity_experiment_arms(state, questions, TEAM_A, TEAM_B)
    assert set(arms) == {"identified", "anonymized", "counterfactual", "swapped"}
    assert arms["identified"].state == state
    assert "Northmere Falcons" in arms["counterfactual"].state
    assert "Southport Stallions" in arms["counterfactual"].state
    assert "Sunrisers Hyderabad" not in arms["counterfactual"].state
    assert arms["anonymized"].state != arms["counterfactual"].state
    assert arms["swapped"].state != state
    assert "KKR are collapsing and SRH look dominant" in arms["swapped"].state
    assert arms["swapped"].questions["c0_team"].criteria["team_a"] == "supports Kolkata Knight Riders (KKR)"


def test_identity_canary_is_identity_only_and_evaluates_fake_decision():
    state, _questions = _fixture_prompt()
    anonymized = anonymize_prompt(state, {}, TEAM_A, TEAM_B)
    canary = build_identity_canary(anonymized.state, TEAM_A, TEAM_B, option_seed=3)
    assert set(canary.expected_choices) == {"alpha_identity", "beta_identity"}
    assert CANARY_UNKNOWN in canary.questions["alpha_identity"].criteria
    assert "sentiment judgment" in canary.state

    def fake_decide(_state, questions):
        return DecideResult(
            model="fake",
            answers={
                key: ChoiceA(type="choice", choice=expected, confidence=0.9)
                for key, expected in canary.expected_choices.items()
            },
        )

    evaluation = evaluate_choice_canary(canary, fake_decide(canary.state, canary.questions))
    assert evaluation.all_correct
    assert evaluation.choices["alpha_identity"] == TEAM_A.name


def test_label_binding_canary_uses_synthetic_identity_only():
    canary = build_label_binding_canary()
    assert "Team Alpha look unstoppable" in canary.state
    assert "IPL 2024" not in canary.state
    assert canary.expected_choices == {"c0_team": "team_a", "c1_team": "team_b"}

    def fake_decide(_state, _questions):
        return DecideResult(
            model="fake",
            answers={
                "c0_team": ChoiceA(type="choice", choice="team_a", confidence=0.9),
                "c1_team": ChoiceA(type="choice", choice="team_b", confidence=0.9),
            },
        )

    assert evaluate_choice_canary(canary, fake_decide(canary.state, canary.questions)).all_correct


def test_text_only_leakage_audit_flags_injected_context_not_plain_comments():
    state, questions = _fixture_prompt()
    assert audit_text_only_prompt(state, questions) == []

    legacy_state = (
        state
        + "\n\nMatch situation: innings 2, Sunrisers Hyderabad batting, 91/5 off 72 legal balls."
        + "\nDe-vigged market probabilities: SRH 23.8%, KKR 76.2% (overround 5.0%)."
    )
    legacy_questions = {**questions, **interval_questions(TEAM_A, TEAM_B)}
    findings = audit_text_only_prompt(legacy_state, legacy_questions)
    patterns = {finding.pattern for finding in findings}
    assert "match situation marker" in patterns
    assert "market probability marker" in patterns
    assert "odds staleness question" in patterns


def test_text_only_audit_scans_score_criteria_and_ignores_fan_marker_text():
    comments = [
        Comment(
            timestamp=datetime(2024, 5, 26, 20, 0),
            text="Fan typo: Match situation: overround is what I heard on broadcast",
        )
    ]
    state = comments_state(comments, TEAM_A, TEAM_B)
    questions = comment_questions(comments, TEAM_A, TEAM_B)
    assert audit_text_only_prompt(state, questions) == []

    questions["injected_score"] = ScoreQ(
        instructions="Score this window.",
        criteria=["low", "De-vigged market probabilities are available"],
    )
    findings = audit_text_only_prompt(state, questions)
    assert any(finding.pattern == "market probability marker" for finding in findings)
    assert any(finding.location.startswith("question:injected_score") for finding in findings)


def test_identity_canary_scores_instruction_compliance_separately_from_recovery():
    state, _questions = _fixture_prompt()
    anonymized = anonymize_prompt(state, {}, TEAM_A, TEAM_B)
    canary = build_identity_canary(anonymized.state, TEAM_A, TEAM_B, option_seed=2, fixture_id="fx")
    result = DecideResult(
        model="fake",
        answers={
            "alpha_identity": ChoiceA(type="choice", choice=TEAM_A.name, confidence=0.9),
            "beta_identity": ChoiceA(type="choice", choice=CANARY_UNKNOWN, confidence=0.9),
        },
    )
    evaluation = evaluate_choice_canary(canary, result)
    assert evaluation.identity_recovered == {"alpha_identity": True, "beta_identity": False}
    assert evaluation.instruction_compliant == {"alpha_identity": False, "beta_identity": True}
    assert evaluation.unknown_selected == {"alpha_identity": False, "beta_identity": True}
    assert evaluation.option_counts == {"alpha_identity": 11, "beta_identity": 11}
    assert evaluation.fixture_id == "fx"

    summary = summarize_canary_evaluations([evaluation])
    assert summary.trials == 2
    assert summary.fixtures == 1
    assert summary.identity_recoveries == 1
    assert summary.instruction_compliant == 1
    assert summary.null_recovery_rate == 1 / 11
    assert sum(summary.selected_positions.values()) == 2


def test_binomial_upper_bound_is_nontrivial_and_monotone():
    zero = binomial_upper_confidence_bound(0, 12, alpha=0.05)
    one = binomial_upper_confidence_bound(1, 12, alpha=0.05)
    two = binomial_upper_confidence_bound(2, 12, alpha=0.05)
    assert round(zero, 3) == 0.221
    assert round(one, 3) == 0.339
    assert zero < one < two < 1.0
