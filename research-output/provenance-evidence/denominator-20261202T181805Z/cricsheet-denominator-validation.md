# Independent validation of Cricsheet IPL structural denominators

Generated: `2026-12-02T18:42:27.127539+00:00`
Public-source retrieval evidence: immutable manifest `research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json` (46/60 targeted requests)
Curated claim-inventory date retained for traceability: `2026-12-02`

Scope: scheduled-match structure only. This report does not validate delivery clocks, score correctness, historical odds, social sentiment, or official persistent match IDs. The repository keys remain prototype join keys, even when their cardinality and shape are corroborated.

## Season-level result

| Season | Status | Independent denominator | Prototype denominator | Cricsheet files / expected files | League gaps | Zero-ball evidence | Partial-play no-results |
|---:|---|---:|---:|---:|---|---|---|
| 2016 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2017 | corroborated | 60 | 60 | 59/59 | 29 | 29 | none |
| 2018 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2019 | corroborated | 60 | 60 | 60/60 | none | none | 49 |
| 2020 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2021 | corroborated | 60 | 60 | 60/60 | none | none | none |
| 2022 | corroborated | 74 | 74 | 74/74 | none | none | none |
| 2023 | corroborated | 74 | 74 | 74/74 | none | none | 45 |
| 2024 | corroborated | 74 | 74 | 71/71 | 63,66,70 | 63,66,70 | none |
| 2025 | corroborated | 74 | 74 | 74/74 | none | none | 44,55,58 |
| 2026 | corroborated | 74 | 74 | 74/74 | none | none | 12 |

## Interpretation

- A zero-ball abandonment is a real scheduled match but has no deliveries for a ball-by-ball artifact to contain. Its absence from Cricsheet is therefore consistent with a real scheduling/cancellation artifact rather than an unexplained Cricsheet omission.
- A partial-play no-result can still have deliveries. Such matches should remain present in Cricsheet and do not reduce the structural denominator.
- The canonical playoff shape is Qualifier 1, Eliminator, Qualifier 2, Final in every validated season. Cricsheet's 2016 `Elimination Final` label is a naming variant normalized to `Eliminator`; official IPL copy sometimes says `Grand Final` rather than `Final`.
- Official IPL schedule tables may number playoff rows (for example 71-74 in 2024), while Cricsheet playoff events omit `event.match_number`; stage keys are therefore prototype structural keys, not official IDs.

## Contradictions and unresolved uncertainty

- 2016: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: espn-schedule-2016. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2017: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: ipl2017-match29-espn,espn-schedule-2017. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2018: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: espn-schedule-2018. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2019: uncertainty — The official article supports the 56-match league denominator through eight teams in home-and-away format; ESPNcricinfo's enumeration is the direct independent numbering cross-check.
- 2019: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: nr2019-49,espn-schedule-2019. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2019: immutable-evidence limitation — Partial-play no-result explanatory evidence remains unverified for matches 49; those matches do not reduce the structural denominator.
- 2020: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: espn-schedule-2020. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2021: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: espn-schedule-2021. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2022: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: espn-schedule-2022. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2023: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: nr2023-45,espn-schedule-2023. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2023: immutable-evidence limitation — Partial-play no-result explanatory evidence remains unverified for matches 45; those matches do not reduce the structural denominator.
- 2024: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: ipl2024-match70-espn,espn-schedule-2024. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2025: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: nr2025-44,nr2025-55,nr2025-58,espn-schedule-2025. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2025: immutable-evidence limitation — Partial-play no-result explanatory evidence remains unverified for matches 44,55,58; those matches do not reduce the structural denominator.
- 2026: immutable-evidence limitation — Registered source evidence that failed immutable retrieval/excerpt verification was not used for corroboration: nr2026-12,espn-schedule-2026. Reasons recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- 2026: immutable-evidence limitation — Partial-play no-result explanatory evidence remains unverified for matches 12; those matches do not reduce the structural denominator.

## Source evidence

### 2016
- `ipl2016-m56-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/preview-m56-dd-vs-rcb-1djq1chj>
  - Establishes: Calls match 56 the final league fixture of IPL 2016. Lists the playoff sequence as Qualifier 1, Eliminator, Qualifier 2, and Grand Final.
  - Does not establish: Does not enumerate every league fixture or prove the correctness of any ball-by-ball payload.
  - Immutable retrieval: `raw/0a96c40f741af52920075fd8267816745858f225e1236cf7f6846db925efc0fd.bin.gz`; retrieved `2026-12-02T18:21:36.850225+00:00`; HTTP `200`; response sha256 `0a96c40f741af52920075fd8267816745858f225e1236cf7f6846db925efc0fd`
  - Exact excerpt `league-m56-final` (claims: league-count:56; text sha256 `5b536668ce97540eadb1c1ac230e79fdc8606b88e2b4e114d3fd460550c51f8b`; bytes 5-207):
    > Preview: M56 - DD vs RCB
    > Share
    > Sun 22 May 2016, 1:57 pm
    > Summary
    > Delhi Daredevils, RCB battle for final Playoff spot
    > What
    > It is the final league fixture of VIVO IPL 2016 – but it is a virtual knockout.
    - Interpretation note: The page labels the preview M56 and calls it the final league fixture; together these bound league-number cardinality at 56.
  - Exact excerpt `playoff-schedule` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `5b536668ce97540eadb1c1ac230e79fdc8606b88e2b4e114d3fd460550c51f8b`; bytes 4346-4647):
    > VIVO IPL 2016 Playoff Schedule:
    > Qualifier 1: 1st Placed team v 2nd Placed team – May 24 at Bengaluru
    > Eliminator: 3rd Placed team v 4th Placed team – May 25 at Delhi
    > Qualifier 2: Winner of Eliminator v Loser of Q1 – May 27 at Delhi
    > Grand Final: Winner of Q1 v Winner of Q2 – May 29 at Bengaluru
    - Interpretation note: The official copy says Grand Final; the validation model normalizes that label to Final.
- `espn-schedule-2016` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2016-968923/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/1d8d263ea6a18c93ea6596fb25b03a3596c27ae2e80065752a1b591f1a8f6319.bin.gz`; retrieved `2026-12-02T18:21:49.858107+00:00`; HTTP `403`; response sha256 `1d8d263ea6a18c93ea6596fb25b03a3596c27ae2e80065752a1b591f1a8f6319`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2017
- `ipl2017-fixtures` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-indian-premier-league-2017-fixtures-announced>
  - Establishes: Says each IPL 2017 team was scheduled for 14 matches, seven at home.
  - Does not establish: Does not by itself enumerate all match numbers or prove which matches were abandoned.
  - Immutable retrieval: `raw/dd35540a5607017c772534319b2ec7f06dcc3bd7a7b2977b00afdb5470d885bf.bin.gz`; retrieved `2026-12-02T18:21:37.995046+00:00`; HTTP `200`; response sha256 `dd35540a5607017c772534319b2ec7f06dcc3bd7a7b2977b00afdb5470d885bf`
  - Exact excerpt `fourteen-per-team` (claims: league-format:14-matches-per-team; text sha256 `efdc70fdb1aabdf51a5f48fc2eecae5d44cc965edf53e6d50770c70f9363535c`; bytes 571-726):
    > The tournament will be spread over 47 days across 10 venues. The schedule has been designed with each team playing 14 matches – 7 of them at home venues.
    - Interpretation note: Per-team league-format evidence only; it is not needed when total-count plus playoff-count arithmetic is available.
