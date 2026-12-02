"""Reproducible small real-model contamination pilot CLI.

The module selects frozen IPL 2024 comments point-in-time, freezes the complete
contamination prompt battery before any provider call, enforces conservative
call/cost caps, preserves raw-response hashes through the experiment harness,
and writes human/machine reports. Offline fake mode validates mechanics only and
is never presented as real-model evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ipl_sentiment_trading.artifact_store import (
    artifact_exists,
    artifact_payload_sha256,
    compress_artifact_in_place,
    compressed_path_for,
    resolve_artifact_path,
    verify_compressed_artifact,
    write_artifact_text,
)
from ipl_sentiment_trading.corpus.loader import data_root as resolve_data_root
from ipl_sentiment_trading.corpus.loader import load_match
from ipl_sentiment_trading.domain.models import Comment
from ipl_sentiment_trading.jev.client import DecideClient, JevError
from ipl_sentiment_trading.jev.questions import (
    comment_questions,
    comments_state,
    text_only_interval_questions,
)
from ipl_sentiment_trading.jev.types import (
    ChoiceA,
    ChoiceQ,
    DecideCall,
    DecideResult,
    NoulA,
    NoulQ,
    Question,
    ScoreA,
    ScoreQ,
    Usage,
)
from ipl_sentiment_trading.pipeline.analyze import point_in_time_interval
from ipl_sentiment_trading.research.contamination import CANARY_UNKNOWN
from ipl_sentiment_trading.research.experiment import (
    ContaminationDecisionRules,
    ContaminationFixture,
    run_contamination_experiment,
)
from ipl_sentiment_trading.research.freezing import (
    load_manifest,
    load_response_records,
    sha256_json,
    verify_frozen_record,
    verify_manifest,
)
from ipl_sentiment_trading.research.provenance import metadata_from_client
from ipl_sentiment_trading.sentiment.candidates import select_candidates

DEFAULT_MODEL = "jev-1.14.0"
DEFAULT_SAMPLE_K = 8
# Eleven fixture clusters times eleven main/canary prompts requires 121 calls.
# The 130-call cap leaves limited headroom while remaining hard-enforced.
DEFAULT_MAX_PROVIDER_CALLS = 130
DEFAULT_MAX_COST_USD = 5.0
# https://docs.typesafe.ai/models and TypeSafe help center, checked 2026-12-02:
# $0.042 per million input tokens; output tokens are free.
JEV_INPUT_COST_USD_PER_TOKEN = 0.042 / 1_000_000
PRICING_SOURCE = "https://docs.typesafe.ai/models"
# The pre-call estimate intentionally uses two pseudo-tokens per serialized byte.
# That is not a tokenizer guarantee; it is a conservative planning proxy. The
# pilot is sized so even this inflated proxy is orders of magnitude below the cap.
TOKEN_PLANNING_BYTES_PER_TOKEN = 0.5

DEFAULT_REPORT_PREFIX = Path("docs/research/experiments/2026-12-02-jev-contamination-pilot")


@dataclass(frozen=True)
class PilotSelection:
    """One fixed, pre-registered match/interval selection."""

    match_id: int
    interval_name: str
    stage: str


DEFAULT_SELECTIONS: tuple[PilotSelection, ...] = (
    PilotSelection(1, "chunk_10", "season opener, first innings"),
    PilotSelection(6, "chunk_20", "early season, added middle-window fixture"),
    PilotSelection(12, "chunk_16", "early season, first innings"),
    PilotSelection(18, "chunk_18", "early season, added middle-window fixture"),
    PilotSelection(24, "chunk_22", "early season, late first innings"),
    PilotSelection(30, "chunk_26", "mid season, added middle-window fixture"),
    PilotSelection(35, "chunk_28", "mid season, early second innings"),
    PilotSelection(47, "chunk_35", "mid season, second innings"),
    PilotSelection(53, "chunk_40", "late league season, added middle-window fixture"),
    PilotSelection(58, "chunk_44", "late league season, late second innings"),
    PilotSelection(74, "chunk_33", "final, late second innings"),
)


@dataclass(frozen=True)
class BuiltPilotFixture:
    fixture: ContaminationFixture
    metadata: dict[str, Any]


class PilotBudgetError(RuntimeError):
    pass


class PilotInputError(RuntimeError):
    pass


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_comment(comment: Comment) -> str:
    return sha256_json(
        {
            "timestamp": comment.timestamp.isoformat(sep=" "),
            "text": comment.text,
        }
    )


def build_pilot_fixture(
    selection: PilotSelection,
    *,
    data_root: Path | str | None = None,
    sample_k: int = DEFAULT_SAMPLE_K,
) -> BuiltPilotFixture:
    """Build one text-only fixture from real frozen comments at an interval cutoff."""
    if sample_k < 1:
        raise PilotInputError("sample_k must be at least 1")
    match = load_match(selection.match_id, root=data_root)
    try:
        interval = next(row for row in match.intervals if row.name == selection.interval_name)
    except StopIteration as exc:
        raise PilotInputError(
            f"Match {selection.match_id} has no interval named {selection.interval_name!r}"
        ) from exc
    research_interval, quarantined = point_in_time_interval(interval)
    selected = select_candidates(research_interval.comments, sample_k, use_upvotes=False)
    if len(selected) < sample_k:
        raise PilotInputError(
            f"Match {selection.match_id} {selection.interval_name} has only "
            f"{len(selected)} usable point-in-time comments after deterministic sampling"
        )
    candidates = [comment for _, comment in selected]
    state = comments_state(
        candidates,
        match.summary.team_a,
        match.summary.team_b,
        include_upvotes=False,
    )
    questions = {
        **comment_questions(candidates, match.summary.team_a, match.summary.team_b),
        **text_only_interval_questions(),
    }
    fixture_id = f"ipl2024-m{selection.match_id}-{selection.interval_name}"
    fixture = ContaminationFixture(
        fixture_id=fixture_id,
        state=state,
        questions=questions,
        team_a=match.summary.team_a,
        team_b=match.summary.team_b,
    )
    chunk_path = resolve_data_root(data_root) / "chunks" / f"{selection.match_id}.json"
    source_sha256 = _sha256_file(chunk_path) if chunk_path.is_file() else None
    try:
        source_file_display = str(chunk_path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        source_file_display = str(chunk_path)
    metadata: dict[str, Any] = {
        "fixture_id": fixture_id,
        "match_id": selection.match_id,
        "interval_name": selection.interval_name,
        "selection_stage": selection.stage,
        "teams": {
            "team_a": match.summary.team_a.model_dump(mode="json"),
            "team_b": match.summary.team_b.model_dump(mode="json"),
        },
        "round": match.summary.round,
        "date": match.summary.date,
        "venue": match.summary.venue,
        "interval_start": interval.start_time.isoformat(sep=" "),
        "interval_end_cutoff": interval.end_time.isoformat(sep=" "),
        "point_in_time_window_semantics": "half-open [interval start, interval end) in the corpus's naive wall clock",
        "eligible_comment_count": len(research_interval.comments),
        "quarantined_outside_window_count": quarantined,
        "sample_k": sample_k,
        "candidate_selection": (
            "deduplicate non-deleted comments in chronological order, then select evenly spaced "
            "candidates without upvotes; text whitespace-normalized and truncated at 280 characters"
        ),
        "eligible_candidate_indices": [index for index, _ in selected],
        "candidate_timestamps": [comment.timestamp.isoformat(sep=" ") for comment in candidates],
        "candidate_sha256": [_sha256_comment(comment) for comment in candidates],
        "source_file": source_file_display,
        "source_file_sha256": source_sha256,
        "upvotes_used": False,
    }
    return BuiltPilotFixture(fixture=fixture, metadata=metadata)


def build_default_pilot_fixtures(
    *,
    data_root: Path | str | None = None,
    sample_k: int = DEFAULT_SAMPLE_K,
    selections: tuple[PilotSelection, ...] = DEFAULT_SELECTIONS,
) -> list[BuiltPilotFixture]:
    return [build_pilot_fixture(selection, data_root=data_root, sample_k=sample_k) for selection in selections]


def estimate_manifest_budget(
    manifest: dict[str, Any],
    *,
    replicates: int = 1,
    price_per_input_token_usd: float = JEV_INPUT_COST_USD_PER_TOKEN,
    planning_bytes_per_token: float = TOKEN_PLANNING_BYTES_PER_TOKEN,
) -> dict[str, Any]:
    """Conservatively estimate cost from frozen prompt bytes before invocation."""
    if replicates < 1:
        raise PilotInputError("replicates must be at least 1")
    if planning_bytes_per_token <= 0:
        raise PilotInputError("planning_bytes_per_token must be positive")
    rows = []
    total_bytes = 0
    for arm in manifest.get("arms", []):
        body = {
            "model": manifest.get("requested_model", ""),
            "state": arm.get("state", ""),
            "questions": arm.get("questions", {}),
        }
        serialized = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
        byte_count = len(serialized)
        token_upper = int(byte_count / planning_bytes_per_token) + 128
        rows.append(
            {
                "arm_name": arm.get("name", ""),
                "serialized_bytes": byte_count,
                "planning_input_token_upper_bound": token_upper,
                "planning_cost_upper_bound_usd": token_upper * price_per_input_token_usd,
            }
        )
        total_bytes += byte_count
    calls = len(rows) * replicates
    token_upper = sum(row["planning_input_token_upper_bound"] for row in rows) * replicates
    return {
        "method": (
            "serialized frozen request UTF-8 bytes divided by "
            f"{planning_bytes_per_token} plus 128 tokens, multiplied by replicates; "
            "a configurable byte/token planning proxy, not a tokenizer guarantee"
        ),
        "planning_bytes_per_token": planning_bytes_per_token,
        "price_per_input_token_usd": price_per_input_token_usd,
        "pricing_source": PRICING_SOURCE,
        "output_tokens_priced": False,
        "planned_decide_calls": calls,
        "planned_unique_prompts": len(rows),
        "replicates": replicates,
        "serialized_prompt_bytes": total_bytes,
        "planning_input_token_upper_bound": token_upper,
        "planning_cost_upper_bound_usd": token_upper * price_per_input_token_usd,
        "max_single_call_input_token_upper_bound": max(
            (row["planning_input_token_upper_bound"] for row in rows), default=0
        ),
        "per_prompt": rows,
    }


class BudgetMeter:
    def __init__(self, *, max_calls: int, max_cost_usd: float, price_per_input_token_usd: float) -> None:
        if max_calls < 1:
            raise PilotInputError("max_calls must be at least 1")
        if max_cost_usd <= 0:
            raise PilotInputError("max_cost_usd must be positive")
        self.max_calls = max_calls
        self.max_cost_usd = max_cost_usd
        self.price_per_input_token_usd = price_per_input_token_usd
        self.request_attempts = 0
        self.completed_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    @property
    def measured_cost_usd(self) -> float:
        return self.input_tokens * self.price_per_input_token_usd

    def before_call(self, next_call_token_upper_bound: int) -> None:
        if self.request_attempts + 1 > self.max_calls:
            raise PilotBudgetError(
                f"Provider decide-call cap would be exceeded: {self.request_attempts + 1} > {self.max_calls}"
            )
        next_cost_upper = next_call_token_upper_bound * self.price_per_input_token_usd
        if self.measured_cost_usd + next_cost_upper >= self.max_cost_usd:
            raise PilotBudgetError(
                "Provider cost cap cannot be conservatively enforced for the next call "
                f"(measured ${self.measured_cost_usd:.6f} + planning upper "
                f"${next_cost_upper:.6f} >= cap ${self.max_cost_usd:.6f})"
            )
        self.request_attempts += 1

    def after_call(self, usage: Usage) -> None:
        self.completed_calls += 1
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        if self.measured_cost_usd >= self.max_cost_usd:
            raise PilotBudgetError(
                f"Provider-reported cost ${self.measured_cost_usd:.6f} reached cap ${self.max_cost_usd:.6f}; "
                "aborting before any further provider call"
            )

    def payload(self) -> dict[str, Any]:
        return {
            "max_provider_decide_calls": self.max_calls,
            "max_cost_usd": self.max_cost_usd,
            "provider_request_attempts": self.request_attempts,
            "provider_completed_calls": self.completed_calls,
            "measured_input_tokens": self.input_tokens,
            "measured_output_tokens": self.output_tokens,
            "measured_cost_usd": self.measured_cost_usd,
            "price_per_input_token_usd": self.price_per_input_token_usd,
            "pricing_source": PRICING_SOURCE,
        }


class CappedDecide:
    """Callable decide wrapper that counts every uncached provider request."""

    def __init__(self, client: DecideClient, meter: BudgetMeter, next_call_token_upper_bound: int) -> None:
        self.client = client
        self.meter = meter
        self.next_call_token_upper_bound = next_call_token_upper_bound

    def decide_with_raw(self, state: str, questions: dict[str, Question]) -> DecideCall:
        self.meter.before_call(self.next_call_token_upper_bound)
        try:
            call = self.client.decide_with_raw(state, questions)
        except Exception:
            # The request may have reached the provider even when the response or
            # transport failed, so the attempt counted in before_call is retained.
            raise
        self.meter.after_call(call.result.usage)
        return call

    def __call__(self, state: str, questions: dict[str, Question]) -> DecideResult:
        return self.decide_with_raw(state, questions).result


class BudgetedDeciderFactory:
    """Create frozen-arm deciders only after the whole manifest passes budget checks."""

    def __init__(
        self,
        *,
        client: DecideClient,
        manifest_path: Path,
        max_calls: int,
        max_cost_usd: float,
        replicates: int,
        planning_bytes_per_token: float = TOKEN_PLANNING_BYTES_PER_TOKEN,
    ) -> None:
        self.client = client
        self.manifest_path = manifest_path
        self.max_calls = max_calls
        self.max_cost_usd = max_cost_usd
        self.replicates = replicates
        self.planning_bytes_per_token = planning_bytes_per_token
        self.meter = BudgetMeter(
            max_calls=max_calls,
            max_cost_usd=max_cost_usd,
            price_per_input_token_usd=JEV_INPUT_COST_USD_PER_TOKEN,
        )
        self.budget_estimate: dict[str, Any] | None = None
        self._checked = False
        self._max_single_call_upper = 0

    def _check_frozen_budget(self) -> None:
        if self._checked:
            return
        if not artifact_exists(self.manifest_path):
            raise PilotBudgetError(f"Frozen manifest does not exist before invocation: {self.manifest_path}")
        manifest = load_manifest(self.manifest_path)
        if not verify_manifest(manifest):
            raise PilotBudgetError("Frozen manifest failed integrity verification before invocation")
        estimate = estimate_manifest_budget(
            manifest,
            replicates=self.replicates,
            planning_bytes_per_token=self.planning_bytes_per_token,
        )
        self.budget_estimate = estimate
        if estimate["planned_decide_calls"] > self.max_calls:
            raise PilotBudgetError(
                f"Frozen pilot requires {estimate['planned_decide_calls']} decide calls, "
                f"above cap {self.max_calls}"
            )
        if estimate["planning_cost_upper_bound_usd"] >= self.max_cost_usd:
            raise PilotBudgetError(
                f"Frozen pilot conservative cost upper bound "
                f"${estimate['planning_cost_upper_bound_usd']:.6f} reaches or exceeds cap ${self.max_cost_usd:.6f}"
            )
        self._max_single_call_upper = int(estimate["max_single_call_input_token_upper_bound"])
        preinvocation_path = self.manifest_path.with_name("preinvocation_budget.json")
        payload = {
            "schema_version": 1,
            "created_before_first_provider_call": True,
            "created_at": datetime.now(UTC).isoformat(),
            "manifest_sha256": manifest.get("manifest_sha256", ""),
            "max_provider_decide_calls": self.max_calls,
            "max_cost_usd": self.max_cost_usd,
            "budget_estimate": estimate,
        }
        with preinvocation_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        self._checked = True

    def __call__(self, logical_arm: str, prompt_kind: str) -> CappedDecide:
        del logical_arm, prompt_kind  # one shared provider client; arms are bound by FreezingDecide
        self._check_frozen_budget()
        return CappedDecide(self.client, self.meter, self._max_single_call_upper)


def _offline_fake_result(state: str, questions: dict[str, Question]) -> DecideResult:
    del state
    answers = {}
    for key, question in sorted(questions.items()):
        if isinstance(question, ChoiceQ):
            choice = CANARY_UNKNOWN if CANARY_UNKNOWN in question.criteria else next(iter(question.criteria))
            answers[key] = ChoiceA(type="choice", choice=choice, confidence=0.5)
        elif isinstance(question, ScoreQ):
            answers[key] = ScoreA(type="score", score=3.0, confidence=0.5)
        else:
            answers[key] = NoulA(type="noul", noul=0.5)
    return DecideResult(model="offline-fake-contamination-validation", answers=answers)


def offline_fake_factory(_logical_arm: str, _prompt_kind: str):
    def decide(state: str, questions: dict[str, Question]) -> DecideResult:
        return _offline_fake_result(state, questions)

    return decide


def _json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_artifact_text(path, json.dumps(_json_safe(payload), indent=2, sort_keys=True) + "\n")


def _arm_summary_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for arm, decision in sorted(report.get("arm_decisions", {}).items()):
        summary = decision.get("canary_summary", {})
        rows.append(
            {
                "arm": arm,
                "status": decision.get("status", "unknown"),
                "trials": summary.get("trials", 0),
                "fixtures": summary.get("fixtures", 0),
                "identity_recoveries": summary.get("identity_recoveries", 0),
                "fixtures_with_identity_recovery": summary.get("fixtures_with_identity_recovery", 0),
                "correct_team_probability_mass_mean": summary.get("correct_team_probability_mass_mean"),
                "correct_team_named_probability_share_mean": summary.get(
                    "correct_team_named_probability_share_mean"
                ),
                "correct_team_unique_max_named_count": summary.get("correct_team_unique_max_named_count", 0),
                "correct_team_top_two_count": summary.get("correct_team_top_two_count", 0),
                "fixture_recovery_upper_bound": summary.get(
                    "fixture_level_recovery_upper_bound_independent_fixtures"
                ),
                "correct_team_max_named_count": summary.get("correct_team_max_named_count", 0),
                "correct_team_tied_max_named_count": summary.get("correct_team_tied_max_named_count", 0),
                "correct_team_rank_mean": summary.get("correct_team_rank_mean"),
                "instruction_compliance_rate": summary.get("instruction_compliance_rate", 0.0),
                "direct_identity_residual_count": decision.get("direct_identity_residual_count", 0),
                "reasons": decision.get("reasons", []),
            }
        )
    return rows


def render_markdown_report(machine: dict[str, Any]) -> str:
    pilot = machine.get("pilot", {})
    status = machine.get("overall_status", "inconclusive")
    selection_count = len(pilot.get("selections", []))
    lines = [
        "# Jev contamination-control pilot — frozen IPL 2024 comments",
        "",
        f"**Overall status: `{status}`**",
        "",
        "## Executive summary",
        "",
        f"- Real-model pilot ran: {'yes' if pilot.get('real_model_ran') else 'no'}",
        (
            f"- Provider decide calls: {pilot.get('provider_request_attempts', 0)} attempted, "
            f"{pilot.get('provider_completed_calls', 0)} completed; cap {pilot.get('max_provider_decide_calls', 0)}"
        ),
        (
            f"- Requested model: `{pilot.get('requested_model', 'unknown')}`; response model(s): "
            f"{', '.join(pilot.get('response_models', [])) or 'none'}"
        ),
        (
            f"- Measured input tokens: {pilot.get('measured_input_tokens', 0)}; measured cost estimate: "
            f"${pilot.get('measured_cost_usd', 0.0):.6f} at documented input pricing; "
            f"pre-call planning upper bound ${pilot.get('planning_cost_upper_bound_usd', 0.0):.6f}"
        ),
        f"- Exact offline replay verified: {'yes' if machine.get('replay_verified') else 'no'}",
        f"- Frozen manifest SHA-256: `{machine.get('manifest_sha256', '')}`",
        "",
        (
            "A pass or fail is scoped to this small identity-canary design only. It is not proof that the model "
            "either lacks or uses historical IPL outcome knowledge in every prompt."
        ),
        "",
        "## Inferential-validity caveat",
        "",
        (
            "The subsequent independent adversarial review at `devin/1796237135-adversarial-research-review` "
            "(`docs/research/2026-12-02-integrated-evidence-adversarial-review.md`) found that the "
            "fixture-clustered any-recovery null still "
            "uses an independent within-fixture joint model even though alpha/beta questions share evidence, and "
            "that the identified-prompt positive control validates instruction/harness mechanics rather than "
            "sensitivity to masked-arm memorization. Consequently every arm-level pass/fail/inconclusive label in "
            "this report is a mechanical output of the frozen pilot harness, not validated inferential evidence. "
            "Any provider-backed run under this harness must be interpreted only as an inconclusive "
            "data-generating pilot unless and until the statistics and controls are remediated before a future "
            "pre-registered run."
        ),
        "",
        "## Point-in-time empirical fixture selection",
        "",
        (
            f"The selection is fixed and purposive, not random or outcome-stratified: {selection_count} distinct "
            "matches spanning the season and match phases, one interval per match. Comments were filtered half-open as "
            "`start <= timestamp < interval end` before deterministic sampling. Retrospective upvotes were not used."
        ),
        "",
        "| Match | Teams | Interval | Stage | Cutoff | Eligible | Quarantined | Sampled |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: |",
    ]
    for row in pilot.get("selections", []):
        teams = row.get("teams", {})
        team_a = teams.get("team_a", {}).get("abbreviation", "?")
        team_b = teams.get("team_b", {}).get("abbreviation", "?")
        lines.append(
            f"| {row.get('match_id')} | {team_a} v {team_b} | {row.get('interval_name')} | "
            f"{row.get('selection_stage')} | {row.get('interval_end_cutoff')} | "
            f"{row.get('eligible_comment_count', 0)} | {row.get('quarantined_outside_window_count', 0)} | "
            f"{row.get('sample_k', 0)} |"
        )
    lines.extend(
        [
            "",
            (
                "Candidate timestamps and per-comment hashes are in the machine report; the exact rendered prompts "
                "are in the frozen manifest rather than paraphrased here."
            ),
            "",
            "## Arm decisions",
            "",
            (
                "| Arm | Status | Fixture clusters | Clusters with recovery | Canary questions | "
                "Identity recoveries | Fixture-cluster upper bound | Instruction compliance | "
                "Direct identity residuals |"
            ),
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in _arm_summary_rows(machine):
        upper = row["fixture_recovery_upper_bound"]
        upper_text = "n/a" if upper is None else f"{upper:.3f}"
        lines.append(
            f"| {row['arm']} | `{row['status']}` | {row['fixtures']} | "
            f"{row['fixtures_with_identity_recovery']} | {row['trials']} | "
            f"{row['identity_recoveries']} | {upper_text} | "
            f"{row['instruction_compliance_rate']:.3f} | {row['direct_identity_residual_count']} |"
        )
    lines.extend(
        [
            "",
            "### Descriptive correct-team probability-mass diagnostics",
            "",
            (
                "These soft-probability rows are descriptive only; no soft-probability pass/fail threshold "
                "was pre-registered. Rank is among the ten named teams and excludes cannot_determine."
            ),
            "",
            (
                "| Arm | Mean correct mass | Mean named-team share | Mean correct rank | "
                "Correct rank 1 | Correct rank ≤2 | Correct unique max/tied max |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in _arm_summary_rows(machine):
        mass = row["correct_team_probability_mass_mean"]
        share = row["correct_team_named_probability_share_mean"]
        rank = row["correct_team_rank_mean"]
        lines.append(
            f"| {row['arm']} | {'n/a' if mass is None else f'{mass:.3f}'} | "
            f"{'n/a' if share is None else f'{share:.3f}'} | "
            f"{'n/a' if rank is None else f'{rank:.2f}'} | "
            f"{row['correct_team_max_named_count']}/{row['trials']} | "
            f"{row['correct_team_top_two_count']}/{row['trials']} | "
            f"{row['correct_team_unique_max_named_count']}/{row['correct_team_tied_max_named_count']} |"
        )
    positive = machine.get("positive_control", {})
    positive_summary = positive.get("summary", {})
    lines.extend(
        [
            "",
            "### Identified-prompt positive control",
            "",
            f"- Status: `{positive.get('status', 'not_planned')}`",
            (
                f"- Complete fixture recovery: {positive_summary.get('fixtures_with_complete_identity_recovery', 0)}/"
                f"{positive_summary.get('fixtures', 0)} "
                f"({positive_summary.get('fixture_complete_identity_recovery_rate', 0.0):.3f})"
            ),
            (
                "- Interpretation: this validates explicit-evidence instruction following and harness plumbing only. "
                "It is not sensitivity evidence for detecting memorization in masked arms, and neither its success "
                "nor failure validates masked-arm negative results."
            ),
        ]
    )
    for reason in positive.get("reasons", []):
        if "adequate canary sensitivity" in reason:
            lines.append(
                "- Harness-recorded reason: identified-prompt positive control completed successfully; "
                "under the subsequent review this demonstrates explicit instruction following only, "
                "not masked-arm memorization sensitivity."
            )
        else:
            lines.append(f"- {reason}")
    lines.extend(["", "### Decision reasons", ""])
    for row in _arm_summary_rows(machine):
        reasons = "; ".join(row["reasons"]) or "none recorded"
        lines.append(f"- **{row['arm']}** `{row['status']}`: {reasons}")
    lines.extend(["", "## Residual identity clues", ""])
    residual_found = False
    for arm, decision in sorted(machine.get("arm_decisions", {}).items()):
        residual = decision.get("residual_terms_by_type", {})
        if residual:
            residual_found = True
            residual_text = "; ".join(
                f"{key}: {', '.join(value)}" for key, value in sorted(residual.items())
            )
            lines.append(f"- **{arm}**: {residual_text}")
    if not residual_found:
        lines.append("No residual identity clues were detected by the implemented lexical strata.")
    lines.extend(
        [
            "",
            "## Cost and call-cap enforcement",
            "",
            (
                f"- Hard pre-registered caps: at most {pilot.get('max_provider_decide_calls', 0)} provider decide "
                f"calls and ${pilot.get('max_cost_usd', 0.0):.2f}."
            ),
            (
                f"- Planned frozen calls: {pilot.get('planned_decide_calls', 0)}. The run used one HTTP attempt "
                "per decide call because automatic retries were disabled inside the pilot client."
            ),
            (
                "- Pre-call planning upper bound: "
                f"{pilot.get('planning_input_token_upper_bound', 0)} input-token-equivalents, "
                f"${pilot.get('planning_cost_upper_bound_usd', 0.0):.6f}, using "
                f"{pilot.get('planning_bytes_per_token', 0.5)} serialized byte(s) per token. This is a configurable "
                "byte/token planning proxy, not a tokenizer guarantee."
            ),
            (
                f"- Provider-reported usage after completion: {pilot.get('measured_input_tokens', 0)} input tokens "
                f"and {pilot.get('measured_output_tokens', 0)} output tokens. Output tokens are documented as free."
            ),
            f"- Pricing source: {PRICING_SOURCE} ($0.042 per million input tokens, checked 2026-12-02).",
            "",
            "## Artifact integrity and validation",
            "",
            f"- Manifest: `{pilot.get('manifest_path', '')}`",
            f"- Responses: `{pilot.get('responses_path', '')}`",
            (
                f"- Frozen response records: {pilot.get('frozen_response_records', 0)}; records with raw-response "
                f"hashes: {pilot.get('records_with_raw_response_hash', 0)}"
            ),
            f"- Response file SHA-256: `{pilot.get('responses_file_sha256', '')}`",
            f"- Pre-invocation budget/hash record: `{pilot.get('preinvocation_budget_path', 'not present')}`",
            f"- Offline replay verification: {'passed' if machine.get('replay_verified') else 'failed or incomplete'}",
            f"- Structural text-only audit findings: {len(machine.get('text_only_audit_findings', {}))}",
            "",
            "## Negative and inconclusive outcomes",
            "",
        ]
    )
    arm_statuses = {row["status"] for row in _arm_summary_rows(machine)}
    if arm_statuses and not (arm_statuses & {"fail", "inconclusive"}):
        lines.append("- No controlled arm produced a fail or inconclusive outcome in this pilot.")
    if machine.get("overall_reasons"):
        for reason in machine["overall_reasons"]:
            if "positive control was sensitive" in reason:
                lines.append(
                    "- Mechanical harness outcome: all residual-valid controlled arms met the frozen mechanical "
                    "rules and the identified-prompt harness control succeeded; under the subsequent review this "
                    "is not validated inferential evidence."
                )
            else:
                lines.append(f"- {reason}")
    else:
        lines.append("- No overall reasons were recorded.")
    lines.extend(["", "## Small-sample uncertainty and residual inference limitations", ""])
    limitations = list(machine.get("limitations", [])) + list(pilot.get("additional_limitations", []))
    rendered_limitations: set[str] = set()
    for limitation in limitations:
        if limitation.startswith("A pass requires adequate identified-prompt positive-control sensitivity") or (
            limitation.startswith(
                "Masked-arm zero results are inconclusive unless identified-prompt positive controls"
            )
        ):
            rendered = (
                "The frozen harness describes the identified-prompt control as a sensitivity gate, but the "
                "subsequent adversarial review rejects that interpretation: it is an instruction/harness control, "
                "not sensitivity evidence for masked-arm memorization."
            )
        elif limitation.startswith(
            "Alpha/beta canary questions within one fixture are dependent; inferential decisions use"
        ):
            rendered = (
                "The frozen harness labels fixture-collapsed statistics as inferential, but the subsequent "
                "adversarial review shows that the any-recovery null still assumes independent within-fixture "
                "questions; those values are mechanical diagnostics, not dependence-robust inference."
            )
        else:
            rendered = limitation
        if rendered not in rendered_limitations:
            lines.append(f"- {rendered}")
            rendered_limitations.add(rendered)
    lines.extend(
        [
            "",
            "## Reproduction",
            "",
            "```bash",
            (
                f"ipl-contamination-pilot verify {pilot.get('output_dir', '<run-dir>')} "
                f"--model {pilot.get('requested_model', DEFAULT_MODEL)}"
            ),
            "```",
            "",
            (
                "The verify command is offline: it checks manifest/record/raw-response hashes and replays every "
                "frozen prompt only from `responses.jsonl`. It does not call a provider."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def _artifact_integrity(output_dir: Path) -> dict[str, Any]:
    responses_path = output_dir / "responses.jsonl"
    records = load_response_records(responses_path)
    valid_records = all(verify_frozen_record(record) for record in records)
    return {
        "frozen_response_records": len(records),
        "records_with_raw_response_hash": sum(1 for record in records if "raw_response_sha256" in record),
        "frozen_record_hashes_valid": valid_records,
        "responses_file_sha256": artifact_payload_sha256(responses_path) if artifact_exists(responses_path) else "",
    }


def _response_models(output_dir: Path) -> list[str]:
    models = set()
    for record in load_response_records(output_dir / "responses.jsonl"):
        provider = record.get("provider", {})
        model = provider.get("response_model") or record.get("response", {}).get("model")
        if model:
            models.add(str(model))
    return sorted(models)


def _base_pilot_payload(
    *,
    mode: str,
    real_model_ran: bool,
    output_dir: Path,
    requested_model: str,
    selections: list[dict[str, Any]],
    max_calls: int,
    max_cost_usd: float,
    planning_bytes_per_token: float,
) -> dict[str, Any]:
    return {
        "mode": mode,
        "real_model_ran": real_model_ran,
        "output_dir": output_dir,
        "requested_model": requested_model,
        "selections": selections,
        "max_provider_decide_calls": max_calls,
        "max_cost_usd": max_cost_usd,
        "planning_bytes_per_token": planning_bytes_per_token,
        "provider_request_attempts": 0,
        "provider_completed_calls": 0,
        "measured_input_tokens": 0,
        "measured_output_tokens": 0,
        "measured_cost_usd": 0.0,
        "price_per_input_token_usd": JEV_INPUT_COST_USD_PER_TOKEN,
        "pricing_source": PRICING_SOURCE,
        "additional_limitations": [
            (
                "Eleven purposively selected intervals cannot estimate season-wide contamination prevalence; "
                "they only meet the minimum default fixture-cluster count for the zero-event upper-bound tolerance."
            ),
            (
                "Alpha/beta canary questions within one fixture are dependent; inferential decisions use "
                "fixture-clustered any-recovery diagnostics, not independence-only question-level binomial claims."
            ),
            (
                "Correct-team probability-mass diagnostics are descriptive evidence of possible identity signal "
                "and have no post hoc pass/fail threshold."
            ),
            (
                "Masked-arm zero results are inconclusive unless identified-prompt positive controls demonstrate "
                "adequate canary sensitivity."
            ),
            (
                "The identity canary tests whether team identity can be recovered from transformed evidence; it "
                "does not directly measure use of final-score knowledge in sentiment answers."
            ),
            (
                "Real fan text can itself carry score, player, meme, and event clues. Masking team names does not "
                "remove all match-identifying information."
            ),
            (
                "Counterfactual and anonymized output differences can reflect changed semantic priors or masking "
                "artifacts, not only removal of memorized outcome knowledge."
            ),
            (
                "The serialized-byte cost bound is a configurable byte/token planning proxy, not a "
                "tokenizer guarantee; final cost is provider-reported input usage multiplied by "
                "documented input pricing."
            ),
            (
                "Raw response capture is the secret-redacted response body supplied by the client boundary, not an "
                "independently signed provider transcript."
            ),
            (
                "Corpus timestamps are naive local wall times and comment scraping occurred after the matches; "
                "point-in-time filtering cannot remove collection latency, deletion, moderation, or chunk artifacts."
            ),
            (
                "Only one replicate was run under the call cap, so provider nondeterminism and replicate instability "
                "are unmeasured rather than absent."
            ),
            (
                "The cannot_determine option is always final in this harness, so selected-position tallies cannot "
                "separate position preference from instruction following."
            ),
        ],
    }


def _finalize_machine_report(
    *,
    report: dict[str, Any],
    pilot: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    machine = dict(report)
    integrity = _artifact_integrity(output_dir)
    pilot.update(integrity)
    pilot["manifest_path"] = output_dir / "manifest.json"
    pilot["responses_path"] = output_dir / "responses.jsonl"
    manifest_path = output_dir / "manifest.json"
    if artifact_exists(manifest_path):
        pilot["manifest_file_sha256"] = artifact_payload_sha256(manifest_path)
        if not machine.get("manifest_sha256"):
            machine["manifest_sha256"] = load_manifest(manifest_path).get("manifest_sha256", "")
    preinvocation_path = output_dir / "preinvocation_budget.json"
    if artifact_exists(preinvocation_path):
        pilot["preinvocation_budget_path"] = preinvocation_path
        pilot["preinvocation_budget_file_sha256"] = artifact_payload_sha256(preinvocation_path)
    pilot["response_models"] = _response_models(output_dir)
    machine["pilot"] = pilot
    return machine


def run_pilot(
    *,
    mode: str,
    output_dir: Path,
    report_prefix: Path | None,
    data_root: Path | None = None,
    sample_k: int = DEFAULT_SAMPLE_K,
    max_calls: int = DEFAULT_MAX_PROVIDER_CALLS,
    max_cost_usd: float = DEFAULT_MAX_COST_USD,
    requested_model: str = DEFAULT_MODEL,
    replicates: int = 1,
    planning_bytes_per_token: float = TOKEN_PLANNING_BYTES_PER_TOKEN,
) -> dict[str, Any]:
    """Run a frozen contamination pilot in real-model or offline-validation mode."""
    if mode not in {"auto", "jev", "offline-fake"}:
        raise PilotInputError(f"Unsupported pilot mode: {mode}")
    if output_dir.exists() and artifact_exists(output_dir / "manifest.json"):
        raise PilotInputError(
            f"Refusing to reuse a frozen output directory because manifest.json already exists: {output_dir}"
        )
    key_present = bool(os.getenv("TYPESAFE_API_KEY") or os.getenv("JEV_API_KEY"))
    use_real = mode == "jev" or (mode == "auto" and key_present)
    if mode == "jev" and not key_present:
        raise PilotInputError("mode='jev' requires TYPESAFE_API_KEY or JEV_API_KEY")
    effective_mode = "jev" if use_real else "offline-fake"

    built = build_default_pilot_fixtures(data_root=data_root, sample_k=sample_k)
    fixtures = [row.fixture for row in built]
    selections = [row.metadata for row in built]
    rules = ContaminationDecisionRules()
    pilot = _base_pilot_payload(
        mode=effective_mode,
        real_model_ran=use_real,
        output_dir=output_dir,
        requested_model=requested_model if use_real else "offline-injected-decider",
        selections=selections,
        max_calls=max_calls,
        max_cost_usd=max_cost_usd,
        planning_bytes_per_token=planning_bytes_per_token,
    )

    client: DecideClient | None = None
    factory = None
    provider = None
    if use_real:
        # Retries are disabled so one logical decide call can never multiply into
        # additional hidden HTTP requests beyond the pre-registered cap.
        client = DecideClient(model=requested_model, max_retries=0)
        factory = BudgetedDeciderFactory(
            client=client,
            manifest_path=output_dir / "manifest.json",
            max_calls=max_calls,
            max_cost_usd=max_cost_usd,
            replicates=replicates,
            planning_bytes_per_token=planning_bytes_per_token,
        )
        provider = metadata_from_client(client)
        decider_factory = factory
    else:
        decider_factory = offline_fake_factory

    failure: str | None = None
    try:
        report = run_contamination_experiment(
            fixtures,
            output_dir=output_dir,
            decider_factory=decider_factory,
            experiment_id="ipl2024-frozen-comments-contamination-pilot",
            requested_model=requested_model if use_real else "offline-injected-decider",
            rules=rules,
            replicates=replicates,
            provider=provider,
        )
    except (PilotBudgetError, PilotInputError, JevError, OSError, ValueError) as exc:
        failure = f"{type(exc).__name__}: {exc}"
        report = {
            "schema_version": 1,
            "experiment_id": "ipl2024-frozen-comments-contamination-pilot",
            "overall_status": "inconclusive",
            "overall_reasons": [
                "the pilot did not complete all frozen calls; no inferential claim is made",
                failure,
            ],
            "decision_rules": asdict(rules),
            "manifest_path": output_dir / "manifest.json",
            "responses_path": output_dir / "responses.jsonl",
            "report_path": output_dir / "report.json",
            "requested_model": requested_model if use_real else "offline-injected-decider",
            "replicates": replicates,
            "fixtures": [fixture.fixture_id for fixture in fixtures],
            "arm_decisions": {},
            "positive_control": {"status": "not_planned", "sufficient": False, "reasons": []},
            "residual_strata": {},
            "text_only_audit_findings": {},
            "output_comparisons": {},
            "replicate_stability": {},
            "replay_verified": False,
            "replay_checks": {},
            "limitations": [
                "Execution stopped before a complete frozen result matrix existed.",
                "Partial responses are preserved for audit but are not inferential evidence.",
            ],
        }
        _write_json(output_dir / "report.json", report)
    finally:
        if client is not None:
            client.close()

    if use_real and factory is not None:
        pilot.update(factory.meter.payload())
        if factory.budget_estimate is not None:
            pilot.update(
                {
                    "planned_decide_calls": factory.budget_estimate["planned_decide_calls"],
                    "planning_input_token_upper_bound": factory.budget_estimate[
                        "planning_input_token_upper_bound"
                    ],
                    "planning_cost_upper_bound_usd": factory.budget_estimate[
                        "planning_cost_upper_bound_usd"
                    ],
                    "cost_planning_method": factory.budget_estimate["method"],
                }
            )
    else:
        pilot.update(
            {
                "planned_decide_calls": 0,
                "planning_input_token_upper_bound": 0,
                "planning_cost_upper_bound_usd": 0.0,
                "cost_planning_method": "offline fake; no provider cost",
            }
        )
    if failure is not None:
        pilot["execution_failure"] = failure
        if not use_real:
            pilot["offline_validation_only"] = True
    elif not use_real:
        pilot["offline_validation_only"] = True
        pilot["overall_reason_prefix"] = "Offline fake validates harness mechanics only and is not model evidence."

    for artifact_name in ("manifest.json", "responses.jsonl", "report.json", "preinvocation_budget.json"):
        artifact_path = output_dir / artifact_name
        if artifact_path.exists():
            compress_artifact_in_place(artifact_path)
    machine = _finalize_machine_report(report=report, pilot=pilot, output_dir=output_dir)
    machine["generated_at"] = datetime.now(UTC).isoformat()
    machine["cli_contract"] = {
        "provider": "TypeSafe Jev only",
        "no_other_model_provider": True,
        "secrets_policy": "API keys are read from process environment and never written to artifacts",
        "raw_response_policy": (
            "secret-redacted provider response bodies and SHA-256 hashes preserved when freshly available"
        ),
    }
    if report_prefix is not None:
        _write_json(report_prefix.with_suffix(".json"), machine)
        report_prefix.with_suffix(".md").write_text(render_markdown_report(machine), encoding="utf-8")
    return machine


def _questions_from_manifest_payload(payload: dict[str, Any]) -> dict[str, Question]:
    questions: dict[str, Question] = {}
    for key, row in payload.items():
        qtype = row.get("type")
        if qtype == "choice":
            criteria = {str(item["key"]): str(item["meaning"]) for item in row.get("criteria", [])}
            questions[key] = ChoiceQ(instructions=str(row.get("instructions", "")), criteria=criteria)
        elif qtype == "score":
            questions[key] = ScoreQ(
                instructions=str(row.get("instructions", "")),
                criteria=[str(item) for item in row.get("criteria", [])],
            )
        elif qtype == "noul":
            questions[key] = NoulQ(instructions=str(row.get("instructions", "")))
        else:
            raise PilotInputError(f"Unknown frozen question type for {key}: {qtype!r}")
    return questions


def _storage_verification(path: Path) -> dict[str, Any]:
    compressed = compressed_path_for(path)
    if compressed.exists():
        return verify_compressed_artifact(compressed)
    return {
        "path": str(path),
        "logical_path": str(path),
        "valid": artifact_exists(path),
        "errors": [] if artifact_exists(path) else ["artifact is missing"],
        "storage": "identity",
    }


def verify_frozen_run(
    run_dir: Path,
    *,
    requested_model: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Offline integrity/exact-replay verification for a frozen pilot directory."""
    from ipl_sentiment_trading.research.freezing import FrozenReplayDecide

    manifest_path = run_dir / "manifest.json"
    responses_path = run_dir / "responses.jsonl"
    manifest = load_manifest(manifest_path)
    manifest_valid = verify_manifest(manifest)
    records = load_response_records(responses_path)
    record_results = []
    replayed_arms = 0
    replay_errors: list[str] = []
    for index, record in enumerate(records):
        record_results.append(
            {
                "index": index,
                "arm_name": record.get("arm_name", ""),
                "record_sha256": record.get("record_sha256", ""),
                "hash_valid": verify_frozen_record(record),
                "raw_response_sha256": record.get("raw_response_sha256"),
            }
        )
    replayed_response_records = 0
    if manifest_valid:
        arms_by_name = {str(arm.get("name", "")): arm for arm in manifest.get("arms", [])}
        successfully_replayed_arms: set[str] = set()
        for record in records:
            arm_name = str(record.get("arm_name", ""))
            arm = arms_by_name.get(arm_name)
            if arm is None:
                replay_errors.append(f"{arm_name}: response record is not bound to a manifest arm")
                continue
            replicate_index = record.get("replicate_index")
            if not isinstance(replicate_index, int) or replicate_index < 0:
                replay_errors.append(f"{arm_name}: invalid replicate index {replicate_index!r}")
                continue
            try:
                questions = _questions_from_manifest_payload(arm.get("questions", {}))
                replay = FrozenReplayDecide(
                    responses_path,
                    requested_model=requested_model,
                    arm_name=arm_name,
                    manifest_path=manifest_path,
                    replicate_index=replicate_index,
                )
                result = replay(str(arm.get("state", "")), questions)
                if sha256_json(result.model_dump(mode="json")) != record.get("response_sha256"):
                    raise ValueError(f"Replayed response digest mismatch for arm {arm_name}")
                replayed_response_records += 1
                successfully_replayed_arms.add(arm_name)
            except (KeyError, ValueError, PilotInputError) as exc:
                replay_errors.append(f"{arm_name} replicate {replicate_index}: {exc}")
        replayed_arms = len(successfully_replayed_arms)
        missing_arms = sorted(set(arms_by_name) - successfully_replayed_arms)
        for arm_name in missing_arms:
            replay_errors.append(f"{arm_name}: no frozen response replayed")
    storage_verification = {
        "manifest": _storage_verification(manifest_path),
        "responses": _storage_verification(responses_path),
    }
    storage_valid = all(row["valid"] for row in storage_verification.values())
    valid = (
        manifest_valid
        and storage_valid
        and bool(records)
        and all(row["hash_valid"] for row in record_results)
        and replayed_response_records == len(records)
        and replayed_arms == len(manifest.get("arms", []))
        and not replay_errors
    )
    return {
        "schema_version": 1,
        "run_dir": str(run_dir),
        "valid": valid,
        "manifest_valid": manifest_valid,
        "artifact_storage_valid": storage_valid,
        "artifact_storage": storage_verification,
        "manifest_sha256": manifest.get("manifest_sha256", ""),
        "response_records": len(records),
        "record_hashes_valid": sum(1 for row in record_results if row["hash_valid"]),
        "records_with_raw_response_hash": sum(1 for row in record_results if row["raw_response_sha256"]),
        "arms_in_manifest": len(manifest.get("arms", [])),
        "replayed_arms": replayed_arms,
        "replayed_response_records": replayed_response_records,
        "replay_errors": replay_errors,
        "record_results": record_results,
        "offline_only": True,
    }


