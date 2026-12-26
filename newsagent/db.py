"""SQLite storage for articles, briefings, stories and reader feedback."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

import pandas as pd

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id          TEXT PRIMARY KEY,
    publisher   TEXT NOT NULL,
    feed        TEXT NOT NULL,
    hint        TEXT,
    title       TEXT NOT NULL,
    summary     TEXT,
    url         TEXT NOT NULL,
    image       TEXT,
    tags        TEXT,
    published   TEXT,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published);

CREATE TABLE IF NOT EXISTS briefings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    edition     TEXT NOT NULL,
    engine      TEXT NOT NULL,
    stats       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    briefing_id     INTEGER NOT NULL REFERENCES briefings(id) ON DELETE CASCADE,
    selected        INTEGER NOT NULL DEFAULT 0,
    rank            INTEGER,
    category        TEXT NOT NULL,
    headline        TEXT NOT NULL,
    summary         TEXT,
    why_it_matters  TEXT,
    region          TEXT,
    importance      REAL,
    n_sources       INTEGER,
    publishers      TEXT,
    sources         TEXT,
    published       TEXT,
    image           TEXT
);
CREATE INDEX IF NOT EXISTS idx_stories_briefing ON stories(briefing_id);

CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id    INTEGER NOT NULL,
    category    TEXT NOT NULL,
    value       INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE(story_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        # lightweight migrations for databases created by older versions
        for table, column in (("articles", "image"), ("stories", "image")):
            cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")


# ----------------------------------------------------------------- articles --

def upsert_articles(rows: list[dict]) -> int:
    """Insert new articles; returns how many were new."""
    if not rows:
        return 0
    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        conn.executemany(
            """INSERT OR IGNORE INTO articles
               (id, publisher, feed, hint, title, summary, url, image, tags, published, fetched_at)
               VALUES (:id, :publisher, :feed, :hint, :title, :summary, :url, :image, :tags, :published, :fetched_at)""",
            rows,
        )
        after = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    return after - before


def recent_articles(since_iso: str) -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            "SELECT * FROM articles WHERE published >= ? ORDER BY published DESC", conn, params=(since_iso,)
        )


# ---------------------------------------------------------------- briefings --

def save_briefing(edition: str, engine: str, stats: dict, stories: list[dict]) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO briefings (created_at, edition, engine, stats) VALUES (?, ?, ?, ?)",
            (now_iso(), edition, engine, json.dumps(stats)),
        )
        bid = cur.lastrowid
        conn.executemany(
            """INSERT INTO stories (briefing_id, selected, rank, category, headline, summary, why_it_matters,
                                    region, importance, n_sources, publishers, sources, published, image)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    bid, int(s["selected"]), s.get("rank"), s["category"], s["headline"], s["summary"],
                    s["why_it_matters"], s["region"], s["importance"], s["n_sources"],
                    ", ".join(s["publishers"]), json.dumps(s["sources"]), s["published"], s.get("image") or "",
                )
                for s in stories
            ],
        )
    return bid


def list_briefings() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query("SELECT * FROM briefings ORDER BY id DESC", conn)


def get_briefing(briefing_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM briefings WHERE id = ?", (briefing_id,)).fetchone()
    if not row:
        return None
    b = dict(row)
    b["stats"] = json.loads(b["stats"])
    return b


def get_stories(briefing_id: int, selected_only: bool = False) -> pd.DataFrame:
    q = "SELECT * FROM stories WHERE briefing_id = ?"
    if selected_only:
        q += " AND selected = 1"
    q += " ORDER BY selected DESC, rank ASC, importance DESC"
    with connect() as conn:
        df = pd.read_sql_query(q, conn, params=(briefing_id,))
    df["sources"] = df["sources"].apply(lambda s: json.loads(s) if s else [])
    return df


# ----------------------------------------------------------- personalisation --

def record_feedback(story_id: int, category: str, value: int) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO feedback (story_id, category, value, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(story_id) DO UPDATE SET value = excluded.value, created_at = excluded.created_at""",
            (story_id, category, value, now_iso()),
        )


def feedback_for(story_ids: list[int]) -> dict[int, int]:
    if not story_ids:
        return {}
    marks = ",".join("?" * len(story_ids))
    with connect() as conn:
        rows = conn.execute(f"SELECT story_id, value FROM feedback WHERE story_id IN ({marks})", story_ids)
        return {r["story_id"]: r["value"] for r in rows}


def category_preferences() -> dict[str, float]:
    """Net likes per category, turned into a gentle ranking multiplier (0.7–1.4)."""
    with connect() as conn:
        rows = conn.execute("SELECT category, SUM(value) AS net FROM feedback GROUP BY category").fetchall()
    return {r["category"]: max(0.7, min(1.4, 1 + 0.05 * r["net"])) for r in rows}


def get_setting(key: str, default: str = "") -> str:
    with connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
