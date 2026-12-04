"""Discover: catalog resources ranked by the caller's interests and note titles."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.engine import Connection

from app.api.deps import get_current_user_id, get_db
from app.repositories import list_active_interests, list_notes
from app.services.memory.retrieval import query_words
from app.services.recommendations.catalog import CatalogError

logger = logging.getLogger(__name__)
router = APIRouter()

INTEREST_WEIGHT = 1.0
NOTE_WORD_WEIGHT = 0.25


def rank_resources(catalog: list[dict], interests: list[dict], notes: list[dict], limit: int) -> list[dict]:
    """Score every resource, drop the zeros, and return the best `limit`.

    raw = 1.0 per active interest named in the resource's tags + 0.25 per word shared by
    the resource's title or description and the user's note titles. score = raw divided by
    the best raw score, so the top result is 1.0. Ties go to the lower resource id.
    """
    note_words: set[str] = set()
    for note in notes:
        note_words |= set(query_words(note["title"]))

    scored = []
    for resource in catalog:
        tags = {tag.strip().casefold() for tag in resource.get("tags", [])}
        matched = sorted(
            (i["name"] for i in interests if i["name"].strip().casefold() in tags),
            key=str.casefold,
        )
        words = set(query_words(f"{resource.get('title', '')} {resource.get('description', '')}"))
        terms = sorted(words & note_words)
        raw = INTEREST_WEIGHT * len(matched) + NOTE_WORD_WEIGHT * len(terms)
        if raw > 0:
            scored.append((raw, resource, matched, terms))

    if not scored:
        return []
    best = max(raw for raw, *_ in scored)
    scored.sort(key=lambda item: (-item[0], str(item[1]["id"])))
    return [
        {"resource": resource, "matched_interests": matched, "matched_terms": terms, "score": round(raw / best, 3)}
        for raw, resource, matched, terms in scored[:limit]
    ]


@router.get("/discover")
def discover(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    db: Connection = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> list[dict]:
    sources = getattr(request.app.state, "recommendation_sources", None)
    if sources is None:
        raise HTTPException(status_code=503, detail="Recommendation data sources are not configured.")
    try:
        catalog = sources.load_catalog()
    except CatalogError as exc:
        logger.warning("Recommendation catalog unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=f"Recommendation catalog unavailable: {exc}") from exc
    return rank_resources(catalog, list_active_interests(db, user_id), list_notes(db, user_id), limit)
