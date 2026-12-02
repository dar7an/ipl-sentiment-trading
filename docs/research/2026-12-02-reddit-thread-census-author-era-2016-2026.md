# Author-era-informed Reddit IPL thread-container census, 2016-2026

**Date:** 2026-12-02
**Scope:** thread-container metadata census only. No comment endpoint was called, no comment body was ingested, and no sentiment observation was created.

## Bottom line

The author-era-informed census validated at least one exact date/team thread container for **719 of 730** structural IPL denominator rows (**98.49%**). These are thread-container metadata observations only: they do not establish comment availability, completeness, sentiment coverage, licensing rights, or independence from the documented author-era evidence.

This is **not de novo discovery**. It used the author eras documented in `docs/research/source_audits/2026-12-02-reddit-sentiment-provenance-audit.md` as scan priors. No de novo independence is claimed.

Compared with the existing de novo census, all **198** rows validated by that prototype were also validated here, with the same thread IDs on all 198 state-validated overlapping rows. The author-era census validated **521** additional rows. One further thread-ID overlap exists on the 2019 opening, which was ambiguous in the de novo census but validated here. This is a coverage comparison only, not evidence of de novo independence.

## Critical request-accounting caveat

The formal immutable census harness consumed exactly **100/100** Reddit/Arctic Shift metadata-only post-scan requests. However, before that harness existed, six exploratory Arctic Shift operations were performed during scan-design preflight. Counting all targeted provider operations honestly gives **106 targeted Arctic Shift operation-equivalents**, exceeding the session-level 100-request cap by six. One of the six preflight operations also used `/api/posts/search/aggregate`, outside the formal post-endpoint-only constraint.

Those six operations are preserved as negative/disclosure artifacts in `reddit-thread-census-author-era-2016-2026/preflight/`; they did not contribute candidates, validation evidence, scan units, or coverage rows. They did inform the unsuccessful-experiment decision not to rely on server-side title or aggregate preplanning. This caveat is a compliance failure in session-level request accounting, not something the later 100/100 formal harness can retroactively cure.

## Method

1. Reused the immutable Cricsheet IPL zip already registered by the de novo research foundation. No fresh Cricsheet HTTP request was made. The reused uncompressed zip SHA-256 is `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`.
2. Extracted **726** fixture-spine rows for the **730** structural denominator keys. Missing fixture-spine rows were never filled by inference.
3. Used documented author-era priors only as scan-planning inputs: `rCricketBot` (2016), mixed manual/`CricinfoBot` (2017), `CricinfoBot` (2018), `CricketMatchBot` (2019-2024), and `cricket-match` (2025-2026).
4. Scanned author-specific season windows with metadata-only `/api/posts/search`; windows were month-clamped and sized by author verbosity (32 days for `rCricketBot`/`CricinfoBot`, 15 days for `CricketMatchBot`, 7 days for `cricket-match`).
5. Because 2017 is documented as mixed manual/bot authorship, scanned one opening daytime r/Cricket window, then expanded to observed exact-opening manual authors without using benchmark thread IDs. The live scan observed and scanned `ViratKolhi`.
6. Treated exact-limit (`limit=100`) responses as potentially truncated and split windows conservatively. HTTP 422 timeout responses were split once where applicable, retained as failures, and later supplementarily retried only within the remaining formal budget.
7. After canonical scanning, ran targeted supplemental daytime r/Cricket scans only for already unresolved dated rows. These were completeness probes, not exhaustive manual-author discovery or season-wide de novo discovery.
8. Validation required exact UTC calendar date and the complete canonical team pair from the independent Cricsheet spine, with no structural contradiction. Exact match number/playoff stage was positive evidence when present; missing legacy structure did not invalidate exact date/team evidence, but contradictory number/stage/date evidence did. Multiple simultaneously validated threads remain ambiguous rather than being silently canonicalized.
9. Benchmark thread IDs and prior de novo coverage rows were loaded only after coverage derivation as evaluation labels.

