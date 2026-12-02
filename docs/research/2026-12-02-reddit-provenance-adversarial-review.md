# Reddit provenance adversarial review — de novo census and comment pilot

Date: 2026-12-02  
Reviewed base: `origin/devin/1796187718-research-foundation` at `b250d9bdb1e0479b3173b5474a76bf37cf251455`  
Reviewer branch: `devin/1796248391-reddit-provenance-adversarial-review`  
External evidence calls: none. Review, validation, and tests were offline.

## Bottom line

I did not invalidate the two central positive numerical claims as **internally reported**:

- the de novo census contains 200 validated thread assessments across 198 unique fixture rows, including the two additional ambiguous-opening threads; and
- the comment pilot contains 27 derived records and 19 exact `(whole-second UTC timestamp, NFKC/whitespace-normalized text SHA-256)` overlap keys.

However, the comment pilot's positive overlap evidence is much weaker as provenance than the artifacts first suggest: the archive response bytes were deliberately transient, the committed artifact set is not reconstructible by the current CLI contract, and the record-level transformation cannot be independently replayed. That is a construct-validity/provenance limitation, not an arithmetic contradiction.

I found four unambiguous implementation correctness bugs and fixed them with regression tests:

1. candidate-assessment `derivation_id` values did not join to `derivation-lineage` records;
2. failed comment probes skipped request pacing, plausibly amplifying Arctic Shift HTTP 429 cascades;
3. response comments provably outside the intended half-open probe window were still converted into provenance records;
4. `CommentRetrievalProbe.endpoint_kind` had a stale default inconsistent with its default Arctic source.

No frozen data, prior research artifact, `README.md`, or `docs/research/RESEARCH_LEDGER.md` was edited.

## Severity-ranked findings

| ID | Severity | Type | Finding |
|---|---:|---|---|
| R1 | High | Construct validity / provenance | Comment overlap counts are internally consistent but not independently reproducible from committed artifacts because archive response bytes are absent and the committed pilot output is not reconstructible under the current CLI contract. |
| R2 | Medium | Correctness, fixed | Candidate-assessment derivation joins were broken in the committed census artifact: all 449 assessment-level `derivation_id` values were absent from `derivation-lineage`. |
| R3 | Medium | Correctness, fixed | The comment pilot skipped pacing after failed probes, so rapid repeated failures may have contributed to the 23/23 Arctic HTTP 429 outcome and weaken interpretation of archive unavailability. |
| R4 | Medium | Numerical framing / scan semantics | Census coverage states are precedence labels, not orthogonal scan-completeness labels: 205 rows have at least one incomplete leaf scan when validated/unvalidated positive rows are included, not only the 130 rows whose final state is `partial-scan`. |
| R5 | Medium | Accounting | De novo machine-readable request accounting mixes measurement units and reports `requests_attempted=56` against `request_budget_maximum=55`. |
| R6 | Medium | Privacy/construct validity | “Privacy-preserving” is stronger than the static artifacts support: unkeyed text hashes plus lengths and timestamps are guessable for low-entropy comments, while HMAC key ephemerality and same-key continuity cannot be verified after the fact. |
| R7 | Low/medium | Correctness, fixed | Comments outside the intended probe window were not filtered before derivation, and the probe endpoint-kind default/committed metadata was inconsistent. No current numerical claim changes. |
| R8 | Low | Reproducibility wording | “Exact response bytes” are exact **decoded** response-body bytes retained by the client, not necessarily exact wire bytes; artifact validation verifies logical payload integrity, not transport-byte fidelity. |

### R1 — Comment overlap is not independently reproducible from committed artifacts

Severity: high as provenance/construct validity; no numerical contradiction found.

The comment pilot intentionally discards response bodies and stores only response hashes, sizes, status codes, and URLs. That is a defensible privacy/licensing tradeoff, but it has a hard audit consequence: a later reviewer cannot re-parse the exact returned JSON or test alternate normalization/population rules against the original archive response. The committed artifacts prove internal consistency of the derived outputs; they do not independently prove that those outputs were the only faithful transformation of the source response.

The reproducibility gap is concrete, not hypothetical:

- the current CLI supports only Arctic Shift (`arctic`) or PullPush (`pullpush`) probes;
- the committed summary reports `prior_probe_count=25` and `newly_planned_probe_count=0`;
- the same summary mixes 23 Arctic probes with 2 PullPush probes;
- therefore the committed mixed-endpoint artifact cannot have been produced by one ordinary current CLI invocation that planned zero additional probes.