- `ipl2017-60-matches` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world-6lwx3kia>
  - Establishes: Describes IPL 2017 as a 60-match tournament.
  - Does not establish: Does not split the total into league and playoff matches.
  - Immutable retrieval: `raw/53afab64ba4bbc4eab9e7d25d93ab0cb0512af26526b5ac6e012612f9d03c5cb.bin.gz`; retrieved `2026-12-02T18:21:38.465396+00:00`; HTTP `200`; response sha256 `53afab64ba4bbc4eab9e7d25d93ab0cb0512af26526b5ac6e012612f9d03c5cb`
  - Exact excerpt `season-total-60` (claims: season-total:60; text sha256 `1db940b7d0cb253cddfba58ebd8042cc9c823666d007fcee445617cecc7c1c5f`; bytes 363-573):
    > One of the marquee global sporting events, VIVO IPL 2017 will be played from April 5 to May 21, 2017 and will be spread over 47 days across 10 venues. The T20 extravaganza with 60 matches will be available LIVE
    - Interpretation note: Explicit total-season count. Combined with four playoff stages it implies 56 league matches arithmetically.
- `ipl2017-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/venues-for-vivo-ipl-2017-playoff-matches-confirmed>
  - Establishes: Lists four IPL 2017 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
  - Immutable retrieval: `raw/4f626520e282ecbf6287af5c0000333e9078377cac6b902107374c7cd8268323.bin.gz`; retrieved `2026-12-02T18:21:38.938472+00:00`; HTTP `200`; response sha256 `4f626520e282ecbf6287af5c0000333e9078377cac6b902107374c7cd8268323`
  - Exact excerpt `playoff-table` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `932cea70dcdfed8b8f44b505e3da47e41ee32fac51798201500a403659f8cb6d`; bytes 436-691):
    > 16-May
    > 8:00 PM IST
    > Qualifier 1
    > Wankhede Stadium, Mumbai
    > 17-May
    > 8:00 PM IST
    > Eliminator
    > M. Chinnaswamy Stadium, Bengaluru
    > 19-May
    > 8:00 PM IST
    > Qualifier 2
    > M. Chinnaswamy Stadium, Bengaluru
    > 21-May
    > 8:00 PM IST
    > Final
    > Rajiv Gandhi Intl. Cricket Stadium, Hyderabad
    - Interpretation note: The table rows enumerate Qualifier 1, Eliminator, Qualifier 2, and Final.
- `ipl2017-match29-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/matches/0c42ae3c-bcfd-4240-bdcf-69f59788eef4/royal-chal-bangalore-vs-sunrisers-hyderabad/match-details>
  - Establishes: Official match centre identifies RCB vs SRH as Match 29 on 25 Apr 2017 and says it was abandoned without a ball bowled.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/0230450de51c1a6c30d1f4b77f6806d8c72c8e08296edb9682e24819e2c8cdd6.bin.gz`; retrieved `2026-12-02T18:21:47.718712+00:00`; HTTP `200`; response sha256 `0230450de51c1a6c30d1f4b77f6806d8c72c8e08296edb9682e24819e2c8cdd6`
  - Exact excerpt `match29-zero-ball` (claims: zero-ball:29; text sha256 `368c3b8176e734c30dae13505517b898a7190fd484cfd40179b5e714172c5d52`; bytes 0-264):
    > Royal Chal Bangalore vs Sunrisers Hyderabad at Bengaluru, Vivo Indian Premier League, 25 Apr 2017
    > Match Abandoned without a ball bowled
    > RCBRoyal Challengers Bangalore
    > VS
    > SRHSunrisers Hyderabad
    > Match 29•Tue, 25 Apr 2017, 2:30 pm•M Chinnaswamy Stadium, Bangalore
    - Interpretation note: The official match centre binds Match 29 to 'Match Abandoned without a ball bowled'.
- `ipl2017-match29-espn` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2017-1078425/royal-challengers-bangalore-vs-sunrisers-hyderabad-29th-match-1082619/match-report>
  - Establishes: Independently reports Match 29 as abandoned without a toss after rain.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/3a32a0df8969511d0009d7c73225f0c24d523c86af88d7ab7fc255ce5a5fefdc.bin.gz`; retrieved `2026-12-02T18:21:48.506242+00:00`; HTTP `403`; response sha256 `3a32a0df8969511d0009d7c73225f0c24d523c86af88d7ab7fc255ce5a5fefdc`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2017` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2017-1078425/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/b5a2ab6cfd252b9191b41c9cb49f96e9646624c1ce733b46fc1cdc96697f7d59.bin.gz`; retrieved `2026-12-02T18:21:49.951259+00:00`; HTTP `403`; response sha256 `b5a2ab6cfd252b9191b41c9cb49f96e9646624c1ce733b46fc1cdc96697f7d59`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2018