Every formal Reddit probe was a GET to `/api/posts/search` with `limit=100`, `sort=asc`, and fields exactly `id,title,created_utc,subreddit,author,num_comments,score,url,retrieved_on`. No formal probe used a comment endpoint.

## Formal scan accounting

| Scan kind | Probes/scan units | HTTP 200 | HTTP 422 timeout | Exact-limit responses |
|---|---:|---:|---:|---:|
| author-era season | 79 | 66 | 13 | 1 |
| 2017 mixed opening subreddit | 1 | 1 | 0 | 0 |
| observed-manual-author season | 3 | 1 | 2 | 0 |
| supplemental author retry | 5 | 5 | 0 | 0 |
| unresolved-row subreddit daytime | 10 | 8 | 2 | 0 |
| supplemental unresolved-row retry | 2 | 2 | 0 | 0 |
| **Total formal** | **100** | **83** | **17** | **1** |

Every scan unit has exactly one retained probe record; there are no not-run scan units in the final artifact. Historical scan-unit statuses are preserved as **82 completed**, **10 failed-split**, **7 failed-terminal**, and **1 truncated-split**. All seven terminal failures were later superseded by completed supplemental scans where budget remained, so final coverage has no partial-scan state. The failure records remain immutable evidence rather than being erased.

The iteration sequence was explicit: the initial 83-request canonical/mixed-author pass validated 697 rows; five supplemental author-window retries raised coverage to 715; ten unresolved-row daytime probes raised it to 719; two final retries of timed-out daytime probes added no validated rows. Thus the last two formal probes were negative results, and six of the ten unresolved-row daytime probes were also negative for their target rows.

## Coverage findings

| Season | Validated | Ambiguous | Unvalidated | Missing/no thread observed | Not scanned | Structural rows |
|---|---:|---:|---:|---:|---:|---:|
| 2016 | 58 | 0 | 2 | 0 | 0 | 60 |
| 2017 | 58 | 0 | 1 | 0 | 1 | 60 |
| 2018 | 60 | 0 | 0 | 0 | 0 | 60 |
| 2019 | 60 | 0 | 0 | 0 | 0 | 60 |
| 2020 | 60 | 0 | 0 | 0 | 0 | 60 |
| 2021 | 60 | 0 | 0 | 0 | 0 | 60 |
| 2022 | 74 | 0 | 0 | 0 | 0 | 74 |
| 2023 | 72 | 1 | 1 | 0 | 0 | 74 |
| 2024 | 71 | 0 | 0 | 0 | 3 | 74 |
| 2025 | 72 | 0 | 1 | 1 | 0 | 74 |
| 2026 | 74 | 0 | 0 | 0 | 0 | 74 |
| **Total** | **719** | **1** | **5** | **1** | **4** | **730** |

There are **721 validated thread identities** across the 719 validated rows because one ambiguous row has two independently validated thread containers. Validated identities by author field at archive retrieval time are: `CricketMatchBot` 399, `cricket-match` 146, `CricinfoBot` 114, `rCricketBot` 57, `TyroshiSellsword` 3, `ViratKolhi` 1, and `[deleted]` 1. The `[deleted]` author field is an archive-time metadata value, not proof about current account or content status.

The supplemental manual/duplicate discoveries included:

- 2016 final: `4lkhuk`, author field `[deleted]`, exact final/date/team title.
- 2017 opening: `63liq6`, author `ViratKolhi`.
- 2017 playoff qualifier 1/eliminator/qualifier 2: `6bhic2`, `6bos0t`, and `6c3tsa`, all by `TyroshiSellsword`.

## Explicitly unresolved rows

