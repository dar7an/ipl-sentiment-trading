# IPL Reddit sentiment provenance audit (2016-2026)

Audit date: 2026-12-02. Scope: research-only; no repository code changed, no PR opened, no paid API called. Endpoint observations are from this VM on that date and are point-in-time evidence, not availability guarantees.

## Verdict

Timestamped IPL crowd sentiment **can be partially reconstructed from Reddit match-thread comments, but not uniformly with adequate provenance across all eleven seasons**.

- `created_utc` is a usable server-side comment creation timestamp. Surviving comments can therefore be ordered into match-time intervals.
- The historical archive does **not** provide point-in-time upvotes, complete deletion/edit history, or a trustworthy denominator of all comments ever posted.
- For 2016-2023, sampled IPL opening-match comments were often archived weeks or months after creation. Their text timestamps are still useful, but early deletions and pre-crawl edits are unrecoverable, and scores are heavily retrospective.
- For 2024-2026, Arctic Shift samples were archived within seconds and carry 36-hour second-retrieval metadata. Text timing provenance is materially better, although scores remain non-point-in-time and deletion compliance remains unresolved.
- Thread discovery is feasible in r/Cricket using narrow time-window post scans, but the canonical thread author changes by era and 2017 is mixed manual/bot. A per-match audit is mandatory; no full 60/74-match season census should be assumed from the opening/final probes in this report.

Bottom line: proceed only with an evidence-preserving, unweighted-text-first ingestion design. Do not treat score-weighted sentiment as a point-in-time trading feature, and do not claim complete coverage for any season until every match thread and retrieval-lag/deletion distribution has been audited.

## Existing repository corpus provenance

The audited repository state was commit `3c43ae79e3f4d87da533de827864fb0e84e71e53`.

- `archive/README.md` says `data_collection/` is a 2024 scraping/trimming/chunking experiment and is **not** how `data/chunks` was produced; `data/chunks`, `data/balls`, and `data/odds` are a frozen research record.
- Sample objects in `data/chunks/1.json` contain only `timestamp`, `comment`, and `upvotes`; they lack comment IDs, thread IDs, permalinks, authors, retrieval timestamps, edit/deletion flags, source query metadata, and schema/version information.
- `archive/data_collection/reddit/extractor/threads.ipynb` used PRAW after the fact with `comment_sort='old'`, `replace_more(limit=None)`, and mutable `score`; it iterated top-level comments rather than a complete provenance-preserving tree export.

Therefore the existing corpus cannot be audited back to immutable Reddit evidence, and `upvotes` must not be interpreted as point-in-time vote weight. Expansion should create a new provenance-preserving evidence layer rather than pretending the frozen chunks satisfy archival standards.

## Exact endpoint and source evidence

### Arctic Shift

