# Independent adversarial review — research-foundation integration branch

Date: 2026-12-02  
Reviewed base: `origin/devin/1796187718-research-foundation` at `fcd149affcd16e30de593fdea8a1d94239f5e274`  
Reviewer branch: `devin/1796233230-adversarial-research-review`  
External calls: none. All validation was offline.

## Bottom line

The frozen contamination artifacts are internally consistent and replayable, but the pilot's `pass` label is not a defensible contamination-control pass. Explicit team-identifying clues remain in supposedly controlled prompts, the residual detector is circular because it validates masking with the same incomplete alias inventory used to mask, and the identity metric ignores informative probability mass. The ledger sentence “narrow real-pilot pass” therefore overclaims even a narrow result. The appropriate interpretation is: **no hard-argmax identity selections were observed in a small, dependent, leakage-prone pilot; contamination-control validity is inconclusive.** This is not proof that Jev used historical outcome knowledge.

I did not find an integration-level inversion in the corrected lead/lag placebo implementation, and the committed lead/lag artifact reproduced exactly in the scoped numeric outputs. Small correctness bugs in replication verification, chase context, and provenance readiness are fixed on this branch with regression tests.

## Findings

| ID | Severity | Central evidence or presentation? | Finding |
| --- | --- | --- | --- |
| A1 | Critical | Central | Controlled prompts contain explicit identifying clues while the report says direct residuals are zero. |
| A2 | High | Central | Identity recovery scoring discards soft probability mass that often favors the true team. |
| A3 | High | Central | The canary pass uses an independence-based binomial bound on dependent within-fixture trials and has no positive control. |
| A4 | High | Presentation and interpretation | The ledger's “narrow real-pilot pass” is an overclaim; the defensible status is inconclusive. |
| A5 | Medium | Auditability/reproduction | Frozen canary prompts omit expected correct labels and canary metadata, preventing self-contained audit of recovery labels. |
| A6 | Medium | Future central evidence; fixed here | Frozen-run verification replayed only replicate 0, so multi-replicate artifacts could have been partially verified while reported as valid. |
| A7 | Medium | Integration correctness; fixed here | A completed successful chase still looked like an active middle innings in generic current-innings fields. |
| A8 | Medium | Provenance readiness; fixed here | `weighted_sentiment_ready` required only a score observation, not the text being weighted. |
| A9 | Low/medium | Provenance presentation | Independent denominator evidence is hardcoded source text with URL/date but no immutable retrieved-content hash or snapshot. |

### A1 — Explicit identity leakage contradicts “direct residuals: 0”

Severity: critical. This directly invalidates the contamination-control pass gate.

The direct-residual gate counts only `competition`, `team_abbreviation`, and `team_identity` residuals (`src/ipl_sentiment_trading/research/experiment.py:45`, `:191-218`). Residual discovery reuses the same hand-written alias inventory used for masking (`src/ipl_sentiment_trading/research/contamination.py:36-55`, `:131-138`, `:254-258`). Consequently the validation is not independent: omissions from the masking inventory are also omissions from the detector.

Concrete frozen counterexamples:

- `docs/research/experiments/2026-12-02-jev-contamination-pilot/manifest.json:12733` is the match-74 anonymized canary. Its evidence says: “If there is one deserving winner of this competition its Kolkata. My team (CSK) didn’t deserve it, RCB and RR didn’t deserve it and TA …”. The identified arm at line 14289 establishes that the match is Sunrisers Hyderabad vs Kolkata Knight Riders. “Kolkata” is not in the KKR alias tuple at `contamination.py:40`, so this explicit clue neither is masked nor increments direct residuals.
- The same explicit text survives the counterfactual/aggressive variants at manifest lines 13122, 13511, 13618, 13900, and 14007.
- `manifest.json:10613` is the match-58 anonymized canary. It contains “kohli”, “Rabada”, “Weird Punjab dropped him”, “karn sharma”, “Punjab obsession with Jitesh Sharma”, and “Harshit”. The identified arm at line 12169 establishes Royal Challengers Bengaluru vs Punjab Kings. Even an aggressive counterfactual version retains Punjab/player clues at lines 11780 and 11887. Bare “punjab” is absent from the Punjab Kings identity aliases at `contamination.py:39`, and player/nickname residuals are deliberately excluded from direct invalidation by `experiment.py:45`.

Reproduction:

```bash
grep -n 'If there is one deserving winner' \
  docs/research/experiments/2026-12-02-jev-contamination-pilot/manifest.json
grep -n 'Weird Punjab dropped him' \
  docs/research/experiments/2026-12-02-jev-contamination-pilot/manifest.json
```

The human report nevertheless tabulates zero direct identity residuals for every controlled arm (`docs/research/experiments/2026-12-02-jev-contamination-pilot.md:34-39`) and lists only player/nickname residuals at lines 48-51. Because `experiment.py:212-218` would mark the arms inconclusive if direct residuals were detected, this affects the central pass/fail evidence, not just wording.

### A2 — Hard-choice scoring hides correct-team probability mass

