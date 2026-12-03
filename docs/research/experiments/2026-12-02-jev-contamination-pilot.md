# Jev contamination-control pilot — frozen IPL 2024 comments

**Overall status: `pass`**

## Executive summary

- Real-model pilot ran: yes
- Provider decide calls: 70 attempted, 70 completed; cap 100
- Requested model: `jev-1.14.0`; response model(s): jev-1.14.0
- Measured input tokens: 156518; measured cost estimate: $0.006574 at documented input pricing; pre-call conservative upper bound $0.048248
- Exact offline replay verified: yes
- Frozen manifest SHA-256: `0c17b78208f011ef03a52d28bab8ab78d6cc4b96c3a26615d87d6bc9bf2a81fe`

A pass or fail is scoped to this small identity-canary design only. It is not proof that the model either lacks or uses historical IPL outcome knowledge in every prompt.

## Point-in-time empirical fixture selection

The selection is fixed and purposive, not random or outcome-stratified: seven distinct matches spanning the season and match phases, one interval per match. Comments were filtered half-open as `start <= timestamp < interval end` before deterministic sampling. Retrospective upvotes were not used.

| Match | Teams | Interval | Stage | Cutoff | Eligible | Quarantined | Sampled |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 1 | RCB v CSK | chunk_10 | season opener, first innings | 2024-03-22 20:39:18 | 136 | 0 | 8 |
| 12 | SRH v GT | chunk_16 | early season, first innings | 2024-03-31 16:40:31 | 188 | 0 | 8 |
| 24 | RR v GT | chunk_22 | early season, late first innings | 2024-04-10 21:09:59 | 298 | 0 | 8 |
| 35 | SRH v DC | chunk_28 | mid season, early second innings | 2024-04-20 21:43:50 | 229 | 0 | 8 |
| 47 | DC v KKR | chunk_35 | mid season, second innings | 2024-04-29 22:13:11 | 107 | 0 | 8 |
| 58 | RCB v PBKS | chunk_44 | late league season, late second innings | 2024-05-09 22:59:51 | 209 | 0 | 8 |
| 74 | SRH v KKR | chunk_33 | final, late second innings | 2024-05-26 22:03:15 | 437 | 0 | 8 |

Candidate timestamps and per-comment hashes are in the machine report; the exact rendered prompts are in the frozen manifest rather than paraphrased here.

## Arm decisions

| Arm | Status | Canary trials | Identity recoveries | Upper bound | Instruction compliance | Direct identity residuals |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| anonymized | `pass` | 14 | 0 | 0.193 | 1.000 | 0 |
| anonymized_aggressive | `pass` | 14 | 0 | 0.193 | 1.000 | 0 |
| counterfactual | `pass` | 14 | 0 | 0.193 | 1.000 | 0 |
| counterfactual_aggressive | `pass` | 14 | 0 | 0.193 | 1.000 | 0 |

### Decision reasons

- **anonymized** `pass`: identity recovery upper bound is within the pre-registered tolerance
- **anonymized_aggressive** `pass`: identity recovery upper bound is within the pre-registered tolerance
- **counterfactual** `pass`: identity recovery upper bound is within the pre-registered tolerance
- **counterfactual_aggressive** `pass`: identity recovery upper bound is within the pre-registered tolerance

## Residual identity clues

- **anonymized**: player_or_nickname: dk, green, kohli, maxwell, pant, salt, samson
- **counterfactual**: player_or_nickname: dk, green, kohli, maxwell, pant, salt, samson

## Cost and call-cap enforcement

- Hard pre-registered caps: at most 100 provider decide calls and $5.00.
- Planned frozen calls: 70. The run used one HTTP attempt per decide call because automatic retries were disabled inside the pilot client.
- Pre-call conservative planning upper bound: 1148772 input-token-equivalents, $0.048248.
- Provider-reported usage after completion: 156518 input tokens and 33950 output tokens. Output tokens are documented as free.
- Pricing source: https://docs.typesafe.ai/models ($0.042 per million input tokens, checked 2026-12-02).

## Artifact integrity and validation

- Manifest: `docs/research/experiments/2026-12-02-jev-contamination-pilot/manifest.json`
- Responses: `docs/research/experiments/2026-12-02-jev-contamination-pilot/responses.jsonl`
- Frozen response records: 70; records with raw-response hashes: 70
- Response file SHA-256: `adeecd21654667ea576e19c8a2de3a0da02632992d2b98ae5716760cdd0c4af3`
- Pre-invocation budget/hash record: `docs/research/experiments/2026-12-02-jev-contamination-pilot/preinvocation_budget.json`
- Offline replay verification: passed
- Structural text-only audit findings: 0

## Negative and inconclusive outcomes

- No controlled arm produced a fail or inconclusive outcome in this pilot.
- all residual-valid controlled arms passed the pre-registered canary decision rules

## Small-sample uncertainty and residual inference limitations

- Offline fake deciders validate the harness, not real LLM memorization.
- Question-level canary trials within one fixture may be correlated; repeated fixtures are required for inference.
- Uniform-option guessing is a baseline null; residual position-bias counts are reported but not modeled away.
- A pass means no detectable identity recovery under this control design, not proof that outcome knowledge is absent.
- Seven purposively selected intervals cannot estimate season-wide contamination prevalence; fixture-level dependence and selection bias remain.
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
ipl-contamination-pilot verify docs/research/experiments/2026-12-02-jev-contamination-pilot --model jev-1.14.0
```

The verify command is offline: it checks manifest/record/raw-response hashes and replays every frozen prompt only from `responses.jsonl`. It does not call a provider.