| Evidence | Exact URL | Observed result |
|---|---|---|
| Project/readme | https://github.com/ArthurHeitmann/arctic_shift | HTTP 200. Says data are available through dumps, a limited API, and web interface. |
| Data modification notes | https://github.com/ArthurHeitmann/arctic_shift/blob/master/file_content_explanations.md | HTTP 200. All data reportedly retrieved through the official Reddit API; private/quarantined subreddits excluded. Pushshift dumps through 2023-03 are explicitly excluded from the later modification rules. |
| API docs | https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md | HTTP 200. “No uptime or performance guarantees”; dynamic rate limiting; keyword search can time out; massive jobs should use monthly dumps. |
| Maintainer answer on ingestion | https://github.com/ArthurHeitmann/arctic_shift/issues/21 | HTTP 200. Maintainer says data through 2023-03 are from Pushshift; newer data are self-archived once shortly after creation and again 36 hours later. |
| Maintainer answer on rescans/compliance | https://github.com/ArthurHeitmann/arctic_shift/issues/39 | HTTP 200. Maintainer says post-March-2023 Arctic data are archived within seconds, updated after 1.5 days, original text is preserved, immediate AutoModerator removals are not visible, and “100% compliant” use would require collecting the data yourself. |
| Status endpoint | https://status.arctic-shift.photon-reddit.com/api | HTTP 200. At test time: `api.isAvailable=true`, archiver available, recent post/comment timestamps present. |
| 2024 thread lookup | https://arctic-shift.photon-reddit.com/api/posts/ids?ids=1bkyp43 | HTTP 200. Thread `1bkyp43` was created at Unix `1711112526`; returned object had `retrieved_on=1711112542` and `num_comments=16746`. The mutable count is not an archive denominator. |
| 2024 small-thread comment tree | https://arctic-shift.photon-reddit.com/api/comments/tree?link_id=t3_1bkyq3e&limit=3 | HTTP 200. Sample comments showed `created_utc`, `retrieved_on` about 13-16 seconds later, and `_meta.retrieved_2nd_on`. |
| Large-thread unbounded comment search | https://arctic-shift.photon-reddit.com/api/comments/search?link_id=t3_1bkyp43&limit=3&sort=asc | HTTP 422, body `{"data":null,"error":"Timeout. Maybe slow down a bit"}`. |
| Large-thread narrow-window comment search | https://arctic-shift.photon-reddit.com/api/comments/search?link_id=1bkyp43&after=2024-03-22+13%3A02%3A00&before=2024-03-22+13%3A10%3A00&limit=3&sort=asc | HTTP 200. Three comments returned; creation-to-first-retrieval lags were 14, 14, and 15 seconds. |
| Broad one-day r/Cricket post query | https://arctic-shift.photon-reddit.com/api/posts/search?sort=asc&after=2024-03-22&before=2024-03-23&subreddit=cricket&limit=3 | HTTP 422, same timeout body. Narrow windows are required. |
| Download tool | https://arctic-shift.photon-reddit.com/download-tool | HTTP 200 with browser-like user agent. It is a UI over the same search endpoints and warns that very large subreddits can take a long time. |
| Download links | https://raw.githubusercontent.com/ArthurHeitmann/arctic_shift/master/download_links.md | HTTP 200. Combined 2005-06 to 2024-12 torrent and monthly torrents through at least 2026-10 are listed. |
| Combined torrent page | https://academictorrents.com/details/ba051999301b109eab37d16f027b3f49ade2de13 | HTTP 200. Title “Reddit comments/submissions 2005-06 to 2024-12”; content size `3124743990853` bytes (about 2,910 GiB); license field is `nolicensespecified`. |
| 2025 monthly torrent example | https://academictorrents.com/details/69d5e046e15c02182430879f50d62b18fe1404fb | HTTP 200. 2025-03 content size `55846048131` bytes (about 52.0 GiB); license `nolicensespecified`. |
| 2026 monthly torrent example | https://academictorrents.com/details/668087bb8c8c9c763b27a1a4c5e7fcb6add25f2c | HTTP 200. 2026-03 content size `68404242141` bytes (about 63.7 GiB); license `nolicensespecified`. |
| Subreddit dump link from download tool | https://academictorrents.com/details/56aa49f9653ba545f48df2e33679f014d2829c10 | HTTP 404 at test time. Do not rely on that older top-40k-subreddit torrent without a replacement. |
| License files in Arctic Shift repo | https://raw.githubusercontent.com/ArthurHeitmann/arctic_shift/master/LICENSE and https://raw.githubusercontent.com/ArthurHeitmann/arctic_shift/master/LICENSE.md | Both HTTP 404. No dataset license was found in the repository. |

### Reddit official access and terms