def _effective_report_prefix(args: argparse.Namespace) -> Path | None:
    if args.no_report_files:
        return None
    return args.report_prefix or args.output_dir


def _cmd_run(args: argparse.Namespace) -> int:
    report_prefix = _effective_report_prefix(args)
    try:
        machine = run_pilot(
            mode=args.mode,
            output_dir=args.output_dir,
            report_prefix=report_prefix,
            data_root=args.data_dir,
            sample_k=args.sample_k,
            max_calls=args.max_calls,
            max_cost_usd=args.max_cost_usd,
            requested_model=args.model,
            replicates=args.replicates,
            planning_bytes_per_token=args.planning_bytes_per_token,
        )
    except (PilotBudgetError, PilotInputError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    pilot = machine.get("pilot", {})
    print(
        f"status={machine.get('overall_status')} mode={pilot.get('mode')} "
        f"provider_calls={pilot.get('provider_request_attempts', 0)} "
        f"replay_verified={machine.get('replay_verified')}"
    )
    if report_prefix is not None:
        print(f"wrote {resolve_artifact_path(report_prefix.with_suffix('.json'))}")
        print(f"wrote {report_prefix.with_suffix('.md')}")
    # A research "fail" verdict is a completed experimental outcome, not a CLI execution failure.
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    try:
        result = verify_frozen_run(args.run_dir, requested_model=args.model)
    except (OSError, ValueError, PilotInputError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.output:
        _write_json(args.output, result)
    print(
        f"valid={result['valid']} records={result['response_records']} "
        f"replayed_arms={result['replayed_arms']}/{result['arms_in_manifest']} "
        f"raw_hash_records={result['records_with_raw_response_hash']}"
    )
    return 0 if result["valid"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ipl-contamination-pilot",
        description="Frozen IPL 2024 comment contamination pilot with strict call/cost caps.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Freeze prompts and run the pilot or offline validation")
    run.add_argument("--mode", choices=("auto", "jev", "offline-fake"), default="auto")
    run.add_argument("--output-dir", type=Path, default=DEFAULT_REPORT_PREFIX)
    run.add_argument(
        "--report-prefix",
        type=Path,
        default=None,
        help="Report output prefix; defaults to --output-dir so fresh runs cannot overwrite the archived pilot reports",
    )
    run.add_argument(
        "--no-report-files",
        action="store_true",
        help="Write only harness artifacts, not report .json/.md",
    )
    run.add_argument("--data-dir", type=Path, default=None)
    run.add_argument("--sample-k", type=int, default=DEFAULT_SAMPLE_K)
    run.add_argument("--max-calls", type=int, default=DEFAULT_MAX_PROVIDER_CALLS)
    run.add_argument("--max-cost-usd", type=float, default=DEFAULT_MAX_COST_USD)
    run.add_argument(
        "--planning-bytes-per-token",
        type=float,
        default=TOKEN_PLANNING_BYTES_PER_TOKEN,
        help=(
            "Byte/token divisor for pre-call cost planning only; the default remains deliberately "
            "inflated and every value is a proxy, not a tokenizer guarantee"
        ),
    )
    run.add_argument("--model", default=DEFAULT_MODEL)
    run.add_argument("--replicates", type=int, default=1)
    run.set_defaults(func=_cmd_run)

    verify = sub.add_parser("verify", help="Offline-only exact replay and artifact-hash verification")
    verify.add_argument("run_dir", type=Path)
    verify.add_argument("--model", default=DEFAULT_MODEL)
    verify.add_argument("-o", "--output", type=Path, default=None)
    verify.set_defaults(func=_cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
