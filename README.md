# Scout

Find Telegram channels for an ad campaign. Give Scout a brief (product, audience, language, budget,
max price per post, target cost per follower) and it returns a ranked shortlist where every channel
has a score you can take apart: topic fit, audience quality, fraud risk with reasons, and a CPM/CPF
forecast. A budget plan picks the best channels that fit the money.

![Shortlist report](docs/screenshots/shortlist-report.jpg)

Channels dropped as fraud risk are listed with the reason, so a buyer can check the call:

![Flagged channels](docs/screenshots/flagged-channels.jpg)

> The screenshots and numbers in this README come from the **synthetic demo catalogue**
> (`src/scout/providers/demo.py`): made-up channels with known fraud labels. They show the pipeline
> working end to end; they are not measurements on real Telegram channels.

## How it works

```
brief ─► discover ─► fetch (cached) ─► fit ─► quality ─► fraud ─► price ─► rank ─► budget plan
```

| Step | What it does | Where |
|---|---|---|
| Discover | Keyword search from the provider, then expands through similar channels and the channels that candidates repost from (known promotion farms are not expanded). | `pipeline.py` |
| Fit | TF-IDF cosine between the brief and each channel's title, description and recent posts. The top candidates then go to Claude in batches, which names the topic and scores audience fit 0-100 with a one-line reason. Without an API key it stays on TF-IDF. | `fit.py` |
| Quality | Median views / subscribers (ER), ERR with forwards, spread of post views, share of ad posts (`#ad`, `#реклама`, `erid`…), posting rate, channel age, 30-day growth. | `metrics.py` |
| Fraud | Subscriber spikes with no inbound mentions nearby; near-identical views on every post (bots); low reach for the channel size (dead or bought audience); views above subscriber count; reposts from known promotion farms or mostly one source; ad-heavy feed. Each flag adds to a 0-1 risk score and writes a reason. | `fraud.py` |
| Price | Price per post from the catalogue, a manual quote, or estimated from views × category CPM. Expected followers = real reach × follow rate, where reach is discounted by fraud risk. CPF uses past campaign data when you have it. | `pricing.py` |
| Rank | `score = fit·w₁ + quality·w₂ + (1 − risk)·w₃ + min(target CPF / CPF, 1)·w₄`, weights in config. High-risk and over-limit channels are excluded. Every channel keeps its four weighted parts and a plain-English explanation. | `ranking.py` |
| Budget plan | Walks the ranked list and marks channels until the total budget is used. | `ranking.py` |

All thresholds and weights are in `src/scout/config.py` and can be overridden with a YAML file
(`examples/settings.yaml`).

## Fraud flags: how well they work

`scout eval-fraud` scores the flags against the labelled synthetic set. About 30% of those channels
are deliberately borderline: smaller spikes, bots with jitter, farms not on the known list, and
clean channels with real but unrecorded spikes or a tired audience. On three held-out seeds of
300 channels each:

| Seed | Recall | Precision | False alarms on clean channels |
|---|---|---|---|
| 101 | 87.5% | 87.5% | 4.0% |
| 202 | 82.5% | 92.9% | 1.7% |
| 303 | 94.2% | 89.0% | 3.5% |

The weak spot is view bots that add jitter to their counts (14/21 caught on seed 101). On real data
the next steps would be a labelled set of real channels and per-hour view curves (bots deliver
views in a flat line, people in a decay curve).

## Data sources

Scout uses official APIs or data you own, no scraping.

| Provider | Needs | Status |
|---|---|---|
| `demo` | nothing | Default. Synthetic channels with fraud labels. |
| `tgstat` | `TGSTAT_TOKEN` (paid TGStat API) | Search, channel info, posts, daily subscribers, mentions. Written from TGStat's API docs and tested against mocked responses; **not yet run against the live API**. |
| `telegram` | `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` (my.telegram.org) | Telethon reader for public channel posts, views, forwards and repost sources. Telegram has no topic search, so use it to enrich channels found elsewhere. **Not yet run against live Telegram.** |

Add another source (Telemetr, your own price sheet) by implementing `search` and `fetch` in a
`Provider` subclass.

## Run it

```bash
uv sync
uv run scout run examples/brief.json --html report.html --csv shortlist.csv
uv run scout eval-fraud -v
uv run scout serve            # http://localhost:8000/docs
```

Set `ANTHROPIC_API_KEY` (or run `ant auth login`) to turn on the Claude fit step; `--no-llm` keeps it
off. Model: `claude-opus-5-5` by default, change it with `SCOUT_MODEL`. Only the top 150 candidates
by TF-IDF go to the model, in batches of 25, and the cost is reported on every run.

With Docker (API, RQ worker, Postgres, Redis):

```bash
cp .env.example .env    # optional: tokens; empty = demo data
docker compose up --build
```

The compose file has not been run yet on the machine this was written on (no Docker daemon there);
the app itself is tested with SQLite and with the in-process job runner.

## API

![API](docs/screenshots/api-docs.jpg)

```bash
curl -X POST localhost:8000/jobs -H 'content-type: application/json' -d @examples/brief.json
curl localhost:8000/jobs/<id>              # status + shortlist JSON
curl localhost:8000/jobs/<id>/csv
open http://localhost:8000/jobs/<id>/report
curl -X POST localhost:8000/jobs/<id>/sheets -H 'content-type: application/json' -d '{"spreadsheet_id": "..."}'
```

`POST /shortlist` runs a brief synchronously. With `REDIS_URL` set, jobs go to an RQ queue;
otherwise they run in the API process. Set `SCOUT_API_KEY` to require an `X-API-Key` header.
Google Sheets export uses a service account (`GOOGLE_APPLICATION_CREDENTIALS`); share the sheet
with its email first.

Example output: [`docs/sample-shortlist.json`](docs/sample-shortlist.json),
[`docs/sample-report.html`](docs/sample-report.html).

## Tests

```bash
uv run pytest
```

22 tests: each fraud flag, quality metrics, price sources, score breakdown, budget plan, cache
reuse, the LLM step with a fake client, TGStat response parsing with mocked HTTP, the API, and a
check that fraud recall stays at or above 80% on held-out seeds.

## Licence

MIT