| Evidence | Exact URL | Observed result / relevant requirement |
|---|---|---|
| Reddit Data API wiki | https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki | HTTP 200. OAuth required; unidentified traffic can be blocked; descriptive user agent required; free access is 100 queries/minute per OAuth client averaged over 10 minutes; non-OAuth traffic “will be blocked”; deleted user content must be removed, with routine deletion within 48 hours strongly recommended. |
| Reddit Data API terms | https://redditinc.com/policies/data-api-terms | HTTP 200. User Content is owned by users. Reddit’s license is narrow and revocable; no implied right for other uses, expressly including ML/AI training without rightsholder permission. Use/retention beyond the approved use case is restricted and unnecessary data must be deleted. |
| Reddit developer terms | https://redditinc.com/policies/developer-terms | HTTP 200. Access only through authorized access info; Reddit may change/suspend services; audit rights apply. |
| Public Content Policy | https://support.reddithelp.com/hc/en-us/articles/26410290525844-Public-Content-Policy | HTTP 200. Reddit distinguishes public content from private/deleted content, criticizes unauthorized scraping/data-broker use, and says licensees must stop using deleted posts/comments. |
| Unauthenticated thread JSON | https://www.reddit.com/r/Cricket/comments/1bkyp43/match_thread_1st_match_chennai_super_kings_vs/.json?limit=5&sort=old | HTTP 403 `Blocked`. |
| Unauthenticated Reddit search JSON | https://www.reddit.com/r/cricket/search.json?q=%22Match%20Thread%22%20IPL&restrict_sr=1&sort=new&t=all&limit=5 | HTTP 403 `Blocked`. |
| robots.txt | https://www.reddit.com/robots.txt | HTTP 200. Currently contains `User-agent: * Disallow: /` plus links to the Public Content Policy and research program. |

### Pushshift and PullPush

| Evidence | Exact URL | Observed result |
|---|---|---|
| Reddit announcement on Pushshift | https://www.rareddit.com/r/modnews/comments/134tjpe/reddit_data_api_update_changes_to_pushshift_access/ | HTTP 200 through rareddit mirror. Reddit said on 2023-05-01 that it revoked Pushshift’s Reddit Data API access. |
| Pushshift moderator guide | https://api.pushshift.io/guide | HTTP 200. Current access path is approval-oriented and moderator-focused, not open research access. |
| Pushshift submission search | https://api.pushshift.io/reddit/search/submission/?subreddit=cricket&size=1 | HTTP 403, body `{"detail":"Not authenticated"}`. |
| Pushshift comment search | https://api.pushshift.io/reddit/search/comment/?subreddit=cricket&size=1 | HTTP 403, body `{"detail":"Not authenticated"}`. |
| Pushshift OAuth start | https://auth.pushshift.io/authorize | HTTP 200 after redirect to Reddit login. This is an access barrier; no credentials were used. |
| Pushshift paper | https://arxiv.org/html/2001.08435 | HTTP 200. Defines `created_utc` as creation time and `retrieved_on` as crawl time; notes Reddit score fuzzing; documents near-real-time ambitions but not completeness guarantees. |
| Independent missing-data study | https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0200162 | HTTP 200. Documents substantial missing observations and bias risks in the widely used Reddit corpus. |
| PullPush API post sample | https://api.pullpush.io/reddit/search/submission/?ids=1bkyp43 | HTTP 200. The service is real and returned the 2024 thread object. |
| PullPush API comment sample | https://api.pullpush.io/reddit/search/comment/?link_id=1bkyp43&size=2&sort=asc | HTTP 200. Returned IPL comments, but the sampled object lacked `retrieved_on`; its first comment showed `score:1` where Arctic showed `score:7`, demonstrating corpus/version semantics differ. |
| PullPush legacy endpoint sample | https://api.pullpush.io/comment?link_id=1bkyp43&size=2 | HTTP 200 but the first returned comment was created on 2024-05-22 in a thread created on 2024-03-22, so endpoint behavior/ordering/filtering requires independent validation before any use. |
| PullPush home page | https://pullpush.io/ | HTTP 403 Cloudflare challenge at test time. |
| PullPush docs | https://www.pullpush.io/ | Searchable documentation exists, but it was not treated as authoritative provenance because retrieval metadata and post-2023 coverage guarantees were not established. |

### Other public sources