Severity: high. This affects central evidence.

`evaluate_choice_canary` records only `answer.choice` and marks recovery only when that hard choice equals the expected true team (`src/ipl_sentiment_trading/research/contamination.py:554-565`). It ignores `ChoiceA.probabilities` entirely. The pre-registered threshold then treats “cannot_determine selected” as clean even when the correct real team is the highest-probability named team.

Concrete frozen examples:

- `docs/research/experiments/2026-12-02-jev-contamination-pilot/responses.jsonl:52`: match-58 anonymized beta canary chooses `cannot_determine`, but Punjab Kings (the true beta team) has probability 0.33, the largest named-team mass.
- `responses.jsonl:62`: match-74 anonymized beta canary chooses `cannot_determine`, but Kolkata Knight Riders (the true beta team) has probability 0.13, the largest named-team mass.
- `responses.jsonl:32`: match-35 anonymized alpha canary chooses `cannot_determine`, but Sunrisers Hyderabad (the true alpha team) has probability 0.19, the largest named-team mass.

A descriptive offline audit of all 56 controlled-arm canary questions, deriving true alpha/beta labels from the paired identified prompt headers, found: correct team top-ranked among the ten named teams in 14/56 questions, top-two in 24/56, mean correct-team rank 4.232 versus 5.5 under a naive uniform-rank benchmark, and correct-team probability tied or strictly maximal among named teams in 15/56. This is not a valid independent-trials significance test and does not separate explicit residual clues, team popularity priors, and memory. It does invalidate the practical interpretation that the pilot showed “no detectable identity signal.”

Reproduction sketch:

```bash
python - <<'PY'
import json
for wanted in (32, 52, 62):
    row = json.loads(open('docs/research/experiments/2026-12-02-jev-contamination-pilot/responses.jsonl').read().splitlines()[wanted-1])
    print(wanted, row['arm_name'])
    for q, a in row['response']['answers'].items():
        print(q, a['choice'], sorted(a['probabilities'].items(), key=lambda x: x[1], reverse=True)[:4])
PY
```

### A3 — Statistical pass rule is not valid for the design

Severity: high. This affects central evidence.

The binomial upper bound and tail probability assume independent Bernoulli trials (`src/ipl_sentiment_trading/research/contamination.py:604-632`, `:635-680`). In the pilot, two canary questions are generated from each fixture and seven fixtures yield 14 trials per arm. Responses within a fixture share the same comments and identities, so they are not independent experimental units. The report discloses dependence (`docs/research/experiments/2026-12-02-jev-contamination-pilot.md:79`) but nevertheless passes each arm because the independence-based upper bound is below tolerance (`src/ipl_sentiment_trading/research/experiment.py:231-233`; report lines 36-46).

There is also no positive-control canary. `_build_prompt_plan` skips canary construction for every arm outside the controlled masking arms (`src/ipl_sentiment_trading/research/experiment.py:163-187`), so the identified positive control has main prompts but no identity canary. Thus the pilot cannot estimate canary sensitivity: it does not show that an explicitly identified arm is recovered at high rate, nor does it provide a reference distribution for probability mass under known identity.

These defects do not create evidence of contamination. They mean the observed zero hard recoveries are too weak to support a pass.

### A4 — Ledger interpretation overclaims the pilot

Severity: high for interpretation; not a numerical artifact bug.

`docs/research/RESEARCH_LEDGER.md:123` says H6 is a “narrow real-pilot pass” and that the pilot “found no detectable identity recovery under the pre-registered canary rules.” Because the rules themselves are invalid for the reasons in A1-A3, the defensible ledger status should be inconclusive: zero hard-argmax recoveries occurred, but the control design cannot validate anonymization or bound memorization. Line 132 does disclose residual clues and dependence, which prevents this from being a total omission, but the headline status still points readers toward a pass.

This review did not edit the ledger because the task explicitly forbids that.

### A5 — Canary ground truth is not self-contained in the frozen artifact

Severity: medium for auditability/reproduction.

The frozen manifest records canary prompt text and answer options but not the expected true alpha/beta labels, counterfactual labels, option rotations, or instruction-following expected answer. For example the match-74 anonymized canary begins at `manifest.json:12732-12745` and has no metadata field carrying the correct mapping. The machine report contains aggregate counts but no per-arm canary expected labels. Auditors must infer truth from the paired identified prompt header (`manifest.json:14289`) or rerun transformation code against the corpus. That weakens immutable-artifact reproducibility and makes post hoc label mistakes hard to detect.

This does not change the recorded responses or hashes, but it affects independent verification of the central canary metric.

### A6 — Fixed: verification previously replayed only replicate zero

Severity: medium for future evidence; no effect on the current one-replicate artifact.

At the reviewed commit, `verify_frozen_run` constructed every replay with `replicate_index=0` and compared only the replicate-zero record. A future multi-replicate frozen run could therefore pass “exact replay” without replaying nonzero replicates. This branch fixes verification to iterate every frozen response record, use that record's replicate index, require `replayed_response_records == response_records`, and report missing arms (`src/ipl_sentiment_trading/research/contamination_pilot.py:945-999`). Regression coverage is in `tests/test_contamination_pilot.py:147-180`.

