# Bounded Reddit comment-provenance pilot: IPL 2024 opening thread

**Date:** 2026-12-02  
**Scope:** one independently validated thread container, IPL 2024 league match 1, Reddit thread `1bkyp43`. This was a bounded provenance pilot, not a bulk crawl and not a season-coverage or license-clearance exercise.

## Verdict

The pilot recovered **27 comment records** from two bounded one-minute PullPush fallback windows and found **19 exact whole-second timestamp + normalized-text hash overlaps** with the frozen 2024 corpus. All 19 frozen rows inside the successful sampled windows matched a top-level archive record not flagged as edited or deleted. No frozen-only rows remained inside those two successful windows.

However, the high-quality Arctic Shift provenance path was **inconclusive because access failed**: all 23 narrow Arctic Shift comment probes returned HTTP 429. The successful PullPush rows lack archive ingestion retrieval timestamps, second-retrieval metadata, and `_meta` edit/deletion diagnostics. Therefore the overlap is evidence that specific frozen rows survive verbatim in the mirror, but it is **not sufficient evidence to treat them as verified original point-in-time text**. The frozen corpus as a whole must not be treated as point-in-time surviving text on the basis of this pilot.

## Request accounting and negative results

Exactly **25/25 targeted HTTP requests** were used:

| Source | Requests | Result |
|---|---:|---|
| Arctic Shift `comments/search` | 23 | 23 HTTP 429 `Too many requests`; zero comment payloads |
| PullPush `reddit/search/comment` | 2 | 2 HTTP 200; 27 comment payloads total |

The Arctic sequence comprised 22 distinct intended one-minute windows spaced across the match, plus one later retry of the opening window. Every response hash/status was preserved. The initial 22-probe cadence was too fast for a rate-sensitive public endpoint: adjacent request-start intervals had median 0.750 seconds, mean 0.750 seconds, minimum 0.347 seconds, and maximum 1.816 seconds. The opening-window retry 302 seconds after the initial sequence still returned HTTP 429, so the artifacts cannot distinguish a short-term cadence-triggered rate limit from broader endpoint/IP limiting. These failures are access/liveness evidence only; they are not evidence of comment absence. No further retrieval was attempted after the cap was exhausted. The offline artifact recomputation used only already-derived artifacts and made no network requests.

The two successful windows were:

- `2024-03-22T13:03:00Z` to `13:04:00Z`: 1 returned comment, response SHA-256 `d6d05d58b6db06aabefe003b42ba8649919ee2dd5946e78984bdf7ad10ab8967`
- `2024-03-22T18:03:00Z` to `18:04:00Z`: 26 returned comments, response SHA-256 `8b712c38ad74c5b810f59cb927ed29205a9dd9f0a32599901595161e433d913c`

Neither successful response hit the requested size limit of 100, so neither was flagged as potentially truncated.

## Privacy and retention boundary

Durable artifacts do **not** contain raw comment bodies, author identifiers, comment IDs, parent comment IDs, or raw response bodies. Responses were parsed transiently. Durable per-comment identity uses ephemeral HMAC-SHA256 tokens whose key was generated in process and not retained; these tokens support duplicate/ambiguity accounting inside this artifact set only and cannot be joined to future runs.

Schema field names such as `author` or `body` may appear in `schema_fields` because they are schema-drift evidence, not author or content values. The offline privacy scan found no forbidden payload keys in the derived artifacts and found no `raw/` response directory.

## Frozen-corpus comparison

Comparison key: exact whole-second UTC timestamp plus SHA-256 of Unicode-NFKC, whitespace-folded normalized text. Frozen naive wall times were interpreted as fixed UTC+05:30 for comparison. The control that incorrectly interprets those naive wall times as UTC produced **zero** overlaps, confirming that timezone handling materially affects the result rather than being assumed silently.

Because the frozen extraction path iterated top-level comments, top-level archive rows are the primary comparison population. “Clean” here means not flagged as edited or deleted/removed, body present, and `created_utc` present; missing archive retrieval metadata is separately quarantined rather than silently treated as a text mismatch.

| Measure | Count |
|---|---:|
| Frozen rows total | 12,118 |
| Frozen rows inside the two successful sampled windows | 19 |
| Frozen rows outside successful sample windows | 12,099 |
| Frozen rows matching clean top-level archive rows | 19 |
| Frozen-only rows inside successful sample windows | 0 |
| Exact overlap keys, any archive row | 19 |
| Exact overlap keys, top-level archive rows | 19 |
| Exact overlap keys, clean top-level archive rows | 19 |
| Overlap groups with duplicates/ambiguity | 0 |
| Archive rows recovered | 27 |
| Archive top-level rows | 21 |
| Archive reply rows | 6 |
| Archive-only rows, all rows | 8 |
| Archive-only rows, top-level | 2 |
| Archive-only rows, clean top-level | 2 |