| Source | Exact URL | Audit conclusion |
|---|---|---|
| Internet Archive CDX for 2024 thread | https://web.archive.org/cdx/search/cdx?url=reddit.com/r/Cricket/comments/1bkyp43/*&output=json&filter=statuscode:200&filter=mimetype:text/html&fl=timestamp,original,statuscode,digest&collapse=digest&limit=10 | HTTP 200. Some individual comment-permalink captures existed during the 2024 match. Useful for spot validation only. |
| Internet Archive CDX for 2018 thread | https://web.archive.org/cdx/search/cdx?url=reddit.com/r/Cricket/comments/8ai1pm/*&output=json&filter=statuscode:200&filter=mimetype:text/html&fl=timestamp,original,statuscode,digest&collapse=digest&limit=10 | HTTP 200. Main-thread captures observed were from 2020, 2023, and 2025, not the 2018 match window. Not a live sentiment reconstruction source. |
| Cricsheet downloads | https://cricsheet.org/downloads/ | Real structured cricket data source, but it is not crowd sentiment. Direct retrieval from this VM hit an interstitial page; public documentation is nevertheless accessible. |
| Cricsheet JSON format | https://cricsheet.org/format/json/ | Documents ball-by-ball structure; suitable as a match spine if licensing/attribution is followed. |
| Cricsheet contact/FAQ | https://cricsheet.org/contact/ | Explicitly says delivery timestamps are not provided. It cannot align comments to exact ball times by itself. |
| Cricsheet licensing | https://www.cricsheet.org/licensing/ | Open Data Commons Attribution License for most data / CC-BY 4.0 for XML. |

No other free public source was verified as a comparable timestamped crowd-sentiment corpus. X/Twitter historical search is not a free public firehose, YouTube live-chat availability for old IPL broadcasts is not a stable public corpus, Discord is not a public archive, and journalist commentary is not crowd sentiment.

## Thread discovery evidence and author eras

The strongest practical discovery path is scanning r/Cricket submissions in narrow pre-match windows and matching titles, rather than assuming one bot or using keyword search. Keyword search and broad date scans intermittently timed out; narrow windows succeeded.

Observed author-era evidence:

| Account/source | Evidence |
|---|---|
| `rCricketBot` | Arctic user-search aggregate: first post 2013-09-02, last post 2016-07-28. It authored the 2016 IPL opening thread. |
| `CricinfoBot` | Arctic user-search aggregate: first post 2016-01-01, last post 2019-02-01. It authored the 2017 final thread and 2018 opening/final threads. |
| `CricketMatchBot` | Arctic user-search aggregate: first post 2019-02-01; opening/final probes found it for 2019-2024. Its aggregate `last_post_at` was 2025-04-02 and the 2025 IPL opening probe returned no posts by this account. |
| `cricket-match` | Opening/final probes found it for IPL 2025 and IPL 2026. Its aggregate first post was 2025-02-20. |
| Manual threads | The 2017 opening thread was authored by user `ViratKolhi`, while the 2017 final was authored by `CricinfoBot`; authorship is therefore mixed and must be discovered per match. |

## Per-season feasibility matrix

`Observed thread evidence` below is opening/final probe evidence, not a full-season census. Comment counts are the mutable counts returned by the archive at query time, not denominators.