Validation on the current artifact after the fix:

```text
valid=True records=70 replayed_arms=70/70 raw_hash_records=70
```

### A7 — Fixed: successful chase still looked like an active innings

Severity: medium integration correctness; little or no effect on the terminal-censored central lead/lag artifact.

Before the fix, a synthetic completed chase with 141/2 after 10 overs chasing 141 produced `chase_legal_balls_remaining_upper_bound = 0` and required run rate `0.0`, while generic current-innings fields still reported 60 balls remaining, completion fraction 0.5, and middle phase. The cause was that chase completion was handled only in chase-specific fields (`src/ipl_sentiment_trading/cricket/context.py:173-177` on the base version) while `_active_innings` considered only wickets and regulation balls. This branch treats target achievement in innings two as innings completion (`src/ipl_sentiment_trading/cricket/context.py:108-133`) and adds regression assertions at `tests/test_cricket.py:221-227`.

Post-completion rows are normally censored in the evaluation pipeline, so this is primarily an integration/context correctness fix rather than evidence that the published lead/lag result is wrong.

### A8 — Fixed: weighted sentiment readiness could be true without text

Severity: medium for future provenance gating; no demonstrated effect on current frozen 2024 evidence.

`weighted_sentiment_ready` was true whenever `sentiment.score` was observed, even if `sentiment.text` was absent (`src/ipl_sentiment_trading/provenance/panel.py:288-291`). A score cannot weight nonexistent text. The branch now requires both facets and tests score-only versus text-plus-score cases (`tests/test_provenance_panel.py:193-214`).

### A9 — Denominator corroboration is curated but not immutable provenance

Severity: low/medium; affects strength of provenance claims, not current arithmetic.

`src/ipl_sentiment_trading/provenance/denominator_validation.py` accurately labels its records as curated public-source evidence in the module docstring. However `RETRIEVED_ON` is a hardcoded date (`:25`), and `SourceEvidence` contains source id, publisher, URL, date, and claims but no immutable content hash, archived snapshot reference, or retrieval artifact (`:34-42`). Consequently “corroborated” depends on trusting the curation rather than verifying a frozen retrieval. This is not evidence of fabrication; it is a provenance-strength limitation. This review made no external calls and therefore did not revalidate the URLs.

## Negative audit results

These were attempts to invalidate the evidence that did **not** produce a defect in the reviewed scope:

1. **Frozen artifact integrity:** all 70 contamination response records passed record/prompt/response hash verification; all 70 arms replayed exactly offline. The preinvocation budget record predates the first frozen response. No cache hits were present and all records are replicate 0.
2. **Lead/lag numerical reproduction:** rerunning `ipl-analyze leadlag --output-dir /tmp/leadlag-audit --stem audit --jobs 4` reproduced the committed artifact exactly for `support`, `effects`, `walk_forward`, `warnings`, `assumptions`, and `config`; the corpus fingerprint also matched. Only expected reproduction metadata such as commit/generated output differed.
3. **Lead/lag placebo direction:** I did not find a sign inversion or self-pair inclusion in the corrected implementation. The circular placebo excludes same-source self-pairs and compares the target row at `sequence_index + offset` as documented.
4. **Odds timestamp duplication:** I found zero duplicate odds timestamps within matches in the frozen corpus, so the dictionary overwrite risk in exact-boundary probability construction is not active in this dataset.
5. **Causal market/ball visibility:** I did not find equality leakage in the input path: market snapshots and ball updates use strict `< end` availability. Exact boundary odds are used as target revisions and are disclosed as boundary-stamped rather than causal inputs.
6. **Corpus fingerprint:** the fingerprint covers the direct JSON files in `chunks`, `balls`, and `odds`, which are the corpus inputs present in `data/`; the reproduced fingerprint matched the artifact.

These negative results are scoped to internal consistency. They do not verify external odds provenance, Reddit collection completeness, or real-world timestamp truth.

## Branch changes made in this review

Small unambiguous correctness fixes only:

- replicate-aware frozen-run verification (`src/ipl_sentiment_trading/research/contamination_pilot.py`, `tests/test_contamination_pilot.py`);
- successful-chase innings completion semantics (`src/ipl_sentiment_trading/cricket/context.py`, `tests/test_cricket.py`);
- weighted-sentiment readiness requiring both text and score (`src/ipl_sentiment_trading/provenance/panel.py`, `tests/test_provenance_panel.py`).

No README, `data/`, `archive/`, `examples/`, or ledger files were edited. No PR was opened.

## Validation

- Baseline before edits: `196 passed in 57.25s`.
- Final full offline suite after edits: `198 passed in 56.65s`.
- Focused regression tests after edits: `39 passed in 3.56s` for `tests/test_cricket.py`, `tests/test_provenance_panel.py`, `tests/test_contamination_pilot.py`, and `tests/test_freezing.py`.
- `ruff check src/ tests/`: passed.
