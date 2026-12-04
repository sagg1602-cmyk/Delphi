"""GET /discover/feed: a live feed per interest, or per free-text topic (ADR-008)."""

import logging
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.engine import Connection

from app.api.deps import get_current_user_id, get_db
from app.repositories import list_active_interests
from app.services.discover.feed import (
    MAX_TOPICS,
    build_topic_feed,
    default_fetchers,
    load_video_pool,
    mentions_any_part,
    parse_topic,
)
from app.services.memory.retrieval import build_task_query, retrieve_notes
from app.services.recommendations.catalog import CatalogError

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/discover/feed")
def discover_feed(
    request: Request,
    topic: str | None = Query(None, min_length=2, max_length=80),
    db: Connection = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> dict:
    if topic is not None:
        parts = parse_topic(topic)
        if not parts:
            raise HTTPException(status_code=422, detail="Topic must contain a word to explore.")
        topics = [parts[:3]]
    else:
        topics = [[i["name"]] for i in list_active_interests(db, user_id)][:MAX_TOPICS]

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not topics:
        return {"generated_at": generated_at, "topics": []}

    fetchers = getattr(request.app.state, "discover_fetchers", None) or default_fetchers()
    videos_loader = getattr(request.app.state, "discover_videos", None) or load_video_pool
    sources = getattr(request.app.state, "recommendation_sources", None)
    try:
        catalog = sources.load_catalog() if sources is not None else []
    except CatalogError as exc:  # Discover still works without the catalog; the warning is logged
        logger.warning("Catalog unavailable for Discover: %s", exc)
        catalog = []

    # The user's own notes stay on the server: they are matched here, never sent to a source.
    notes_by_topic = []
    for parts in topics:
        query = build_task_query(" ".join(parts))
        found = retrieve_notes(db, user_id, query, limit=8) if query else []
        # Keyword search matches single words; keep notes that name a whole part ("machine learning", not "learning").
        notes_by_topic.append([n for n in found if mentions_any_part(f"{n['title']} {n.get('excerpt', '')}", parts)][:3])

    videos = videos_loader()
    today = date.today()
    feeds = [
        build_topic_feed(parts, fetchers=fetchers, videos=videos, notes=notes, catalog=catalog, today=today)
        for parts, notes in zip(topics, notes_by_topic)
    ]
    return {"generated_at": generated_at, "topics": feeds}
