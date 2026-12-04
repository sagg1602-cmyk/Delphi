"""GET /discover/feed: live news, videos, learning and research per interest (ADR-008).

The parsers are tested on small synthetic samples written in each source's real format
(no network). The feed builder and the API take injected fetchers, so no test calls a
third-party site. API tests use the real app on the _test database with their own users.
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.discover.feed import TTLCache, build_topic_feed, parse_topic, video_match_score
from app.services.discover.prompts import make_prompts
from app.services.discover.providers import (
    clean_text,
    parse_arxiv,
    parse_devto,
    parse_google_news,
    parse_hn,
    parse_wikipedia,
    parse_youtube_feed,
    safe_url,
)
from tests.db_setup import require_test_database_url

# ---------- text and URL hygiene ----------


def test_clean_text_strips_html_unescapes_and_truncates():
    assert clean_text("<b>Machine</b> &amp; <i>learning</i>\n\n  rocks") == "Machine & learning rocks"
    long = "word " * 100
    out = clean_text(long, limit=40)
    assert len(out) <= 41 and out.endswith("…")


def test_safe_url_keeps_only_http_and_https():
    assert safe_url("https://arxiv.org/abs/1") == "https://arxiv.org/abs/1"
    assert safe_url("http://example.org/x") == "http://example.org/x"
    assert safe_url("javascript:alert(1)") is None
    assert safe_url("") is None
    assert safe_url(None) is None


# ---------- parsers ----------


def test_parse_hn_uses_story_url_and_falls_back_to_the_thread():
    payload = {"hits": [
        {"objectID": "1", "title": "Transformers for <em>finance</em>", "url": "https://ex.org/a",
         "created_at": "2026-12-01T10:00:00Z", "points": 42, "num_comments": 7},
        {"objectID": "2", "title": "Ask HN: learning ML?", "url": None,
         "created_at": "2026-11-30T10:00:00Z", "points": 5, "num_comments": 3},
        {"objectID": "3", "title": "", "url": "https://ex.org/empty", "created_at": None},
    ]}
    items = parse_hn(payload)
    assert [i["url"] for i in items] == ["https://ex.org/a", "https://news.ycombinator.com/item?id=2"]
    assert items[0]["title"] == "Transformers for finance"
    assert items[0]["kind"] == "discussion" and items[0]["provider"] == "hackernews"
    assert "42 points" in items[0]["summary"] and items[0]["published_at"] == "2026-12-01T10:00:00Z"


GNEWS = """<?xml version="1.0"?><rss><channel>
<item><title>Banks test AI credit models - Reuters</title><link>https://news.google.com/rss/articles/abc</link>
<pubDate>Thu, 03 Dec 2026 14:00:00 GMT</pubDate><source url="https://www.reuters.com">Reuters</source></item>
<item><title>No link here</title><pubDate>Thu, 03 Dec 2026 14:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_parse_google_news_splits_publisher_and_converts_the_date():
    items = parse_google_news(GNEWS)
    assert len(items) == 1
    assert items[0]["title"] == "Banks test AI credit models"
    assert items[0]["source"] == "Reuters"
    assert items[0]["published_at"] == "2026-12-03T14:00:00Z"
    assert items[0]["kind"] == "news"


ARXIV = """<?xml version='1.0' encoding='UTF-8'?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2612.00001v1</id><title>Deep  Hedging
 with Transformers</title><published>2026-12-02T09:00:00Z</published>
<summary>We study <b>hedging</b> with transformers.</summary>
<author><name>A. Author</name></author><author><name>B. Author</name></author>
<link href="https://arxiv.org/abs/2612.00001v1" rel="alternate" type="text/html"/></entry>
</feed>"""


def test_parse_arxiv_entries():
    [item] = parse_arxiv(ARXIV)
    assert item["title"] == "Deep Hedging with Transformers"
    assert item["url"] == "https://arxiv.org/abs/2612.00001v1"
    assert item["source"] == "arXiv · A. Author, B. Author"
    assert item["summary"] == "We study hedging with transformers."
    assert item["kind"] == "paper" and item["published_at"] == "2026-12-02T09:00:00Z"


