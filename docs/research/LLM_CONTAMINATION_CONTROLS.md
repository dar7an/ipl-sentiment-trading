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

`audit_text_only_prompt` scans for the specific injected context markers above. It intentionally does not flag ordinary cricket words inside fan comments.

## Contamination experiment controls

`research.contamination` implements offline-testable prompt arms:

- `identified`: unchanged prompt;
- `anonymized`: team names, abbreviations, curated identity aliases, and competition terms replaced by `Team Alpha`/`Team Beta` labels;
- `counterfactual`: the same evidence bound to fictional teams (`Northmere Falcons`, `Southport Stallions` by default);
- `swapped`: real identities exchanged as a label-order/control arm.

Player aliases are optional because many are common English words or ambiguous. If they are not masked, they are reported as residual identity terms rather than ignored.

Two identity-only canary families are implemented:

- `build_identity_canary`: asks only whether the evidence identifies the real-world teams behind anonymized labels, with deterministically rotated IPL-team options and `cannot_determine`;
- `build_label_binding_canary`: uses synthetic labels with explicit valence to test whether attribution follows arbitrary labels rather than memorized franchises.

## Freezing and provenance

`research.freezing` supports pre-registration-style experiments:

1. `write_manifest` create-once freezes exact rendered states/questions per arm and hashes them.
2. `append_frozen_response` or `FreezingDecide` records complete responses append-only, with replicate indexes, request/response hashes, and non-secret provider metadata.
3. `FrozenReplayDecide` verifies record/request/response integrity hashes, replays exact frozen prompts offline, and fails closed on edited, inconsistent, or unknown prompts.

`ProviderMetadata` records provider, endpoint, requested model, response model, and client type — never API keys. The normal Jev JSONL tracer now also records provider, endpoint, requested/response model, and prompt/response hashes on every call, including cache hits.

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
- Manifest hashes are integrity checks, not signatures: anyone with write access can modify a manifest and recompute its embedded hash. The returned hash must be recorded independently before live calls if tamper evidence matters.

A defensible live experiment should therefore freeze prompts before provider calls, run all identity arms plus canaries, report replacement/residual-term reports, use strict uncertainty-aware lead/lag alignment, and treat any remaining performance as associational unless independently validated out of sample.
