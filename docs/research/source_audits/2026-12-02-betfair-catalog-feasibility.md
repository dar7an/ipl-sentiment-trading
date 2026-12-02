# Betfair historical-data catalog feasibility for IPL in-play coverage, 2016-2026

Audit date: 2026-12-02. Scope: unauthenticated research only; no purchases, credentials, access-control bypass, bulk crawling, or large data downloads. This audit builds on `2026-12-02-historical-odds-audit.md` but uses only newly collected evidence plus local inspection of official Betfair/Betfair Data Scientists repositories.

## Bottom line

**Betfair catalog/sample metadata available without login or purchase does not verify IPL in-play market coverage for any season in 2016-2026.** Official Betfair Data Scientists documentation verifies that cricket is within the historical-stream product and that the product begins in 2016, but it does not name the IPL, enumerate IPL events, or prove per-season completeness. The wording itself is not absolute: one page says “all Exchange markets” since 2016, while another says “nearly all markets” since 2016.

**The stream format is suitable if IPL events are actually present.** The verified format has millisecond publish times, pre-match and in-play state fields, suspension/close/settlement metadata, exchange last-traded price, and—in paid tiers—traded volume and price ladders. However, stream files omit competition id and match score, so IPL attribution still requires an external schedule/event key.

**Even an authenticated catalog result would not by itself prove in-play coverage.** At most, catalog/filter metadata can support a targeted existence probe; time coverage and granularity require downloading and inspecting the underlying stream files.

**No purchase should be made yet under the data-quality mandate.** The smallest next probe is not a paid probe: it is a zero-price Basic Cricket one-month “purchase” using a Betfair account from a permitted jurisdiction. Even though Basic is free, it is still a transaction and was outside this audit's mandate. A paid Advanced one-month probe is justified only after that free probe proves exact IPL event existence and in-play continuity.

## Request budget and method

Conservative count: **24 targeted retrieval operations out of 40 permitted**. This counts each numbered curl/HTTP attempt and each small targeted git clone as one operation, plus conservative allowances for the initial repository branch fetch and a `git remote show` metadata check. It does not count local file reads or offline parsing. No iterative crawling was performed. The largest single curl body was 199,752 bytes. The 6,639,045-byte sample stream was **not** downloaded in full; only two 32,768-byte ranges were inspected.

## Verified facts vs inference

### Verified from official Betfair or Betfair Data Scientists sources

1. **Cricket is in the historical-stream product, but IPL is not named.** Betfair Data Scientists' pricing-source page says the data covers “Australian and overseas racing, plus soccer, tennis, cricket, golf and ‘other sport’ data,” “all Exchange markets” since the Stream API was introduced in 2016, time-stamped odds/volume, and filtering by event id/market type. This is sport-level evidence only.
2. **Coverage is not represented as exhaustive.** The historic-site guide says “complete historic data for nearly all markets offered on the Exchange since 2016.” “Nearly all” is not a completeness guarantee for IPL or any season.
3. **Tier granularity is documented.**
   - Basic: free, 1-minute intervals, last traded price, no volume.
   - Advanced: paid, 1-second intervals, top-3 price ladder, volume.
   - Pro: paid, API tick/50-ms intervals, full price ladder, volume.
   - The official workbook independently confirms that Basic extraction exposes Date & Time, MarketId, Market Status, In-Play, SelectionId, and LastPriceTraded.
