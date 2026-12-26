# Daily World News AI Agent

Collects news from international RSS feeds, groups duplicate coverage into single events
(multi-source verification), ranks and summarises them, and serves a 15–20 story morning
briefing in a Streamlit dashboard.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/streamlit run app.py              # dashboard → http://localhost:8501
.venv/bin/python -m newsagent.pipeline      # or build a briefing from the terminal
.venv/bin/python scheduler.py --now         # build now, then every day at 06:30
```

### Optional: AI-written summaries (local LLM)

```bash
ollama pull llama3.2:3b        # any model works; set OLLAMA_MODEL to choose
```

When Ollama has a model, the dashboard detects it and the agent rewrites the top
~32 events into headline / 3–5 sentence summary / why it matters / region / importance.
Without a model it uses the **offline extractive engine**: no network calls besides the
feeds, sentences taken from the publishers' own text.

## How it works

| Phase | Module | What happens |
|---|---|---|
| 1. Collection | `newsagent/collector.py` | 17 RSS feeds from 7 publishers (BBC, Guardian, Al Jazeera, DW, France 24, NPR, Ars Technica), fetched in parallel |
| 2. Processing | `newsagent/processor.py` | HTML/boilerplate cleaning, junk filter (quizzes, podcasts, live blogs…), URL + headline de-duplication |
| 2b. Verification | `processor.cluster_events` | TF-IDF + average-linkage clustering in two stages (article↔article at 0.17, cluster↔cluster at 0.20) so that five publishers covering one event become **one story with five sources** |
| 3. Intelligence | `newsagent/intelligence.py`, `geo.py`, `llm.py` | category, region, importance score (publisher count, impact terms, recency, opinion penalty), summary, why it matters |
| 4. Selection | `newsagent/selector.py` | best stories with per-section minimum/maximum and a penalty for repeating the same country |
| 5. Interface | `app.py`, `newsagent/ui.py` | image-led, responsive briefing (top story, swipeable headline rail, section cards), explore-all-events table, insights charts, feed health, Markdown download |
| 6. Automation | `scheduler.py` | APScheduler daily job (`BRIEFING_TIME=07:15` to change) |
| 7. Personalisation | `db.py` | 👍/👎 per story adjusts section weights (×0.7–1.4); "topics you follow" boosts matching stories |

Everything is stored in SQLite at `data/news.db`.

### Images

Each story uses the sharpest image across all publishers covering it: `media:content` /
`media:thumbnail` / enclosures / inline `<img>` from the feeds (BBC thumbnails are requested at
800px). Feeds without images (Al Jazeera, DW) fall back to the article page's `og:image`, only for
stories that made the briefing. Images are hot-linked from the publishers, never downloaded;
a coloured section placeholder shows if one fails to load.

### Mobile

The layout is responsive: on phones the stats wrap to two columns, the top story and cards stack
image-first, "Also making headlines" becomes a swipeable rail, and the sidebar folds into the
menu. Open it from your phone on the same Wi-Fi with
`streamlit run app.py --server.address 0.0.0.0` and visit `http://<your-mac's-IP>:8501`.

## Tuning (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL` | `llama3.2:3b` | preferred model (falls back to any installed model) |
| `NEWS_TARGET_STORIES` | `20` | stories per briefing |
| `NEWS_MAX_AGE_HOURS` | `48` | how far back to look |
| `NEWS_CLUSTER_SIMILARITY` | `0.17` | lower = more aggressive merging of coverage |
| `NEWS_CLUSTER_MERGE_SIMILARITY` | `0.20` | second-stage merging of related clusters |
| `NEWS_LLM_CANDIDATES` | `32` | events sent to the LLM per run |

Add or remove sources in `FEEDS` in `newsagent/config.py`; section sizes are in `CATEGORIES`.

## Next steps

- Delivery: `newsagent/export.py` already renders Markdown, ready to send through a Telegram bot or email.
- GDELT / NewsAPI collectors alongside RSS.
- Fetching full article text for richer LLM summaries.
