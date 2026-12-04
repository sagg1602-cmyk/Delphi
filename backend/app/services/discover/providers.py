"""Keyless public sources for Discover (ADR-008): parse functions plus thin fetchers.

Every item has the same shape:
    {"id", "kind", "title", "url", "source", "published_at", "summary", "thumbnail", "provider"}
Text is plain (HTML stripped, entities unescaped, capped). Only http(s) URLs survive.
Parsers never raise on a missing field; they skip the entry instead.
"""

from __future__ import annotations

import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlencode

import httpx

USER_AGENT = "Delphi/0.1 (+https://github.com/sagg1602-cmyk/Delphi)"
TIMEOUT_SECONDS = 6.0
SUMMARY_LIMIT = 280

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


def clean_text(value: str | None, limit: int = SUMMARY_LIMIT) -> str:
    text = _SPACE.sub(" ", html.unescape(_TAG.sub(" ", value or ""))).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] if " " in text[:limit] else text[:limit]
    return cut.rstrip(" ,.;:") + "…"


def safe_url(value: str | None) -> str | None:
    value = (value or "").strip()
    return value if re.match(r"^https?://", value, re.IGNORECASE) else None


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_from_text(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _iso(datetime.fromisoformat(value.strip().replace("Z", "+00:00")))
    except ValueError:
        return None


def _inner_text(element) -> str:
    """All text inside an XML element, including text inside child tags such as <b>."""
    return "".join(element.itertext()) if element is not None else ""


def _item(kind, title, url, source, published_at, summary, provider, thumbnail=None) -> dict | None:
    title = clean_text(title, 200)
    url = safe_url(url)
    if not title or not url:
        return None
    return {
        "id": url,
        "kind": kind,
        "title": title,
        "url": url,
        "source": source,
        "published_at": published_at,
        "summary": clean_text(summary),
        "thumbnail": safe_url(thumbnail),
        "provider": provider,
    }


# ---------- parsers (pure) ----------


def parse_hn(payload: dict) -> list[dict]:
    items = []
    for hit in payload.get("hits", []) or []:
        thread = f"https://news.ycombinator.com/item?id={hit.get('objectID')}" if hit.get("objectID") else None
        points, comments = hit.get("points") or 0, hit.get("num_comments") or 0
        made = _item(
            "discussion", hit.get("title"), hit.get("url") or thread, "Hacker News",
            _iso_from_text(hit.get("created_at")), f"{points} points · {comments} comments on Hacker News", "hackernews",
        )
        if made:
            items.append(made)
    return items


def parse_google_news(xml_text: str) -> list[dict]:
    items = []
    root = ET.fromstring(xml_text)
    for node in root.iter("item"):
        source_el = node.find("source")
        source = (source_el.text or "").strip() if source_el is not None else ""
        title = (node.findtext("title") or "").strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")]
        try:
            published = _iso(parsedate_to_datetime(node.findtext("pubDate") or ""))
        except (TypeError, ValueError):
            published = None
        made = _item("news", title, node.findtext("link"), source or "Google News", published, "", "googlenews")
        if made:
            items.append(made)
    return items


def parse_arxiv(xml_text: str) -> list[dict]:
    items = []
    root = ET.fromstring(xml_text)
    for entry in root.iter(f"{ATOM}entry"):
        link = next(
            (l.get("href") for l in entry.findall(f"{ATOM}link") if l.get("rel") == "alternate"),
            entry.findtext(f"{ATOM}id"),
        )
        authors = [a.findtext(f"{ATOM}name") or "" for a in entry.findall(f"{ATOM}author")]
        shown = ", ".join(a for a in authors[:3] if a) + (" et al." if len(authors) > 3 else "")
        made = _item(
            "paper", _inner_text(entry.find(f"{ATOM}title")), link, f"arXiv · {shown}" if shown else "arXiv",
            _iso_from_text(entry.findtext(f"{ATOM}published")), _inner_text(entry.find(f"{ATOM}summary")), "arxiv",
        )
        if made:
            items.append(made)
    return items


def parse_wikipedia(payload: dict) -> list[dict]:
    pages = (payload.get("query") or {}).get("pages") or []
    items = []
    for page in sorted(pages, key=lambda p: p.get("index", 0)):
        made = _item("reference", page.get("title"), page.get("fullurl"), "Wikipedia", None, page.get("extract"), "wikipedia")
        if made:
            items.append(made)
    return items


def parse_devto(payload: list) -> list[dict]:
    items = []
    for article in payload or []:
        author = (article.get("user") or {}).get("name") or ""
        minutes = article.get("reading_time_minutes")
        summary = clean_text(article.get("description"))
        if minutes:
            summary = f"{summary} · {minutes} min read" if summary else f"{minutes} min read"
        made = _item(
            "tutorial", article.get("title"), article.get("url"), f"DEV · {author}" if author else "DEV",
            _iso_from_text(article.get("published_at")), summary, "devto", article.get("cover_image"),
        )
        if made:
            items.append(made)
    return items


def parse_youtube_feed(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    channel = (root.findtext(f"{ATOM}title") or "YouTube").strip()
    items = []
    for entry in root.iter(f"{ATOM}entry"):
        video_id = (entry.findtext(f"{YT}videoId") or "").strip()
        if not video_id:
            continue
        group = entry.find(f"{MEDIA}group")
        thumb = group.find(f"{MEDIA}thumbnail") if group is not None else None
        description = group.findtext(f"{MEDIA}description") if group is not None else ""
        made = _item(
            "video", entry.findtext(f"{ATOM}title"), f"https://www.youtube.com/watch?v={video_id}", channel,
            _iso_from_text(entry.findtext(f"{ATOM}published")), description, "youtube",
            thumb.get("url") if thumb is not None else None,
        )
        if made:
            items.append(made)
    return items


# ---------- fetchers (network; not used by tests) ----------


def _client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def fetch_google_news(parts: list[str], limit: int = 8) -> list[dict]:
    query = " ".join(f'"{p}"' if " " in p else p for p in parts) + " when:30d"
    url = "https://news.google.com/rss/search?" + urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    with _client() as client:
        res = client.get(url)
        res.raise_for_status()
    return parse_google_news(res.text)[:limit]


def fetch_hn(parts: list[str], limit: int = 8) -> list[dict]:
    since = int(time.time()) - 60 * 24 * 3600
    params = {"query": " ".join(parts), "tags": "story", "hitsPerPage": limit, "numericFilters": f"created_at_i>{since}"}
    with _client() as client:
        res = client.get("https://hn.algolia.com/api/v1/search", params=params)
        res.raise_for_status()
    return parse_hn(res.json())


ARXIV_WINDOW_DAYS = 180


def arxiv_query(parts: list[str], today: date) -> str:
    """Each part must appear in the title or abstract, within the last six months."""
    def field(part: str) -> str:
        term = f'"{part}"' if " " in part else part
        return f"(ti:{term} OR abs:{term})"

    since = (today - timedelta(days=ARXIV_WINDOW_DAYS)).strftime("%Y%m%d")
    return " AND ".join(field(p) for p in parts) + f" AND submittedDate:[{since}0000 TO {today.strftime('%Y%m%d')}2359]"


def fetch_arxiv(parts: list[str], limit: int = 6) -> list[dict]:
    # The most relevant recent papers; the feed then shows them newest first.
    params = {"search_query": arxiv_query(parts, date.today()), "sortBy": "relevance", "max_results": limit}
    with _client() as client:
        res = client.get("https://export.arxiv.org/api/query", params=params)
        res.raise_for_status()
    return parse_arxiv(res.text)


def fetch_wikipedia(parts: list[str], limit: int = 3) -> list[dict]:
    params = {
        "action": "query", "format": "json", "formatversion": 2, "generator": "search",
        "gsrsearch": " ".join(parts), "gsrlimit": limit, "prop": "extracts|info", "exintro": 1,
        "explaintext": 1, "exsentences": 2, "inprop": "url",
    }
    with _client() as client:
        res = client.get("https://en.wikipedia.org/w/api.php", params=params)
        res.raise_for_status()
    return parse_wikipedia(res.json())


def fetch_devto(parts: list[str], limit: int = 6) -> list[dict]:
    items: list[dict] = []
    with _client() as client:
        for part in parts[:2]:
            tag = re.sub(r"[^a-z0-9]", "", part.casefold())
            if not tag:
                continue
            res = client.get("https://dev.to/api/articles", params={"tag": tag, "top": 90, "per_page": limit})
            if res.status_code == 404:
                continue
            res.raise_for_status()
            items.extend(parse_devto(res.json()))
    return items


def fetch_youtube_channel(channel_id: str) -> list[dict]:
    with _client() as client:
        res = client.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": channel_id})
        res.raise_for_status()
    return parse_youtube_feed(res.text)


def youtube_search_link(parts: list[str]) -> str:
    return "https://www.youtube.com/results?search_query=" + quote_plus(" ".join(parts))
