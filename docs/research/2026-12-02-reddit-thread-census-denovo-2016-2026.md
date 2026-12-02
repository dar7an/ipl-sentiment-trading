# De novo Reddit IPL match-thread discovery prototype, 2016-2026

**Date:** 2026-12-02  
**Scope:** thread-container metadata discovery only. No comment endpoint was called, no comment body was ingested, and no sentiment observation was created.

## Bottom line

A bounded de novo prototype independently rediscovered and validated **11 of 22** opening/final benchmark thread IDs without using those IDs in scan planning, author selection, parsing, or validation. This is not a like-for-like replacement for the prior benchmark-conditioned **13/22** result: the prior run targeted known benchmark windows/IDs, while this run started from an independent fixture spine and bounded subreddit listings.

Across the full structural denominator of **730 IPL matches**, the scan states are:

| State | Rows |
|---|---:|
| validated-thread-observed | 198 |
| ambiguous-match-thread-candidates | 1 |
| unvalidated-match-thread-candidates | 56 |
| partial-scan | 130 |
| not-scanned | 345 |
| missing-no-thread-observed | 0 |
| scan-failed | 0 |

The 198 validated rows are evidence only that independently validated thread containers were observed inside the explicit bounded scan design. They are not full-season coverage, comment availability, completeness, or sentiment evidence.

## Method

1. Built an independent fixture spine from the Cricsheet IPL JSON zip: 726 fixture rows for the 730 structural denominator keys. Four denominator keys had no corresponding fixture-spine row.
2. For each season, probed the UTC opening fixture day in `r/Cricket` with metadata-only `posts/search` results.
3. If an opening-day candidate exactly matched the independent opening fixture date and complete team pair, selected the candidate author with the largest archive-time `num_comments` as a discovery heuristic. This mutable count was never validation evidence.
4. Scanned that author's season months with bounded metadata-only listing probes. Responses returning exactly the requested limit of 100 were treated as potentially truncated and split into narrower windows where budget remained.
5. Parsed titles conservatively. A fixture association required fixture-specific evidence: exact team pair, or exact fixture date combined with team overlap or exact structural number/stage. Same-date unrelated threads were not treated as candidates.
6. Validation required exact UTC fixture date, exact complete canonical team pair, and no structural contradiction. Exact match number/playoff stage was positive structural evidence when present, but missing legacy structure did not invalidate an otherwise exact date/team match.
7. Loaded benchmark thread IDs only after coverage derivation, as evaluation labels.

## Request and integrity accounting

The formal captured run recorded **56 retrieval records**:

| Kind | Count | Result |
|---|---:|---|
| Reddit/Arctic Shift `posts/search` | 54 | 43 HTTP 200, 11 HTTP 422 bodies saying `Timeout. Maybe slow down a bit` |
| Cricsheet zip acquisition records | 2 | one scripted HTTP 200 access-verification HTML response, rejected as non-zip; one browser-mediated valid zip registration |

Additional session-level operations outside the formal capture harness are disclosed rather than hidden:

- One pre-implementation exploratory Arctic Shift metadata-only probe was made before immutable capture existed. It contributed no census rows and its response body is not part of the artifact store; no claim in this report depends on it.
- One first scripted Cricsheet acquisition crashed on an access-verification HTML response before the formal run. Its bytes are preserved as orphaned negative-result artifact `raw/5b481eb0683323a8189c419ce5b058cc6c9be69ff0b64517b93cd3117840305a.bin.gz`.
- The formal scripted Cricsheet response was also access-verification HTML, not a zip: uncompressed SHA-256 `1a715c8645506f6a3d68beabcb8e404e30baefa2a63fdf316350b9005d6383e3`. It is retained but was not used as fixture evidence.
- The valid browser-mediated Cricsheet zip used for the spine has uncompressed SHA-256 `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495`. The browser challenge/subrequests were not exposed to the harness, so the probe honestly records no HTTP status rather than inventing one.

