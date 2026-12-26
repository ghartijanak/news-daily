"""Phase 4 — Pick the best 15–20 stories with topic and regional diversity."""
from __future__ import annotations

from collections import Counter

from .config import CATEGORIES

REGION_PENALTY = 0.85  # each extra story about the same country is worth a bit less


def _country(story: dict) -> str:
    return story["region"].split(" · ")[0]


def select(stories: list[dict], target: int, score_key: str = "score") -> list[dict]:
    pool = sorted(stories, key=lambda s: s[score_key], reverse=True)
    chosen: list[dict] = []
    per_cat: Counter = Counter()
    per_country: Counter = Counter()

    def take(s):
        chosen.append(s)
        per_cat[s["category"]] += 1
        per_country[_country(s)] += 1
        pool[:] = [x for x in pool if x is not s]

    # Pass 1: guarantee every section its minimum (best stories first).
    for cat, cfg in CATEGORIES.items():
        for s in [s for s in pool if s["category"] == cat][: cfg["min"]]:
            take(s)

    # Pass 2: fill up to the target by diversity-adjusted score, respecting section caps.
    while len(chosen) < target and pool:
        eligible = [s for s in pool if per_cat[s["category"]] < CATEGORIES[s["category"]]["max"]]
        if not eligible:
            break
        best = max(eligible, key=lambda s: s[score_key] * REGION_PENALTY ** per_country[_country(s)])
        take(best)

    order = list(CATEGORIES)
    chosen.sort(key=lambda s: (order.index(s["category"]), -s[score_key]))
    for i, s in enumerate(chosen, 1):
        s["rank"] = i
    return chosen
