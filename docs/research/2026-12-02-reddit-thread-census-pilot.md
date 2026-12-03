# Reddit/Arctic Shift thread-census pilot report

Date: 2026-12-02. Implementation: `src/ipl_sentiment_trading/provenance/reddit_census.py`. Machine-readable outputs: `docs/research/reddit-thread-census-pilot/`.

## Scope

This pilot implements the first step recommended by the Reddit provenance audit: fixture/thread coverage census before sentiment modeling. It covers opening and final benchmark targets for IPL 2016, 2021, and 2024, embedded in Cricsheet-style structural denominators for those seasons. It does **not** ingest comments or model sentiment.

The final preserved live run attempted 6 targeted Arctic Shift `posts/search` requests, all in narrow windows, with `limit=100` and no retries. Exact endpoints, retrieval timestamps, HTTP statuses, byte counts, and SHA-256 response hashes are in `reddit-thread-census-probes.jsonl`. Including superseded implementation/debug probes and three initial field-schema probes, total Arctic Shift API use remained 27 requests, below the 60-request cap; only the final preserved run is evidence for the results below.

## Coverage result

The structural denominator for the three pilot seasons contains 194 matches. 188 rows are explicitly `not-scanned`; this is a pilot boundary, not evidence of absence.

| Season | Target | Final state | Benchmark thread | Result |
|---:|---|---|---|---|
| 2016 | opening | `unvalidated-match-thread-candidates` | `4e1916` | Benchmark observed, but no canonical identity selected. Legacy title lacks `1st Match`; team/start fixture spine is absent. |
| 2016 | final | `unvalidated-match-thread-candidates` | `4lkfmh` | Benchmark observed with duplicate/alternate `4lkhuk`; selection suppressed because legacy-title heterogeneity cannot be resolved without team/start validation. |
| 2021 | opening | `canonical-thread-observed` | `mng5mo` | Benchmark rediscovered. |
| 2021 | final | `canonical-thread-observed` | `q8on8c` | Benchmark rediscovered; non-IPL Denmark/Italy thread rejected as not plausible IPL evidence. |
| 2024 | opening | `canonical-thread-observed` | `1bkyp43` | Benchmark rediscovered. |
| 2024 | final | `scan-failed` | `1d10tre` | Arctic Shift returned HTTP 422 `Timeout. Maybe slow down a bit`; no thread inference made. |

Final-run counts: 5 HTTP 200 probes, 1 HTTP 422 probe, 7 Match Thread candidate rows, 194 coverage rows, and 194 missingness rows. Benchmarks: 3 rediscovered as canonical, 2 observed but unvalidated, 1 unresolved by scan failure. No candidate or missingness row was fabricated.

## Schema and provenance observations

- Final-run candidate retrieval fields: 6 `retrieved_on`, 1 missing. No live `retrieved_utc` value was observed. Offline mocked tests verify that both `retrieved_on` and `retrieved_utc` normalize without discarding the original field name.
- Arctic Shift rejects `retrieved_utc` as a selectable field in `fields`; the implementation requests only documented valid fields. This limits direct validation of older retrieval-schema heterogeneity through field-selected post scans.
- The 2016 candidates show multi-week retrieval lag: approximately 38.5 days for `4e1916` and 22.8 days for `4lkfmh`. The 2024 opening candidate showed a 16-second retrieval lag. These are thread-object retrieval lags, not comment provenance.
- The 2016 final exposes canonical-thread ambiguity: the audit benchmark `4lkfmh` has 3,400 mutable archived comments but an incomplete legacy title (`To Be Decided`), while `4lkhuk` has an explicit `Final` title but only 3 archived comments and a deleted author. The implementation now preserves both and refuses to invent a canonical selection in the absence of an independently verified team/start spine.

## Bias and validity limitations

1. This is not a full-season census: 188 of 194 denominator rows were deliberately not scanned.
2. Scan windows are benchmark-derived pilot parameters, not independently verified scheduled-start windows.
3. Benchmark thread IDs come from the prior audit and are evaluation labels, not independent proof of canonical identity.
4. r/Cricket commenters are a self-selected English-speaking Reddit population, not IPL viewers or bettors generally.
5. Thread discovery excludes team subreddits, post-match threads, private/quarantined spaces, deleted-before-crawl content, and non-Reddit crowds.
6. Mutable `num_comments` and `score` are archive-time diagnostics only. They are not denominators, point-in-time votes, or trading weights.
7. Late pre-2023 retrieval creates survivorship and pre-crawl edit blind spots; immediate moderation removals may never appear.
8. Successful thread discovery does not imply comment coverage, complete paging, usable text quality, or accurate ball-time alignment.
9. Cricsheet supplies structural match keys and season denominators here, but no per-delivery wall-clock times.

## Licensing, retention, and deletion limitations

Reddit user content remains subject to Reddit terms and user deletion rights. Arctic Shift/PullShift-style redistribution does not itself clear licensing or deletion obligations, and the audit found no Arctic dataset license. This pilot writes post metadata, exact endpoints, hashes, and retrieval timestamps, but does not persist raw response bodies, comment bodies, comment authors, or sentiment text. Long-term storage of any future raw Reddit corpus requires separate legal/compliance review and a deletion lifecycle.

## Exactly what remains unverified

- A complete fixture spine with independently verified date, teams, stage, venue, and scheduled start instant for all 2016-2026 matches.
- Thread discovery for every league/playoff match in every season; only 6 opening/final targets in 3 seasons were probed.
- Whether the suppressed 2016 opening/final benchmark threads should be canonical after team/start validation and duplicate-thread audit.
- Comment retrieval, slicing, pagination, tree expansion, timeouts, retrieval-lag distributions, deletion/edit fractions, and empty-interval rates.
- Whether Arctic responses are complete within even the successful narrow windows; a returned list is not a denominator.
- Historical team-name normalization beyond the pilot alias examples.
- Licensing/deletion compliance for any durable raw Reddit corpus.
- All odds, sentiment modeling, ball-by-ball alignment, and point-in-time trading feature construction.

## Offline verification

`tests/test_reddit_census.py` uses `httpx.MockTransport` only. It covers exact-URL/hash provenance, hard request budgets, schema heterogeneity, team aliases, final-stage matching, legacy-title suppression, HTTP 422 scan failure, empty scans, denominator expansion, and output writing.