Counting the formal run as 56 operation-equivalents plus the two pre-harness operations gives **58 targeted retrieval operation-equivalents**, within the 60-request cap. Browser-generated ancillary challenge/resource subrequests were not visible to the harness and are not represented as targeted census probes.

Immutable capture validation is machine-recorded in `reddit-thread-census-denovo-2016-2026/artifact-validation.json`:

- 43 gzip files exist under `raw/`; 42 unique raw artifacts are referenced by probe records.
- The one orphan is the preserved pre-harness Cricsheet access-verification failure.
- 56 probe-to-artifact hash checks passed; 0 failed.
- 9 compressed derived-artifact integrity checks passed; 0 failed. The repository artifact index has 49/49 valid entries.
- None of the 22 benchmark thread IDs occurs in any retained discovery URL or query-parameter record.

## Benchmark-conditioned comparison

`Observed+validated` below means the exact benchmark thread ID was independently observed in de novo scan output and validated against the independent fixture spine. It does not mean the benchmark ID was used to find it.

| Season | Opening de novo state | Final de novo state | Benchmark IDs observed+validated | Prior benchmark-conditioned result |
|---|---|---|---|---|
| 2016 | validated (`4e1916`) | partial-scan | 1/2 | opening/final unvalidated |
| 2017 | not-scanned | not-scanned | 0/2 | opening/final unvalidated |
| 2018 | not-scanned | not-scanned | 0/2 | opening/final unvalidated |
| 2019 | ambiguous (`b4isly`, `b4je4k`) | validated (`bnp3x5`) | 2/2 | opening unvalidated; final scan failed |
| 2020 | validated (`ivrdtv`) | validated (`jrjwwl`) | 2/2 | opening canonical; final scan failed |
| 2021 | validated (`mng5mo`) | validated (`q8on8c`) | 2/2 | opening/final canonical |
| 2022 | not-scanned | not-scanned | 0/2 | opening/final canonical |
| 2023 | not-scanned | not-scanned | 0/2 | opening/final canonical |
| 2024 | validated (`1bkyp43`) | validated (`1d10tre`) | 2/2 | opening/final canonical |
| 2025 | validated (`1jh7dqs`) | validated (`1l2anes`) | 2/2 | opening/final canonical |
| 2026 | not-scanned | not-scanned | 0/2 | opening/final canonical |

Totals: de novo **11/22** benchmark IDs observed and validated; prior benchmark-conditioned census **13/22** canonical. The counts answer different design questions and must not be interpreted as a completeness regression or improvement without qualification.

## Coverage findings by season

| Season | Validated | Ambiguous | Unvalidated | Partial scan | Not scanned | Selected author |
|---|---:|---:|---:|---:|---:|---|
| 2016 | 1 | 0 | 1 | 58 | 0 | `rCricketBot` |
| 2017 | 0 | 0 | 0 | 0 | 60 | none |
| 2018 | 0 | 0 | 0 | 0 | 60 | none |
| 2019 | 55 | 1 | 4 | 0 | 0 | `CricketMatchBot` |
| 2020 | 60 | 0 | 0 | 0 | 0 | `CricketMatchBot` |
| 2021 | 20 | 0 | 22 | 18 | 0 | `CricketMatchBot` |
| 2022 | 0 | 0 | 0 | 0 | 74 | none |
| 2023 | 0 | 0 | 0 | 0 | 74 | none |
| 2024 | 36 | 0 | 13 | 22 | 3 | `CricketMatchBot` |
| 2025 | 26 | 0 | 16 | 32 | 0 | `cricket-match` |
| 2026 | 0 | 0 | 0 | 0 | 74 | none |

The 2019 opening is intentionally ambiguous: both `b4isly` (`Match Thread: CSK vs RCB #IPL2019`, author `icricketnews`) and `b4je4k` (`Match Thread: 1st Match - Chennai Super Kings v Royal Challengers Bangalore`, author `CricketMatchBot`) validated against the same date/team spine. The prototype preserves both identities instead of silently choosing a canonical thread.