This is consistent with manual or multi-stage assembly, but no invocation manifest, dependency lock reference, exact command, or assembly script is committed in the pilot directory. The exact HMAC key is deliberately absent. Consequently the artifacts are auditable for internal consistency, not end-to-end reproducible provenance.

This does **not** invalidate the 19-overlap count. I recomputed the frozen comparison rows, overlap keys, duplicate checks, and population counts from committed artifacts and frozen `data/chunks/1.json`; they agree. The limitation is that the archive-side inputs cannot be independently reconstructed.

### R2 — Candidate-assessment derivation joins were broken

Severity: medium for machine-readable provenance; no numerical effect.

Every committed `CandidateAssessment` has a `derivation_id`, but none of the 449 values appears as a `derivation_id` in `derivation-lineage.jsonl.gz`. I verified:

- lineage rows: 1,179;
- unique lineage derivation IDs: 1,179;
- candidate-assessment lineage rows: 449;
- assessment objects whose own `derivation_id` joined to a lineage row: **0 of 449**.

Other joins were intact: coverage derivation IDs, candidate artifact references, candidate probe references, probe inputs, and spine hashes all resolved. This isolated break weakened exactly the machine-readable evidence chain from fixture spine + raw thread payload to validation outcome.

Regression fix on this branch: assessment derivation IDs now use the same deterministic lineage-ID construction as the emitted `DerivationLineageRecord`, and a test asserts every generated assessment joins to lineage. The committed census artifacts were not rewritten, so the defect remains visible in the evidence under review; the fix is forward-looking.

### R3 — Failed comment probes skipped request pacing

Severity: medium for interpreting archive-availability evidence; no effect on the 19 overlap arithmetic.

The original control flow slept only after successful probes. A failed probe hit `continue` before the pacing call. In the committed pilot, all 23 Arctic probes failed with HTTP 429; the first two were about 0.095 seconds apart and 20 later Arctic probes were about 0.007 seconds apart. Those cadences are consistent with the missing failure-path delay and are far below the intended 8-second spacing.

This does not prove Arctic Shift would have succeeded with correct pacing. It does mean the 23/23 failure block is partly self-inflicted or at least not a clean measurement of endpoint availability. The report's broad conclusion that endpoint availability cannot be distinguished remains correct, but the implementation defect should be explicit.

Regression fix on this branch: spacing now occurs after every probe when another probe will be attempted, including failures; a regression test uses two HTTP 429 responses and verifies one pacing call.

### R4 — Coverage states are precedence labels; scan completeness is broader than `partial-scan`

Severity: medium for numerical framing; positive validation counts are not contradicted.

The report presents mutually exclusive coverage states. Those are valid as precedence labels: a validated or unvalidated candidate outranks `partial-scan`. But they are not a complete measure of scan completeness. Recomputing leaf scan-unit statuses from the committed artifacts gives:

- 130 rows with final state `partial-scan`;
- 56 rows with final state `unvalidated-match-thread-candidates` and at least one non-complete leaf scan status;
- 19 rows with final state `validated-thread-observed` and at least one non-complete leaf scan status;
- total rows with at least one non-complete leaf scan status: **205**.

Thus “130 partial scans” is correct only for rows whose final precedence state is `partial-scan`; it is not the total number of fixtures with incomplete scan evidence. The human report does not clearly state this distinction.

Opening-scan truncation is also broader than the 2022/2023-focused caveat can imply. Every successful opening probe returned exactly the 100-item cap, including 2016, 2019, 2020, 2021, 2024, and 2025. Exact-100 responses are disclosed as scan units, but author selection is therefore non-exhaustive in every discovered season, not just the two unscanned seasons.

None of this invalidates positive validated threads: a thread directly returned with exact date/team evidence remains positive evidence even if the broader scan is incomplete. It does mean negative space and season-coverage comparisons are conditional, author-scoped, and truncation-limited.

### R5 — De novo request accounting mixes units and exceeds its own budget field

Severity: medium for machine accounting; no coverage arithmetic effect.

The machine summary reports:

- `request_budget_maximum=55`;
- `requests_attempted=56`;
- `reddit_requests_attempted=54`;
- `spine_requests_attempted=2`.

