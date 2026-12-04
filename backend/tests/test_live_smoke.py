"""Live smoke test of the whole MVP loop on a disposable PostgreSQL database.

Run it:
    cd backend && source .venv/bin/activate && pytest tests/test_live_smoke.py -v

It goes through the real app (create_app + TestClient), the real LiveSources and the
real shared/fixtures/resources.json. No fake sources and no fixtures stand in for data.
Dates are relative to the day it runs.

Database: it reads only TEST_DATABASE_URL, and tests/db_setup.py refuses any database
whose name does not end in _test. It uses its own users (smoke-alex, smoke-empty).

Cleanup: none is done. The test leaves its rows in the _test database, and the session
fixture rebuilds that database at the start of the next pytest session. So the test is
not re-runnable inside one session (a second run would get 409 for the duplicate
interest "python").

Expected failure modes:
  - PostgreSQL is not running, or the database name does not end in _test: these fail as
    pytest setup errors in the migrated_database fixture, before the test body runs.
  - The catalog file is missing or not valid JSON: the test fails at the start, when it
    reads the catalog. A catalog that is valid JSON but fails validation shows up as a
    503 on the first generate call.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.recommendations.live_sources import LiveSources
from tests.db_setup import require_test_database_url

CATALOG = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "resources.json"


def _headers(external_id: str) -> dict[str, str]:
    return {"X-Dev-User": external_id}


def _evidence(card: dict) -> set[tuple[str, object]]:
    return {(item["type"], item["id"]) for item in card["evidence"]}


def _generate(client: TestClient, user: str) -> list[dict]:
    response = client.post("/recommendations/generate", headers=_headers(user))
    assert response.status_code == 200, response.text
    return response.json()["recommendations"]


def _all_evidence(cards: list[dict]) -> set[tuple[str, object]]:
    found: set[tuple[str, object]] = set()
    for card in cards:
        found |= _evidence(card)
    return found


def test_live_mvp_loop(migrated_database: None) -> None:
    url = require_test_database_url()
    today = date.today()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    catalog_ids = {resource["id"] for resource in catalog}
    catalog_urls = {resource["url"] for resource in catalog}
    assert any("python" in resource["tags"] for resource in catalog)

    engine_one = make_engine(url)
    try:
        # Dedicated users: test_main.py writes dev-user-1 rows into the same database.
        with engine_one.begin() as conn:
            for external_id in ("smoke-alex", "smoke-empty"):
                conn.execute(
                    text(
                        "INSERT INTO users (external_id, name) VALUES (:e, :e) "
                        "ON CONFLICT (external_id) DO NOTHING"
                    ),
                    {"e": external_id},
                )

        with TestClient(create_app(engine_one)) as client:
            # 1. Real sources, not fakes.
            assert isinstance(client.app.state.recommendation_sources, LiveSources)

            # 3. Create a task, a note and an interest as smoke-alex.
            alex = _headers("smoke-alex")
            task = client.post(
                "/tasks",
                headers=alex,
                json={
                    "title": "Smoke: Calculus problem set",
                    "due_date": (today + timedelta(days=2)).isoformat(),
                    "status": "todo",
                    "duration_minutes": 45,
                },
            )
            note = client.post(
                "/notes",
                headers=alex,
                json={
                    "title": "Smoke: Calculus derivative rules",
                    "content": "Calculus derivatives: power rule, product rule, chain rule.",
                },
            )
            interest = client.post("/interests", headers=alex, json={"name": "python"})
            assert (task.status_code, note.status_code, interest.status_code) == (201, 201, 201)
            task_id, note_id, interest_id = task.json()["id"], note.json()["id"], interest.json()["id"]

            # 4. Generate: one study card and one discovery card, evidence matches the rows.
            cards = _generate(client, "smoke-alex")
            study = [card for card in cards if card["type"] == "study"]
            discovery = [card for card in cards if card["type"] == "discovery"]
            assert len(study) == 1, cards
            assert {("task", task_id), ("note", note_id)} <= _evidence(study[0])
            assert study[0]["action"] == {"type": "open_task", "target": task_id}
            assert len(discovery) == 1, cards
            assert discovery[0]["action"]["type"] == "open_url"
            assert discovery[0]["action"]["target"] in catalog_urls
            assert ("interest", interest_id) in _evidence(discovery[0])
            resources = [item for item in discovery[0]["evidence"] if item["type"] == "resource"]
            assert resources, discovery[0]
            task_ids = {row["id"] for row in client.get("/tasks", headers=alex).json()}
            interest_ids = {row["id"] for row in client.get("/interests", headers=alex).json()}
            for kind, evidence_id in _all_evidence(cards):
                where = f"{kind} evidence {evidence_id!r}"
                if kind == "resource":
                    assert evidence_id in catalog_ids, where
                elif kind == "task":
                    assert evidence_id in task_ids, where
                elif kind == "note":
                    got = client.get(f"/notes/{evidence_id}", headers=alex)
                    assert got.status_code == 200, where
                elif kind == "interest":
                    assert evidence_id in interest_ids, where

            # 5. Complete the task: it disappears from the suggestions.
            done = client.patch(f"/tasks/{task_id}", headers=alex, json={"status": "done"})
            assert done.status_code == 200
            cards = _generate(client, "smoke-alex")
            assert ("task", task_id) not in _all_evidence(cards)
            assert all(card["action"]["target"] != task_id for card in cards)
            # The discovery card is still there, so the next step can prove it goes away.
            assert ("interest", interest_id) in _all_evidence(cards)

            # 6. Deactivate the interest: no interest evidence remains.
            off = client.patch(f"/interests/{interest_id}", headers=alex, json={"active": False})
            assert off.status_code == 200
            assert ("interest", interest_id) not in _all_evidence(_generate(client, "smoke-alex"))

            # 7. Delete the note. A second task keeps the study card alive, so "the note is
            # gone from the evidence" can actually fail: first prove the note IS cited.
            second = client.post(
                "/tasks",
                headers=alex,
                json={
                    "title": "Smoke: Calculus review",
                    "due_date": (today + timedelta(days=3)).isoformat(),
                    "status": "todo",
                },
            )
            assert second.status_code == 201
            before = _generate(client, "smoke-alex")
            assert ("note", note_id) in _all_evidence(before), before
            found = client.get("/notes/search", params={"q": "derivative"}, headers=alex)
            assert found.status_code == 200, found.text
            assert note_id in {hit["note_id"] for hit in found.json()}
            assert client.delete(f"/notes/{note_id}", headers=alex).status_code == 204
            after = _generate(client, "smoke-alex")
            assert any(card["type"] == "study" for card in after), after
            assert ("note", note_id) not in _all_evidence(after)
            assert client.get(f"/notes/{note_id}", headers=alex).status_code == 404
            gone = client.get("/notes/search", params={"q": "derivative"}, headers=alex)
            assert gone.status_code == 200, gone.text
            assert note_id not in {hit["note_id"] for hit in gone.json()}

            # 8. Another user is empty and cannot read smoke-alex's rows.
            kept = client.post(
                "/notes",
                headers=alex,
                json={"title": "Smoke: Kept note", "content": "Survives the restart."},
            )
            assert kept.status_code == 201
            kept_id = kept.json()["id"]
            empty = _headers("smoke-empty")
            for path in ("/tasks", "/notes", "/interests"):
                assert client.get(path, headers=empty).json() == []
            assert _generate(client, "smoke-empty") == []
            assert client.get(f"/notes/{kept_id}", headers=empty).status_code == 404
    finally:
        engine_one.dispose()

    # 9. Restart: a new app on a new engine for the same database keeps everything.
    engine_two = make_engine(url)
    try:
        with TestClient(create_app(engine_two)) as client:
            alex = _headers("smoke-alex")
            tasks = {row["id"]: row for row in client.get("/tasks", headers=alex).json()}
            assert tasks[task_id]["status"] == "done"
            interests = {row["id"]: row for row in client.get("/interests", headers=alex).json()}
            assert interests[interest_id]["active"] is False
            assert client.get(f"/notes/{note_id}", headers=alex).status_code == 404
            assert client.get(f"/notes/{kept_id}", headers=alex).status_code == 200
    finally:
        engine_two.dispose()
