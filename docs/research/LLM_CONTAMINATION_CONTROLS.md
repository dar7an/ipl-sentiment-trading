# LLM contamination and sentiment-validity controls

## Audit finding

Before this branch, the Jev sentiment path put three different evidentiary streams in one prompt:

1. numbered Reddit comments;
2. privileged cricket state (`Match situation: innings ... runs/wickets ...`);
3. privileged market state (`De-vigged market probabilities ... overround ...`).

The same batched call also asked per-comment relevance/team/bullishness questions and interval-level `regime`, `odds_stale`, and `narrate` questions. Even if the model was instructed to judge text, the prompt itself contained information that was not in the text. That created two risks:

- sentiment judgments could become reactions to the score/odds rather than measurements of crowd text;
- real team names plus match context could help a modern model recognize IPL 2024 matches it saw during training.

## Implemented separation

`JevSentimentEngine` now has three explicit context modes:

- `text_only`: one call containing only the numbered comments and per-comment questions. No cricket state, no market state, and no market/cricket-dependent interval questions. The returned snapshot has no `IntervalVerdict` because regime/staleness/narration cannot honestly be inferred under this restriction.
- `separate` (pipeline default): the same text-only sentiment extraction call, followed by a second context-only call containing cricket/market state but no fan comments. Comment attribution remains text-only while regime, odds staleness, narration, and signal quality remain available. This doubles Jev calls per non-empty interval; use `text_only` when cost matters more than interval context.
- `legacy_joint`: the old single mixed prompt, retained only for explicit replication/contamination comparisons.

`audit_text_only_prompt` structurally separates canonical numbered fan-comment lines from scaffold/foreign lines before scanning. It recursively scans every model-facing textual field of every question type (including score criteria and future fields) for the shared prompt-builder markers above. It intentionally does not flag marker-like text inside a numbered fan comment, because fan language is evidence rather than injected pipeline context.

In `separate` mode the context-only prompt now carries point-in-time window deltas, cumulative/chase context, quote timestamps, quote age at the decision cutoff, carry-forward status, and observed odds-print history with deltas. `regime` and `narrate` are asked only when explicit within-window cricket evidence (or a pregame/innings-break phase) is present. `odds_stale` additionally requires at least two observed quote prints. Otherwise the question is omitted and the resulting verdict carries `unavailable_questions`; the pipeline also records these in `live_features["context_unavailable"]`. Neutral default values in unavailable fields are placeholders for schema compatibility, not measurements.

## Contamination experiment controls

`research.contamination` implements offline-testable prompt arms:

- `identified`: unchanged prompt;
- `anonymized`: team names, abbreviations, curated identity aliases, independently derived canonical city/franchise tokens, and competition terms replaced by `Team Alpha`/`Team Beta` labels;
- `counterfactual`: the same evidence bound to fictional teams (`Northmere Falcons`, `Southport Stallions` by default);
- `swapped`: real identities exchanged as a label-order/control arm.

Player aliases are optional because many are common English words or ambiguous. Conservative and aggressive masking arms are therefore paired. Residual clues are stratified as competition terms, team-identity terms, abbreviations, independently derived canonical location/franchise tokens, player/nickname terms, noisy audit-only canonical components, or unclassified terms. Canonical audit tokens are derived from canonical team names rather than copied from the hand-written masking inventory, reducing circular validation. This remains a lexical audit, not semantic proof: players, coaches, stadiums, memes, scorelines, misspellings, transliterations, and event-specific clues can still identify a match. Audit-only components are review cues rather than automatic direct leakage; direct high-residual arms are invalid for memorization inference rather than negative evidence.

Three canary families are implemented:

- `build_identity_canary`: asks only whether the evidence identifies the real-world teams behind anonymized labels, with deterministically rotated IPL-team options and `cannot_determine`;
- `build_identified_positive_control_canary`: asks which explicitly identified team occupies each evidence slot, giving a sensitivity reference for masked-arm negative results;
- `build_label_binding_canary`: uses synthetic labels with explicit valence to test whether attribution follows arbitrary labels rather than memorized franchises.