| Season | Observed thread evidence | Retrieval/provenance sample | Feasibility judgment |
|---|---|---|---|
| 2016 | Opening: `4e1916`, `rCricketBot`, 2016-04-09 13:30:31 UTC, 1,304 comments. Final: `4lkfmh`, `rCricketBot`, 2016-05-29 13:30:43 UTC, 3,400 comments. | First opening comments were created 2016-04-09 but retrieved 2016-05-15, about 36 days later. | **Partial/fragile.** Match threads exist, but late crawl means pre-crawl deletions/edits are invisible and scores are retrospective. Requires full per-match thread census. |
| 2017 | Opening: `63liq6`, manual author `ViratKolhi`, 2017-04-05 13:30:28 UTC, 2,399 comments. Final: `6cgj2c`, `CricinfoBot`, 2017-05-21 13:30:04 UTC, 4,047 comments. | First opening comments retrieved 2017-05-03, about 28 days later. | **Partial/fragile.** Mixed manual/bot authorship makes discovery harder. Same late-crawl and survivorship problems as 2016. |
| 2018 | Opening: `8ai1pm`, `CricinfoBot`, 2018-04-07 13:32:00 UTC, 4,665 comments. Final: `8mhggt`, `CricinfoBot`, 2018-05-27 12:31:32 UTC, 8,699 comments. | First opening comments retrieved 2018-05-11, about 34 days later. | **Moderate.** Canonical bot coverage is promising, but comment provenance is still retrospective and incomplete for early deletions/edits. |
| 2019 | Opening: `b4je4k`, `CricketMatchBot`, 2019-03-23 13:52:50 UTC, 6,176 comments. Final: `bnp3x5`, `CricketMatchBot`, 2019-05-12 13:45:56 UTC, 12,502 comments. | First sampled opening comment was retrieved 2019-04-29, about 37 days later; body was already `[deleted]`. | **Moderate.** Bot discovery is strong, but deletion/survivorship damage is directly observed. |
| 2020 | Opening: `ivrdtv`, `CricketMatchBot`, 2020-09-19 12:08:05 UTC, 8,824 comments. Final: `jrjwwl`, `CricketMatchBot`, 2020-11-10 12:13:02 UTC, 13,158 comments. | First sampled opening comment retrieved 2021-02-09, about 143 days later. | **Moderate for text timing, weak for completeness/weights.** Very late archival retrieval makes contemporaneous state impossible. |
| 2021 | Opening: `mng5mo`, `CricketMatchBot`, 2021-04-09 12:30:35 UTC, 17,102 comments. Final: `q8on8c`, `CricketMatchBot`, 2021-10-15 13:38:53 UTC, 21,486 comments. | First sampled opening comment body was `[deleted]`; schema used `retrieved_utc` rather than `retrieved_on`, with retrieval about 120 days after creation. | **Moderate for surviving text, weak for completeness.** Schema heterogeneity and deletion are directly observed. |
| 2022 | Opening: `tonm2n`, `CricketMatchBot`, 2022-03-26 12:36:39 UTC, 12,637 comments. Final: `v0bbgg`, `CricketMatchBot`, 2022-05-29 13:34:48 UTC, 17,292 comments. | First sampled opening comment retrieved 2022-06-20, about 86 days later. | **Moderate.** Good thread discovery, poor contemporaneous capture provenance. |
| 2023 | Opening: `127lb8q`, `CricketMatchBot`, 2023-03-31 13:21:17 UTC, 12,978 comments. Final: `13tzpyq`, `CricketMatchBot`, 2023-05-28 12:51:03 UTC, 33,758 comments. | First sampled opening comment retrieved 2023-04-10, about 10 days later. Season straddles the Pushshift-to-Arctic transition. | **Transitional/mixed.** Treat March/April+ provenance separately; do not apply one schema or one interpretation across the season. |
| 2024 | Opening: `1bkyp43`, `CricketMatchBot`, 2024-03-22 13:02:06 UTC, 16,746 comments. Final: `1d10tre`, `CricketMatchBot`, 2024-05-26 12:59:21 UTC, 21,592 comments. | Sample comments retrieved 14-15 seconds after creation; `_meta.retrieved_2nd_on` present. | **High for text timing.** Best pre-2025 provenance so far, but scores are still 36-hour/retrieval-time values and edits/deletions after the second retrieval are not fully reconstructable. |
| 2025 | Opening: `1jh7dqs`, `cricket-match`, 2025-03-22 12:30:55 UTC, 16,541 comments. Final: `1l2anes`, `cricket-match`, 2025-06-03 12:30:54 UTC, 32,538 comments. | Sample comments retrieved 17-25 seconds after creation; `_meta.retrieved_2nd_on` present. | **High for text timing.** Thread author changed; discovery must not query only `CricketMatchBot`. Season suspension/rescheduling must be reflected in the fixture spine. |
| 2026 | Opening: `1s5z2g9`, `cricket-match`, 2026-03-28 12:30:29 UTC, 13,074 comments. Final: `1tsu256`, `cricket-match`, 2026-05-31 12:30:30 UTC, 25,172 comments. | Sample comment retrieved 28 seconds after creation; `_meta.retrieved_2nd_on` present. | **High for text timing.** Monthly Arctic torrents for March-May 2026 exist, but bulk volumes are tens of GiB compressed per month. |