4. **Purchase and download granularity is month-first, then market filtering.** The guide says even free data must be “purchased” after login; the purchase flow selects plan, sport, and month range. After purchase, My Data can filter by sport, exact date range, event id, event name, market type, country, and file type. File type `M` is market-level and `E` is event-level.
5. **The official client corroborates authenticated-only access.** The `betfair/historicdata` repository at commit `285e7209e0ee923995a1a301ba9f683d5460b92c` uses base URL `https://historicdata.betfair.com` and sends an `ssoid` session-token header to `/api/GetCollectionOptions`, `/api/GetAdvBasketDataSize`, `/api/DownloadListOfFiles`, `/api/DownloadFile`, and `/api/GetMyData`. Its filter schema is sport, plan, day/month/year range, event id, event name, market types, countries, and file types. `GetMyData` represents purchased packages as sport/plan/month (`forDate`) plus purchase item id.
6. **The public catalog could not be enumerated from this environment.** Both historic-data hosts and the unauthenticated `GetCollectionOptions` probe returned Betfair's HTTP 403 country/unusual-traffic page. The official specification PDF also returned HTTP 403. Therefore no public catalog rows, event ids, or season lists were observed.
7. **Official sample evidence is not IPL evidence.** In the official Data Scientists repository at commit `27154e27a34715e73a67802a6b396d30d7c00cf0`, `src/tutorials/resources` and its generated `docs/tutorials/resources` counterpart contain only three distinct tutorial resource files: `252161052.json`, `main.py`, and `oldRatingsDump.7z`; no resource filename contains `ipl` or `cricket`. The stream sample is Flemington horse racing, not cricket.
8. **The sample format contains the required point-in-time market state.** In the horse-racing sample, `pt` is milliseconds since epoch. The first inspected message was `pt=1766988791945` (`2025-12-29T06:13:11.945Z`) with `status=OPEN`, `inPlay=false`, `betDelay=0`, `marketTime=2025-12-31T08:00:00.000Z`, and `openDate=2025-12-31T04:40:00.000Z`. Near the end, messages show `status=SUSPENDED`, `inPlay=true`, `betDelay=1`; the final parsed message was `pt=1767168806500` (`2025-12-31T08:13:26.500Z`) with `status=CLOSED`, `inPlay=true`, and `settledTime=2025-12-31T08:12:56.000Z`.
9. **Settlement/result fields exist in the format, but not cricket state.** The sample's final market definition had runner statuses including `WINNER`, `LOSER`, and `REMOVED`. The Data Scientists stream guide says the files contain every bet placed/matched/cancelled and market/runner status, but omit cross-matching/virtual bets, persistence types, race status or match score, race type, and competition id.
10. **Current official pricing is not reliably public from this environment.** A current documentation page embeds a UI screenshot using 2018 example dates and showing Cricket Basic “free,” Cricket Advanced `$134.15` per month, and Cricket Pro `$268.31` per month. The currency is not explicit beyond `$`; treat those as historical illustrative prices, not a current procurement quote.

### Inference, not verified fact

- IPL is a major cricket competition, so IPL markets are *plausibly* within the broad “cricket since 2016” claim. That is not evidence that any particular IPL event, season, or in-play market exists.
- The catalog probably can test exact event existence after login because it supports event id/event-name filters. That workflow is documented, but its output for IPL was not observed.
- The exact cricket market-type label (for example, whether the desired market appears as `MATCH_ODDS`) was **not** verified in accessible official evidence. Do not hard-code it without catalog evidence.

## Event, market, and time granularity verified

| Layer | Verified granularity | Evidence and caveat |
|---|---|---|
| Purchase package | Plan + sport + month range | UI screenshot and guide. A package is not an IPL-season object. |
| Catalog/filter after purchase | Exact date range, event id, event name, market type, country, file type | Documented, but only after login/purchase; no IPL output observed. |
| Download packaging | TAR containing `.bz2` files; market filenames look like market ids (`1.xxxxxxxx.bz2`) | Screenshot evidence. Filenames alone do not preserve IPL/competition metadata. |
| File type | `M` market-level, `E` event-level | Exact meaning of event-level file content was not verified beyond the guide's example. |
| Market identity | `marketId`, `eventId`, `eventTypeId`, `eventName`, `marketType`, runner ids/names | Present in stream sample. `competitionId` is absent. |
| Event timing | `openDate`, `marketTime`, `suspendTime` | These are market/event times, not ball-by-ball cricket events. |
| Source timestamp | `pt` in milliseconds since epoch | Verified in sample. This is the key point-in-time ordering field. |
| In-play state | `turnInPlayEnabled`, `inPlay`, `betDelay`, `status` | Format verified; IPL-specific transitions unverified. |
| Settlement | `status=CLOSED`, `settledTime`, runner `WINNER`/`LOSER` statuses | Verified in horse-racing sample. |
| Basic data cadence | 1-minute last traded price, no volume | Documented. Not research-grade exchange microstructure. |
| Advanced data cadence | 1-second prices, volume, top-3 ladder | Documented. Minimum plausible research-grade tier. |
| Pro data cadence | API tick/50-ms prices, volume, full ladder | Documented. Needed only if full-depth/microstructure fidelity is required. |

## Per-season IPL coverage tiers

Tier definitions here are strict:

- **Verified**: an IPL-specific catalog row, file, or sample was inspected.
- **Plausible**: official sport-level evidence is consistent with coverage, but no IPL-specific artifact was inspected.
- **Unverified**: no trustworthy positive evidence exists at the required IPL-event level.
- **Unavailable**: an authoritative source proves absence.

