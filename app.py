"""Streamlit dashboard for the Daily World News AI Agent.

Run:  streamlit run app.py
"""
from __future__ import annotations

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from newsagent import db, llm, pipeline, ui
from newsagent.config import CATEGORIES, FEEDS, OLLAMA_IS_REMOTE, OLLAMA_MODEL, TARGET_STORIES
from newsagent.export import to_markdown

st.set_page_config(page_title="World News Briefing", page_icon="📰", layout="wide")
db.init_db()
st.markdown(ui.CSS, unsafe_allow_html=True)

SERIES_1 = "#257de0"  # single-series chart colour (validated default palette, slot 1)


def greeting() -> str:
    h = datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


def run_pipeline(use_llm: bool, target: int) -> None:
    with st.status("Building your briefing…", expanded=True) as status:
        bar = st.progress(0.0)
        line = st.empty()

        def progress(msg: str, frac: float) -> None:
            bar.progress(min(1.0, frac))
            line.write(msg)

        try:
            bid = pipeline.run(use_llm=use_llm, target=target, progress=progress)
        except Exception as exc:  # surface any failure in the UI
            status.update(label=f"Failed: {exc}", state="error")
            return
        status.update(label="Briefing ready", state="complete", expanded=False)
    st.session_state["briefing_id"] = bid
    st.rerun()


def vote(story_id: int, category: str) -> None:
    choice = st.session_state.get(f"fb{story_id}")  # 1 = 👍, 0 = 👎, None = cleared
    db.record_feedback(story_id, category, {1: 1, 0: -1}.get(choice, 0))


def hbar(df: pd.DataFrame, cat: str, val: str, title: str, val_title: str, order=None) -> alt.Chart:
    """Thin single-series horizontal bars, rounded data-end, hover tooltip, no legend."""
    return (
        alt.Chart(df, title=alt.TitleParams(title, anchor="start", fontSize=14))
        .mark_bar(color=SERIES_1, cornerRadiusEnd=4, height={"band": 0.6})
        .encode(
            y=alt.Y(f"{cat}:N", sort=order or "-x", title=None,
                    axis=alt.Axis(labelLimit=220, ticks=False, domain=False, labelOverlap=False, labelPadding=6)),
            x=alt.X(f"{val}:Q", title=val_title, axis=alt.Axis(grid=True, gridColor="#eeeeee", domain=False, tickCount=5)),
            tooltip=[alt.Tooltip(f"{cat}:N", title=cat.capitalize()), alt.Tooltip(f"{val}:Q", title=val_title)],
        )
        .properties(height=alt.Step(30))
        .configure_view(stroke=None)
    )


# -------------------------------------------------------------------- sidebar --
model = llm.available_model()
briefings = db.list_briefings()

with st.sidebar:
    st.header("📰 Daily Briefing")
    if model:
        st.success(f"{'Ollama Cloud' if OLLAMA_IS_REMOTE else 'Local AI'} ready: **{model}**", icon="🤖")
    elif OLLAMA_IS_REMOTE:
        st.warning(
            "Can't reach Ollama Cloud, so summaries use the **offline extractive engine**.\n\n"
            "Check `OLLAMA_API_KEY` and `OLLAMA_MODEL` in the app's secrets.",
            icon="⚠️",
        )
    else:
        st.info(
            "Ollama has no model available, so summaries use the **offline extractive engine**.\n\n"
            f"For AI-written summaries run:\n\n`ollama pull {OLLAMA_MODEL}`\n\n"
            "On Streamlit Cloud, add an Ollama Cloud API key to the app's secrets instead.",
            icon="ℹ️",
        )
    use_llm = st.toggle("Use AI summaries (Ollama)", value=bool(model), disabled=not model)
    target = st.slider("Stories in briefing", 15, 20, TARGET_STORIES)
    if st.button("🔄 Generate new briefing", type="primary", width="stretch"):
        run_pipeline(use_llm, target)

    if not briefings.empty:
        st.divider()
        opts = {int(r.id): f"{r.edition}  (#{r.id})" for r in briefings.itertuples()}
        default = st.session_state.get("briefing_id", int(briefings.iloc[0].id))
        bid = st.selectbox(
            "Edition", list(opts), format_func=opts.get, index=list(opts).index(default) if default in opts else 0
        )
        st.session_state["briefing_id"] = bid

    st.divider()
    st.subheader("Personalise")
    interests = st.text_input(
        "Topics you follow (comma-separated)",
        value=db.get_setting("interests"),
        placeholder="e.g. Nepal, climate, AI chips",
        help="Matching stories get a ranking boost in the next briefing.",
    )
    if interests != db.get_setting("interests"):
        db.set_setting("interests", interests)
        st.toast("Interests saved, applied to the next briefing")
    prefs = db.category_preferences()
    if prefs:
        st.caption(
            "Learned from your 👍/👎: "
            + ", ".join(f"{CATEGORIES[c]['emoji']} ×{w:.2f}" for c, w in prefs.items() if c in CATEGORIES)
        )

