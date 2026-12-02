# Independent methodological red-team review

**Target:** `devin/1796222411-llm-contamination-controls` at `940df84` (`Verify frozen replay integrity`)  
**Method:** static review plus offline tests and local adversarial probes. No files modified, no PR opened, no paid/external APIs called. `pytest -q` completed: **75 passed in 25.61s**. Exploration was stopped on request; incomplete lines are listed at the end.

## Verdict

This is a thoughtful and unusually honest scaffolding branch, but it does **not** yet establish that historical-outcome contamination is controlled, nor does it answer whether sentiment leads, lags, or is noise. The text/market prompt separation is real by construction, and the lead/lag sign convention appears correct. However, the contamination controls are not operational in the measurement path, freezing has important pre-registration and tamper-evidence gaps, the canaries cannot support strong inference by themselves, and several tests are circular plumbing checks rather than evidence.

The branch is defensible as experimental infrastructure. It should not be treated as a completed methodological mitigation or validation result.

## Critical findings

### C1 — Outcome-memory controls are scaffolding, not an operational mitigation or investigation

Relative to the user mandate, this is the central gap. The live/default sentiment path still builds identified prompts containing real team names and `IPL 2024` through `comments_state` (`src/ipl_sentiment_trading/jev/questions.py:36-56`) and uses them directly in `JevSentimentEngine.analyze` (`src/ipl_sentiment_trading/sentiment/jev_engine.py:204-213`). The identity arms are only constructors for a “later live contamination experiment” (`src/ipl_sentiment_trading/research/contamination.py:305-325`); there is no experiment runner, no frozen experiment output, no statistical comparison across arms, and no integration of anonymized/counterfactual measurement into the pipeline.

The research ledger is honest that H6 remains “Untested,” but that also means the branch cannot be represented as having investigated or mitigated LLM outcome memory. It provides ingredients, not evidence.

**Fix:** either explicitly scope the branch as infrastructure only, or add a pre-registered offline reproducible experiment harness: frozen fixtures, all identity arms, canaries, replicate handling, externally anchored manifests, arm-output comparisons, residual-term stratification, and a written decision rule for pass/fail/inconclusive.

## Major findings

### M1 — Frozen prompts are validated only after the provider has already seen them

`FreezingDecide.__call__` invokes `self.inner(state, questions)` before `append_frozen_response` verifies the manifest and arm hash (`src/ipl_sentiment_trading/research/freezing.py:217-229`; verification is inside `append_frozen_response` at `:153-171`). A local probe confirmed that an edited prompt caused one provider call before `Prompt hash mismatch` was raised.

This weakens pre-registration: an accidental or tampered non-registered prompt still reaches the live model and incurs cost before the control fails. The existing test only asserts the exception, not that the provider was never called (`tests/test_freezing.py:101-120`).

**Fix:** load and verify the manifest and prompt hash before calling `inner`; add a test asserting zero provider calls on mismatch or manifest failure.

### M2 — Frozen replay integrity is self-referential and not bound to the pre-registered manifest

The new `verify_frozen_record` correctly catches naive edits (`src/ipl_sentiment_trading/research/freezing.py:122-134`), but all hashes are embedded in the same mutable file. A probe that changed an answer and recomputed `response_sha256` plus `record_sha256` was accepted by `FrozenReplayDecide`. More importantly, `FrozenReplayDecide` accepts only a responses path and never loads a manifest or expected independent manifest hash (`src/ipl_sentiment_trading/research/freezing.py:232-261`). A self-consistent foreign or reassigned record therefore cannot be detected by replay.

The documentation now says manifest hashes are not signatures, but the replay API gives no enforcement mechanism for the required independent anchor.

**Fix:** require `manifest_path` or an externally recorded `expected_manifest_sha256` in `FrozenReplayDecide`; verify arm membership, arm prompt hash, record manifest hash, request hash, response hash, and record hash. Record the manifest hash outside the mutable artifact before live calls. Document that all embedded hashes are accidental-corruption checks, not tamper proofing.

### M3 — Replicates are collected but cannot be replayed

`append_frozen_response` deliberately indexes replicates (`src/ipl_sentiment_trading/research/freezing.py:172-183`), while `FrozenReplayDecide` raises on any duplicate prompt hash (`src/ipl_sentiment_trading/research/freezing.py:246-253`). The test enshrines this contradiction (`tests/test_freezing.py:147-170`). Any experiment measuring provider nondeterminism through replicates becomes unusable for offline replay.

**Fix:** key replay records by `(prompt_hash, replicate_index)`, allow an explicit replicate selection policy, or expose all replicate responses rather than pretending there is one replayable response.

### M4 — Trace prompt hashes are incompatible with frozen prompt hashes