- `ipl2018-60-matches` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/vivo-ipl-lines-up-the-best-global-broadcasters-for-fans-across-the-world>
  - Establishes: Describes IPL 2018 as a 60-match tournament.
  - Does not establish: Does not split the total into league and playoff matches.
  - Immutable retrieval: `raw/eb90e1619e4efcd8ee43b9150b8c448e47299432bb17a7f226f61cad03af80f7.bin.gz`; retrieved `2026-12-02T18:21:39.654909+00:00`; HTTP `200`; response sha256 `eb90e1619e4efcd8ee43b9150b8c448e47299432bb17a7f226f61cad03af80f7`
  - Exact excerpt `season-total-60` (claims: season-total:60; text sha256 `40342713837e7e63dfef822eeca8cad9ad22595e2ff1a2c4f6b6141477479b9b`; bytes 518-713):
    > One of the marquee global sporting events, VIVO IPL 2018 will be played from April 7 to May 27. Spread over 50 days across 10 venues the 60 matches of this T20 extravaganza will be available LIVE
    - Interpretation note: Explicit total-season count. Combined with four playoff stages it implies 56 league matches arithmetically.
- `ipl2018-m56` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/preview-m56-csk-vs-kxip>
  - Establishes: Calls match 56 the final league fixture of IPL 2018.
  - Does not establish: Does not enumerate every league fixture.
  - Immutable retrieval: `raw/134eeaa8877685b9347fabd04d25e816da20452062bc9f7e566798394680b930.bin.gz`; retrieved `2026-12-02T18:21:40.104159+00:00`; HTTP `200`; response sha256 `134eeaa8877685b9347fabd04d25e816da20452062bc9f7e566798394680b930`
  - Exact excerpt `league-m56-final` (claims: league-count:56; text sha256 `6000caf821e61151977032bcba8b903776ceedaa004f88d689ef56fabb94784a`; bytes 132-245):
    > Match 56 – the final league fixture of VIVO IPL 2018, will feature the Chennai Super Kings and Kings XI Punjab.
    - Interpretation note: Explicitly identifies Match 56 as the final league fixture.
- `ipl2018-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/two-playoff-matches-to-be-played-at-eden-gardens-kolkata>
  - Establishes: Lists four IPL 2018 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
  - Immutable retrieval: `raw/386337e11f12a03e5cddef715d9aa2d1af0b9bd5ee95da34978fb94b7463eb67.bin.gz`; retrieved `2026-12-02T18:21:40.510375+00:00`; HTTP `200`; response sha256 `386337e11f12a03e5cddef715d9aa2d1af0b9bd5ee95da34978fb94b7463eb67`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `4b916ef2cd6a188a20fbf2657a0112b621ae7c76fbf1c91758ff56ab30a3f35e`; bytes 447-662):
    > The Qualifier 1 will go ahead as scheduled at the Wankhede Stadium, Mumbai on 22nd May followed by the Eliminator (23rd May) and the Qualifier 2 (25th May) at Kolkata. The final will be staged at Mumbai on 27th May.
    - Interpretation note: The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.
- `espn-schedule-2018` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2018-1131611/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/24ed4b41b062be560a6f20ed52c168c0c59e24f368dc07de5ddeaadb97294c2e.bin.gz`; retrieved `2026-12-02T18:21:49.992517+00:00`; HTTP `403`; response sha256 `24ed4b41b062be560a6f20ed52c168c0c59e24f368dc07de5ddeaadb97294c2e`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2019
- `ipl2019-league-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-full-schedule-for-league-stage-of-vivo-ipl-2019>
  - Establishes: Announces the full IPL 2019 league-stage schedule and says each of the eight franchises would play seven home games in a home-and-away format.
  - Does not establish: The article itself does not print the arithmetic result 56 or enumerate playoff matches.
  - Immutable retrieval: `raw/cfdd52f457fbf8096c60c8d79ca4f1c37d58a6a8c8e303b164c510c8c9141257.bin.gz`; retrieved `2026-12-02T18:21:40.949137+00:00`; HTTP `200`; response sha256 `cfdd52f457fbf8096c60c8d79ca4f1c37d58a6a8c8e303b164c510c8c9141257`
  - Exact excerpt `home-away-arithmetic` (claims: league-count:56; text sha256 `41e9c596023856a1820ea6a9249de1f8f9a1e983fcad6ad3bc51da1b6f03520c`; bytes 312-679):
    > The BCCI is pleased to announce that not only will the entire tournament be held in India, but also each of the eight franchises will play their 7 home games at their respective venues.
    > The Board thanks the Election Commission of India, local police authorities at each venue for their cooperation. This has ensured that the league sticks to the home and away format.
    - Interpretation note: Arithmetic inference: eight franchises, seven home games each, home-and-away pairs imply 56 league matches.
- `ipl2019-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/ipl-announces-venues-for-the-vivo-ipl-2019-playoffs-and-final>
  - Establishes: Lists four IPL 2019 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
  - Immutable retrieval: `raw/7d632248c8be8ff5f1c615bb372f9e9ee04063c5cf5992b6279c7b69ac39bdf6.bin.gz`; retrieved `2026-12-02T18:21:41.370937+00:00`; HTTP `200`; response sha256 `7d632248c8be8ff5f1c615bb372f9e9ee04063c5cf5992b6279c7b69ac39bdf6`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `9d46dddfb575ce5cf48c0df9c9c919cf521412723749b70f977558de6f3015d2`; bytes 220-402):
    > Qualifier 1 will take place in Chennai on 7th May followed by the Eliminator (8th May) and Qualifier 2 (10th May) in Visakhapatnam. The final will be staged in Hyderabad on 12th May.
    - Interpretation note: The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.
