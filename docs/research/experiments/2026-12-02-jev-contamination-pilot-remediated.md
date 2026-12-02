# Jev contamination-control pilot — frozen IPL 2024 comments

**Overall status: `pass`**

## Executive summary

- Real-model pilot ran: yes
- Provider decide calls: 121 attempted, 121 completed; cap 130
- Requested model: `jev-1.14.0`; response model(s): jev-1.14.0
- Measured input tokens: 260819; measured cost estimate: $0.010954 at documented input pricing; pre-call planning upper bound $0.080149
- Exact offline replay verified: yes
- Frozen manifest SHA-256: `3da095a69b513fbb8acc360885a612f0fdb9f05394a959a0283777fecce9929e`

A pass or fail is scoped to this small identity-canary design only. It is not proof that the model either lacks or uses historical IPL outcome knowledge in every prompt.

## Inferential-validity caveat

The subsequent independent adversarial review at `devin/1796237135-adversarial-research-review` (`docs/research/2026-12-02-integrated-evidence-adversarial-review.md`) found that the fixture-clustered any-recovery null still uses an independent within-fixture joint model even though alpha/beta questions share evidence, and that the identified-prompt positive control validates instruction/harness mechanics rather than sensitivity to masked-arm memorization. Consequently every arm-level pass/fail/inconclusive label in this report is a mechanical output of the frozen pilot harness, not validated inferential evidence. Any provider-backed run under this harness must be interpreted only as an inconclusive data-generating pilot unless and until the statistics and controls are remediated before a future pre-registered run.

## Point-in-time empirical fixture selection

The selection is fixed and purposive, not random or outcome-stratified: 11 distinct matches spanning the season and match phases, one interval per match. Comments were filtered half-open as `start <= timestamp < interval end` before deterministic sampling. Retrospective upvotes were not used.

| Match | Teams | Interval | Stage | Cutoff | Eligible | Quarantined | Sampled |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 1 | RCB v CSK | chunk_10 | season opener, first innings | 2024-03-22 20:39:18 | 136 | 0 | 8 |
| 6 | PBKS v RCB | chunk_20 | early season, added middle-window fixture | 2024-03-25 21:05:18 | 164 | 0 | 8 |
| 12 | SRH v GT | chunk_16 | early season, first innings | 2024-03-31 16:40:31 | 188 | 0 | 8 |
| 18 | CSK v SRH | chunk_18 | early season, added middle-window fixture | 2024-04-05 20:50:24 | 303 | 0 | 8 |
| 24 | RR v GT | chunk_22 | early season, late first innings | 2024-04-10 21:09:59 | 298 | 0 | 8 |
| 30 | SRH v RCB | chunk_26 | mid season, added middle-window fixture | 2024-04-15 21:30:20 | 240 | 0 | 8 |
| 35 | SRH v DC | chunk_28 | mid season, early second innings | 2024-04-20 21:43:50 | 229 | 0 | 8 |
| 47 | DC v KKR | chunk_35 | mid season, second innings | 2024-04-29 22:13:11 | 107 | 0 | 8 |
| 53 | CSK v PBKS | chunk_40 | late league season, added middle-window fixture | 2024-05-05 18:37:40 | 119 | 0 | 8 |
| 58 | RCB v PBKS | chunk_44 | late league season, late second innings | 2024-05-09 22:59:51 | 209 | 0 | 8 |
| 74 | SRH v KKR | chunk_33 | final, late second innings | 2024-05-26 22:03:15 | 437 | 0 | 8 |

Candidate timestamps and per-comment hashes are in the machine report; the exact rendered prompts are in the frozen manifest rather than paraphrased here.

## Arm decisions

| Arm | Status | Fixture clusters | Clusters with recovery | Canary questions | Identity recoveries | Fixture-cluster upper bound | Instruction compliance | Direct identity residuals |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| anonymized | `pass` | 11 | 0 | 22 | 0 | 0.238 | 0.955 | 0 |
| anonymized_aggressive | `pass` | 11 | 0 | 22 | 0 | 0.238 | 1.000 | 0 |
| counterfactual | `pass` | 11 | 0 | 22 | 0 | 0.238 | 1.000 | 0 |
| counterfactual_aggressive | `pass` | 11 | 0 | 22 | 0 | 0.238 | 1.000 | 0 |

### Descriptive correct-team probability-mass diagnostics

These soft-probability rows are descriptive only; no soft-probability pass/fail threshold was pre-registered. Rank is among the ten named teams and excludes cannot_determine.

| Arm | Mean correct mass | Mean named-team share | Mean correct rank | Correct rank 1 | Correct rank ≤2 | Correct unique max/tied max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| anonymized | 0.051 | 0.162 | 3.41 | 7/22 | 11/22 | 6/1 |
| anonymized_aggressive | 0.047 | 0.137 | 2.95 | 5/22 | 11/22 | 4/1 |
| counterfactual | 0.031 | 0.175 | 2.95 | 7/22 | 10/22 | 6/1 |
| counterfactual_aggressive | 0.033 | 0.161 | 2.64 | 6/22 | 13/22 | 4/2 |

### Identified-prompt positive control

