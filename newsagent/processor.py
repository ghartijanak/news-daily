"""Phase 2 — Cleaning, filtering, de-duplication and multi-source event clustering."""
from __future__ import annotations

import html
import re

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .config import CLUSTER_MERGE_SIMILARITY, CLUSTER_SIMILARITY

_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_END_RE = re.compile(r"</p>|<br\s*/?>|</li>|</h\d>", re.I)
_PROMO = re.compile(
    r"(Get our breaking news email\s*,?\s*free app or daily news podcast\.?|"
    r"Sign up for [^.]{0,80}newsletter[^.]*\.?|Follow (our|the) live coverage[^.]*\.?)",
    re.I,
)
_WS_RE = re.compile(r"\s+")
_INVISIBLE_RE = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")
_BOILERPLATE = re.compile(
    r"(Continue reading\.*|Read more\.*|The post .* appeared first on .*|\[…\]|\[\.\.\.\])\s*$", re.I
)

# Things that are not news for a morning briefing.
_IRRELEVANT = re.compile(
    r"\b(?:quiz|crossword|wordle|sudoku|horoscope|recipe|podcast|newsletter|"
    r"puzzle|in pictures|photos of the day|week in pictures|best .{0,30} to buy|deals?\b.*\b(?:sale|discount)|"
    r"gift guide|tv tonight|what to watch|letters?:|corrections and clarifications|"
    r"live:|as it happened|weekend reads?|cartoon|obituar)",
    re.I,
)


def clean_text(text: str, paragraphs: bool = True) -> str:
    """Strip HTML and boilerplate. With `paragraphs`, each block becomes a sentence
    (Guardian standfirsts have no full stop); headlines use paragraphs=False."""
    parts = []
    text = _INVISIBLE_RE.sub("", text or "")
    for block in _BLOCK_END_RE.split(text):
        block = _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", block))).strip()
        block = _PROMO.sub("", block).strip()
        if not block:
            continue
        if paragraphs and block[-1] not in ".!?\"'”’…:":
            block += "."
        parts.append(block)
    return _BOILERPLATE.sub("", " ".join(parts)).strip()


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def filter_and_dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """Drop junk, near-empty items and exact duplicates (same URL or same headline)."""
    if df.empty:
        return df
    df = df.copy()
    df = df[df["title"].str.len() >= 20]
    df = df[~df["title"].str.contains(_IRRELEVANT)]
    df["norm_title"] = df["title"].map(_norm_title)
    df["url_key"] = df["url"].str.split("?").str[0].str.rstrip("/")
    df = df.sort_values("published", ascending=False)
    df = df.drop_duplicates("url_key").drop_duplicates(["publisher", "norm_title"])
    return df.drop(columns=["url_key"]).reset_index(drop=True)


def _agglomerate(X: np.ndarray, threshold: float) -> np.ndarray:
    if len(X) < 2:
        return np.zeros(len(X), dtype=int)
    return AgglomerativeClustering(
        n_clusters=None, metric="cosine", linkage="average", distance_threshold=1 - threshold
    ).fit_predict(X)


def cluster_events(
    df: pd.DataFrame, threshold: float = CLUSTER_SIMILARITY, merge_threshold: float = CLUSTER_MERGE_SIMILARITY
) -> pd.DataFrame:
    """Group articles that describe the same event (multi-source verification).

    Stage 1: TF-IDF on headline (weighted x2) + description, average-linkage
    agglomerative clustering on cosine distance. Average linkage avoids the
    "chaining" problem where A~B and B~C glues unrelated A and C together.
    Stage 2: merge clusters whose centroids are similar, which joins different
    angles on one event (e.g. "Kyiv hit by missiles" + "Christmas truce ends").
    Adds `cluster` and `centrality` (how typical an article is of its cluster).
    """
    df = df.copy()
    if len(df) < 2:
        df["cluster"], df["centrality"] = range(len(df)), 1.0
        return df

    docs = (df["title"] + ". " + df["title"] + ". " + df["summary"].fillna("")).tolist()
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True, max_df=0.5)
    X = vec.fit_transform(docs)
    dense = X.toarray()

    labels = _agglomerate(dense, threshold)
    uniq = np.unique(labels)
    centroids = np.vstack([dense[labels == lab].mean(axis=0) for lab in uniq])
    merged = _agglomerate(centroids, merge_threshold)
    labels = merged[np.searchsorted(uniq, labels)]

    sim = cosine_similarity(X)
    centrality = np.zeros(len(df))
    for lab in np.unique(labels):
        idx = np.where(labels == lab)[0]
        centrality[idx] = sim[np.ix_(idx, idx)].mean(axis=1) if len(idx) > 1 else 1.0

    df["cluster"] = labels
    df["centrality"] = centrality
    return df