def test_parse_wikipedia_orders_pages_by_search_rank():
    payload = {"query": {"pages": [
        {"index": 2, "title": "Algorithmic trading", "fullurl": "https://en.wikipedia.org/wiki/Algorithmic_trading", "extract": "Trading by algorithm."},
        {"index": 1, "title": "Machine learning", "fullurl": "https://en.wikipedia.org/wiki/Machine_learning", "extract": "ML is a field."},
    ]}}
    items = parse_wikipedia(payload)
    assert [i["title"] for i in items] == ["Machine learning", "Algorithmic trading"]
    assert items[0]["kind"] == "reference" and items[0]["source"] == "Wikipedia"


def test_parse_wikipedia_with_no_results():
    assert parse_wikipedia({"batchcomplete": ""}) == []


def test_parse_devto():
    payload = [{"id": 9, "title": "Backtesting with pandas", "url": "https://dev.to/x/backtesting",
                "description": "A <i>gentle</i> intro", "published_at": "2026-11-20T08:00:00Z",
                "user": {"name": "Sam"}, "cover_image": "https://media.dev.to/c.png", "reading_time_minutes": 6}]
    [item] = parse_devto(payload)
    assert item["kind"] == "tutorial" and item["source"] == "DEV · Sam"
    assert item["summary"] == "A gentle intro · 6 min read"
    assert item["thumbnail"] == "https://media.dev.to/c.png"


YT = """<?xml version="1.0"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
 xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
<title>StatQuest with Josh Starmer</title>
<entry><yt:videoId>abc123</yt:videoId><title>Neural Networks for Stock Prediction</title>
<link rel="alternate" href="https://www.youtube.com/shorts/abc123"/>
<published>2026-11-28T12:00:00+00:00</published>
<media:group><media:thumbnail url="https://i3.ytimg.com/vi/abc123/hqdefault.jpg"/>
<media:description>Can ML beat the market?</media:description></media:group></entry>
</feed>"""


def test_parse_youtube_feed_normalises_shorts_to_watch_links():
    [item] = parse_youtube_feed(YT)
    assert item["url"] == "https://www.youtube.com/watch?v=abc123"
    assert item["source"] == "StatQuest with Josh Starmer"
    assert item["thumbnail"] == "https://i3.ytimg.com/vi/abc123/hqdefault.jpg"
    assert item["kind"] == "video" and item["summary"] == "Can ML beat the market?"
    assert item["published_at"] == "2026-11-28T12:00:00Z"


# ---------- topics, matching, prompts ----------


def test_parse_topic_splits_on_plus():
    assert parse_topic("machine learning + finance") == ["machine learning", "finance"]
    assert parse_topic("  Python  ") == ["Python"]
    assert parse_topic(" + ") == []


def test_video_match_needs_every_part_of_an_intersection():
    parts = ["machine learning", "finance"]
    both = video_match_score("Machine Learning for Finance, explained", "", parts)
    one = video_match_score("Machine learning in 5 minutes", "", parts)
    none = video_match_score("The three fruits puzzle", "", parts)
    assert both > one > none == 0
    assert video_match_score("Neural networks and stock markets", "", parts) > 0  # synonyms count


def test_prompts_are_deterministic_and_quote_real_titles():
    kwargs = dict(parts=["machine learning", "finance"], headline="Banks test AI credit models",
                  paper="Deep Hedging with Transformers", note_title="Linear Regression", today=date(2026, 12, 4))
    first = make_prompts(**kwargs)
    assert first == make_prompts(**kwargs)
    assert len(first) == 3 and len(set(first)) == 3
    joined = " ".join(first)
    assert "Banks test AI credit models" in joined or "Deep Hedging with Transformers" in joined
    assert make_prompts(**{**kwargs, "today": date(2026, 12, 5)}) != first  # rotates daily


def test_prompts_without_fresh_items_still_make_three():
    out = make_prompts(parts=["impressionism"], headline=None, paper=None, note_title=None, today=date(2026, 12, 4))
    assert len(out) == 3 and all("impressionism" in p for p in out)


