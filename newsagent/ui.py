"""HTML/CSS building blocks for the Streamlit dashboard (responsive, image-led)."""
from __future__ import annotations

import html
from datetime import datetime, timezone

from .config import CATEGORIES

# Section accents: validated categorical palette, slots in fixed order. Used for
# bars, dots and image placeholders only; text always stays in text colours.
ACCENT = {
    "world": "#257de0",
    "politics": "#6a4ce2",
    "tech": "#00b894",
    "business": "#f47230",
    "science": "#008a17",
    "other": "#ee7fac",
}

CSS = """
<style>
:root {
  --ink: #16181d; --ink-2: #4a4f59; --ink-3: #7a808b;
  --rule: #e7e8ec; --paper: #ffffff; --soft: #f6f7f9;
  --serif: Georgia, 'Iowan Old Style', 'Times New Roman', serif;
  --radius: 14px;
}
.block-container { max-width: 1180px; padding: 3.2rem 2rem 4rem; }
[data-testid="stSidebar"] { background: #fafafa; }

/* ---------- masthead ---------- */
.masthead { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem;
            border-bottom: 3px double var(--ink); padding-bottom: .9rem; margin-bottom: 1.2rem; flex-wrap: wrap; }
.masthead .edition { font-size: .78rem; letter-spacing: .12em; text-transform: uppercase; color: var(--ink-3); }
.masthead h1 { font-family: var(--serif); font-weight: 700; font-size: clamp(1.7rem, 4.6vw, 2.9rem);
               line-height: 1.08; margin: .25rem 0 .35rem; color: var(--ink); }
.masthead .tagline { font-size: clamp(.95rem, 2.6vw, 1.1rem); color: var(--ink-2); }
.engine { font-size: .78rem; color: var(--ink-2); background: var(--soft); border: 1px solid var(--rule);
          border-radius: 999px; padding: .3rem .75rem; white-space: nowrap; }

/* ---------- stat strip ---------- */
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: .75rem; margin: 0 0 1.6rem; }
.stat { background: var(--soft); border-radius: 12px; padding: .8rem 1rem; }
.stat b { display: block; font-size: clamp(1.3rem, 4vw, 1.75rem); font-weight: 700; color: var(--ink); line-height: 1.1; }
.stat span { font-size: .78rem; color: var(--ink-3); }

/* ---------- images ---------- */
.img { position: relative; overflow: hidden; border-radius: var(--radius); aspect-ratio: 16 / 9;
       background: linear-gradient(135deg, var(--accent, #999) 0%, color-mix(in srgb, var(--accent, #999) 45%, #111) 100%); }
.img::after { content: attr(data-emoji); position: absolute; inset: 0; display: grid; place-items: center;
              font-size: 2.6rem; opacity: .55; z-index: 0; }
.img img { position: relative; z-index: 1; width: 100%; height: 100%; object-fit: cover; display: block;
           transition: transform .35s ease; }
a:hover .img img, .story:hover .img img { transform: scale(1.03); }

/* ---------- lead story ---------- */
.lead { display: grid; grid-template-columns: 1.2fr 1fr; gap: 1.6rem; align-items: start; margin-bottom: 1.8rem; }
.lead > a { position: sticky; top: 4.5rem; }   /* photo stays beside a long summary */
.lead .img { aspect-ratio: 4 / 3; }
.kicker { font-size: .74rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--ink-2);
          display: inline-flex; align-items: center; gap: .4rem; }
.kicker::before { content: ""; width: .6rem; height: .6rem; border-radius: 50%; background: var(--accent); }
.lead h2 { font-family: var(--serif); font-size: clamp(1.45rem, 3.6vw, 2.1rem); line-height: 1.18; margin: .45rem 0 .6rem; }
.lead h2 a, .story h3 a, .card h4 a { color: var(--ink); text-decoration: none; }
.lead h2 a:hover, .story h3 a:hover, .card h4 a:hover { text-decoration: underline; text-underline-offset: 3px; }
.lead .summary { font-size: 1.02rem; }

/* ---------- top stories rail ---------- */
.rail-title, .section-head { font-family: var(--serif); font-size: clamp(1.25rem, 3vw, 1.55rem); font-weight: 700;
                             margin: 1.6rem 0 .8rem; color: var(--ink); }
.rail { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin-bottom: 1rem; }
.card a { text-decoration: none; color: inherit; }
.card h4 { font-family: var(--serif); font-size: 1.02rem; line-height: 1.3; margin: .55rem 0 .3rem; color: var(--ink); }
.card .meta { margin: 0; }

/* ---------- sections & stories ---------- */
.section-head { display: flex; align-items: center; gap: .6rem; border-top: 4px solid var(--accent);
                padding-top: .7rem; margin-top: 2.4rem; }
.section-head small { font-family: system-ui, sans-serif; font-size: .8rem; font-weight: 500; color: var(--ink-3); margin-left: auto; }
.story { display: grid; grid-template-columns: 260px 1fr; gap: 1.3rem; padding: 1.2rem 0 .4rem;
         border-top: 1px solid var(--rule); scroll-margin-top: 4rem; }
.section-head + div .story, .story.first { border-top: none; }
.story h3 { font-family: var(--serif); font-size: clamp(1.12rem, 2.6vw, 1.32rem); line-height: 1.3; margin: 0 0 .45rem; }
.story .num { color: var(--ink-3); font-weight: 400; margin-right: .35rem; }
.meta { font-size: .78rem; color: var(--ink-2); margin-bottom: .55rem; display: flex; gap: .4rem; flex-wrap: wrap; align-items: center; }
.chip { background: var(--soft); border-radius: 999px; padding: .12rem .55rem; white-space: nowrap; }
.verified { background: #e4f4e7; color: #0b5a19; border-radius: 999px; padding: .12rem .55rem; font-weight: 600; white-space: nowrap; }
.single { background: #f6f1e7; color: #6b5517; border-radius: 999px; padding: .12rem .55rem; white-space: nowrap; }
.summary { font-size: .98rem; line-height: 1.62; color: #22252b; margin: 0 0 .65rem; }
.why { background: color-mix(in srgb, var(--accent) 8%, white); border-left: 3px solid var(--accent);
       padding: .55rem .85rem; border-radius: 0 10px 10px 0; font-size: .92rem; line-height: 1.5; color: var(--ink); margin-bottom: .6rem; }
.sources { font-size: .78rem; color: var(--ink-3); display: flex; flex-wrap: wrap; gap: .35rem; align-items: center; }
.sources a { color: var(--ink-2); text-decoration: none; border: 1px solid var(--rule); border-radius: 999px; padding: .1rem .55rem; }
.sources a:hover { border-color: var(--ink-3); color: var(--ink); }
.glance { margin: 0; padding-left: 1.1rem; }
.glance li { margin-bottom: .3rem; }

/* ---------- tablet ---------- */
@media (max-width: 980px) {
  .rail { grid-template-columns: repeat(2, 1fr); }
  .story { grid-template-columns: 200px 1fr; }
}
/* ---------- phone ---------- */
@media (max-width: 680px) {
  .block-container { padding: 2.6rem .9rem 3rem; }
  .masthead { border-bottom-width: 3px; }
  .engine { white-space: normal; }
  .stats { grid-template-columns: repeat(2, 1fr); gap: .5rem; }
  .stat { padding: .65rem .8rem; }
  .lead { grid-template-columns: 1fr; gap: .9rem; }
  .lead > a { position: static; }
  .lead .img { aspect-ratio: 16 / 9; }
  /* swipeable rail */
  .rail { display: flex; overflow-x: auto; scroll-snap-type: x mandatory; gap: .75rem;
          margin: 0 0 1rem; padding: 0 0 .4rem; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
  .rail .card { flex: 0 0 72%; scroll-snap-align: start; }
  .story { grid-template-columns: 1fr; gap: .75rem; }
  .summary { font-size: .97rem; }
  .section-head small { display: none; }
  [data-testid="stHorizontalBlock"] { gap: .5rem; }
}
</style>
"""


