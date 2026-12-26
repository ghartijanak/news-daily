"""Phase 3 — AI news intelligence: categorise, rank, summarise, explain significance.

Two engines share one interface:
  * "ollama"     – a local LLM rewrites each multi-source cluster into a briefing item.
  * "extractive" – no LLM needed: keyword categories, centrality-ranked sentences and
                   rule-based "why it matters". Used automatically when Ollama is absent.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

import pandas as pd

from . import llm
from .config import CATEGORIES
from .geo import detect_region

# ------------------------------------------------------------ categorisation --

_KW = {
    "politics": r"election|elections|elected|vote|voters|voting|ballot|parliament|congress|senate|lawmakers|"
                r"legislation|bill|minister|ministers|cabinet|government|governor|policy|party|campaign|"
                r"referendum|coalition|opposition|supreme court|impeach|mps?|labour|tories|conservatives|"
                r"republicans?|democrats?|white house|downing street|chancellor|president-elect",
    "world": r"war|ceasefire|truce|troops|military|army|missiles?|drones?|airstrikes?|strikes|attack|attacks|"
             r"killed|conflict|fighting|diplomat\w*|talks|summit|sanctions|refugees|humanitarian|invasion|"
             r"border|rebels|militants?|peace|un|united nations|nato|hostages?|jihadist\w*|insurgen\w*|"
             r"foreign minister|embassy|genocide|massacre|occupation",
    "tech": r"ai|artificial intelligence|openai|chatgpt|chatbots?|llms?|software|apps?|tech|technology|chips?|"
            r"semiconductors?|robots?|robotics|cyber\w*|hack\w*|data|internet|online|smartphones?|apple|google|"
            r"microsoft|meta|nvidia|amazon|tesla|quantum|start-?ups?|social media|algorithms?|gadgets?|"
            r"self-driving|encryption|deepfakes?|silicon valley|anthropic|spacex",
    "business": r"markets?|stocks?|shares|economy|economic|economies|inflation|interest rates?|central bank|"
                r"federal reserve|fed|gdp|trade|tariffs?|compan(y|ies)|profits?|revenue|sales|jobs|"
                r"unemployment|oil prices?|investors?|banks?|banking|recession|mergers?|takeover|retail|"
                r"ceo|dollar|currency|bitcoin|crypto\w*|exports?|imports?|prices|wages|budget|debt|"
                r"shareholders?|ipo|earnings|bonds?",
    "science": r"climate|environment\w*|emissions|carbon|species|scientists?|study|research(ers)?|space|nasa|"
               r"planet|wildfires?|floods?|flooding|droughts?|storms?|heatwave|biodiversity|fossil fuels?|"
               r"renewables?|solar|wind farms?|oceans?|genomes?|discovery|astronom\w*|telescope|wildlife|"
               r"pollution|glaciers?|el ni[nñ]o|hurricanes?|typhoons?|earthquakes?|volcan\w*|extinction|"
               r"fossils?|dinosaurs?|moon|mars|physics|biology",
    "other": r"health|hospitals?|disease|vaccines?|covid|flu|virus|outbreak|doctors|patients|nhs|cancer|"
             r"school|schools|education|students|universit(y|ies)|sport|football|soccer|cricket|tennis|"
             r"olympics?|world cup|match|film|music|culture|crime|police|murder|court|trial|pope|church|"
             r"religion|celebrity|festival|christmas|museum|nba|premier league|athletes?|athletics|sprinter|"
             r"record holder|championship|tournament|coach|players?|goals?",
}
_KW_RE = {c: re.compile(rf"\b({p})\b", re.I) for c, p in _KW.items()}


def categorise(title: str, text: str, hints: list[str]) -> str:
    scores = {c: 2 * len(r.findall(title)) + len(r.findall(text)) for c, r in _KW_RE.items()}
    for h in hints:  # the sections publishers filed it under are a strong prior (3 points in total)
        scores[h] = scores.get(h, 0) + 3 / len(hints)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "world"


# -------------------------------------------------------------------- ranking --

_IMPACT = re.compile(
    r"\b(killed|dead|deaths?|dies|war|invasion|ceasefire|earthquake|tsunami|coup|election|elected|president|"
    r"prime minister|sanctions|nuclear|missiles?|famine|pandemic|outbreak|central bank|interest rates?|"
    r"recession|inflation|tariffs?|ai|summit|treaty|crisis|emergency|hurricane|floods?|resigns?|"
    r"historic|record|first|ban|landmark|breakthrough|billion|trillion|millions)\b",
    re.I,
)
_SOFT = re.compile(
    r"^(my |i |how i |why i |what i |the best |\d+ (ways|things|tips))|"
    r"\b(review|opinion|explainer|what you need to know|tips|recipe|gift|celebrity|quiz|watch:|video:|"
    r"predictions?|preview|teams, )",
    re.I,
)


# Guardian-style "Headline | Columnist", editorials, "The X view on …"
_OPINION = re.compile(r"\s\|\s[A-Z][\w'’.-]+(\s[A-Z][\w'’.-]+){0,3}$|\|\s*editorial|^the \w+ view on", re.I)


def base_score(n_publishers: int, title: str, text: str, newest: str) -> float:
    verification = 3.0 * math.log2(1 + n_publishers)  # multi-source coverage = strongest signal
    impact = 0.75 * min(4, len(set(m.lower() for m in _IMPACT.findall(title + " " + text))))
    try:
        age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(newest)).total_seconds() / 3600
    except ValueError:
        age_h = 24
    recency = 2.0 * math.exp(-max(0, age_h) / 18)
    soft = -2.0 if _SOFT.search(title) else 0.0
    if _OPINION.search(title):
        soft -= 4.0
    return round(verification + impact + recency + soft, 3)


# -------------------------------------------------------- extractive summary --

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"‘“'])")


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", s.lower()))


_STOP = set(
    "the and for that with from this have has had was were are been said says will would could their "
    "after over into about more than also they them its his her who which what when where while other "
    "some such only just very most many much being there here these those then year years day days".split()
)


def extractive_summary(articles: pd.DataFrame, max_sentences: int = 4, max_words: int = 110) -> str:
    """Pick the most representative, non-redundant sentences across all publishers.

    A sentence scores by how many of the cluster's frequent words it contains
    (headline words count double), so facts confirmed by several outlets win.
    The most central sentence opens the summary.
    """
    freq: dict[str, int] = {}
    for a in articles.itertuples():
        for w in _words(a.title) - _STOP:
            freq[w] = freq.get(w, 0) + 2
        for w in _words(a.summary or "") - _STOP:
            freq[w] = freq.get(w, 0) + 1

    candidates = []
    for a in articles.itertuples():
        for pos, sent in enumerate(_SENT_SPLIT.split(a.summary or "")):
            sent = sent.strip()
            n = len(sent.split())
            if len(sent) < 40 or n > 60:
                continue
            if not sent.endswith((".", "!", "?", "\"", "”", "’")):
                sent += "."
            w = _words(sent) - _STOP
            score = sum(freq.get(x, 0) for x in w) / (len(w) ** 0.5 + 1) + (1.0 if pos == 0 else 0)
            candidates.append((score, sent, w, n))

    chosen, seen, words = [], [], 0
    for score, sent, w, n in sorted(candidates, key=lambda c: c[0], reverse=True):
        if any(len(w & s) / max(1, min(len(w), len(s))) > 0.6 for s in seen):  # says the same thing
            continue
        if chosen and words + n > max_words:
            continue
        chosen.append(sent)
        seen.append(w)
        words += n
        if len(chosen) >= max_sentences:
            break
    if not chosen:  # headline-only feeds
        lead = articles.iloc[0]
        return lead["summary"] or lead["title"]
    return " ".join(chosen)


_WHY_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(ceasefire|truce|peace talks?|negotiat\w+)\b", re.I),
     "Talks like these decide whether fighting stops, aid gets through and displaced civilians can return home."),
    (re.compile(r"\b(war|invasion|airstrikes?|missiles?|drones?|troops|offensive|shelling)\b", re.I),
     "Escalating military action carries a heavy humanitarian cost and can shift regional security and diplomacy."),
    (re.compile(r"\b(fire|blaze|explosion|collapsed?|crash(ed)?|derail\w*|stampede)\b", re.I),
     "Disasters like this raise urgent questions about safety standards, emergency response and accountability."),
    (re.compile(r"\b(massacre|attack|militants?|jihadist\w*|insurgen\w*|gunmen|bomb\w*|terror\w*)\b", re.I),
     "Violence on this scale threatens civilians and can destabilise governments and neighbouring countries."),
    (re.compile(r"\b(election|vote|voters|referendum|ballot)\b", re.I),
     "The result shapes who holds power and which policies follow, with knock-on effects beyond the country's borders."),
    (re.compile(r"\b(tariffs?|trade war|export controls?|sanctions)\b", re.I),
     "Trade restrictions ripple through supply chains and prices and strain relations between major economies."),
    (re.compile(r"\b(inflation|interest rates?|central bank|federal reserve|recession|gdp)\b", re.I),
     "Prices and borrowing costs feed directly into household budgets, mortgages, jobs and business investment."),
    (re.compile(r"\b(ai|artificial intelligence|chatbots?|llms?|openai|deepfakes?)\b", re.I),
     "AI is moving faster than the rules around it; developments like this shape jobs, safety, privacy and regulation."),
    (re.compile(r"\b(cyber\w*|hack\w*|data breach|ransomware)\b", re.I),
     "Digital attacks can disrupt essential services and expose the personal data of millions of people."),
    (re.compile(r"\b(chips?|semiconductors?)\b", re.I),
     "Chips power everything from phones to weapons, so control over them is now a core economic and security issue."),
    (re.compile(r"\b(climate|emissions|carbon|fossil fuels?|global heating|warming)\b", re.I),
     "Climate decisions made now determine future warming, energy costs and the risk of extreme weather."),
    (re.compile(r"\b(wildfires?|floods?|flooding|storms?|hurricanes?|typhoons?|cyclones?|heatwave|droughts?|landslides?|mudslides?|earthquakes?|severe weather|torrential)\b", re.I),
     "Extreme events like this cost lives and livelihoods, and their growing frequency strains emergency services and insurers."),
    (re.compile(r"\b(outbreak|virus|covid|flu|pandemic|vaccines?|disease)\b", re.I),
     "Public-health developments affect hospital capacity, travel and personal risk, sometimes far beyond where they start."),
    (re.compile(r"\b(refugees?|migrants?|asylum|displaced|humanitarian|famine|aid)\b", re.I),
     "Millions of lives depend on humanitarian access and funding, and displacement puts pressure on neighbouring states."),
]
_WHY_DEFAULT = {
    "world": "Developments like this can change the balance of power and the lives of people across the region.",
    "politics": "Government decisions set the rules people and businesses live by and signal where policy is heading.",
    "tech": "Technology shifts like this change how people work, communicate and protect their data.",
    "business": "Corporate and market moves feed through to jobs, prices and pensions.",
    "science": "New findings expand what we know and can inform policy on health, energy and the environment.",
    "other": "This touches everyday life for many people and may shape public debate in the coming days.",
}


def why_it_matters(category: str, title: str, text: str) -> str:
    blob = f"{title} {title} {text}"
    best, best_hits = None, 0
    for pat, msg in _WHY_RULES:
        hits = len(pat.findall(blob))
        if hits > best_hits:
            best, best_hits = msg, hits
    return best or _WHY_DEFAULT[category]


# ---------------------------------------------------------------- LLM engine --

_SYSTEM = (
    "You are the editor of a daily world news briefing. You receive several reports from different "
    "publishers about ONE event. Write strictly from the facts in the reports; never add names, numbers "
    "or claims that are not there. Neutral, plain English. Reply with a JSON object only."
)


def llm_enrich(model: str, story: dict, articles: pd.DataFrame) -> dict | None:
    reports = "\n\n".join(
        f"[{a.publisher}] {a.title}\n{(a.summary or '')[:900]}" for a in articles.head(6).itertuples()
    )
    cats = ", ".join(f'"{k}" ({v["label"]})' for k, v in CATEGORIES.items())
    prompt = f"""Reports:
{reports}

