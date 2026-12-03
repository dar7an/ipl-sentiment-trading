# ipl-sentiment-trading

**Cricket fans argue online. Bookmakers set prices. This project asks: when the crowd disagrees with the price, who's right?**

It replays the IPL 2024 season — saved match data, saved comments, saved odds — and lets an AI judge the mood of the crowd every few minutes. If the crowd's mood and the price disagree enough, it makes a *pretend* bet and keeps score. No real money ever moves.

## The story in one picture

![Fans' comments, bookmaker odds, and every ball feed into Jev, a small AI judge. Plain math turns Jev's answers into fair prices and bet sizes. A paper book keeps score. Gemma 4 writes commentary.](docs/img/big-picture.svg)

## The idea

- Every few minutes of a match, fans post comments like *"KKR are on fire!"*
- At the same time, the bookmaker's odds say how likely each team is to win.
- This project reads the comments, works out which team the crowd believes in, and compares that to the price.
- If the crowd is more excited than the price — or less — there might be an opportunity. It pretends to bet, then checks at the end whether the bet would have won.

The whole thing runs on old data. Think of it as a flight simulator for a trading idea, not a betting app.

## Meet Jev — the judge

The hard part isn't math. It's *judgment*: is a comment really about the match? Which team does it support? Is the crowd's edge real, or just noise?

**Jev** is a small AI model built for exactly this. You give it a situation (the comments, the score, the odds) plus a list of typed questions, and it answers every question in one go — with probabilities, not guesses:

- *"Is this comment about the game?"* → yes/no, with a probability
- *"Which team is it about?"* → KKR / SRH / neither, with probabilities
- *"How upbeat is it?"* → a score from 0 to 5

Because all the questions go in one request, reading 30 comments costs about as much as reading one — and every single answer is written down in a log you can audit.

![The five jobs Jev does: read each comment, judge the moment, veto shaky bets, rate the drama, tidy the notes.](docs/img/jev-five-jobs.svg)

**Important:** Jev never does arithmetic. Fair prices, bet sizes, and winnings are plain code — you can check every number by hand.

## A real decision, step by step

On the 2024 final (KKR vs SRH), the crowd leaned hard toward KKR — but the market already knew that. Here's one moment, exactly as it happened:

![A fan comment gets read by Jev, 30 comments lean KKR, the market says 82% while the crowd implies ~88% — a +5.9% gap — but the gate asks "is it genuine?" and answers 0.40: no.](docs/img/one-decision.svg)

That's the point of the optional gate: before any pretend bet, Jev is asked one last question — *"is this edge genuine?"* — and anything under 50% sure gets rejected. (If Jev gives no clear answer, nothing is vetoed — the bet goes through.) The gate is now off by default because it is an intervention being tested, not part of the base measurement.

The older final-match example was a specific gate-on exploratory run, not a current benchmark. Current reproducible offline results belong in versioned experiment reports rather than in this README, because data-integrity fixes can change them.

## What it looks like

`ipl-ui` serves a small web dashboard: pick a match, press Analyze, replay the game interval by interval — price vs. crowd view, the paper account, and every Jev decision laid out as chips and tables.

![The dashboard: crowd view vs price, the paper account, and every Jev decision.](docs/img/dashboard.png)

## Try it

You need Python 3.11+ and Node 18+.

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest                                  # tests use no API keys
.venv/bin/ipl-analyze analyze 74 --sentiment vader # works with zero API keys

export TYPESAFE_API_KEY=...   # turns on Jev
export GEMINI_API_KEY=...     # turns on the commentary writer
.venv/bin/ipl-analyze analyze 74 --sentiment jev --narrative
.venv/bin/ipl-analyze eval 74 --sentiment jev      # Jev vs. baseline + cost report
.venv/bin/ipl-analyze audit-data --format md       # measure frozen-data integrity