- `nr2019-49` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2019-1165643/royal-challengers-bangalore-vs-rajasthan-royals-49th-match-1178424/full-scorecard>
  - Establishes: IPL 2019 Match 49 was a no-result after partial play, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/05af420c44b71c2836f9b785f29e8bee86f3b204ad20d5416b8a54a82929b26f.bin.gz`; retrieved `2026-12-02T18:21:49.572458+00:00`; HTTP `403`; response sha256 `05af420c44b71c2836f9b785f29e8bee86f3b204ad20d5416b8a54a82929b26f`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2019` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2019-1165643/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/10a0cc5d56204db17dc8195fc8bf0e9f01882d0558881ba2c6ffd6a506aa92b9.bin.gz`; retrieved `2026-12-02T18:21:50.036548+00:00`; HTTP `403`; response sha256 `10a0cc5d56204db17dc8195fc8bf0e9f01882d0558881ba2c6ffd6a506aa92b9`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2020
- `ipl2020-league-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-dream11-ipl-2020>
  - Establishes: Allocates the IPL 2020 league-stage fixtures as 24 matches in Dubai, 20 in Abu Dhabi, and 12 in Sharjah, totaling 56 league matches.
  - Does not establish: Does not itself enumerate playoff stages or prove every fixture was completed.
  - Immutable retrieval: `raw/967a87033c596a6755aacfbabff0ec5bfd01d37eae2bcf2fadfaf6105eed1458.bin.gz`; retrieved `2026-12-02T18:21:41.749678+00:00`; HTTP `200`; response sha256 `967a87033c596a6755aacfbabff0ec5bfd01d37eae2bcf2fadfaf6105eed1458`
  - Exact excerpt `venue-sum-56` (claims: league-count:56; text sha256 `53eeca0e22a1a4f6eaa7df65e41012189170da1b3b154c86f2e075599d883dcc`; bytes 948-1024):
    > In all, 24 matches will be held in Dubai, 20 in Abu Dhabi and 12 in Sharjah.
    - Interpretation note: Arithmetic inference: 24 + 20 + 12 = 56 league matches.
- `ipl2020-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-playoffs-and-womens-t20-challenge-2020>
  - Establishes: Lists four IPL 2020 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering or total season count.
  - Immutable retrieval: `raw/14353a6a4811cdd54c2d9a51945bbbcb179e1a380c7419f486b85a095ba91570.bin.gz`; retrieved `2026-12-02T18:21:42.405590+00:00`; HTTP `200`; response sha256 `14353a6a4811cdd54c2d9a51945bbbcb179e1a380c7419f486b85a095ba91570`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `28f54d7554ca212dec52c03d5fa2a4acf472ae9239a0b6ec187db4589960b65f`; bytes 254-579):
    > The Dream11 Indian Premier League (IPL) Playoffs and Final will be played from 5th November to 10th November, 2020 in Dubai and Abu Dhabi. Qualifier 1 will be held in Dubai on 5th November followed by the Eliminator (6th November) and Qualifier 2 (8th November) in Abu Dhabi. The final will be held on 10th November in Dubai.
    - Interpretation note: The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.
- `espn-schedule-2020` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2020-21-1210595/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/569bec59206b68cbb66aa4d36ce39bb8920b3ddaee3b4795951f90ed4ff9398b.bin.gz`; retrieved `2026-12-02T18:21:50.073907+00:00`; HTTP `403`; response sha256 `569bec59206b68cbb66aa4d36ce39bb8920b3ddaee3b4795951f90ed4ff9398b`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2021
- `ipl2021-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-vivo-ipl-2021>
  - Establishes: Explicitly says IPL 2021 had 56 league matches in the original schedule.
  - Does not establish: Does not reflect the later UAE resumption or establish actual completion.
  - Immutable retrieval: `raw/1005563e0570bf7d1187aeef4dbea17d93e41b6859593b44c1dee8af9e2cc9c3.bin.gz`; retrieved `2026-12-02T18:21:42.869390+00:00`; HTTP `200`; response sha256 `1005563e0570bf7d1187aeef4dbea17d93e41b6859593b44c1dee8af9e2cc9c3`
  - Exact excerpt `explicit-56-league` (claims: league-count:56; text sha256 `1d713f33e63c05c3c13d9ace480b5270824fae046e6cedc8e9c5bd1888212f9a`; bytes 893-987):
    > Each team is set to play at four venues during the league stage. Out of the 56 league matches,
    - Interpretation note: Explicit official league-match count.
- `ipl2021-remainder` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-remainder-of-vivo-ipl-2021-in-uae>
  - Establishes: Says 31 remaining matches were scheduled after suspension, names the final league game, and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate all 56 league match numbers in the article text.
  - Immutable retrieval: `raw/c6589656f9236ef12e933e48239b9536452d1b337b530483d04f05643b33cb43.bin.gz`; retrieved `2026-12-02T18:21:43.271236+00:00`; HTTP `200`; response sha256 `c6589656f9236ef12e933e48239b9536452d1b337b530483d04f05643b33cb43`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `3f011233d49517d667765800fe3e30ce73a1e7355726d76fb47fe19f12f97524`; bytes 1306-1528):
    > The 1st Qualifier will be played in Dubai on 10th October. The Eliminator & Qualifier 2 will be played in Sharjah on 11th & 13th October respectively with Dubai hosting the Final of VIVO IPL 2021 on 15th October this year.
    - Interpretation note: The sentence enumerates the first qualifier, Eliminator, Qualifier 2, and Final in order.
- `espn-schedule-2021` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2021-1249214/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 56, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/6d07b97bb7a416a78cb828392e661e72c445b7d8c90b95a9d2cb1ec2187e2b9c.bin.gz`; retrieved `2026-12-02T18:21:50.120897+00:00`; HTTP `403`; response sha256 `6d07b97bb7a416a78cb828392e661e72c445b7d8c90b95a9d2cb1ec2187e2b9c`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2022
- `ipl2022-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2022>
  - Establishes: Explicitly says IPL 2022 would have 70 league matches and 4 playoff games.
  - Does not establish: At announcement time it did not name all playoff venues or prove actual completion.
  - Immutable retrieval: `raw/d9034137bdf6b9da3c79adb5c3319ee4cbd2f0bc806c126047d477897d53b93f.bin.gz`; retrieved `2026-12-02T18:21:43.741016+00:00`; HTTP `200`; response sha256 `d9034137bdf6b9da3c79adb5c3319ee4cbd2f0bc806c126047d477897d53b93f`
  - Exact excerpt `explicit-70-plus-4` (claims: league-count:70, playoff-count:4; text sha256 `a60933a64299d7f62644aee63ae53406ee7803ee0cfcff83678e4684cff0b9a4`; bytes 316-414):
    > A total number of 70 league matches and 4 Playoff games will be played in the duration of 65 days.
    - Interpretation note: Explicit official league-match and playoff-count evidence.
- `ipl2022-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-playoffs-and-womens-t20-challenge-2022>
  - Establishes: Lists four IPL 2022 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering.
  - Immutable retrieval: `raw/9c857af751f34623f20e906c6d14887c9a1d60b2ff92bfc74ff193fc0a80f76a.bin.gz`; retrieved `2026-12-02T18:21:44.137968+00:00`; HTTP `200`; response sha256 `9c857af751f34623f20e906c6d14887c9a1d60b2ff92bfc74ff193fc0a80f76a`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `b79b577c758ab758aa298169d9bf79c3b11adb98c69f1908e7951c6def094103`; bytes 271-619):
    > The TATA Indian Premier League (IPL) Playoffs and Final will be played from 24th May to 29th May, 2022 in Kolkata and Ahmedabad. Qualifier 1 will be held in Eden Gardens, Kolkata on 24th May followed by the Eliminator on 25thMay. The Narendra Modi Stadium in Ahmedabad will host Qualifier 2 and the TATA IPL final on 27th and 29th May respectively.
    - Interpretation note: The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.