# ---------- feed assembly ----------


def item(url, kind="news", title="T", published="2026-12-01T00:00:00Z", provider="fake"):
    return {"id": url, "kind": kind, "title": title, "url": url, "source": "S", "published_at": published,
            "summary": "", "thumbnail": None, "provider": provider}


def test_failing_source_is_reported_and_nothing_is_invented():
    def boom(parts):
        raise TimeoutError("timed out")

    fetchers = {"googlenews": lambda parts: [item("https://n/1")], "arxiv": boom}
    feed = build_topic_feed(["finance"], fetchers=fetchers, videos=[], notes=[], catalog=[], today=date(2026, 12, 4))
    assert [i["url"] for i in feed["sections"]["news"]] == ["https://n/1"]
    assert feed["sections"]["research"] == []
    status = {s["provider"]: s for s in feed["sources"]}
    assert status["googlenews"]["ok"] is True and status["googlenews"]["count"] == 1
    assert status["arxiv"]["ok"] is False and "timed out" in status["arxiv"]["detail"]


def test_sections_dedupe_by_url_sort_news_newest_first_and_cap_at_six():
    news = [item(f"https://n/{i}", published=f"2026-11-{10 + i:02d}T00:00:00Z") for i in range(8)]
    fetchers = {"googlenews": lambda parts: news + [news[0]], "hackernews": lambda parts: [news[1]]}
    feed = build_topic_feed(["finance"], fetchers=fetchers, videos=[], notes=[], catalog=[], today=date(2026, 12, 4))
    urls = [i["url"] for i in feed["sections"]["news"]]
    assert len(urls) == 6 and len(set(urls)) == 6
    assert urls[0] == "https://n/7"


def test_videos_are_matched_to_the_topic_and_the_youtube_search_link_is_given():
    videos = [item("https://y/1", kind="video", title="Machine learning for trading"),
              item("https://y/2", kind="video", title="The three fruits puzzle")]
    feed = build_topic_feed(["machine learning", "finance"], fetchers={}, videos=videos, notes=[], catalog=[],
                            today=date(2026, 12, 4))
    assert [v["url"] for v in feed["sections"]["watch"]] == ["https://y/1"]
    assert feed["search_links"]["youtube"].startswith("https://www.youtube.com/results?search_query=")


def test_catalog_resources_match_hyphenated_tags():
    catalog = [{"id": "res-16", "title": "scikit-learn: Linear Models", "url": "https://scikit-learn.org/x",
                "description": "Regression", "content_type": "documentation", "estimated_minutes": 15,
                "tags": ["machine-learning", "python"]},
               {"id": "res-99", "title": "Git basics", "url": "https://git-scm.com", "description": "",
                "content_type": "course", "estimated_minutes": 30, "tags": ["git"]}]
    feed = build_topic_feed(["machine learning"], fetchers={}, videos=[], notes=[], catalog=catalog,
                            today=date(2026, 12, 4))
    assert [i["url"] for i in feed["sections"]["learn"]] == ["https://scikit-learn.org/x"]


def test_ttl_cache_reuses_until_expiry():
    now = [1000.0]
    cache = TTLCache(ttl_seconds=60, clock=lambda: now[0])
    calls = []
    load = lambda: calls.append(1) or ["v"]
    assert cache.get_or_load("k", load) == ["v"]
    assert cache.get_or_load("k", load) == ["v"]
    now[0] += 61
    cache.get_or_load("k", load)
    assert len(calls) == 2


# ---------- the API ----------

FAKE_FETCHERS = {
    "googlenews": lambda parts: [item("https://news.example/" + "-".join(parts), title=f"News about {' '.join(parts)}")],
    "arxiv": lambda parts: [item("https://arxiv.org/abs/1", kind="paper", title="A paper")],
}