cd web && npm ci && npm run build && cd ..        # build the locked UI
.venv/bin/ipl-ui              # open http://localhost:8000
```

See `.env.example` for all the keys. Without keys everything still works — sentiment falls back to the offline VADER baseline and there's no commentary.

VADER downloads its NLTK lexicon on first use. Run setup as the same user that
runs the app. Set `NLTK_DATA` to an existing private directory if the default
user data directory is unsuitable; do not use a shared writable directory.
For a replay without API calls, unset `TYPESAFE_API_KEY`, `JEV_API_KEY`,
`GEMINI_API_KEY`, and `GOOGLE_API_KEY`, and set `PYTHON_DOTENV_DISABLED=1` so a
local `.env` cannot restore them. VADER mode does not call the Jev trade gate unless `--trade-gate` is explicitly enabled
and a key is present.

After pulling dependency updates, run `.venv/bin/pip install -e ".[dev]"`
again and rebuild with `npm ci && npm run build` in `web/`. The package requires
certifi 2026.10.19+ and NLTK 3.10.4+, so this also upgrades older pip installs.
To reproduce the exact Python versions tested by CI, use `uv sync --locked`
instead. A lockfile change alone does not update an existing environment.
Restart the app only after the updated environment passes its checks.

## Research integrity

The saved 2024 data is useful for development, but it is **not yet clean enough to prove or disprove a predictive edge**. The audit shows wrong or unverifiable timestamps in parts of the corpus, retrospective Reddit upvotes, missing XI-publication times, mixed bookmakers, and prices whose exact availability time is not proven.

The replay therefore makes conservative choices by default:

- comments outside their assigned time window are quarantined and counted;
- retrospective upvotes are ignored unless `--use-upvotes` is explicitly requested for a legacy replication run;
- the optional Jev trade gate is off unless `--trade-gate` is explicitly requested.

The dashboard also includes a research-evidence panel served from `/api/research-summary`. It summarizes the current exploratory forecast comparison, timing diagnostics, contamination-control status, multi-season source coverage, and limitations so negative or inconclusive evidence is visible beside the match replay.

Reproduce the main offline experiment artifacts with:

```bash
.venv/bin/ipl-analyze walkforward --output-dir research-output --stem walkforward-vader
.venv/bin/ipl-analyze walkforward --team-strength --output-dir research-output --stem walkforward-team-strength
.venv/bin/ipl-analyze leadlag --output-dir research-output --stem leadlag-vader
.venv/bin/ipl-analyze execution-experiment --output-dir research-output --stem simulated-execution-vader
.venv/bin/ipl-analyze player-xi-sensitivity --output-dir research-output --stem cricsheet-player-strength-sensitivity --linkage-stem cricsheet-player-linkage
.venv/bin/ipl-analyze phase-sensitivity-from-artifact --input docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket-predictions.json --reference-artifact docs/research/experiments/2026-12-02-frozen-walkforward-vader-causal-cricket.json --output-dir research-output --stem phase-heterogeneity-vader
.venv/bin/ipl-analyze verify-artifact-index
```

Large machine-readable research artifacts may be stored as deterministic `.json.gz` or `.jsonl.gz` files with `.integrity.json` sidecars. The commands above use the logical uncompressed paths; repository readers transparently verify and decompress the compressed storage.

Read `docs/research/SCIENTIFIC_FINDINGS_2026-12-02.md` for the current evidence synthesis, `docs/research/RESEARCH_LEDGER.md` for the running research record, `docs/research/DATA_INTEGRITY_BASELINE.md` for the measured baseline, and `research-output/provenance-evidence/denominator-20261202T181805Z/manifest.json` for hash-pinned season-denominator evidence.

## Words you might not know

- **Paper trading** — pretending to bet, keeping score honestly.
- **Odds → probability** — a bookmaker's price implies a win chance, minus a built-in fee we remove first ("de-vig").
- **Edge** — the gap between our view and the market's.
- **Kelly staking** — a cautious formula for "how much to risk": tiny edges get tiny bets.
- **Gate veto** — Jev's last-minute "I don't believe this edge is real" no.
- **VADER** — the classic word-list sentiment tool; our free baseline that needs no AI keys.

## Where things live

```
data/            the saved 2024 season — comments, balls, odds (read-only)
src/ipl_sentiment_trading/
  jev/           talking to Jev: client, questions, the audit log
  sentiment/     turning comments into a crowd score
  market/        bookmaker prices → fair probabilities
  signal/ policy/ ledger/   the math: view → size → pretend book
  narrate/       Gemma 4 commentary, routed by Jev's drama score
  pipeline/ eval/ ui/       run it / measure it / show it
web/             the React + StyleX dashboard
ARCHITECTURE.md  the design spec for grown-ups
```

## The fine print

This is a research demo. It's not live betting, it's not a broker, and past cricket games don't predict anything else. The saved data is the product; the AI prose is decoration.