There are 56 recorded probe rows: 54 Reddit/Arctic probes, one scripted Cricsheet transport retrieval, and one registered browser/manual spine retrieval. The `55` budget constrains transport-client requests but not the external browser/manual registration. Adding that external operation into `requests_attempted` while comparing it with the transport-only budget mixes operation-equivalents with transport requests.

The human report uses careful “operation-equivalents” language, but the machine field names do not. This is not evidence of hidden network calls; it is a schema/accounting defect. I did not apply a code fix because the least disruptive correction requires a schema naming/semantics decision rather than an unambiguous one-line bug fix.

### R6 — Privacy language is stronger than the committed artifact can prove

Severity: medium as a privacy/construct-validity limitation; no accidental raw-text leak was found.

The artifact contains no raw comment bodies, authors, permalinks, or comment IDs. Structured scans found no forbidden raw-text keys and no exact frozen body scalar values of length greater than one embedded in committed JSON artifacts. That is a good negative result.

Nevertheless, “privacy-preserving” should not be read as a proof of non-reversibility:

- `text_sha256` and `normalized_text_sha256` are unkeyed hashes;
- the artifacts also expose exact timestamps, text lengths, normalized lengths, parent relationship, score, and VADER scores;
- low-entropy or short comments can be dictionary/guessing attacked against those hashes;
- the shortest committed archive-only rows have text lengths as low as 9 characters;
- HMAC tokens protect cross-record linkage only if the key was generated as claimed, used consistently, and destroyed; the static artifact cannot independently prove any of those facts;
- because the committed summary indicates prior/manual assembly, same-key continuity across the original generation cannot be fully verified.

This is not a claim that raw text is recoverable or leaked. It is a limitation on the strength of the privacy guarantee. Frozen overlapping comments are already public in the frozen corpus, but archive-only comment hashes are new potentially attackable artifacts.

### R7 — Window filtering and endpoint-kind metadata defects fixed

Severity: low/medium correctness; no current numerical claim changes.

The original comment-pilot loop derived records for every payload returned by a successful response. It did not drop payloads whose parsed `created_utc` was outside the intended half-open `[window_start, window_end)` interval. In the committed PullPush responses all 27/27 derived records are inside their intended windows, so this defect did not change the current counts. It is still an unambiguous future correctness bug because archive endpoints can return boundary or ordering anomalies.

Regression fix on this branch: payloads with parseable timestamps outside the intended half-open window are not converted into comment-provenance records. A regression test verifies an exact `window_end` payload is excluded.

`CommentRetrievalProbe.endpoint_kind` also defaulted to `reddit-comments-search` while its default source was Arctic Shift. All 23 Arctic probes in the committed artifact carry the stale literal `reddit-comments-search`, even though their URLs are unambiguously Arctic Shift. The two PullPush probes use the correct `pullpush-comments-search`. I fixed the default to `arctic-shift-comments-search` and added a regression test. The committed artifact metadata was not rewritten.

### R8 — “Exact response bytes” means decoded logical body bytes

Severity: low reproducibility/wording limitation.

The census stores `httpx.Response.content` as the raw artifact payload. In HTTP client semantics this is the decoded response body content exposed by the client, not a guarantee of exact compressed wire bytes. Response headers and content-encoding metadata are not retained. The SHA-256 chain is therefore an exact chain over the logical decoded payload bytes as parsed by the client, not necessarily over transport framing or compressed wire representation.

This does not weaken internal artifact validation: hashes, byte sizes, compression, candidate references, and decoded JSON all validate. It does narrow what “raw response bytes” and “independent re-parse” mean. An auditor can reparse the retained decoded body, but cannot audit transport encoding, headers, or exact wire bytes.

## Explicit negative audits

These are active attempts to invalidate the positive claims that did **not** find a numerical defect.

### De novo thread census