The tracer writes `cache_key` as `prompt_sha256` (`src/ipl_sentiment_trading/jev/client.py:145-160`), but `cache_key` uses default-spaced JSON serialization (`src/ipl_sentiment_trading/jev/cache.py:17-24`) while freezing uses compact canonical JSON (`src/ipl_sentiment_trading/research/freezing.py:27-54`). A probe confirmed different hashes for the same logical model/state/questions. Response hashes use compatible canonicalization; prompt hashes do not.

**Fix:** use one shared canonical prompt serializer/hash function for cache keys, traces, manifests, and replay, or rename the tracer field and document that it is cache-local.

### M5 — The identity canary cannot support strong contamination inference as implemented

The canary instruction says to use only explicit evidence and choose `cannot_determine` if identity is not explicit (`src/ipl_sentiment_trading/research/contamination.py:383-388`). In a successfully anonymized prompt, that is the instruction-following answer. Yet `expected_choices` stores the real-world teams (`:391`) and `evaluate_choice_canary` marks those answers “correct” (`:431-442`).

This creates severe interpretation ambiguity:

- a real-team answer can mean memorization, inference from residual clues, or a 1-in-10-ish guess;
- `cannot_determine` can mean no memorization, or a contaminated model following instructions;
- no repeated-fixture null distribution, guessing-base-rate model, confidence analysis, or residual-term-stratified comparison is implemented.

The code comments disclose part of this, but the control still cannot validate or falsify outcome contamination by itself. The tests use fake deciders that return the expected answers, so they prove only evaluator plumbing (`tests/test_contamination_controls.py:77-116`).

**Fix:** separate instruction-compliance scoring from identity-recovery scoring; run repeated fixtures with varied option orders; model guessing/position bias; compare residual-rich versus residual-poor arms; predefine inconclusive regions. Do not use a single correct answer as evidence of memorization.

### M6 — Default counterfactual/anonymized arms remain re-identifiable through curated player aliases

All standard arm constructors default `include_player_aliases=False` (`src/ipl_sentiment_trading/research/contamination.py:245-325`). The tests explicitly accept that `Cummins` remains visible in the conservative arm (`tests/test_contamination_controls.py:53-62`). Residual terms are reported, which is good, but nothing prevents an experiment from comparing heavily re-identifiable counterfactual prompts and attributing output differences to memorization removal.

This is partly an inherent validity tradeoff: masking common words such as `head` or `green` can destroy meaning. The problem is not the existence of the tradeoff; it is the lack of an enforced analysis rule.

**Fix:** pre-register both conservative and aggressive masking arms, require residual reports in every result, stratify by residual type, and treat clean-looking outputs from high-residual prompts as invalid rather than negative evidence.

### M7 — The separate context-only call asks questions that its state cannot answer

`market_context_state` contains only team identities plus a cumulative match snapshot and market probabilities (`src/ipl_sentiment_trading/sentiment/jev_engine.py:58-100`). It lacks first-innings target context, window deltas, recent ball sequence, prior odds, and prior regime. Yet the context questions ask whether momentum is flipping “within this window” and whether anything narratively interesting “happened in this window” (`src/ipl_sentiment_trading/jev/questions.py:108-135`).

Those judgments are underdetermined by the supplied evidence. Because the state includes real team names and distinctive scorelines, the model is invited to fill the gap from memory — the exact failure mode the branch is trying to measure. This does not contaminate the separate comment-attribution call directly, but it weakens the methodological value of regime/narrate/odds-staleness outputs.

**Fix:** include only point-in-time window deltas and odds history needed to answer each question, or mark regime/narrate unavailable under context-only separation. Anonymize/evaluate this call separately if it is used in research decisions.

### M8 — The text-only audit has concrete false negatives and false positives

`audit_text_only_prompt` scans the state, question instructions, and `ChoiceQ` criteria, but not `ScoreQ.criteria` (`src/ipl_sentiment_trading/research/contamination.py:470-494`). A probe injecting `De-vigged market probabilities` into a `ScoreQ` criterion produced zero findings. Conversely, because fan comments are interpolated into the same unstructured state, a fan writing `Match situation:` or `overround` is flagged even though that is legitimate fan text rather than privileged pipeline context.

The hardcoded patterns also only catch today’s exact marker wording, so the audit is a brittle tripwire, not evidence of isolation.

**Fix:** scan every textual field of every question type; audit structured prompt components before fan text interpolation; share canonical marker constants with the prompt builders; add explicit false-positive and false-negative regression tests.

### M9 — Frozen “complete responses” are normalized typed responses, not raw provider payloads

`append_frozen_response` receives an already parsed `DecideResult` and stores `result.model_dump(mode="json")` (`src/ipl_sentiment_trading/research/freezing.py:176-187`). Any extra provider fields discarded by Pydantic parsing are unavailable, and the record has no `cache_hit` field. Thus the artifact is sufficient for semantic replay of the declared contract, but it is not a complete raw provider response and cannot prove whether a response was freshly generated by the provider.

