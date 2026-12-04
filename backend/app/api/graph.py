"""The caller's knowledge graph."""

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.api.deps import get_current_user_id, get_db
from app.repositories import list_active_interests, list_active_tasks, list_notes
from app.services.graph import build_graph

router = APIRouter()


@router.get("/graph")
def get_graph(
    db: Connection = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> dict:
    return build_graph(
        list_notes(db, user_id),
        list_active_tasks(db, user_id),
        list_active_interests(db, user_id),
    )