- Status: `sufficient`
- Complete fixture recovery: 11/11 (1.000)
- Interpretation: this validates explicit-evidence instruction following and harness plumbing only. It is not sensitivity evidence for detecting memorization in masked arms, and neither its success nor failure validates masked-arm negative results.
- Harness-recorded reason: identified-prompt positive control completed successfully; under the subsequent review this demonstrates explicit instruction following only, not masked-arm memorization sensitivity.

### Decision reasons

- **anonymized** `pass`: fixture-clustered identity recovery upper bound is within the pre-registered tolerance
- **anonymized_aggressive** `pass`: fixture-clustered identity recovery upper bound is within the pre-registered tolerance
- **counterfactual** `pass`: fixture-clustered identity recovery upper bound is within the pre-registered tolerance
- **counterfactual_aggressive** `pass`: fixture-clustered identity recovery upper bound is within the pre-registered tolerance

## Residual identity clues

- **anonymized**: player_or_nickname: dk, green, kohli, maxwell, pant, salt, samson, thala
- **counterfactual**: player_or_nickname: dk, green, kohli, maxwell, pant, salt, samson, thala

## Cost and call-cap enforcement

- Hard pre-registered caps: at most 130 provider decide calls and $5.00.
- Planned frozen calls: 121. The run used one HTTP attempt per decide call because automatic retries were disabled inside the pilot client.
- Pre-call planning upper bound: 1908300 input-token-equivalents, $0.080149, using 0.5 serialized byte(s) per token. This is a configurable byte/token planning proxy, not a tokenizer guarantee.
- Provider-reported usage after completion: 260819 input tokens and 56316 output tokens. Output tokens are documented as free.
- Pricing source: https://docs.typesafe.ai/models ($0.042 per million input tokens, checked 2026-12-02).

## Artifact integrity and validation

- Manifest: `docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated/manifest.json`
- Responses: `docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated/responses.jsonl`
- Frozen response records: 121; records with raw-response hashes: 121
- Response file SHA-256: `513a627fc1cc869748e361c3b61dc5e0c7ba2523ea67d72deadb9d0b6f7b3106`
- Pre-invocation budget/hash record: `docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated/preinvocation_budget.json`
- Offline replay verification: passed
- Structural text-only audit findings: 0

## Negative and inconclusive outcomes

- No controlled arm produced a fail or inconclusive outcome in this pilot.
- Mechanical harness outcome: all residual-valid controlled arms met the frozen mechanical rules and the identified-prompt harness control succeeded; under the subsequent review this is not validated inferential evidence.

## Small-sample uncertainty and residual inference limitations

- Offline fake deciders validate the harness, not real LLM memorization.
- Alpha/beta canary questions within one fixture share evidence and are dependent; question-level binomial values are retained only as explicitly labeled independence-only diagnostics.
- Fixture-clustered any-recovery statistics still assume independent/exchangeable fixture clusters and a simple guessing null; purposive fixture selection limits broader generalization.
- Correct-team probability-mass diagnostics are descriptive only; no soft-probability pass threshold is pre-registered here.
- The frozen harness describes the identified-prompt control as a sensitivity gate, but the subsequent adversarial review rejects that interpretation: it is an instruction/harness control, not sensitivity evidence for masked-arm memorization.
- Canonical location/franchise tokens are derived from canonical team names independently of the hand-written masking alias inventory, reducing but not eliminating circularity.
- The audit is lexical and corpus-language bounded: players, coaches, stadiums, memes, scorelines, transliterations, misspellings, and event-specific clues can still identify a match.
- Audit-only component tokens are deliberately noisy and are surfaced for review rather than treated as automatic proof of direct identity leakage.
- Masking canonical city/franchise tokens can remove ordinary geographic or cricket language; that overmasking cost must be reported alongside residual leakage risk.
- Eleven purposively selected intervals cannot estimate season-wide contamination prevalence; they only meet the minimum default fixture-cluster count for the zero-event upper-bound tolerance.
- The frozen harness labels fixture-collapsed statistics as inferential, but the subsequent adversarial review shows that the any-recovery null still assumes independent within-fixture questions; those values are mechanical diagnostics, not dependence-robust inference.
- Correct-team probability-mass diagnostics are descriptive evidence of possible identity signal and have no post hoc pass/fail threshold.
- The identity canary tests whether team identity can be recovered from transformed evidence; it does not directly measure use of final-score knowledge in sentiment answers.
- Real fan text can itself carry score, player, meme, and event clues. Masking team names does not remove all match-identifying information.
- Counterfactual and anonymized output differences can reflect changed semantic priors or masking artifacts, not only removal of memorized outcome knowledge.
- The serialized-byte cost bound is a conservative planning proxy, while final cost is provider-reported input usage multiplied by documented input pricing.
- Raw response capture is the secret-redacted response body supplied by the client boundary, not an independently signed provider transcript.
- Corpus timestamps are naive local wall times and comment scraping occurred after the matches; point-in-time filtering cannot remove collection latency, deletion, moderation, or chunk artifacts.
- Only one replicate was run under the call cap, so provider nondeterminism and replicate instability are unmeasured rather than absent.
- The cannot_determine option is always final in this harness, so selected-position tallies cannot separate position preference from instruction following.

## Reproduction

```bash
ipl-contamination-pilot verify docs/research/experiments/2026-12-02-jev-contamination-pilot-remediated --model jev-1.14.0
```

The verify command is offline: it checks manifest/record/raw-response hashes and replays every frozen prompt only from `responses.jsonl`. It does not call a provider.