# ------------------------------------------------------------------ helpers --
def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def safe_url(u) -> str:
    u = str(u or "")
    return esc(u) if u.startswith(("http://", "https://")) else "#"


def ago(iso: str) -> str:
    try:
        delta = datetime.now(timezone.utc) - datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    h = int(delta.total_seconds() // 3600)
    if h < 1:
        return "just now"
    return f"{h}h ago" if h < 48 else f"{h // 24}d ago"


def image(story, extra_class: str = "") -> str:
    """Image with a section-coloured placeholder behind it (shows if missing or broken)."""
    cfg = CATEGORIES[story.category]
    img = ""
    if isinstance(story.image, str) and story.image.startswith("https://"):
        # empty alt -> a broken image renders nothing and the placeholder shows through
        img = f"<img src='{esc(story.image)}' alt='' loading='lazy' referrerpolicy='no-referrer'>"
    return f"<div class='img {extra_class}' data-emoji='{cfg['emoji']}'>{img}</div>"


def badge(n: int) -> str:
    if n > 1:
        return f"<span class='verified'>✓ {n} sources</span>"
    return "<span class='single'>1 source</span>"


def meta(story, with_section: bool = False) -> str:
    parts = [badge(story.n_sources), f"<span class='chip'>📍 {esc(story.region)}</span>"]
    when = ago(story.published)
    if when:
        parts.append(f"<span class='chip'>🕒 {when}</span>")
    if with_section:
        parts.insert(0, f"<span class='chip'>{CATEGORIES[story.category]['label']}</span>")
    return f"<div class='meta'>{''.join(parts)}</div>"


def source_links(story) -> str:
    links = "".join(
        f"<a href='{safe_url(s['url'])}' target='_blank' rel='noopener' title='{esc(s['title'])}'>{esc(s['publisher'])} ↗</a>"
        for s in story.sources
    )
    return f"<div class='sources'>Read at {links}</div>"


def lead_url(story) -> str:
    return safe_url(story.sources[0]["url"]) if story.sources else "#"


# ------------------------------------------------------------------ blocks --
def masthead(edition: str, greeting: str, n: int, minutes, engine_label: str) -> str:
    return f"""<div class='masthead'>
      <div>
        <div class='edition'>{esc(edition)}</div>
        <h1>{esc(greeting)}! Your World News Briefing</h1>
        <div class='tagline'><b>{n} stories. {minutes} minutes. One briefing.</b></div>
      </div>
      <div class='engine'>{engine_label}</div>
    </div>"""


def stats_strip(items: list[tuple[str, object]]) -> str:
    cells = "".join(f"<div class='stat'><b>{esc(v)}</b><span>{esc(k)}</span></div>" for k, v in items)
    return f"<div class='stats'>{cells}</div>"


def lead_story(s) -> str:
    cfg = CATEGORIES[s.category]
    return f"""<div class='lead' style='--accent:{ACCENT[s.category]}' id='s-{s.id}'>
      <a href='{lead_url(s)}' target='_blank' rel='noopener'>{image(s)}</a>
      <div>
        <span class='kicker'>Top story · {cfg['label']}</span>
        <h2><a href='{lead_url(s)}' target='_blank' rel='noopener'>{esc(s.headline)}</a></h2>
        {meta(s)}
        <p class='summary'>{esc(s.summary)}</p>
        <div class='why'><b>Why it matters:</b> {esc(s.why_it_matters)}</div>
        {source_links(s)}
      </div>
    </div>"""


def rail(stories) -> str:
    cards = "".join(
        f"""<div class='card' style='--accent:{ACCENT[s.category]}'>
          <a href='#s-{s.id}'>{image(s)}<h4>{esc(s.headline)}</h4></a>
          <div class='meta'>{badge(s.n_sources)}<span class='chip'>{esc(s.region.split(' · ')[0])}</span></div>
        </div>"""
        for s in stories
    )
    return f"<div class='rail-title'>Also making headlines</div><div class='rail'>{cards}</div>"


def section_head(cat: str, count: int) -> str:
    cfg = CATEGORIES[cat]
    return (f"<div class='section-head' style='--accent:{ACCENT[cat]}'>{cfg['emoji']} {cfg['label']}"
            f"<small>{count} stor{'y' if count == 1 else 'ies'}</small></div>")


def story_card(s, first: bool = False, with_section: bool = False) -> str:
    return f"""<div class='story{' first' if first else ''}' style='--accent:{ACCENT[s.category]}' id='s-{s.id}'>
      <a href='{lead_url(s)}' target='_blank' rel='noopener'>{image(s)}</a>
      <div>
        <h3><span class='num'>{s.rank}.</span><a href='{lead_url(s)}' target='_blank' rel='noopener'>{esc(s.headline)}</a></h3>
        {meta(s, with_section)}
        <p class='summary'>{esc(s.summary)}</p>
        <div class='why'><b>Why it matters:</b> {esc(s.why_it_matters)}</div>
        {source_links(s)}
      </div>
    </div>"""