## Negative results and failure modes

These are central results, not incidental implementation details:

1. **Opening-day truncation caused false negative discovery for 2022 and 2023.** Their opening probes returned exactly 100 rows. The retained first-100 payload for 2022 ends at 2022-03-26 12:20:22 UTC, while the evaluation-only benchmark creation time is 12:36:39 UTC; for 2023 the payload ends at 12:33:43 UTC while the benchmark creation time is 13:21:17 UTC. Because no continuation probe was affordable under the adopted author/month design, the opening author was not discovered and the season scan was not started. This is scan truncation, not evidence of thread absence.
2. **2017 and 2018 opening probes failed with HTTP 422** and retained body `Timeout. Maybe slow down a bit`; no opening author was discovered.
3. **2026 was not probed** because the request budget was exhausted during 2025 adaptive scans.
4. **2016 opening validated**, but both author month-scan probes failed with HTTP 422, leaving 58/60 rows partial-scan.
5. **2024 and 2025 are materially incomplete** because of exact-limit truncation, failed adaptive probes, and eventual budget exhaustion.
6. No state in this run proves that a missing thread did not exist on Reddit. Negative rows mean only that the explicit bounded scan design did not observe a validated/partial candidate.
7. The prototype produced no `missing-no-thread-observed` rows because negative coverage never had sufficiently complete scan evidence to justify that stronger state.

## Limitations

- Author-scoped month scanning is inefficient and brittle. A better future bounded design is opening/final date-only scanning with timestamp continuation for exact-100 days, while leaving non-target denominator rows explicitly not scanned. That redesign was not executed because doing so would have exceeded the session's request budget.
- Reddit/Arctic Shift `score` and `num_comments` are mutable archive-time diagnostics, not point-in-time measurements. They were used only to select an opening author.
- Cricsheet dates are date-only; validation is at UTC calendar-date granularity, not official scheduled-start-instant granularity.
- Arctic Shift inherits heterogeneous historical Reddit/Pushshift retention. Metadata completeness is not guaranteed, especially in older rows.
- The fixture spine has 726 rows for 730 structural denominator keys; missing spine rows remain explicitly not scanned rather than being filled by inference.
- Archive deletion, privacy, licensing, and retrospective-edit constraints remain unresolved. This artifact does not establish rights or ability to use comment text.

## Machine artifacts

Machine-readable artifacts are in [`reddit-thread-census-denovo-2016-2026/`](reddit-thread-census-denovo-2016-2026/). Large derived JSON/JSONL artifacts use the repository's deterministic gzip storage with `.integrity.json` sidecars; logical filenames below remain the artifact identities. Compressed derived artifacts are indexed in `docs/research/artifact-index.jsonl`.

- `summary.json` — top-level counts, benchmark evaluation, limitations
- `artifact-validation.json` — raw gzip/hash verification and benchmark-ID URL independence checks
- `http-probes.jsonl` — exact URLs, parameters, timestamps, statuses, errors, payload counts, truncation flags, raw/compressed hashes
- `raw/*.gz` — immutable content-addressed compressed response bodies, including retained failure bodies
- `fixture-spine.jsonl` — independent Cricsheet fixture rows and payload hashes
- `scan-units.jsonl` — adaptive scan windows and completion/failure/truncation states
- `author-discovery.jsonl` — opening-author selection records and rationales
- `thread-candidates.jsonl` — metadata-only parsed thread candidates; no comments or selftext ingestion
- `candidate-assessments.jsonl` — fixture-specific validation evidence/contradictions
- `coverage.jsonl` and `missingness.jsonl` — explicit per-denominator states
- `benchmark-comparison.jsonl` — evaluation-only comparison against prior benchmark IDs
- `derivation-lineage.jsonl` — exact derivation links among probes, raw artifacts, candidates, assessments, spine hashes, and coverage rows
- `denominators.json` — structural match denominators by season