# ------------------------------------------------------------------ empty state --
if briefings.empty:
    st.markdown(
        ui.masthead(datetime.now().strftime("%A, %-d %B %Y"), greeting(), 0, 0, "No briefing yet"),
        unsafe_allow_html=True,
    )
    st.write(f"Generate one to collect today's news from {len({f.publisher for f in FEEDS})} international publishers.")
    if st.button("Generate my first briefing", type="primary"):
        run_pipeline(bool(model), TARGET_STORIES)
    st.stop()

briefing = db.get_briefing(st.session_state["briefing_id"])
stats = briefing["stats"]
all_stories = db.get_stories(briefing["id"])
stories = all_stories[all_stories["selected"] == 1].sort_values("rank").astype({"rank": int})
engine = briefing["engine"]

# -------------------------------------------------------------------- masthead --
engine_label = (
    f"🤖 Written by AI · {ui.esc(engine.split(':', 1)[1])}" if engine.startswith("ollama")
    else "📝 Extracted from publishers' text"
)
st.markdown(
    ui.masthead(briefing["edition"], greeting(), len(stories), stats.get("reading_minutes", "?"), engine_label)
    + ui.stats_strip([
        ("articles scanned", stats.get("articles_considered", 0)),
        ("distinct events", stats.get("events", 0)),
        ("confirmed by 2+ outlets", stats.get("multi_source_events", 0)),
        ("publishers", len(stats.get("publishers", []))),
    ]),
    unsafe_allow_html=True,
)

tab_brief, tab_explore, tab_insights, tab_sources = st.tabs(["📰 Briefing", "🔎 Explore", "📊 Insights", "🛰️ Sources"])

# -------------------------------------------------------------------- briefing --
with tab_brief:
    with st.expander("🔍 Filter stories", expanded=False):
        cats = st.pills(
            "Sections", list(CATEGORIES), default=list(CATEGORIES), selection_mode="multi",
            format_func=lambda c: f"{CATEGORIES[c]['emoji']} {CATEGORIES[c]['label']}",
        ) or []
        f2, f3 = st.columns([3, 1.4], vertical_alignment="bottom")
        query = f2.text_input("Search", placeholder="Keyword or country")
        verified_only = f3.toggle("2+ sources only", key="brief_multi", help="Only events confirmed by several publishers")

    view = stories[stories["category"].isin(cats)]
    if query:
        q = query.lower()
        view = view[view.apply(lambda r: q in f"{r.headline} {r.summary} {r.region}".lower(), axis=1)]
    if verified_only:
        view = view[view["n_sources"] > 1]
    filtered = bool(query or verified_only or len(cats) < len(CATEGORIES))

    votes = db.feedback_for(view["id"].tolist())

    def feedback(s) -> None:
        current = {1: 1, -1: 0}.get(votes.get(s.id))
        st.feedback("thumbs", key=f"fb{s.id}", default=current, on_change=vote, args=(s.id, s.category))

    if view.empty:
        st.info("No stories match these filters.")

    if not filtered and not view.empty:
        by_importance = view.sort_values("importance", ascending=False)
        lead = next(by_importance.itertuples())
        st.markdown(ui.lead_story(lead), unsafe_allow_html=True)
        feedback(lead)
        st.markdown(ui.rail(list(by_importance.iloc[1:5].itertuples())), unsafe_allow_html=True)
        view = view[view["id"] != lead.id]

    for cat in CATEGORIES:
        sec = view[view["category"] == cat]
        if sec.empty:
            continue
        st.markdown(ui.section_head(cat, len(sec)), unsafe_allow_html=True)
        for i, s in enumerate(sec.itertuples()):
            st.markdown(ui.story_card(s, first=(i == 0)), unsafe_allow_html=True)
            feedback(s)

    st.divider()
    st.download_button(
        "⬇️ Download briefing (Markdown)", to_markdown(briefing, stories),
        file_name=f"briefing-{briefing['created_at'][:10]}.md", mime="text/markdown",
    )