1. **Denominator arithmetic:** the structural denominator is 730 rows: 60 per season for 2016-2021 and 74 per season for 2022-2026. Fixture-spine rows are 726 because 2022-2026 include four no-result abandonment rows with missing league ordinal numbers. Coverage state counts exactly sum to 730.
2. **State-count consistency:** coverage states recompute as 198 validated, 1 ambiguous, 56 unvalidated, 130 partial-scan, 345 not-scanned, 0 missing, and 0 scan-failed. Scan-unit references and per-row scan-status counts are internally consistent.
3. **Validated join invariant:** all 200 validated assessments have exact fixture date evidence, exact team-pair evidence, and none of the hard contradiction markers. The 200 consist of 198 primary validated rows plus the two ambiguous 2019 opening threads.
4. **Team/date uniqueness:** every spine row has exactly two distinct canonical teams; no duplicate `(UTC date, unordered canonical team pair)` key exists in the reviewed spine. This removes the strongest simple collision route for false-positive joins in this artifact.
5. **Canonical-team mapping:** canonicalization handles observed IPL aliases including Royal Challengers Bangalore/Bengaluru, Delhi Daredevils/Capitals, Punjab Kings/Kings XI Punjab, and defunct franchises. I did not find a validated row whose normalized title teams mismatched the spine teams.
6. **Timezone-boundary negative control:** validated thread creation times span about 08:05-14:19 UTC. None is within two hours of a UTC date boundary, so the observed validated date joins are not plausibly explained by local/UTC boundary conversion errors. Date-only UTC semantics remain a construct limitation, not an observed numerical defect.
7. **Benchmark-ID independence:** no benchmark thread ID appears in de novo discovery URLs or query parameters. Recomputing benchmark comparison gives 22 benchmark rows and 11 rows whose benchmark thread ID was both observed in de novo output and validated. This supports independence of the discovery input, subject to the row-scope limitation below.
8. **Raw artifact integrity:** 42 unique raw artifacts referenced by census probes all exist and validate by SHA-256/content addressing. There are 43 raw files; the one extra file is the disclosed orphan 2023 probe. No contradiction of the hash chain was found.
9. **Payload minimization:** retained raw Reddit post objects use only the requested field subsets. I found no comment-body keys, `selftext`, or nested comment arrays in census thread objects.
10. **Candidate traceability:** candidate scalar fields and payload hashes match the referenced raw response objects; no scalar mismatches were found.
11. **Compressed census artifacts:** all nine compressed census artifact-validation checks pass. Offline loading of compressed coverage/candidate artifacts succeeds.
12. **Ambiguous duplicate treatment:** both 2019 opening threads are preserved. The higher-comment `CricketMatchBot` thread is selected for author discovery, while the earlier lower-comment `icricketnews` thread remains an ambiguous validated candidate rather than being deleted or silently promoted.

### Comment provenance pilot

13. **Frozen parsing reproduction:** filtering `data/chunks/1.json` by `post_id == t3_1bkyp43` and interpreting naive timestamps as fixed UTC+05:30 exactly reproduces 11,620 thread comments, 21 successful-window rows, 19 overlap keys, and the archived UTC timestamps.
14. **Timezone control:** interpreting the same naive frozen timestamps as UTC produces zero overlap keys. The zero control is consistent with the intended UTC+05:30 interpretation and inconsistent with a naive-UTC interpretation.
15. **Exact-second keys:** all comparison keys use integer whole-second UTC timestamps; no fractional timestamp component enters the key. I found no evidence of millisecond normalization error.
16. **Window containment:** all 27/27 derived comment records fall inside their intended PullPush probe windows. No current payload lies outside the requested intervals.
17. **Duplicate accounting:** committed artifacts report and recompute as 27 records, 19 overlap keys, zero frozen duplicate keys, zero archive duplicate keys, and zero duplicate keyed comment tokens.
18. **Population counts:** the derived population is 21 top-level records and 6 replies. Overlap consists of 19/21 top-level records and 0/6 replies. This is accurately represented as a top-level-biased pilot, not full-thread coverage.
19. **NFKC collision audit:** across all 12,118 frozen rows for the thread, 1,142 raw texts change under NFKC/whitespace normalization, but I found no collision in which distinct frozen raw texts normalize to the same string. Among the 19 overlapping frozen rows, none changes under normalization.
20. **Mirror timing internal consistency:** PullPush-created timestamps match frozen timestamps exactly at whole-second resolution for overlapping rows. This supports internal consistency but does not establish original point-in-time Reddit text.
21. **No observed forbidden keys:** committed comment artifacts contain no `body`, `author`, `permalink`, or comment-ID fields in derived rows. There is no committed raw response directory.
22. **No observed embedded frozen body leakage:** a structured scalar-value scan found no exact frozen raw comment body of length greater than one embedded as a string anywhere in the committed comment-pilot artifacts.
23. **Thread-reference join:** the validated thread reference resolves offline through compressed census coverage/candidate artifacts and matches thread `1bkyp43`, its candidate payload hash, probe lineage, and spine hash.
24. **Compressed comment artifacts:** all six compressed comment-pilot artifact-validation checks pass.

## Remaining construct-validity limitations