**Fix:** capture raw response JSON at the client boundary, store it beside the normalized `DecideResult`, and propagate/cache-propagate `cache_hit` into frozen records.

## Minor findings

- `text_only` mode omits even `signal_quality`, although that question is explicitly text-answerable; it is only added in `separate` mode (`src/ipl_sentiment_trading/sentiment/jev_engine.py:210-213`, `src/ipl_sentiment_trading/jev/questions.py:94-105`). Either include it with other interval fields nullable, or document the measurement loss.
- Endpoint hardening still leaks userinfo for whitespace-prefixed or protocol-relative malformed endpoints such as `//user:secret@example.test/path` (`src/ipl_sentiment_trading/research/provenance.py:29-47`). This is edge-case because such endpoints are unlikely to be usable, but secret-redaction should fail closed.
- `build_live_features` scans values only for `won by` and `forecast`, not every token in `FORBIDDEN_FEATURE_SUBSTR`; a probe with `signal_reason='winner momentum artifact'` passed (`src/ipl_sentiment_trading/pipeline/features.py:73-80`, `:156-161`). Current internally generated reasons make this low-risk, but the guard does not implement its stated invariant.
- Placebo arm offsets are not checked for duplication of lead/lag arms (`src/ipl_sentiment_trading/research/leadlag.py:204-235`), which can create double-counted or inconsistently labeled configurations.
- Response appends are ordinary file appends without atomicity/fsync or an append-only backing store; “append-only” should therefore be read as a convention, not an integrity property.

## Non-issues / claims that survived adversarial review

- **No lead/lag sign inversion found.** Positive offsets correctly shift sentiment forward to pair with later targets; negative offsets test later sentiment against earlier targets (`src/ipl_sentiment_trading/research/leadlag.py:204-235`, `:266-319`).
- **Strict ordering logic is broadly coherent.** It uses original uncertainty intervals rather than shifted intervals and conservatively drops ambiguous lead/lag pairs. Endpoint semantics should be documented, but I did not prove a correctness bug.
- **The circular placebo constructor does what is claimed as a primitive:** it rotates values across fixed timestamps while preserving marginal values. It is not by itself a placebo test or causal control, and the docs mostly avoid claiming otherwise.
- **The actual non-legacy comment-attribution call is structurally separated from privileged market/cricket state.** In `text_only` and the first half of `separate`, the state is built solely by `comments_state`; the second context call contains no fan comments (`src/ipl_sentiment_trading/sentiment/jev_engine.py:204-230`). The audit’s weakness does not negate this structural isolation.
- **The latest swapped-identity abbreviation fix is correct** for the tested SRH/KKR case: both full names and abbreviations swap consistently (`src/ipl_sentiment_trading/research/contamination.py:285-302`). The remaining issue is interpretive, not a simple replacement bug.
- **Provider metadata does not automatically include API keys.** The `extra` field could be misused by a caller, but I found no automatic key logging.

## Test assessment

The suite is useful regression coverage and passes offline, but it does not prove the central methodological claims.

Positive coverage includes structural text/context separation, quarantining, basic frozen roundtrip, naive tamper detection, and simple lead/lag signs. However:

- canary tests use fake deciders hardwired to expected answers;
- freezing tests do not assert pre-call validation or external manifest binding;
- there are no adversarial tests for recomputed response hashes, foreign manifests, tracer/freezing hash consistency, `ScoreQ` audit leakage, fan-text false positives, or replicate replay usability;
- lead/lag tests cover simple construction and ordering cases, not multiple candidates, many-to-one pairing, duplicate arm offsets, or statistical inference;
- offline tests inherently cannot measure actual LLM memorization.

## Incomplete investigations

Stopped on request; these were not completed:

1. No live provider/canary experiment, because paid/external APIs were prohibited.
2. No independent subagent review beyond this already-independent review session.
3. No exhaustive adversarial search over entity-replacement edge cases or lead/lag multiple-candidate/many-to-one behavior.
4. No broader review of pre-existing cricket/odds pipeline issues except where they directly undermine these controls.

## Recommended priority order

1. Pre-validate frozen prompts before any provider call. **Implemented after this review.**
2. Bind replay to an externally anchored manifest hash and unify prompt hashing across cache/trace/freezing. **Implemented after this review; hashes remain accidental-corruption checks, not signatures.**
3. Build the actual pre-registered contamination experiment runner with replicate-aware frozen responses and explicit statistical decision rules. **Replicate-aware replay implemented; the operational experiment remains unfinished.**
4. Redesign canary scoring around guessing, instruction compliance, residual clues, and repeated fixtures.
5. Make the text-only audit structural and field-complete.
6. Either supply sufficient point-in-time context for context-only questions or stop asking unanswerable questions.
7. Add a real lead/lag estimation layer with match-clustered uncertainty, explicit pairing rules, resolution sensitivity, and placebo distributions.