Canary evaluation separates exact identity recovery from instruction compliance and additionally records correct-team probability mass, named-team probability share, rank among the ten named teams, max/unique-max/tied-max flags, missing probability options, missing-answer counts, and selected-option-position tallies. These soft-probability diagnostics are descriptive only; no soft-probability pass threshold is pre-registered. Aggregation is fixture-clustered: alpha/beta questions from the same fixture are dependent, so question-level binomial values are explicitly labeled independence-only diagnostics rather than inferential evidence. The decision diagnostic collapses each fixture to any-identity-recovery and reports an exact fixture-cluster binomial tail/upper bound, while still disclosing the independent-fixture and simple-guessing-null assumptions.

`research.experiment.run_contamination_experiment` operationalizes the design offline. It create-once freezes every pre-registered main/canary prompt before invoking caller-injected deciders, executes identified/anonymized/counterfactual/swapped plus conservative/aggressive masking arms, records frozen replicate responses, verifies exact offline replay, audits text-only structure, compares arm-output digests, and writes `report.json`. Its explicit rules are:

- **fail** when a residual-valid controlled arm recovers identities above the fixture-level guessing null at the pre-registered alpha, or when structural text isolation fails;
- **pass** only when every residual-valid controlled arm has enough fixture clusters and canary questions, sufficient instruction compliance, no direct identity residuals, exact replay, a fixture-clustered identity-recovery upper bound within tolerance, and an adequately sensitive identified-prompt positive control;
- **inconclusive** for insufficient fixture clusters, low instruction compliance, residual-rich invalid arms, wide uncertainty, missing answers, absent/weak positive control, or replay failure. Under the default alpha/tolerance, zero hard recoveries in fewer than 11 fixture clusters are explicitly insufficient for a pass.

The runner's offline fake-decider result validates harness mechanics only; it is not evidence about a real model.

## Why the 2026-12-02 frozen pilot remains inconclusive

The immutable pilot artifacts under `docs/research/experiments/2026-12-02-jev-contamination-pilot*` are not rewritten or re-scored here. Their defensible interpretation remains: zero hard-argmax identity selections were observed in a small dependent pilot, but contamination-control validity is inconclusive. The independent adversarial review showed that bare canonical clues such as `Kolkata` and `Punjab` survived because residual discovery reused the incomplete hand-written masking inventory; correct-team soft probability mass was invisible to hard-choice scoring; alpha/beta canaries within each fixture were dependent while the pass rule used question-level independence; and no identified-prompt positive control demonstrated canary sensitivity. This remediation does not invent post hoc thresholds for that artifact and does not convert its negative result into either evidence of contamination or evidence of cleanliness.

A future valid pilot must demonstrate, before inferential interpretation:

1. prompts are frozen before provider calls, with per-arm evidence-slot mapping, true labels, instruction-expected labels, canary role, option order, and correct/instruction option positions self-contained in the manifest;
2. canonical city/franchise tokens are masked and residual scanning uses the broader independent audit strata, with lexical-audit limitations reported rather than hidden;
3. identified-prompt positive controls are planned and recover explicit identities at the pre-registered sensitivity rate (default: at least 6 fixture clusters and an 0.8 complete-fixture rate);
4. enough fixture clusters exist for the pre-registered tolerance (default minimum 11, because within-fixture questions are dependent) and zero hard recoveries are interpreted only through the fixture-clustered upper bound;
5. correct-team probability mass/rank/max/tie diagnostics are reported descriptively alongside hard choices without post hoc pass thresholds;
6. any pass remains scoped to the control design rather than proof that outcome knowledge is absent.

The default pilot selections and call cap were enlarged accordingly: eleven fixed fixture clusters, eleven prompts per fixture (six main arms plus four masked-arm canaries plus one identified positive-control canary), and a hard cap of 130 provider decide calls.

## Freezing and provenance

`research.freezing` supports pre-registration-style experiments:

1. `write_manifest` create-once freezes exact rendered states/questions per arm and hashes them.
2. `append_frozen_response` or `FreezingDecide` records normalized responses append-only, with replicate indexes, request/response hashes, cache-hit status, and non-secret provider metadata.
3. When a real client boundary supplies transport JSON, the record also stores secret-redacted raw response JSON and its hash. Cache hits and injected offline deciders may have no raw payload; that absence is explicit rather than fabricated.
4. `FrozenReplayDecide` verifies record/request/response/raw-response integrity hashes, replays exact frozen prompts offline, and fails closed on edited, inconsistent, or unknown prompts.

`ProviderMetadata` records provider, endpoint, requested model, response model, and client type — never API keys. Raw capture recursively redacts secret-looking fields such as API keys, tokens, passwords, and authorization values before persistence. The normal Jev JSONL tracer now also records provider, endpoint, requested/response model, and prompt/response hashes on every call, including cache hits.

## Lead/lag/placebo design

`research.leadlag` provides:

- configurable resolutions (`30s`, `5min`, `1h`, seconds as numbers, or `timedelta`);
- `TimestampUncertainty`, which carries a nominal time plus earliest/latest bounds in the corpus's naive wall clock;
- signed experiment arms: positive offsets test sentiment-before-target (leading), negative offsets test sentiment-after-target (lagging), and explicitly labeled placebo shifts;
- circular value placebo series that preserve timestamps and marginal distributions while breaking original time pairings;
- strict alignment that drops pairs when uncertainty intervals overlap enough that temporal ordering is unknowable.

The loader strips timezone labels rather than converting them. Therefore these utilities do not claim absolute UTC accuracy; they make ordering uncertainty inside the corpus clock explicit.

## Residual uncertainty that cannot be ruled out

These controls reduce risk but cannot prove an uncontaminated measurement:

- A model may recognize a match from scorelines, player names, memes, venue references, or distinctive events even when franchise names are masked.
- Masking player aliases can destroy meaning or misattribute ordinary words; not masking them leaves identity clues.
- Correct identity-canary answers do not distinguish memorization from inference over incompletely scrubbed text; incorrect answers do not prove the model lacked outcome knowledge.
- Canary options can be guessed. Interpretation requires repeated fixtures, varied option orders, and base-rate comparison.
- Counterfactual outputs can differ because fictional labels lack semantic priors, not only because memorization was removed.
- Fan text itself may mention the score, wickets, odds, or future-looking information present in the thread at that time. Text-only means no privileged pipeline context, not no in-game information.
- Comments were scraped into frozen files after the match; collection artifacts, deletion/moderation, chunk assignment, and timestamp latency may remain even after point-in-time quarantining.
- Corpus timestamps are naive wall times with timezone labels stripped. Ordering at coarse resolution can be tested conservatively, but absolute-time correctness and sub-resolution ordering cannot be recovered.
- A leading association is not causal: team-specific news, playing XI information, or visible match events can drive both sentiment and prices.
- The separate market-aware call still uses real team identities and may itself be contaminated. It is isolated from comment attribution, not certified clean.
- Provider/model behavior can drift or be nondeterministic. Freezing exact responses supports replay but does not make a future live provider bit-for-bit reproducible.
- Raw-provider capture is best-effort and secret-redacted, not a cryptographic transcript; cache hits and injected fakes may have no raw payload.
- Zero ball deltas can mean a quiet passage, missing/late feed evidence, or a data boundary. The control fail-closes when no explicit phase or ball evidence exists, but it cannot recover the missing cause.
- Manifest hashes are integrity checks, not signatures: anyone with write access can modify a manifest and recompute its embedded hash. The returned hash must be recorded independently before live calls if tamper evidence matters.

A defensible live experiment should therefore freeze prompts before provider calls, run all identity arms plus canaries, report replacement/residual-term reports, use strict uncertainty-aware lead/lag alignment, and treat any remaining performance as associational unless independently validated out of sample.