These limitations matter even where no arithmetic defect was found.

1. **Positive thread validation is container validation, not comment-truth validation.** Exact date/team/no-contradiction evidence strongly supports that a validated Reddit object is the corresponding match-thread container. It does not prove that comments inside the container concern the match, were present at match time, or represent fan sentiment.
2. **Census coverage is author-scoped and archive-conditioned.** Author selection is outcome-dependent: it chooses the highest-comment exact opening candidate. The ambiguous 2019 manual thread shows why this is useful, but a different outcome could select the wrong author for season-wide scanning. Opening scans hitting exactly 100 items in every successful season further limit completeness.
3. **Benchmark row scope is global, not fixture-scoped.** `benchmark_thread_observed` checks whether the benchmark thread ID appeared anywhere in de novo output; `benchmark_thread_validated` checks whether that thread was validated against any fixture. In current artifacts the 11/22 result is numerically correct because validated thread/fixture identity is unique, but the fields are not strict per-target-row joins. This is a latent semantic limitation, not a current numerical error.
4. **Date-only fixture evidence is coarse.** The spine uses UTC calendar dates rather than independently verified scheduled start times. The exact date/team pair is unique in this corpus, but this would not generalize to doubleheaders or same-day repeat fixtures.
5. **Comment overlap is mirror-survival evidence.** PullPush rows lack robust original retrieval metadata and do not prove the text as it existed at the original match time. Equality of normalized current mirror text and frozen extractor text supports continuity/survival, not original point-in-time authorship or unedited status.
6. **Normalization evidence is asymmetric.** NFKC/whitespace normalization caused no collisions in the frozen corpus and no transformation in the 19 overlapping frozen rows, but the archive raw text is unavailable. Therefore I cannot determine whether normalization changed archive-side overlapping comments. The overlap count is exactly a normalized-equality count, not a verbatim raw-text equality count.
7. **Deletion/edit semantics remain unresolved.** The comparison includes archive rows with deleted/removed markers and uses as-of-archive-retrieval scores. VADER recomputation is deterministic but not evidence of original score or visibility.
8. **Compressed artifact index is scoped.** The offline index validation covered 56 indexed compressed artifacts and passed 56/56. It is not a proof that every compressed artifact anywhere in the repository is indexed, nor a substitute for content validation of each artifact family.
9. **No external validation was performed.** This review does not validate current Arctic Shift/PullPush availability, Reddit licensing/deletion status, Cricsheet upstream correctness, or whether the frozen extractor faithfully captured Reddit at collection time.

## Regression fixes on this branch

- `src/ipl_sentiment_trading/provenance/reddit_denovo_census.py`: candidate-assessment derivation IDs now join deterministically to emitted lineage records.
- `tests/test_reddit_denovo_census.py`: regression assertion that generated assessment derivation IDs exist in lineage output.
- `src/ipl_sentiment_trading/provenance/reddit_comment_provenance.py`: pacing no longer skips failed probes; out-of-window payloads are excluded before derivation; the default endpoint kind matches the default Arctic source.
- `tests/test_reddit_comment_provenance.py`: regression tests for failure-path pacing, exact half-open-window exclusion, and endpoint-kind default.

These fixes do not rewrite committed evidence artifacts and do not change any reviewed numerical claim.

## Validation performed on this branch

- `.venv/bin/ruff check src tests` — passed.
- Fully offline `.venv/bin/pytest -q` — **290 passed in 115.31s**.
- Targeted offline provenance tests — 13 passed.
- Compressed artifact index validation — 56 entries, 56 valid, `valid=true`, `offline_only=true`.
- Census artifact validation — 9/9 compressed checks passed.
- Comment-pilot artifact validation — 6/6 compressed checks passed.

## Conclusion

The strongest defensible reading is narrower than “independent end-to-end proof,” but stronger than mere assertion:

- the de novo census's validated thread-container count is internally well supported by unique date/team joins, immutable decoded response bodies, candidate references, and benchmark-ID-independent discovery URLs;
- its negative coverage space remains author-scoped, truncation-limited, and incompletely scanned;
- the comment pilot's overlap count is internally reproducible from committed derived artifacts and the frozen corpus, but archive-side response parsing is not independently replayable;
- overlap wording should remain exact about normalization and mirror provenance: these are exact whole-second plus NFKC/whitespace-normalized text matches in a surviving mirror, not proof of verbatim original point-in-time Reddit text.