The eight archive-only rows comprise six replies plus two top-level rows without a frozen exact timestamp/hash match. Because only two one-minute slices were successfully recovered, “archive-only” is a property of this bounded sample, not a thread-level measure.

## Edit, deletion, schema, score, and retrieval diagnostics

| Diagnostic | Result |
|---|---:|
| Edited records | 0 |
| Deleted/removed records | 1 |
| Records excluded for deleted/removed marker | 1 |
| Records quarantined for missing archive retrieval time | 27 |
| Records with `_meta` absent | 27 |
| Records with first retrieval time present | 0 |
| Records with second retrieval time present | 0 |
| Retrieval-lag distribution | count 0; no min/median/max available |
| Archive rows with `score` field | 27 |

Observed mutable score diagnostics were 1 for 12 rows, 2 for 8 rows, 3 for 5 rows, and 4 for 2 rows. These are retrieval/mirror-time diagnostics only and are not point-in-time vote weights. VADER polarity was computed per record; observed compound values ranged from -0.886 to 0.757, but those values are provenance diagnostics rather than validated trading features.

The one deleted/removed record did not participate in clean overlap. None of the 19 overlapping rows was flagged as edited or deleted. Nevertheless, all 19 overlapping clean rows were missing archive ingestion retrieval metadata, so overlap quality is mirror-survival evidence rather than high-quality archival capture evidence.

## Point-in-time interpretation

The exact overlap supports a narrow statement: **19 specific frozen rows have exact text surviving in PullPush at the same whole-second creation timestamp.** It does not support the stronger claims that:

- those rows are certainly original unedited point-in-time text;
- unmatched rows were deleted, absent, or never posted;
- the frozen corpus is complete;
- PullPush or Arctic Shift has complete thread coverage;
- any season-level sentiment denominator exists.

Accordingly, frozen rows **cannot yet be treated as point-in-time surviving text**. At most, the 19 exact overlaps not flagged as edited can be treated as mirror-surviving text with unresolved capture-time provenance.

## Machine artifacts

All machine artifacts are under `docs/research/reddit-comment-provenance-pilot-2024-opening/`, outside frozen `data/`, `archive/`, and `examples/`. JSON/JSONL artifacts are deterministic gzip files with `.integrity.json` sidecars and are indexed in `docs/research/artifact-index.jsonl`.

- `validated-thread-reference.json.gz` — privacy-minimized de novo thread validation reference
- `http-probes.jsonl.gz` — all 25 exact probe URLs, timestamps, statuses, errors, response hashes, sizes, truncation flags, and endpoint/source identity
- `comment-provenance-records.jsonl.gz` — 27 privacy-minimized per-comment provenance records
- `frozen-comparison-rows.jsonl.gz` — 12,118 hash-only frozen-row comparison outcomes
- `overlap-groups.jsonl.gz` — 19 exact overlap keys with multiplicity/ambiguity accounting
- `summary.json.gz` — machine summary and limitations
- `artifact-validation.json.gz` — offline compressed-artifact and privacy-validation result

Offline validation at generation time found 6/6 derived output artifacts valid, no forbidden privacy keys, no raw response directory, and no validation errors. The repository artifact index subsequently verified **56/56** compressed artifact entries, including the compressed validation artifact.

## Limitations

1. The pilot samples bounded slices of one validated thread; it is not thread-complete and establishes no season coverage denominator.
2. Arctic Shift HTTP 429 failures make the preferred high-quality retrieval-lag comparison unavailable. They are preserved as negative access results, not treated as absence.
3. PullPush fallback rows lack archive ingestion retrieval timestamps, second-retrieval metadata, and `_meta` edit/deletion diagnostics. Their schema is therefore materially weaker than the 2024 Arctic Shift path described in the source audit.
4. Raw response bytes are intentionally not committed for privacy/deletion minimization. Response SHA-256 values bind what was retrieved, but byte-level independent audit requires a fresh equivalent retrieval rather than a repository-local raw artifact.
5. Endpoint window boundary inclusivity is not assumed; intended half-open UTC windows define comparison denominators.
6. Frozen timestamps are naive wall times. The fixed UTC+05:30 interpretation is an explicit comparison derivation, not newly discovered source metadata.
7. HMAC comment tokens are not joinable across runs because the key is deliberately not retained.
8. Mutable scores are retrieval/mirror-time diagnostics only and are never point-in-time vote weights.
9. This artifact does not resolve Reddit licensing, deletion-compliance, or user-content retention requirements.