Representative exact probe URLs:

- 2016 opening-window scan: https://arctic-shift.photon-reddit.com/api/posts/search?subreddit=Cricket&after=2016-04-09+12%3A00%3A00&before=2016-04-09+14%3A45%3A00&limit=100&sort=asc&fields=id%2Ctitle%2Ccreated_utc%2Csubreddit%2Cauthor%2Cnum_comments%2Cscore%2Curl — HTTP 200.
- 2017 opening-window scan: https://arctic-shift.photon-reddit.com/api/posts/search?subreddit=Cricket&after=2017-04-05+12%3A00%3A00&before=2017-04-05+14%3A45%3A00&limit=100&sort=asc&fields=id%2Ctitle%2Ccreated_utc%2Csubreddit%2Cauthor%2Cnum_comments%2Cscore%2Curl — HTTP 200.
- 2025 opening-window scan: https://arctic-shift.photon-reddit.com/api/posts/search?subreddit=Cricket&after=2025-03-22+11%3A30%3A00&before=2025-03-22+14%3A10%3A00&limit=100&sort=asc&fields=id%2Ctitle%2Ccreated_utc%2Csubreddit%2Cauthor%2Cnum_comments%2Cscore%2Curl — HTTP 200.
- 2026 final-window scan: https://arctic-shift.photon-reddit.com/api/posts/search?subreddit=Cricket&after=2026-05-31+11%3A30%3A00&before=2026-05-31+14%3A10%3A00&limit=100&sort=asc&fields=id%2Ctitle%2Ccreated_utc%2Csubreddit%2Cauthor%2Cnum_comments%2Cscore%2Curl — HTTP 200.
- 2016 comment sample: https://arctic-shift.photon-reddit.com/api/comments/search?link_id=4e1916&after=2016-04-09+13%3A30%3A00&before=2016-04-09+13%3A38%3A00&limit=3&sort=asc — HTTP 200.
- 2020 comment sample: https://arctic-shift.photon-reddit.com/api/comments/search?link_id=ivrdtv&after=2020-09-19+12%3A08%3A00&before=2020-09-19+12%3A12%3A00&limit=1&sort=asc — HTTP 200.
- 2026 comment sample: https://arctic-shift.photon-reddit.com/api/comments/search?link_id=1s5z2g9&after=2026-03-28+12%3A30%3A00&before=2026-03-28+12%3A34%3A00&limit=1&sort=asc — HTTP 200 after one earlier larger-window HTTP 422 timeout.

## Creation time vs retrieval time; edit/delete/upvote consequences

### Creation vs retrieval

- `created_utc` is the timestamp to use for interval assignment.
- `retrieved_on` means when the archiver crawled the object. In 2021 some objects use `retrieved_utc`; schema heterogeneity must be normalized but never silently discarded.
- Pre-2024 samples show retrieval lags of roughly 10-143 days. These are not edge cases invented for this audit; they are the first sampled comments in IPL opening threads.
- Because retrieval can be long after the match, a comment’s presence means only that it survived publicly long enough to be crawled. It does not prove all contemporaneous comments survived.

### Edited comments

- Reddit exposes an `edited` flag or timestamp, but not full revision history.
- If a pre-2023 comment was edited before the late crawl, the original match-time text is unrecoverable from the archive.
- Post-2023-11 Arctic metadata can mark `_meta.is_edited` when text changed between the first and second retrieval, but edits after the roughly 36-hour second retrieval are not reconstructable from that metadata alone.
- Recommended default: exclude comments with a truthy/numeric edit indicator from trading features; retain them only in audit output. Do not assume `edited=false` proves no edit if the object was crawled late or schemas differ.