- `espn-schedule-2022` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2022-1298423/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/071c015b498864f1d8bf84d74dcca2eec49fdd4e34cb47edefe7be840234c1d3.bin.gz`; retrieved `2026-12-02T18:21:50.166929+00:00`; HTTP `403`; response sha256 `071c015b498864f1d8bf84d74dcca2eec49fdd4e34cb47edefe7be840234c1d3`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2023
- `ipl2023-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2023>
  - Establishes: Explicitly says IPL 2023 would have 70 league-stage matches.
  - Does not establish: At announcement time it did not name playoff venues or prove actual completion.
  - Immutable retrieval: `raw/b9335bfe07846769e9e58612fccd4a7f4bafa040c94256c0788febb947a981b7.bin.gz`; retrieved `2026-12-02T18:21:44.577028+00:00`; HTTP `200`; response sha256 `b9335bfe07846769e9e58612fccd4a7f4bafa040c94256c0788febb947a981b7`
  - Exact excerpt `explicit-70-league` (claims: league-count:70; text sha256 `03badfa91c2736cbbadae12c111e9084fc2f235758b672d1864c39e52b287e64`; bytes 531-625):
    > A total of 70 league stage matches will be played across 12 venues over the course of 52 days.
    - Interpretation note: Explicit official league-match count.
- `ipl2023-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-and-venue-details-for-tata-ipl-2023-playoffs-and-final>
  - Establishes: Lists four IPL 2023 playoff matches: Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not establish league-stage numbering.
  - Immutable retrieval: `raw/e8a8f4b2f47f1a88f3556d1a6e61bf8bc0cdb918419417d683723e1ef71a218a.bin.gz`; retrieved `2026-12-02T18:21:45.152412+00:00`; HTTP `200`; response sha256 `e8a8f4b2f47f1a88f3556d1a6e61bf8bc0cdb918419417d683723e1ef71a218a`
  - Exact excerpt `playoff-sequence` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `ee98ec2903cfc0499486c5e4f3a81a2997383dda01f7185fde4a4c342b54cf51`; bytes 239-713):
    > The Board of Control for Cricket in India (BCCI) on Friday announced the schedule of the TATA Indian Premier League (IPL) 2023 playoffs and final. The playoffs and final will be played from 23rd May to 28th May 2023 in Chennai and Ahmedabad. The Qualifier 1 will be held on 23rd May at the M. A. Chidambaram Stadium followed by the Eliminator on 24th May.
    > The Narendra Modi Stadium in Ahmedabad will host Qualifier 2 and the TATA IPL final on 26th and 28th May respectively.
    - Interpretation note: Adjacent sentences enumerate Qualifier 1, Eliminator, Qualifier 2, and Final.
- `nr2023-45` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/lucknow-super-giants-vs-chennai-super-kings-45th-match-1359519/match-report>
  - Establishes: IPL 2023 Match 45 was a no-result after 19.2 overs of the first innings.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/d10d2db36e824688f58f09b9f95d26452f6716af878eca3669914628b3f2af53.bin.gz`; retrieved `2026-12-02T18:21:49.620276+00:00`; HTTP `403`; response sha256 `d10d2db36e824688f58f09b9f95d26452f6716af878eca3669914628b3f2af53`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2023` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2023-1345038/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/6b5430f4e3e8376371eb00ff9e992a8127d9169f5629965573a90bef07e55cee.bin.gz`; retrieved `2026-12-02T18:21:50.223828+00:00`; HTTP `403`; response sha256 `6b5430f4e3e8376371eb00ff9e992a8127d9169f5629965573a90bef07e55cee`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2024
