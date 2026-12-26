"""Render a briefing as Markdown (download, email or Telegram delivery)."""
from __future__ import annotations

import pandas as pd

from .config import CATEGORIES


def to_markdown(briefing: dict, stories: pd.DataFrame) -> str:
    st = briefing["stats"]
    lines = [
        "# Good morning! Your World News Briefing",
        f"_{briefing['edition']}_",
        "",
        f"**{len(stories)} stories · {st.get('reading_minutes', '?')} minutes · "
        f"{len(st.get('publishers', []))} publishers · {st.get('articles_considered', '?')} articles scanned**",
        "",
    ]
    for cat, cfg in CATEGORIES.items():
        sec = stories[stories["category"] == cat]
        if sec.empty:
            continue
        lines += [f"## {cfg['emoji']} {cfg['label']}", ""]
        for s in sec.itertuples():
            lines += [
                f"### {s.rank}. {s.headline}",
                f"*{s.region} · reported by {s.n_sources} source{'s' if s.n_sources != 1 else ''}*",
                "",
                s.summary,
                "",
                f"**Why it matters:** {s.why_it_matters}",
                "",
                "Sources: " + " · ".join(f"[{src['publisher']}]({src['url']})" for src in s.sources),
                "",
            ]
    return "\n".join(lines)