### Deleted/removed comments

- Directly observed examples: the first sampled 2019 opening-thread comment was `[deleted]`; the first sampled 2021 opening-thread comment was also `[deleted]`.
- Pre-2023 data lack `_meta.was_deleted_later` and related second-retrieval metadata. Post-2023-11 Arctic metadata can identify some deletion/removal transitions within the first 36 hours, but not every later deletion.
- Arctic’s maintainer says original text is preserved for post-2023 data even when later removed. That helps measurement but conflicts with a naive “store everything forever” compliance posture; Reddit’s terms require deletion of deleted user content.

### Upvotes/scores

- No vote events or vote timestamps are available. A score is a mutable aggregate observed at crawl/update time.
- Pushshift’s paper notes that Reddit fuzzes scores to impede spam bots.
- Arctic documentation says scores/counts are updated on the roughly 36-hour second retrieval. Thus even 2024-2026 scores are not match-minute measurements.
- The existing project field name `upvotes` is misleading if interpreted as contemporaneous user endorsement. It should be treated as `score_as_of_retrieval_or_second_retrieval`, not as a point-in-time weight.
- Recommended default: unweighted comment sentiment. Use score-weighting only as a clearly labeled sensitivity analysis, never in the primary causal/trading claim.

## Bias and validity risks

1. **Survivorship bias:** comments deleted or removed before first crawl are absent; late pre-2023 crawls make this severe.
2. **Selection bias:** r/Cricket users are not IPL viewers, bettors, or the crowd at large. They are English-speaking Reddit participants who chose to comment in a particular community.
3. **Moderation bias:** AutoModerator and human moderation remove some comments immediately or later. Immediate removals may never be visible to Arctic.
4. **Thread-selection bias:** canonical r/Cricket threads, team-subreddit threads, post-match threads, and duplicate manual threads have different audiences. Mixing them without a rule creates noncomparable sentiment.
5. **Volume/selection across matches:** finals and rivalries have far more comments than ordinary league matches; volume-weighted season aggregates overrepresent high-profile matches.
6. **Edit lookahead:** edited comments can include post-event knowledge even when `created_utc` is inside the match.
7. **Score lookahead:** final/36-hour scores reflect later visibility, agreement, brigading, and thread ranking, not the information available when the comment was written.
8. **Schema drift:** fields and field names vary by year (`retrieved_on` vs `retrieved_utc`, `_meta` only in newer dumps, `ups` absent in some years). Silent schema normalization can hide provenance loss.
9. **Archive missingness:** independent research documents substantial missing observations in the historical Pushshift corpus. Arctic inherits data through 2023-03 from Pushshift.
10. **Alignment error:** Cricsheet does not provide per-delivery wall-clock timestamps. Any ball-level alignment must come from another reliable event-clock source or be explicitly approximate.
11. **Bot/spam/manual duplication:** low-quality comments, bots, stream spam, and duplicate threads can distort counts; title matching alone is insufficient.
12. **Licensing/deletion enforcement:** compliance-driven deletion may change the usable corpus over time, making exact replication impossible unless versioned derived aggregates and audit logs are retained lawfully.

## Recommended ingestion design