- `ipl2024-schedule-pdf` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/cms/files/jot2qw8s50z1/5IJ3WQSvV6qNcSdb9SmK80/1eb887bd527570021a74ea2f08123150/1711346895837_TATA_IPL_2024_Schedule_F.pdf>
  - Establishes: The official schedule table numbers rows 1-70 as league fixtures and rows 71-74 as Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: It is a schedule, not proof that every fixture was played; rows may change under BCCI discretion.
  - Immutable retrieval: `raw/8f10485ebf3dd8feb8d04371650795e3dbca2a610e243b99db681188a54cb8ba.bin.gz`; retrieved `2026-12-02T18:18:05+00:00`; HTTP `200`; response sha256 `8f10485ebf3dd8feb8d04371650795e3dbca2a610e243b99db681188a54cb8ba`
  - Exact excerpt `league-row-70` (claims: league-count:70; text sha256 `948cad25d65290f24205da49ee2cec37aefb0b2080a5107dae2d05a2e2e2afca`; bytes 5422-5487):
    > 70 59 19-May-24 Sun 7:30PM Rajasthan Royals Kolkata Knight Riders
    - Interpretation note: The schedule's match-number column reaches 70 immediately before playoff rows 71-74.
  - Exact excerpt `playoff-rows-71-74` (claims: playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `948cad25d65290f24205da49ee2cec37aefb0b2080a5107dae2d05a2e2e2afca`; bytes 5525-5765):
    > 71 61 21-May-24 Tue 7:30PM Qualiﬁer 1 Ahmedabad
    > 72 62 22-May-24 Wed 7:30PM Eliminator Ahmedabad
    > 63 23-May-24 Thu Break Day
    > 73 64 24-May-24 Fri 7:30PM Qualiﬁer 2 Chennai
    > 65 25-May-24 Sat Break Day
    > 74 66 26-May-24 Sun 7:30PM FINAL Chennai
    - Interpretation note: Rows 71-74 enumerate Qualifier 1, Eliminator, Qualifier 2, and FINAL; PDF extraction preserves the ligature in Qualiﬁer.
- `ipl2024-match63-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-63-gt-vs-kkr-match-report>
  - Establishes: Says IPL 2024 Match 63, GT vs KKR, was abandoned without a ball bowled after persistent rain.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/7ad8e888a8569453c815e82d8e796f25c4b1b4b289bbfdc1f282623eea4464bb.bin.gz`; retrieved `2026-12-02T18:18:05+00:00`; HTTP `200`; response sha256 `7ad8e888a8569453c815e82d8e796f25c4b1b4b289bbfdc1f282623eea4464bb`
  - Exact excerpt `match63-zero-ball` (claims: zero-ball:63; text sha256 `a1a4b8a02da42fe24a79cc3119e5504f9a551b2491da618e6434970569e86820`; bytes 95-331):
    > Persistent rain at the Narendra Modi Stadium in Ahmedabad led to the abandonment of Match 63 of the TATA Indian Premier League (IPL) 2024 match between Gujarat Titans (GT) and the Kolkata Knight Riders (KKR) without a ball being bowled.
    - Interpretation note: The sentence explicitly binds Match 63 to abandonment without a ball bowled.
- `ipl2024-match66-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-66-srh-vs-gt-match-report>
  - Establishes: Says IPL 2024 Match 66, SRH vs GT, was washed out without a ball bowled and without a toss.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/32da6ba2c8bdd66cb5696ff6415743b16ce53fd9a96ed81a1ecc8732e5e9c05a.bin.gz`; retrieved `2026-12-02T18:21:48.598122+00:00`; HTTP `200`; response sha256 `32da6ba2c8bdd66cb5696ff6415743b16ce53fd9a96ed81a1ecc8732e5e9c05a`
  - Exact excerpt `match66-zero-ball` (claims: zero-ball:66; text sha256 `00dcae1b5a211f2908ac2b7fe0a6e7b8b935563cbc1e87bd23e650a28ff9f0c3`; bytes 14-389):
    > TATA IPL 2024 Match 66 , SRH Vs GT - Match Report
    > Share
    > Thu 16 May 2024, 4:58 pm
    > The Tata Indian Premier League (IPL) 2024 match between Sunrisers Hyderabad (SRH) and Gujarat Titans (GT) was washed out, without a ball being bowled, due to rain. Persistent rain at the Rajiv Gandhi International Stadium in Hyderabad led to a complete washout, as a toss too wasn’t feasible.
    - Interpretation note: The page title binds Match 66 and the first paragraph says the match was washed out without a ball bowled.
