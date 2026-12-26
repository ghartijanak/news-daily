"""End-to-end pipeline: collect → process → cluster → understand → select → store.

Run from the command line:  python -m newsagent.pipeline [--no-llm]
"""
from __future__ import annotations

import argparse
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Callable

import pandas as pd

from . import db, llm
from .collector import collect, fetch_og_image, run_with_deadline
from .config import LLM_CANDIDATES, MAX_AGE_HOURS, TARGET_STORIES
from .intelligence import build_story, llm_enrich
from .processor import cluster_events, filter_and_dedupe
from .selector import select

log = logging.getLogger(__name__)
Progress = Callable[[str, float], None]


def edition_name(now: datetime | None = None) -> str:
    now = now or datetime.now()
    part = "Morning" if now.hour < 12 else "Afternoon" if now.hour < 17 else "Evening"
    return f"{now:%A, %-d %B %Y} · {part} edition"


def _personal_score(story: dict, prefs: dict[str, float], interests: list[re.Pattern]) -> float:
    score = story["importance"] * prefs.get(story["category"], 1.0)
    blob = f'{story["headline"]} {story["summary"]}'
    if any(p.search(blob) for p in interests):
        score += 1.5
    return score


def run(use_llm: bool = True, target: int = TARGET_STORIES, progress: Progress | None = None) -> int:
    """Build a new briefing and return its id."""
    say = progress or (lambda msg, frac: log.info("[%3d%%] %s", frac * 100, msg))
    db.init_db()

    # 1. Collection
    say("Collecting news from RSS feeds…", 0.05)
    fetched, feed_report = collect()
    new = db.upsert_articles(fetched)

    # 2. Processing (uses the DB so stories seen in earlier runs today still count)
    say("Cleaning, filtering and removing duplicates…", 0.2)
    since = (datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)).isoformat(timespec="seconds")
    raw = db.recent_articles(since)
    articles = filter_and_dedupe(raw)
    if articles.empty:
        raise RuntimeError("No recent articles found — check your internet connection or the feed list.")

    say(f"Grouping {len(articles)} articles into events (multi-source verification)…", 0.3)
    articles = cluster_events(articles)

    # 3. Intelligence (fast extractive pass over every cluster)
    stories = [build_story(group) for _, group in articles.groupby("cluster")]
    groups = {i: g for i, (_, g) in enumerate(articles.groupby("cluster"))}

    prefs = db.category_preferences()
    interests = [
        re.compile(rf"\b{re.escape(t.strip())}\b", re.I)
        for t in db.get_setting("interests").split(",")
        if t.strip()
    ]
    for s in stories:
        s["score"] = _personal_score(s, prefs, interests)

    # 3b. Local LLM pass over the best candidates
    model = llm.available_model() if use_llm else None
    engine = "extractive"
    if model:
        candidates = select([dict(s, _idx=i) for i, s in enumerate(stories)], LLM_CANDIDATES)
        for n, cand in enumerate(candidates, 1):
            say(f"AI editor ({model}) writing story {n}/{len(candidates)}…", 0.35 + 0.55 * n / len(candidates))
            i = cand["_idx"]
            enriched = llm_enrich(model, stories[i], groups[i])
            if enriched:
                stories[i].update({k: v for k, v in enriched.items() if k != "llm_importance"})
                stories[i]["engine"] = "ollama"
                if "llm_importance" in enriched:  # blend LLM judgement into the heuristic score
                    stories[i]["importance"] = round(
                        stories[i]["importance"] + 0.6 * (enriched["llm_importance"] - 5), 3
                    )
                stories[i]["score"] = _personal_score(stories[i], prefs, interests)
        engine = f"ollama:{model}" if any(s["engine"] == "ollama" for s in stories) else "extractive"

    # 4. Selection
    say("Selecting the best stories with topic diversity…", 0.92)
    chosen = select(stories, target)
    _fill_missing_images(chosen, say)
    chosen_ids = {id(s) for s in chosen}
    for s in stories:
        s["selected"] = id(s) in chosen_ids
    # keep the briefing plus the strongest of the rest for the Explore view
    rest = sorted((s for s in stories if not s["selected"]), key=lambda s: s["score"], reverse=True)[:200]

    stats = {
        "articles_fetched": len(fetched),
        "articles_new": new,
        "articles_considered": len(articles),
        "raw_in_window": len(raw),
        "events": len(stories),
        "multi_source_events": sum(1 for s in stories if s["n_sources"] > 1),
        "publishers": sorted(articles["publisher"].unique().tolist()),
        "feeds": feed_report,
        "selected": len(chosen),
        "reading_minutes": max(1, round(sum(len((s["summary"] + s["why_it_matters"]).split()) for s in chosen) / 220)),
    }
    bid = db.save_briefing(edition_name(), engine, stats, chosen + rest)
    say("Briefing ready.", 1.0)
    return bid


def _fill_missing_images(stories: list[dict], say: Progress) -> None:
    """Some feeds (Al Jazeera, DW) carry no images: read og:image from the article page."""
    missing = [s for s in stories if not s.get("image") and s["sources"]]
    if not missing:
        return
    say(f"Fetching images for {len(missing)} stories…", 0.95)

    def find(story: dict) -> str:
        for src in story["sources"][:3]:
            img = fetch_og_image(src["url"])
            if img:
                return img
        return ""

    for story, img in zip(missing, run_with_deadline(find, missing, seconds=25)):
        story["image"] = img or ""


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Generate today's world news briefing")
    ap.add_argument("--no-llm", action="store_true", help="skip Ollama even if it is running")
    ap.add_argument("--stories", type=int, default=TARGET_STORIES)
    args = ap.parse_args()
    bid = run(use_llm=not args.no_llm, target=args.stories)
    b = db.get_briefing(bid)
    df = db.get_stories(bid, selected_only=True)
    print(f"\n{b['edition']}  —  engine: {b['engine']}\n")
    pd.set_option("display.width", 200, "display.max_colwidth", 80)
    print(df[["rank", "category", "n_sources", "region", "headline"]].to_string(index=False))


if __name__ == "__main__":
    main()