# --------------------------------------------------------------------- explore --
with tab_explore:
    st.caption(
        "Every event the agent found in this run, after duplicate removal and clustering. "
        "Selected stories made it into the briefing."
    )
    df = all_stories.assign(
        section=all_stories["category"].map(lambda c: f"{CATEGORIES[c]['emoji']} {CATEGORIES[c]['label']}"),
        link=all_stories["sources"].map(lambda s: s[0]["url"] if s else None),
        in_briefing=all_stories["selected"].astype(bool),
    )
    only_multi = st.toggle("Only events with 2+ sources", key="explore_multi")
    if only_multi:
        df = df[df["n_sources"] > 1]
    st.dataframe(
        df[["in_briefing", "headline", "section", "region", "n_sources", "publishers", "importance", "link"]]
        .sort_values("importance", ascending=False),
        width="stretch", hide_index=True, height=560,
        column_config={
            "in_briefing": st.column_config.CheckboxColumn("In briefing"),
            "headline": st.column_config.TextColumn("Headline", width="large"),
            "section": "Section",
            "region": "Region",
            "n_sources": st.column_config.NumberColumn("Sources", help="Distinct publishers covering this event"),
            "publishers": "Publishers",
            "importance": st.column_config.ProgressColumn(
                "Importance", min_value=0, max_value=float(max(1, all_stories["importance"].max())), format="%.1f"
            ),
            "link": st.column_config.LinkColumn("Link", display_text="open"),
        },
    )

# -------------------------------------------------------------------- insights --
with tab_insights:
    c1, c2 = st.columns(2)
    by_cat = (
        all_stories.groupby("category").size().rename("events").reset_index()
        .assign(section=lambda d: d["category"].map(lambda c: CATEGORIES[c]["label"]))
    )
    c1.altair_chart(hbar(by_cat, "section", "events", "Events found by section", "Events"), width="stretch")

    pubs = all_stories["publishers"].str.split(", ").explode().value_counts().rename_axis("publisher").reset_index(name="events")
    c2.altair_chart(hbar(pubs, "publisher", "events", "Events covered by publisher", "Events"), width="stretch")

    c3, c4 = st.columns(2)
    regions = (
        all_stories["region"].str.split(" · ").str[-1].value_counts().head(8)
        .rename_axis("region").reset_index(name="events")
    )
    c3.altair_chart(hbar(regions, "region", "events", "Events by world region", "Events"), width="stretch")

    ver = (
        all_stories["n_sources"].clip(upper=5).map(lambda n: "5+ publishers" if n >= 5 else f"{n} publisher{'s' if n > 1 else ''}")
        .value_counts().rename_axis("coverage").reset_index(name="events")
    )
    order = ["1 publisher", "2 publishers", "3 publishers", "4 publishers", "5+ publishers"]
    c4.altair_chart(hbar(ver, "coverage", "events", "Events by number of publishers", "Events", order=order),
                    width="stretch")

    with st.expander("Data table"):
        st.dataframe(by_cat[["section", "events"]], hide_index=True)
        st.dataframe(pubs, hide_index=True)

# --------------------------------------------------------------------- sources --
with tab_sources:
    feeds = stats.get("feeds", {})
    pub_of = {f.name: f.publisher for f in FEEDS}
    st.dataframe(
        pd.DataFrame(
            [
                {"Feed": name, "Publisher": pub_of.get(name, ""), "Articles fetched": v["articles"],
                 "Status": "✅ OK" if not v["error"] else f"❌ {v['error'][:80]}"}
                for name, v in feeds.items()
            ]
        ),
        width="stretch", hide_index=True,
    )
    st.caption(
        f"Fetched {stats.get('articles_fetched', 0)} items this run ({stats.get('articles_new', 0)} new). "
        "Feeds are configured in newsagent/config.py."
    )