- `ipl2024-match70-official` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/tata-ipl-2024-match-70-rr-vs-kkr-match-report>
  - Establishes: Says IPL 2024 Match 70, RR vs KKR, was abandoned without a ball bowled; unlike matches 63/66, a toss occurred and the match had been reduced to seven overs a side.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/9667585ea0ea3820d0ca7bbeb2dfd25faa69de6cd8e9e728283b64c19ca723a1.bin.gz`; retrieved `2026-12-02T18:21:49.057179+00:00`; HTTP `200`; response sha256 `9667585ea0ea3820d0ca7bbeb2dfd25faa69de6cd8e9e728283b64c19ca723a1`
  - Exact excerpt `match70-zero-ball` (claims: zero-ball:70; text sha256 `8bee542ebef3647d59281c7bfa4535e97db1b9f1c036ea0324fe4581bb8d7228`; bytes 95-575):
    > The Match 70 of the TATA Indian Premier League 2024 between Rajasthan Royals and Kolkata Knight Riders was abandoned, without a ball being bowled, due to rain. Persistent rains at the Barsapara Cricket Stadium in Guwahati delayed the toss and while the rain did stop late, temporarily, it allowed for the toss to take place. The match was reduced to 7-overs-a-side as the Kolkata Knight Riders won the toss and elected to field. But the rains returned soon and forced abandonment.
    - Interpretation note: The sentence explicitly binds Match 70 to abandonment without a ball bowled after a late toss/reduction.
- `ipl2024-match70-espn` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/rajasthan-royals-vs-kolkata-knight-riders-70th-match-1426308/match-report>
  - Establishes: Independently confirms the Match 70 washout, late toss, and no play.
  - Does not establish: Does not state whether a Cricsheet JSON should exist.
  - Immutable retrieval: `raw/569608fac88d164ba2216186b1dd022b7c41b2bec1d8ecb5cd5cecf98873bc86.bin.gz`; retrieved `2026-12-02T18:18:05+00:00`; HTTP `403`; response sha256 `569608fac88d164ba2216186b1dd022b7c41b2bec1d8ecb5cd5cecf98873bc86`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2024` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/indian-premier-league-2024-1410320/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/ac228924fd75d398e37182bcb2142cbd5b31c5981608386ae38157553f0838de.bin.gz`; retrieved `2026-12-02T18:18:05+00:00`; HTTP `403`; response sha256 `ac228924fd75d398e37182bcb2142cbd5b31c5981608386ae38157553f0838de`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2025
- `ipl2025-schedule` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-tata-ipl-2025>
  - Establishes: Explicitly describes IPL 2025 as a 74-match season and names the playoff stages.
  - Does not establish: The original playoff venues/dates were later revised after suspension; the count claim remains separate.
  - Immutable retrieval: `raw/d512ff2eeab1abd9a42e84e6410f40f1de89322d00aa7e869ba7759ad96cbe34.bin.gz`; retrieved `2026-12-02T18:21:45.552783+00:00`; HTTP `200`; response sha256 `d512ff2eeab1abd9a42e84e6410f40f1de89322d00aa7e869ba7759ad96cbe34`
  - Exact excerpt `season-total-74` (claims: season-total:74; text sha256 `b76856c78daf74fbbb8de7351350339ecebb758df53d337f799d344289975882`; bytes 412-508):
    > The 74 matches of the season will be played across 13 venues and will include 12 double-headers.
    - Interpretation note: Explicit total-season count. The playoff article supplies the 70/4 split directly.
- `ipl2025-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/schedule-for-tata-ipl-2025-playoffs-announced>
  - Establishes: Says the playoffs followed 70 league-stage matches and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate league match numbers.
  - Immutable retrieval: `raw/27351e0882838cba1b96f09a9384e49134e2bdddea5239e56fffcac452678733.bin.gz`; retrieved `2026-12-02T18:21:45.964738+00:00`; HTTP `200`; response sha256 `27351e0882838cba1b96f09a9384e49134e2bdddea5239e56fffcac452678733`
  - Exact excerpt `league-70-playoff-sequence` (claims: league-count:70, playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `fea5b4659ad8505ac5d3d07ed54abf7d873fa9a6df9a98866e9f804dcbbc317e`; bytes 310-1099):
    > After 70 action-packed league-stage matches filled with energy, drama, thrill, and entertainment; the spotlight will shift to the New PCA Stadium in New Chandigarh as it gears up to host the much-awaited Qualifier 1 - featuring the top-two ranked sides on Thursday, May 29 followed by an engrossing Eliminator clash on Friday, 30 May.
    > The excitement will elevate further as Ahmedabad’s Narendra Modi Stadium, the world’s largest cricket stadium in the world will host an electrifying Qualifier 2 and the grand Final. The Qualifier 2, to be played between the loser of Qualifier 1 and the winner of the Eliminator, will take place on Sunday, June 1. The highly-anticipated summit clash, which will crown the winner of the 18th Season of TATA IPL, is set to be played on Tuesday, June 3.
    - Interpretation note: The passage explicitly says 70 league-stage matches and enumerates Qualifier 1, Eliminator, Qualifier 2, and Final.