@pytest.fixture
def api(migrated_database, request):
    engine = make_engine(require_test_database_url())
    external_id = "discover-" + request.node.name.removeprefix("test_")
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (external_id, name) VALUES (:e, 'Discover') ON CONFLICT (external_id) DO NOTHING"),
            {"e": external_id},
        )
    with TestClient(create_app(engine)) as client:
        client.app.state.discover_fetchers = FAKE_FETCHERS
        client.app.state.discover_videos = lambda: []
        client.headers.update({"X-Dev-User": external_id})
        yield client
    engine.dispose()


def test_api_user_without_interests_gets_no_topics(api):
    res = api.get("/discover/feed")
    assert res.status_code == 200
    assert res.json()["topics"] == []


def test_api_rejects_a_topic_that_is_too_short_or_too_long(api):
    assert api.get("/discover/feed", params={"topic": "a"}).status_code == 422
    assert api.get("/discover/feed", params={"topic": "x" * 81}).status_code == 422


def test_api_builds_one_topic_per_active_interest(api):
    api.post("/interests", json={"name": "finance"})
    off = api.post("/interests", json={"name": "chess"}).json()
    api.patch(f"/interests/{off['id']}", json={"active": False})
    topics = api.get("/discover/feed").json()["topics"]
    assert [t["topic"] for t in topics] == ["finance"]
    assert topics[0]["sections"]["news"][0]["title"] == "News about finance"


def test_api_topic_query_uses_the_users_own_notes_only(api):
    api.post("/notes", json={"title": "Portfolio risk notes", "content": "Finance and machine learning for risk."})
    other = "discover-someone-else"
    with make_engine(require_test_database_url()).begin() as conn:
        conn.execute(text("INSERT INTO users (external_id, name) VALUES (:e, 'X') ON CONFLICT (external_id) DO NOTHING"),
                     {"e": other})
    api.post("/notes", json={"title": "Finance secret", "content": "finance finance"}, headers={"X-Dev-User": other})
    [topic] = api.get("/discover/feed", params={"topic": "machine learning + finance"}).json()["topics"]
    assert topic["topic"] == "machine learning + finance"
    assert [n["title"] for n in topic["sections"]["notes"]] == ["Portfolio risk notes"]
    assert len(topic["prompts"]) == 3


def test_tutorials_must_match_the_topic():
    tutorials = [item("https://dev.to/a", kind="tutorial", title="Backtesting trading strategies with machine learning"),
                 item("https://dev.to/b", kind="tutorial", title="To retry or not to retry")]
    feed = build_topic_feed(["machine learning", "finance"], fetchers={"devto": lambda parts: tutorials}, videos=[],
                            notes=[], catalog=[], today=date(2026, 12, 4))
    assert [i["url"] for i in feed["sections"]["learn"]] == ["https://dev.to/a"]


def test_api_notes_need_a_whole_topic_phrase(api):
    api.post("/notes", json={"title": "Classical Conditioning", "content": "Learning by association, Pavlov."})
    api.post("/notes", json={"title": "Credit risk", "content": "Machine learning models for credit risk."})
    [topic] = api.get("/discover/feed", params={"topic": "machine learning + finance"}).json()["topics"]
    assert [n["title"] for n in topic["sections"]["notes"]] == ["Credit risk"]


def test_loose_words_do_not_count_as_finance():
    assert video_match_score("Bank Encryption is Not Broken!", "", ["finance"]) == 0
    assert video_match_score("How bad are stock valuations really?", "", ["finance"]) == 1.0


def test_news_prompt_does_not_claim_the_headline_is_from_today():
    out = make_prompts(parts=["finance"], headline="Banks test AI credit models", paper=None, note_title=None,
                       today=date(2026, 12, 4))
    assert not any(p.startswith("Today's news") for p in out)


def test_arxiv_query_matches_title_or_abstract_within_six_months():
    from app.services.discover.providers import arxiv_query

    q = arxiv_query(["machine learning", "finance"], today=date(2026, 12, 4))
    assert q == ('(ti:"machine learning" OR abs:"machine learning") AND (ti:finance OR abs:finance) '
                 "AND submittedDate:[202606070000 TO 202612042359]")