The accessible evidence does not differentiate one IPL season from another. Accordingly, every season is **plausible but unverified**; none is verified and none is proven unavailable.

| IPL season | Tier | Exact basis | Missing evidence |
|---|---|---|---|
| 2016 | Plausible, unverified | Cricket/all-or-nearly-all Exchange history is documented from 2016 | IPL event rows/files, market type, in-play continuity, completeness |
| 2017 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2018 | Plausible, unverified | Same sport-level claim; screenshot uses 2018 only as a greyhound example, not cricket | Same missing evidence |
| 2019 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2020 | Plausible, unverified | Same sport-level claim | Same missing evidence, including COVID-season schedule handling |
| 2021 | Plausible, unverified | Same sport-level claim | Same missing evidence, including split-season scheduling |
| 2022 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2023 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2024 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2025 | Plausible, unverified | Same sport-level claim | Same missing evidence |
| 2026 | Plausible, unverified | Same sport-level claim | Same missing evidence |

This is intentionally not a stronger rating for 2016-2023 than 2024-2026: the official evidence inspected here does not provide season-specific coverage or a cutoff. Conversely, absence of public proof is not proof of absence.

## Purchase/no-purchase decision framework

### Decision now: no purchase

Do **not** buy Advanced or Pro yet. The current evidence verifies format suitability but not IPL existence, per-season coverage, market-type labels, or in-play continuity.

### Step 1 — smallest next probe, zero price but still a transaction

With explicit permission and a Betfair account in a permitted jurisdiction:

1. Make the smallest Basic Cricket purchase: **one calendar month containing known IPL fixtures**. Use the official IPL/Cricsheet schedule to choose the month; do not assume every season is an April-May season.
2. Record the exact account jurisdiction, timestamp, UI/API request, sport/plan/month, and response metadata.
3. Filter only targeted known events by event id if available, otherwise exact event name plus date. Do not bulk-enumerate the catalog.
4. Inspect whether market-level files exist for the intended match-winner market and whether each file contains:
   - expected teams/event name and date;
   - pre-match `OPEN`/`inPlay=false` period;
   - transition to `inPlay=true` around the actual start;
   - suspension/reopen/close behavior;
   - `CLOSED` plus `settledTime` and winner/loser runner statuses;
   - continuous `pt` ordering with gaps quantified.
5. Treat Basic as a coverage/join probe only: one-minute LTP without volume is not sufficient for the research-grade market feed.

If known IPL events are absent, stop and classify the affected seasons honestly as unavailable or unrecoverable from Betfair. Do not “fill” them with fabricated or mismatched cricket markets.

### Step 2 — smallest paid probe

If Step 1 proves exact IPL event existence and coherent in-play transitions, buy **one Cricket Advanced month** containing at least one already-validated IPL match. This is the smallest paid probe because Advanced is the cheapest documented tier with volume and one-second/top-3-ladder data.

Conditional cost evidence: the official documentation screenshot displays Cricket Advanced at `$134.15` per month and Cricket Pro at `$268.31` per month. Because the screenshot uses February 2018 example dates, the currency is unspecified, and the live catalog was inaccessible, **these are not verified current prices**. If they were current, one Advanced probe month would cost `$134.15`; eleven one-month probes (one per 2016-2026 season) would cost `$1,475.65` before tax/currency conversion. That eleven-month figure would still be only a screening probe, not full-season reconstruction.

Buy Pro for a single month only if the research question requires full ladder depth or 50-ms/tick resolution; otherwise Advanced is the proportionate paid probe.

### Step 3 — scale only after quantitative acceptance

Scale to additional months/seasons only if the probe establishes, without manual rewriting or fabrication:

- exact IPL event identity using external schedule keys, because `competitionId` is absent;
- correct market type and runner mapping;
- pre-match and in-play coverage for the probe events;
- documented cadence and volume fields in the paid tier;
- quantified gaps, suspensions, duplicates, and settlement consistency.

If those checks pass for a probe but not for every match in a season, report partial coverage as partial; do not upgrade the season to verified.

## Negative results and limitations