- `nr2025-44` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/kolkata-knight-riders-vs-punjab-kings-44th-match-1473481/match-report>
  - Establishes: IPL 2025 Match 44 was a no-result after partial play, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/547aa30b234eee7659bf98f14439a08cd8bd1aa6a4528a9cf044a64d65482f34.bin.gz`; retrieved `2026-12-02T18:21:49.660515+00:00`; HTTP `403`; response sha256 `547aa30b234eee7659bf98f14439a08cd8bd1aa6a4528a9cf044a64d65482f34`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `nr2025-55` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/sunrisers-hyderabad-vs-delhi-capitals-55th-match-1473492/match-report>
  - Establishes: IPL 2025 Match 55 was abandoned after the first innings, leaving a no-result with ball data.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/598fc5c685749b39a59adc259f7a4f7bd831c362ca9861736709a1858b865898.bin.gz`; retrieved `2026-12-02T18:21:49.722605+00:00`; HTTP `403`; response sha256 `598fc5c685749b39a59adc259f7a4f7bd831c362ca9861736709a1858b865898`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `nr2025-58` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/story/ipl-2025-pbks-dc-match-in-dharamsala-abandoned-after-floodlight-failure-1485421>
  - Establishes: IPL 2025 Match 58 was abandoned after 10.1 overs because of a significant technical/floodlight failure.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/53f5bbb8a394844b434b20d774b061d7502ed0714ccdb2c20ab4074bfad9c13d.bin.gz`; retrieved `2026-12-02T18:21:49.773932+00:00`; HTTP `403`; response sha256 `53f5bbb8a394844b434b20d774b061d7502ed0714ccdb2c20ab4074bfad9c13d`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2025` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2025-1449924/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/93166d49f1187fbfbb31a5eefe4392292d71b6c759d13dc02e4958850b013dd3.bin.gz`; retrieved `2026-12-02T18:21:50.266169+00:00`; HTTP `403`; response sha256 `93166d49f1187fbfbb31a5eefe4392292d71b6c759d13dc02e4958850b013dd3`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated

### 2026
- `ipl2026-first-phase` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-first-phase-of-tata-ipl-2026>
  - Establishes: Says the first IPL 2026 league-schedule phase contained 20 matches.
  - Does not establish: Does not alone establish the full-season denominator.
  - Immutable retrieval: `raw/ea569ad7b8a3db5097b8840ccc3d46d8cca595a27b6bb54dd0f4a8d94d7c3265.bin.gz`; retrieved `2026-12-02T18:21:46.395198+00:00`; HTTP `200`; response sha256 `ea569ad7b8a3db5097b8840ccc3d46d8cca595a27b6bb54dd0f4a8d94d7c3265`
  - Exact excerpt `first-phase-20` (claims: league-phase-count:20; text sha256 `c0e92ebdb630825bceab81ad3b994d2ac252f6c955087fb294ac441e55d91f7c`; bytes 763-921):
    > A total of 20 matches will be played across 10 venues: Bengaluru, Mumbai, Guwahati, New Chandigarh, Lucknow, Kolkata, Chennai, Delhi, Ahmedabad and Hyderabad.
    - Interpretation note: First-phase component of the league-count arithmetic; not sufficient by itself.
- `ipl2026-second-phase` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/bcci-announces-schedule-for-second-phase-of-tata-ipl-2026>
  - Establishes: Says the remainder of the IPL 2026 league stage comprised 50 matches.
  - Does not establish: Does not name playoff stages or prove final completion.
  - Immutable retrieval: `raw/1a1833b5391cae8921b70339e647c89794ec1f6afeed5894b765e3955a1b00de.bin.gz`; retrieved `2026-12-02T18:21:46.851475+00:00`; HTTP `200`; response sha256 `1a1833b5391cae8921b70339e647c89794ec1f6afeed5894b765e3955a1b00de`
  - Exact excerpt `second-phase-50` (claims: league-phase-count:50; text sha256 `7bec832039de6eac18800477b2ab34d5b70ac61e67e76958d2a17b155d23d4d3`; bytes 342-472):
    > The remainder of the league stage, comprising 50 matches, will be played from April 13 to May 24, 2026, across 12 venues in India.
    - Interpretation note: Second-phase component of the league-count arithmetic; not sufficient by itself.
- `ipl2026-playoffs` — IPLT20/BCCI, retrieved 2026-12-02: <https://www.iplt20.com/news/article/schedule-for-tata-ipl-2026-playoffs-announced-ahmedabad-to-host-grand-finale>
  - Establishes: Refers to 70 IPL 2026 league-stage matches and lists Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not enumerate league match numbers.
  - Immutable retrieval: `raw/4e5f6c5f991f3bedaca90e54944fff501d1bcaf3dfb04a87ec7b5df3293b2540.bin.gz`; retrieved `2026-12-02T18:21:47.280204+00:00`; HTTP `200`; response sha256 `4e5f6c5f991f3bedaca90e54944fff501d1bcaf3dfb04a87ec7b5df3293b2540`
  - Exact excerpt `league-70-playoff-sequence` (claims: league-count:70, playoff-count:4, playoff-stage:qualifier-1, playoff-stage:eliminator, playoff-stage:qualifier-2, playoff-stage:final; text sha256 `2a0a7e1f2cfb3f1e563fc15e64cee76fac329b000670deff6e6d93cfd81cb2b1`; bytes 423-1262):
    > Following 70 high-intensity league-stage matches defined by outstanding performances and edge-of-the-seat moments, the tournament now enters its decisive phase. Qualifier 1, featuring the top two teams in the standings, will be played on May 26 at the HPCA Stadium in Dharamshala, with a direct berth in the Final at stake.
    > The action will then move to the New International Cricket Stadium in New Chandigarh, which will host the Eliminator on May 27 between the third and fourth-placed teams. The same venue will also stage Qualifier 2 on May 29, where the loser of Qualifier 1 will face the winner of the Eliminator to determine the second finalist.
    > The season will conclude with the grand Final on May 31 at the Narendra Modi Stadium in Ahmedabad — the world’s largest cricket stadium — setting the stage for a spectacular finale.
    - Interpretation note: The passage explicitly says 70 league-stage matches and enumerates Qualifier 1, Eliminator, Qualifier 2, and Final.
- `nr2026-12` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2026-1510719/kolkata-knight-riders-vs-punjab-kings-12th-match-1527685/full-scorecard>
  - Establishes: IPL 2026 Match 12 was a no-result after 3.4 overs, so ball-by-ball records can exist despite no result.
  - Does not establish: Does not bear on whether unrelated zero-ball matches should have Cricsheet JSON files.
  - Immutable retrieval: `raw/2b6b67f08251c1188a30ce485426258f85259b8c5ff03c93866ef2d12fccd443.bin.gz`; retrieved `2026-12-02T18:21:49.811430+00:00`; HTTP `403`; response sha256 `2b6b67f08251c1188a30ce485426258f85259b8c5ff03c93866ef2d12fccd443`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
- `espn-schedule-2026` — ESPNcricinfo, retrieved 2026-12-02: <https://www.espncricinfo.com/series/ipl-2026-1510719/match-schedule-fixtures-and-results>
  - Establishes: Season schedule/results enumerate league matches numbered through 70, followed by Qualifier 1, Eliminator, Qualifier 2, and Final.
  - Does not establish: Does not assign the repository's prototype match keys, validate Cricsheet payload contents, or explain source omissions by itself.
  - Immutable retrieval: `raw/5b436f34235b3162c89d1cbfbbd1d9481073ee6765241e9cd2f141e6abd776f7.bin.gz`; retrieved `2026-12-02T18:21:50.310697+00:00`; HTTP `403`; response sha256 `5b436f34235b3162c89d1cbfbbd1d9481073ee6765241e9cd2f141e6abd776f7`
  - Retrieval/extraction failure recorded: public retrieval failed honestly (HTTP 403); no corroborating excerpt was fabricated