| Denominator row | Final state | Preserved evidence/contradiction |
|---|---|---|
| 2016 qualifier 1 | unvalidated | Only reverse-fixture league threads `4g7k9t`/`4jasf4` matched the team pair; both contradict the fixture date. Completed canonical and daytime supplemental scans observed no exact date/team thread. |
| 2016 qualifier 2 | unvalidated | Reverse-fixture threads contradict the date; exact-date `4laq9y` titles the opponent as “To Be Decided”, so only one fixture team is parsed. |
| 2017 final | unvalidated | Reverse-fixture threads contradict the date; exact-date benchmark-era thread `6cgj2c` titles the opponent as “To Be Decided”. Completed supplemental daytime scan found no exact date/team alternative. |
| 2023 eliminator | ambiguous | `13qkdvx` and `13qluz7` both exactly validate. Their archive-time comment counts differ sharply (13,044 vs 17), but count is mutable and cannot canonicalize either thread. |
| 2023 final | unvalidated | `13tzpyq` has exact final stage and team pair but was created 2023-05-28 while the Cricsheet fixture date is 2023-05-29, consistent with a reserve-day structural contradiction rather than proof of absence. |
| 2025 league match 2 | missing-no-thread-observed | Completed canonical-author and daytime supplemental scans observed no match-thread candidate. This is not proof of absence. |
| 2025 league match 10 | unvalidated | Only reverse-fixture thread `1kfafgx` (55th match, 2025-05-05) matched the team pair and contradicts date/match number. |

The four not-scanned rows are structural denominator keys with no independent fixture-spine row: `ipl-2017-league-29`, `ipl-2024-league-63`, `ipl-2024-league-66`, and `ipl-2024-league-70`. They were not inferred, synthesized, or scanned without date/team evidence.

## Benchmark post-hoc evaluation

Benchmark IDs were not present in any scan URL and were not used to plan or validate scans. Loaded afterward as labels, **22/22** benchmark threads were observed somewhere in the metadata scan output and **19/22** exact benchmark IDs validated.

The three non-validated benchmark IDs are informative negatives:

1. 2016 final `4lkfmh`: exact fixture date but title says the second team is “To Be Decided”; only one fixture team is parsed. The row itself is validated by distinct thread `4lkhuk`.
2. 2017 final `6cgj2c`: same “To Be Decided” incomplete-team structure.
3. 2023 final `13tzpyq`: exact final/team structure but created one UTC day before the Cricsheet reserve-day fixture date.

## De novo comparison

| Measure | Rows |
|---|---:|
| prior de novo validated rows | 198 |
| author-era validated rows | 719 |
| rows validated in both state senses | 198 |
| author-era-only validated rows | 521 |
| de-novo-only validated rows | 0 |
| rows with any validated-thread-ID overlap | 199 |

All 198 rows validated in both censuses have overlapping thread IDs. The 199th overlap is the 2019 opening, where the de novo census preserved ambiguity between `b4isly` and `b4je4k`; this census validates `b4je4k`. The comparison does not make this author-era census de novo independent.

## Integrity and artifact validation

Machine validation in `reddit-thread-census-author-era-2016-2026/artifact-validation.json` reports:

- **101** probe-to-raw-artifact hash checks passed, **0** failed. This count is 100 formal Reddit probes plus one reused spine registration record.
- **85** unique compressed raw artifacts exist under `raw/`; all 85 are referenced, with no orphans. Content addressing deduplicates repeated timeout response bodies.
- **10** compressed derived-artifact integrity checks passed, **0** failed.
- None of the 22 benchmark thread IDs occurs in any retained formal discovery URL.
- Repository artifact-index verification passes with **0 errors** across **66** indexed compressed artifacts.

The derived lineage artifact contains **2,218** lineage rows linking scan units/probes, immutable raw artifacts, candidates, assessments, spine payload hashes, and coverage rows. An independent offline consistency check found that all **721** validated assessments contain both `exact-fixture-date` and `exact-team-pair` evidence and zero retained structural contradictions.

## Unsuccessful experiments and negative results