- `https://historicdata.betfair.com/` and `https://historicdata.betfair.com.au/` returned HTTP 403 country/unusual-traffic pages from this environment.
- Unauthenticated POSTs to `/api/GetCollectionOptions` on both hosts returned the same class of HTTP 403 page before any catalog metadata. The payload targeted Cricket Basic for 2024-03-22 with `eventName="IPL"`; payload SHA-256 `3b3a0b4a34b5fad0199891f4a5e1c47fee7788d7c25982bae82da571b20a03ff`.
- `https://historicdata.betfair.com/Betfair-Historical-Data-Feed-Specification.pdf` returned HTTP 403, so the canonical specification could not be inspected.
- `https://docs.betfair.com/docs/using-the-stream-api` did not resolve by DNS here, and `https://developer.betfair.com/` returned the same Betfair 403 restriction page.
- The Data Scientists guide says samples of each tier are available through the historic-data site's help page, but that help route is on the same geo-restricted host. The rendered Data Scientists page also links the stream sample as `/data/resources/252161052.json`, but that URL returned HTTP 404. The file exists instead in the source repository under `src/tutorials/resources/252161052.json`; only ranges were inspected.
- The official client repository is old (latest commit inspected: 2018-09-10). It is linked from current documentation, but current server behavior may have changed.
- The pricing/filter screenshots are UI illustrations using 2018 example dates and embedded in current documentation. They prove documented workflow and historical advertised prices, not necessarily current prices or current UI behavior.
- No IPL-specific event id, market id, market type, catalog row, file name, or stream message was observed. No season can be called verified.
- Betfair stream files do not contain match score or competition id. Even a complete odds stream is not a ball-by-ball cricket-state feed and cannot independently prove that a market belongs to the IPL.

## Evidence log

HTTP status/content hashes are SHA-256 of the exact small response bodies saved during the audit. Times are response `Date` headers in GMT. Repository clones do not have single HTTP response bodies; their resulting commit ids are listed instead.