Return JSON with these keys:
"headline": a clear, factual headline (max 14 words),
"summary": 3-5 sentences explaining what happened,
"why_it_matters": 1-2 sentences on the significance for readers worldwide,
"category": one of {cats},
"region": the main country and world region, e.g. "Ukraine · Europe" or "Global",
"importance": integer 1-10 for global significance (10 = historic, 1 = trivial)."""
    out = llm.chat_json(model, _SYSTEM, prompt)
    if not out or not isinstance(out, dict):
        return None
    result = {}
    if isinstance(out.get("headline"), str) and 10 < len(out["headline"]) < 160:
        result["headline"] = out["headline"].strip()
    if isinstance(out.get("summary"), str) and len(out["summary"]) > 60:
        result["summary"] = out["summary"].strip()
    if isinstance(out.get("why_it_matters"), str) and len(out["why_it_matters"]) > 20:
        result["why_it_matters"] = out["why_it_matters"].strip()
    if out.get("category") in CATEGORIES:
        result["category"] = out["category"]
    if isinstance(out.get("region"), str) and 1 < len(out["region"]) < 60:
        result["region"] = out["region"].strip()
    try:
        result["llm_importance"] = max(1, min(10, int(out.get("importance"))))
    except (TypeError, ValueError):
        pass
    return result


# ------------------------------------------------------------ cluster -> story --

def _image_quality(url: str) -> int:
    """Rough pixel width of a feed image, so the sharpest one wins."""
    m = re.search(r"(?:width=|w:|/)(\d{3,4})(?:[/&x.]|$)", url)
    return int(m.group(1)) if m else 600


def best_image(articles: pd.DataFrame) -> str:
    if "image" not in articles:
        return ""
    with_img = [(a.image, a.centrality) for a in articles.itertuples() if isinstance(a.image, str) and a.image]
    if not with_img:
        return ""
    return max(with_img, key=lambda x: (min(_image_quality(x[0]), 1000), x[1]))[0]


def build_story(articles: pd.DataFrame) -> dict:
    """Turn one cluster of articles into a briefing story (extractive engine)."""
    articles = articles.sort_values(["centrality", "published"], ascending=[False, False])
    lead = articles.iloc[0]
    # one representative link per publisher
    per_pub = articles.drop_duplicates("publisher")
    publishers = per_pub["publisher"].tolist()
    text = " ".join(articles["summary"].fillna("").tolist())
    hints = per_pub["hint"].tolist()
    category = categorise(lead["title"], text + " " + " ".join(articles["tags"].fillna("")), hints)
    newest = articles["published"].max()
    return {
        "headline": lead["title"],
        "summary": extractive_summary(articles),
        "why_it_matters": why_it_matters(category, lead["title"], text),
        "category": category,
        "region": detect_region(" ".join(articles["title"]), text),
        "n_sources": len(publishers),
        "publishers": publishers,
        "sources": [
            {"publisher": a.publisher, "title": a.title, "url": a.url, "published": a.published}
            for a in per_pub.itertuples()
        ],
        "published": newest,
        "image": best_image(articles),
        "importance": base_score(len(publishers), lead["title"], text, newest),
        "engine": "extractive",
    }
