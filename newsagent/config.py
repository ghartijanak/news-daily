"""Central configuration: sources, categories and tuning knobs."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = Path(os.getenv("NEWS_DB_PATH", DATA_DIR / "news.db"))

# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Feed:
    publisher: str  # used for multi-source verification (one vote per publisher)
    name: str
    url: str
    hint: str  # category hint from the feed section ("world", "tech", ...)


FEEDS: list[Feed] = [
    Feed("BBC", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "world"),
    Feed("BBC", "BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "tech"),
    Feed("BBC", "BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "business"),
    Feed("BBC", "BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "science"),
    Feed("The Guardian", "Guardian World", "https://www.theguardian.com/world/rss", "world"),
    Feed("The Guardian", "Guardian Politics", "https://www.theguardian.com/politics/rss", "politics"),
    Feed("The Guardian", "Guardian Technology", "https://www.theguardian.com/technology/rss", "tech"),
    Feed("The Guardian", "Guardian Business", "https://www.theguardian.com/business/rss", "business"),
    Feed("The Guardian", "Guardian Environment", "https://www.theguardian.com/environment/rss", "science"),
    Feed("The Guardian", "Guardian Science", "https://www.theguardian.com/science/rss", "science"),
    Feed("Al Jazeera", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "world"),
    Feed("Deutsche Welle", "DW", "https://rss.dw.com/rdf/rss-en-all", "world"),
    Feed("France 24", "France 24", "https://www.france24.com/en/rss", "world"),
    Feed("NPR", "NPR World", "https://feeds.npr.org/1004/rss.xml", "world"),
    Feed("NPR", "NPR Politics", "https://feeds.npr.org/1014/rss.xml", "politics"),
    Feed("NPR", "NPR Health", "https://feeds.npr.org/1128/rss.xml", "other"),
    Feed("Ars Technica", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "tech"),
]

USER_AGENT = "DailyNewsBriefing/1.0 (+personal news digest)"
FETCH_TIMEOUT = 15
MAX_AGE_HOURS = int(os.getenv("NEWS_MAX_AGE_HOURS", 48))  # wide enough for quiet weekends/holidays

# --------------------------------------------------------------------------- #
# Categories (order = order in the briefing)
# --------------------------------------------------------------------------- #

CATEGORIES: dict[str, dict] = {
    "world": {"label": "World News", "emoji": "🌍", "min": 3, "max": 6},
    "politics": {"label": "Politics", "emoji": "🏛️", "min": 2, "max": 4},
    "tech": {"label": "Technology & AI", "emoji": "🤖", "min": 2, "max": 4},
    "business": {"label": "Business & Economy", "emoji": "📈", "min": 2, "max": 4},
    "science": {"label": "Science & Environment", "emoji": "🔬", "min": 2, "max": 4},
    "other": {"label": "Other Important News", "emoji": "📰", "min": 1, "max": 3},
}

TARGET_STORIES = int(os.getenv("NEWS_TARGET_STORIES", 20))

# Clustering (TF-IDF cosine, average linkage). Tuned on real BBC/Guardian/AJ/DW/F24 headlines:
# same-event pairs from different publishers typically score 0.17–0.35.
CLUSTER_SIMILARITY = float(os.getenv("NEWS_CLUSTER_SIMILARITY", 0.17))  # article ↔ article
CLUSTER_MERGE_SIMILARITY = float(os.getenv("NEWS_CLUSTER_MERGE_SIMILARITY", 0.20))  # cluster ↔ cluster

# --------------------------------------------------------------------------- #
# Local LLM (Ollama)
# --------------------------------------------------------------------------- #

def _setting(name: str, default: str = "") -> str:
    """Read a setting from the environment, then from Streamlit secrets (used on Streamlit Cloud)."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st

        return str(st.secrets.get(name, default))
    except Exception:  # no Streamlit, or no secrets configured
        return default


# Local install: leave these unset. Ollama Cloud: OLLAMA_URL="https://ollama.com" plus an API key
# from https://ollama.com/settings/keys, and OLLAMA_MODEL set to a cloud model.
OLLAMA_URL = _setting("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = _setting("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_API_KEY = _setting("OLLAMA_API_KEY")
OLLAMA_IS_REMOTE = bool(OLLAMA_API_KEY)
LLM_CANDIDATES = int(os.getenv("NEWS_LLM_CANDIDATES", 26))  # clusters sent to the LLM (~8 s each on a 3B model)
LLM_TIMEOUT = int(os.getenv("NEWS_LLM_TIMEOUT", 180))