| ID | Retrieval time | Status/result | Bytes | Hash or commit | URL/target |
|---|---|---:|---:|---|---|
| r001 | Wed, 02 Dec 2026 18:06:01 GMT | 403 GitHub rate limit | 278 | `ec7a449e1a46240cfa6d0a2d159d8499f9ac0045ee1c696e17d593cf71795826` | `https://api.github.com/repos/betfair/historicdata/git/trees/master?recursive=1` |
| r002 | 2026-12-02 18:06:21 UTC | targeted git clone succeeded | n/a | commit `285e7209e0ee923995a1a301ba9f683d5460b92c` | `https://github.com/betfair/historicdata.git` |
| r003 | 2026-12-02 18:06:52 UTC | targeted git clone succeeded | n/a | commit `a6bdb0a43395079e07319a986745b503bf092422` | `https://github.com/betfair/historic-data-workbook.git` |
| r004 | Wed, 02 Dec 2026 18:07:09 GMT | 403 | 3,402 | `031239cca94ae8f6f40febf053848615f4747c7c9b6c9a44eab59c1062cf661b` | `https://historicdata.betfair.com/` |
| r005 | Wed, 02 Dec 2026 18:07:14 GMT | 403 | 3,105 | `7fe599856a0eda7f973efb8cd21504c6b1f6a7952b150fcf8719578516b87623` | `https://historicdata.betfair.com.au/` |
| r006 | Wed, 02 Dec 2026 18:07:21 GMT | 403 | 3,402 | `cb901e5b988bbd130566746ece57ac72c5bb9c6472c2bbc7f3d2e569ac91fc97` | POST `https://historicdata.betfair.com/api/GetCollectionOptions` |
| r007 | Wed, 02 Dec 2026 18:07:24 GMT | 403 | 3,105 | `3bb614935c96f08ec21025fe03dabfad3536ec328e72372572d58656a563d7e2` | POST `https://historicdata.betfair.com.au/api/GetCollectionOptions` |
| r008 | Wed, 02 Dec 2026 18:07:28 GMT | 200 | 74,299 | `bdae3784318a037d12146af88a7f3d15941ce98ba03ba05ab04e036bb387531e` | `https://betfair-datascientists.github.io/modelling/dataSources/` |
| r009 | Wed, 02 Dec 2026 18:07:37 GMT | 403 | 2,760 | `40862cf9e41e9680ed181c5fc079f850fa2749d47e1407fdb6a09173b82d1426` | `https://historicdata.betfair.com/Betfair-Historical-Data-Feed-Specification.pdf` |
| r010 | Wed, 02 Dec 2026 18:07:49 GMT | 200 | 75,380 | `37c04b5b26bb7edb385cfe13e1d45a90b8ebb778f887c8fd4a849b0af085166c` | `https://betfair-datascientists.github.io/data/usingHistoricDataSite/` |
| r011 | Wed, 02 Dec 2026 18:07:54 GMT | 200 | 199,752 | `ed53ea1843214081f80c42890a3bc1508b80da6d310c50fa4ad6670afcbec9df` | `https://betfair-datascientists.github.io/data/historicStreamFiles/` |
| r012 | 2026-12-02 18:08:22 UTC | targeted partial git clone succeeded | n/a | commit `27154e27a34715e73a67802a6b396d30d7c00cf0` | `https://github.com/betfair-datascientists/betfair-datascientists.github.io.git` |
| r013 | Wed, 02 Dec 2026 18:09:14 GMT | 200 | 81,203 | `1e4596fb0ad3e9a82780f5d214d6eff610e7ad85fa3c1c930c8d02ee01d080fd` | `https://betfair-datascientists.github.io/data/img/historicDataDownload2.png` |
| r014 | Wed, 02 Dec 2026 18:09:14 GMT | 200 | 30,917 | `0f79b25be73b47dc5f0db1337cc97b1731b60b642d50eaba11e8da85f4aff286` | `https://betfair-datascientists.github.io/data/img/historicDataDownload3.png` |
| r015 | Wed, 02 Dec 2026 18:09:15 GMT | 200 | 41,193 | `bc3c8a25d981df77d9efb85c4f62ba937e6212e98b3310f86cde4a74e38d8bfd` | `https://betfair-datascientists.github.io/data/img/historicDataUnzip2.png` |
| r016 | Wed, 02 Dec 2026 18:09:15 GMT | 200 | 17,857 | `1cb43b6c6aaba9d274d9262b843b7582b79451917887cc3f0341e19ad7e47bdf` | `https://betfair-datascientists.github.io/data/img/historicDataUnzip3.png` |
| r017 | Wed, 02 Dec 2026 18:09:15 GMT | 200 | 101,807 | `54c7e71e14858fdb6d211138b234a9a6ab15160c527c105fdbac71cb38fdb9b7` | `https://betfair-datascientists.github.io/data/img/historicDataUnzip4.png` |
| r018 | about 2026-12-02 18:10 UTC | DNS failure; no response | 0 | n/a | `https://docs.betfair.com/docs/using-the-stream-api` |
| r019 | Wed, 02 Dec 2026 18:10:53 GMT | 404 | 63,302 | `de6f5b4b1fa006f7c5a8c8c9756e9fa2b782a60d815e4deb734d09721a85fe52` | `https://betfair-datascientists.github.io/data/resources/252161052.json` |
| r020 | Wed, 02 Dec 2026 18:11:06 GMT | 206 range 0-32767 | 32,768 | `5efaf8a19bbae4be2c35d7c1e289bdd4cea373b6e039e3ed66b7a528d75de98b` | `https://raw.githubusercontent.com/betfair-datascientists/betfair-datascientists.github.io/master/src/tutorials/resources/252161052.json` |
| r021 | Wed, 02 Dec 2026 18:11:11 GMT | 206 range 6606277-6639044 | 32,768 | `16a7beff531d9b862a15c6d8ade1e4f92a12a391355e7613f7356624cbd372aa` | same sample URL, tail range |
| r022 | Wed, 02 Dec 2026 18:13:09 GMT | 403 | 3,402 | `d983f9826ed1dff179e606e238fa380b8c67bfe2368130bcdc5bdde01e57c55b` | `https://developer.betfair.com/` |

Additional local integrity evidence from cloned official repositories:

- `betfair/historicdata` file SHA-256 values: `src/filter.ts` `ebdca4c7e8a532624d1ed3139706eeb8b6c8f9d346719bd3c3557bc83fd0d502`; `src/getCollectionOptions.ts` `78357f6bd2f02dfe8781f069ee66c3251d82b55aa00c6d1052287dfdf66ca1b3`; `src/historicDataOptions.ts` `433bc64b6d7915c4f78ce76f4b0e5c9c2fc64701abc50beb7a3f23c9a34f41c0`.
- `betfair/historic-data-workbook` `README.md` SHA-256 `60fe6c6cf1dfb320000ad53f6e2384a54094ec3ca9b54eff2d7e79e8ec1577d8`; it says Basic is free but must previously have been purchased through the historic-data site using a Betfair account.
- `252161052.json` git blob id `f181743e98e20e55d74f2e8d81321b572e930db3`, size 6,639,045 bytes. The full file was not downloaded in this audit; the two inspected range hashes are in the evidence table.