1. Server-side title filtering was not viable in preflight: three title-query probes returned HTTP 422 `Timeout. Maybe slow down a bit`, including one narrower month probe and one OR-title probe.
2. Aggregate preplanning was not viable: one `/api/posts/search/aggregate` probe returned the same timeout body. This operation is additionally outside the formal post-endpoint-only constraint and is disclosed in the request-accounting caveat above.
3. Author-only preflight showed why unsegmented author scans were unsafe: a full-season 2020 `CricketMatchBot` probe returned exactly 100 posts, while a September-only probe returned 49. These probes motivated smaller author windows but are not census evidence.
4. In the formal harness, 17 probes retained HTTP 422 timeout bodies. Exact-limit truncation occurred once. Adaptive splitting and supplemental retries resolved final partial-scan coverage where possible, but failures remain immutable in `scan-units.jsonl` and `http-probes.jsonl`.
5. Completed supplemental scans did not validate 2016 qualifiers 1/2, the 2017 final, the 2023 final, or 2025 league matches 2/10. These remain explicit negative/unvalidated/ambiguous states rather than being filled with synthetic or inferred data.

## Limitations

- This is author-era-informed discovery, not de novo discovery; documented author eras are scan priors and no de novo independence is claimed.
- Canonical-author scanning does not exhaustively scan arbitrary manual or duplicate authors. Supplemental unresolved-row daytime r/Cricket scans are targeted completeness probes, not exhaustive manual-author discovery.
- Negative rows mean no candidate was observed inside the explicit scan design; they do not prove absence from Reddit, r/Cricket, alternate authors, deleted/private content, or other subreddits.
- Fixture dates are Cricsheet date-only values. Validation is exact at UTC calendar-date granularity, not official scheduled-start-instant granularity.
- Thread `num_comments` and `score` are mutable archive-time diagnostics, not point-in-time measurements or validation evidence.
- Arctic Shift inherits heterogeneous historical Reddit/Pushshift retention and has no completeness guarantee; retrieval-time metadata is heterogeneous or absent.
- Reddit user-content licensing, deletion compliance, private/quarantined content, and retrospective-edit constraints remain unresolved.
- This census does not ingest comments and therefore does not establish comment existence, comment completeness, sentiment-usable text, or licensing rights.

## Machine artifacts

Machine-readable artifacts are in [`reddit-thread-census-author-era-2016-2026/`](reddit-thread-census-author-era-2016-2026/). Raw response bodies are immutable content-addressed gzip files; large derived JSON/JSONL artifacts use deterministic gzip with `.integrity.json` sidecars, and compressed derived artifacts are indexed in `docs/research/artifact-index.jsonl`.

- `summary.json` — top-level counts, state counts, evaluation summaries, limitations
- `artifact-validation.json` — raw gzip/hash checks, compressed derived-artifact checks, benchmark-ID URL independence
- `http-probes.jsonl` — exact URLs, parameters, timestamps, statuses, errors, payload counts, truncation flags, raw/compressed hashes
- `scan-units.jsonl` — adaptive scan windows, parent/child splits, superseded retries, completion/failure states
- `author-era-plans.jsonl` — documented author-era priors and 2017 manual-author expansion rationale
- `fixture-spine.jsonl` — independent Cricsheet fixture rows and payload hashes
- `thread-candidates.jsonl` — metadata-only parsed thread candidates; no comments or selftext ingestion
- `candidate-assessments.jsonl` — validation evidence and structural contradictions
- `coverage.jsonl` and `missingness.jsonl` — explicit per-denominator states
- `benchmark-comparison.jsonl` — post-hoc benchmark labels only
- `denovo-comparison.jsonl` — post-hoc comparison with the existing de novo census
- `derivation-lineage.jsonl` — exact derivation links among scan units, probes, raw artifacts, candidates, assessments, spine hashes, and coverage rows
- `denominators.json` — structural match denominators by season
- `preflight/preflight-operations.json` — post-hoc disclosure of six pre-harness exploratory operations and their compliance caveats
- `preflight/*.json.gz` — immutable unique preflight response bodies preserved as negative/disclosure evidence
