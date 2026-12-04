"""Assemble one Discover topic from its sources (ADR-008).

A topic is one or more parts ("machine learning + finance"). Sources are injected as
`fetchers` (name -> callable(parts) -> items) so tests never touch the network. A source
that fails is reported in `sources`; nothing is ever invented in its place.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.services.discover.prompts import make_prompts
from app.services.discover.providers import (
    fetch_arxiv,
    fetch_devto,
    fetch_google_news,
    fetch_hn,
    fetch_wikipedia,
    fetch_youtube_channel,
    safe_url,
    youtube_search_link,
)
from app.services.discover.channels import CHANNELS

SECTION_LIMIT = 6
MAX_TOPICS = 4
CACHE_SECONDS = 30 * 60

SECTION_OF_KIND = {
    "news": "news", "discussion": "news",
    "paper": "research",
    "reference": "learn", "course": "learn", "tutorial": "learn",
    "video": "watch",
}
LEARN_ORDER = {"reference": 0, "course": 1, "tutorial": 2}

# Common ways a video title says the same thing as an interest. Used for matching only.
SYNONYMS: dict[str, list[str]] = {
    "machine learning": ["ml", "ai", "neural network", "neural networks", "deep learning", "llm", "llms", "gpt", "transformer", "transformers"],
    "artificial intelligence": ["ai", "machine learning", "neural network", "llm", "llms", "gpt"],
    "ai": ["artificial intelligence", "machine learning", "llm", "llms", "gpt"],
    "finance": ["financial", "stock", "stocks", "stock market", "trading", "investing", "investment", "investor", "portfolio", "hedge fund", "credit"],
    "economics": ["economy", "economic", "inflation", "markets", "gdp"],
    "data science": ["data", "statistics", "statistical", "regression", "pandas"],
    "data-science": ["data", "statistics", "statistical", "regression", "pandas"],
    "statistics": ["statistical", "probability", "regression"],
    "physics": ["quantum", "relativity", "particle"],
    "programming": ["code", "coding", "software"],
}


def parse_topic(topic: str) -> list[str]:
    return [part.strip() for part in topic.split("+") if part.strip()]


def _has(term: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None


def _terms(part: str) -> list[str]:
    key = part.casefold().strip()
    return [key, key.replace("-", " ")] + SYNONYMS.get(key, [])


def mentions_any_part(text: str, parts: list[str]) -> bool:
    """True when the text names at least one whole part (or a synonym), e.g. 'machine learning', not just 'learning'."""
    lowered = (text or "").casefold()
    return any(_has(t, lowered) for part in parts for t in _terms(part))


def video_match_score(title: str, description: str, parts: list[str]) -> float:
    """1.0 per part found in the title (0.5 if only in the description), averaged over parts."""
    title_l, desc_l = (title or "").casefold(), (description or "").casefold()
    total = 0.0
    for part in parts:
        terms = _terms(part)
        if any(_has(t, title_l) for t in terms):
            total += 1.0
        elif any(_has(t, desc_l) for t in terms):
            total += 0.5
    return total / len(parts) if parts else 0.0


def _catalog_items(catalog: list[dict], parts: list[str]) -> list[dict]:
    wanted = [p.casefold().replace("-", " ") for p in parts]
    items = []
    for res in catalog:
        tags = {str(t).casefold().replace("-", " ") for t in res.get("tags", [])}
        title = str(res.get("title", "")).casefold()
        hits = sum(1 for w in wanted if w in tags or _has(w, title))
        url = safe_url(res.get("url"))
        if hits and url:
            minutes = res.get("estimated_minutes")
            items.append((hits, {
                "id": url, "kind": "course", "title": res.get("title", ""), "url": url,
                "source": f"Delphi catalog · {res.get('content_type', 'resource')}", "published_at": None,
                "summary": (res.get("description") or "") + (f" · about {minutes} min" if minutes else ""),
                "thumbnail": None, "provider": "catalog",
            }))
    items.sort(key=lambda pair: -pair[0])
    return [item for _, item in items]


def _newest_first(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: i.get("published_at") or "", reverse=True)


def build_topic_feed(
    parts: list[str],
    fetchers: dict[str, Callable[[list[str]], list[dict]]],
    videos: list[dict],
    notes: list[dict],
    catalog: list[dict],
    today: date,
) -> dict:
    sources: list[dict] = []
    gathered: list[dict] = []

    def run(name_fn):
        name, fn = name_fn
        try:
            return name, fn(parts), None
        except Exception as exc:  # a broken source is reported, never replaced
            return name, [], f"{type(exc).__name__}: {exc}"[:160]

    with ThreadPoolExecutor(max_workers=max(1, len(fetchers))) as pool:
        for name, items, error in pool.map(run, list(fetchers.items())):
            sources.append({"provider": name, "ok": error is None, "count": len(items)} if error is None
                           else {"provider": name, "ok": False, "detail": error})
            gathered.extend(items)

    # Tutorial feeds are by broad tag, so keep only the ones that actually name the topic.
    gathered = [
        i for i in gathered
        if i.get("kind") != "tutorial" or video_match_score(i["title"], i.get("summary", ""), parts) > 0
    ]

    learn_catalog = _catalog_items(catalog, parts)
    sources.append({"provider": "catalog", "ok": True, "count": len(learn_catalog)})
    gathered.extend(learn_catalog)

    scored_videos = [(video_match_score(v["title"], v.get("summary", ""), parts), v) for v in videos]
    matched = [v for score, v in sorted(scored_videos, key=lambda sv: (sv[0], sv[1].get("published_at") or ""), reverse=True)
               if score > 0]
    sources.append({"provider": "youtube", "ok": True, "count": len(matched)})
    gathered.extend(matched)

    sections: dict[str, list[dict]] = {"news": [], "watch": [], "learn": [], "research": []}
    seen: set[str] = set()
    for item in gathered:
        section = SECTION_OF_KIND.get(item.get("kind", ""))
        if section is None or item["url"] in seen:
            continue
        seen.add(item["url"])
        sections[section].append(item)

    sections["news"] = _newest_first(sections["news"])[:SECTION_LIMIT]
    sections["research"] = _newest_first(sections["research"])[:SECTION_LIMIT]
    sections["learn"] = sorted(
        sections["learn"],
        key=lambda i: (LEARN_ORDER.get(i["kind"], 9), -video_match_score(i["title"], i.get("summary", ""), parts)),
    )[:SECTION_LIMIT]
    sections["watch"] = sections["watch"][:SECTION_LIMIT]

    note_rows = [{"note_id": n["note_id"], "title": n["title"], "excerpt": n.get("excerpt", "")} for n in notes][:3]
    prompts = make_prompts(
        parts,
        headline=sections["news"][0]["title"] if sections["news"] else None,
        paper=sections["research"][0]["title"] if sections["research"] else None,
        note_title=note_rows[0]["title"] if note_rows else None,
        today=today,
    )
    return {
        "topic": " + ".join(parts),
        "sections": {**sections, "notes": note_rows},
        "prompts": prompts,
        "search_links": {"youtube": youtube_search_link(parts)},
        "sources": sources,
    }


class TTLCache:
    """Tiny thread-safe cache so repeat visits do not hammer public APIs. Errors are not cached."""

    def __init__(self, ttl_seconds: float = CACHE_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.ttl, self.clock = ttl_seconds, clock
        self._data: dict = {}
        self._lock = threading.Lock()

    def get_or_load(self, key, loader):
        now = self.clock()
        with self._lock:
            hit = self._data.get(key)
            if hit and hit[0] > now:
                return hit[1]
        value = loader()
        with self._lock:
            self._data[key] = (now + self.ttl, value)
        return value


_cache = TTLCache()


def _cached(name: str, fn: Callable[[list[str]], list[dict]]) -> Callable[[list[str]], list[dict]]:
    return lambda parts: _cache.get_or_load((name, tuple(p.casefold() for p in parts)), lambda: fn(parts))


def default_fetchers() -> dict[str, Callable[[list[str]], list[dict]]]:
    return {
        "googlenews": _cached("googlenews", fetch_google_news),
        "hackernews": _cached("hackernews", fetch_hn),
        "arxiv": _cached("arxiv", fetch_arxiv),
        "wikipedia": _cached("wikipedia", fetch_wikipedia),
        "devto": _cached("devto", fetch_devto),
    }


def load_video_pool() -> list[dict]:
    """Latest videos from every vetted channel, fetched in parallel and cached. Failed channels are skipped."""

    def load():
        def one(channel_id):
            try:
                return fetch_youtube_channel(channel_id)
            except Exception:
                return []

        with ThreadPoolExecutor(max_workers=12) as pool:
            return [video for videos in pool.map(one, CHANNELS) for video in videos]

    return _cache.get_or_load(("youtube-pool",), load)
