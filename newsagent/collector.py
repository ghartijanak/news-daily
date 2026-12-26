"""Phase 1 — News collection from RSS feeds."""
from __future__ import annotations

import calendar
import hashlib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

import feedparser
import requests

from .config import FEEDS, FETCH_TIMEOUT, USER_AGENT, Feed
from .db import now_iso
from .processor import clean_text

log = logging.getLogger(__name__)


def _entry_time(entry) -> str:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc).isoformat(timespec="seconds")
    return now_iso()  # undated items are treated as "just seen"


_IMG_SRC = re.compile(r"<img[^>]+src=[\"']([^\"']+)", re.I)
_META = re.compile(r"<meta\s[^>]*>", re.I)
_ATTR = re.compile(r"([\w:-]+)\s*=\s*[\"']([^\"']*)[\"']")


def http_get(url: str, timeout: float = FETCH_TIMEOUT, max_bytes: int = 5_000_000) -> bytes:
    """GET with a hard wall-clock deadline and size cap.

    requests' own timeout is per socket read, so a server that trickles bytes
    could otherwise stall the whole run.
    """
    deadline = time.monotonic() + timeout
    headers = {"User-Agent": USER_AGENT}  # an honest bot UA; the Guardian 403s fake "Mozilla" ones
    with requests.get(url, timeout=(5, 5), headers=headers, stream=True) as resp:
        resp.raise_for_status()
        chunks, size = [], 0
        for chunk in resp.iter_content(64 * 1024):
            chunks.append(chunk)
            size += len(chunk)
            if size >= max_bytes or time.monotonic() > deadline:
                break
    return b"".join(chunks)


def run_with_deadline(fn, items: list, seconds: float, workers: int = 8) -> list:
    """Map fn over items in threads; results not ready by the deadline become None."""
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = [pool.submit(fn, it) for it in items]
    wait(futures, timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    return [f.result() if f.done() and not f.exception() else None for f in futures]


def _upgrade(url: str) -> str:
    """Ask image CDNs for a bigger rendition where the URL format allows it."""
    return re.sub(r"(ichef\.bbci\.co\.uk/ace/(?:standard|ws)/)\d+/", r"\g<1>800/", url)


def entry_image(entry) -> str:
    """Best image URL in an RSS entry: media:content / media:thumbnail / enclosure / inline <img>."""
    candidates: list[tuple[int, str]] = []
    for m in entry.get("media_content", []) + entry.get("media_thumbnail", []):
        url = m.get("url", "")
        if url and m.get("medium", "image") == "image" and not url.endswith((".mp4", ".mp3")):
            try:
                width = int(m.get("width") or 0)
            except ValueError:
                width = 0
            candidates.append((width, url))
    for link in entry.get("links", []) + entry.get("enclosures", []):
        if link.get("type", "").startswith("image") and link.get("href"):
            candidates.append((0, link["href"]))
    if not candidates:
        raw = (entry.get("summary") or "") + "".join(c.get("value", "") for c in entry.get("content", []))
        m = _IMG_SRC.search(raw)
        if m:
            candidates.append((0, m.group(1)))
    candidates = [(w, u) for w, u in candidates if u.startswith("https://")]
    if not candidates:
        return ""
    return _upgrade(max(candidates, key=lambda c: c[0])[1])


def fetch_og_image(page_url: str) -> str:
    """Read the og:image / twitter:image of an article page (for feeds without images)."""
    try:
        page = http_get(page_url, timeout=8, max_bytes=400_000).decode("utf-8", "ignore")
    except requests.RequestException:
        return ""
    for tag in _META.findall(page):
        attrs = {k.lower(): v for k, v in _ATTR.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key in ("og:image", "twitter:image") and attrs.get("content", "").startswith("https://"):
            return attrs["content"]
    return ""


def fetch_feed(feed: Feed) -> tuple[Feed, list[dict], str | None]:
    # requests (with certifi) instead of feedparser's urllib: proper timeouts and SSL certs.
    try:
        content = http_get(feed.url)
    except requests.RequestException as exc:
        return feed, [], str(exc)

    parsed = feedparser.parse(content)
    fetched_at = now_iso()
    rows = []
    for e in parsed.entries:
        url = e.get("link") or ""
        title = clean_text(e.get("title", ""), paragraphs=False)
        if not url or not title:
            continue
        rows.append(
            {
                "id": hashlib.sha1(url.split("?")[0].encode()).hexdigest(),
                "publisher": feed.publisher,
                "feed": feed.name,
                "hint": feed.hint,
                "title": title,
                "summary": clean_text(e.get("summary") or e.get("description") or ""),
                "url": url,
                "image": entry_image(e),
                "tags": ", ".join(t.get("term", "") for t in e.get("tags", []) if t.get("term")),
                "published": _entry_time(e),
                "fetched_at": fetched_at,
            }
        )
    return feed, rows, None


def collect(feeds: list[Feed] = FEEDS) -> tuple[list[dict], dict]:
    """Fetch every feed in parallel. Returns (articles, per-feed report)."""
    articles, report = [], {}
    for feed, result in zip(feeds, run_with_deadline(fetch_feed, feeds, seconds=FETCH_TIMEOUT + 10)):
        _, rows, err = result or (feed, [], "timed out")
        report[feed.name] = {"articles": len(rows), "error": err}
        if err:
            log.warning("Feed %s failed: %s", feed.name, err)
        articles.extend(rows)
    return articles, report