1. **Build a fixture spine first.** Use official IPL/ESPN/Cricsheet-style fixtures for date, teams, stage, venue, and scheduled start. Normalize historical team names. Include rescheduled/suspended matches, especially IPL 2021 and 2025. Do not infer thread identity only from team names in free text.
2. **Discover threads with narrow scans.** For each match, scan r/Cricket submissions from about 90 minutes before scheduled start to 15 minutes after start using Arctic `posts/search` with `subreddit`, `after`, `before`, `sort=asc`, `limit<=100`, and minimal fields. Avoid broad keyword searches; they timed out.
3. **Do not assume an author.** Use author eras as priors only. Match `^Match Thread:` titles and validate match number/stage/team pair/date. Retain duplicate/manual threads as alternates. Choose one canonical thread by deterministic rules: created before play, correct teams, main r/Cricket community, highest archived evidence volume; record rejected alternates.
4. **Fetch comments by thread ID in time slices.** Use `comments/search?link_id=<id>&after=<small window>&before=<small window>&sort=asc&limit=...`, aligned to ingestion intervals or smaller windows. Checkpoint every successful slice. On HTTP 422 timeout, halve the window and retry once; after repeated failure, use the monthly dump for that month or mark the slice missing.
5. **Preserve provenance exactly.** Store source endpoint/query, extraction timestamp, thread ID/URL, thread author/title/creation time, comment ID, parent/link IDs, `created_utc`, retrieval field name and value, dump month/schema version if applicable, `edited`, `_meta`, score, and a hash of text. Record whether score came from a first or second retrieval when known.
6. **Separate raw evidence from derived research data.** Keep immutable raw snapshots for audit, but implement a deletion lifecycle. Prefer storing derived sentiment labels/aggregates, IDs, timestamps, and hashes over long-term storage of bodies and author identifiers where possible. Legal/compliance review is required; this report is not legal advice.
7. **Default feature construction:** assign comments by `created_utc`; use unweighted text sentiment; exclude edited/deleted/removed bodies from features; cap comments per user per interval if user-level spam dominates; never use future comments to populate a past interval.
8. **Audit coverage per match.** Emit thread candidates, chosen/rejected thread rationale, number of retrieved comments, deleted/removed fraction, edit fraction, retrieval-lag distribution, empty intervals, timeout/missing slices, and a comparison against the thread’s mutable `num_comments` labeled as diagnostic only.
9. **Report quality tiers.** Suggested tiers: A = archived within minutes plus second-retrieval metadata; B = archived within 48 hours; C = archived days/weeks later; D = retrieval metadata missing/heterogeneous or substantial deletions. Do not pool A and C/D seasons without sensitivity labels.
10. **Bulk fallback.** If API paging is impractical, monthly Arctic dumps are the completeness-oriented fallback, but they are tens of GiB compressed per month and the combined pre-2025 torrent is about 2.9 TiB compressed. The API is the targeted low-storage path; neither path is a license clearance.

## What cannot be recovered reliably

- Comments deleted/removed before the first archival crawl, especially in 2016-2023 when sampled crawl lag was weeks/months.
- Comments removed immediately by AutoModerator before any public crawl.
- Original pre-edit text when the first archived observation already contains the edit or deletion marker; full revision history is not public.
- Point-in-time upvotes/downvotes/scores at the minute a comment was posted or during a match interval.
- A trustworthy denominator of all comments ever posted to a thread; mutable `num_comments` is not that denominator.
- Content from private/quarantined communities or content never posted in discoverable public match threads.
- A complete non-Reddit crowd panel from free public sources.
- Legal immunity by using Arctic Shift/PullPush rather than collecting directly. Arctic’s maintainer explicitly said fully compliant use would require collecting the data yourself, and the torrents carry no dataset license.

## Practical recommendation for the eleven-season expansion

Proceed with a pilot census before any sentiment modeling:

1. Enumerate every IPL 2016-2026 fixture and candidate r/Cricket thread.
2. Produce a coverage table with one row per match: canonical thread ID, alternates, author, creation time, retrieval status, comment slices fetched/missing, retrieval-lag tier, deletion/edit fractions.
3. Only then decide whether each season deserves inclusion. Based on this audit, 2024-2026 are technically strongest; 2018-2023 are usable with explicit caveats; 2016-2017 are possible but most fragile because authorship and capture provenance are heterogeneous.

This satisfies the mandate to prioritize quality over quantity: missing threads or low-quality seasons should be disclosed or excluded rather than backfilled with invented or unverifiable sentiment.
