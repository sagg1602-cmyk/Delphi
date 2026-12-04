"""Live recommendation scenarios: the real app, LiveSources, PostgreSQL and the real catalog.

Run: cd backend && source .venv/bin/activate && pytest tests/test_recommendation_scenarios.py -v

Every test inserts its own user (external_id "scn-<test name without test_>") and sends X-Dev-User, so
scenarios never share rows with each other or with other test modules. The database is
TEST_DATABASE_URL only (names must end in _test). Nothing is faked: the only change to
real behavior is that the catalog-error tests point CATALOG_PATH at a temp file.
The test database is session-scoped and nothing is cleaned up, so these tests are not
re-runnable inside one pytest session (a second run would get 409 for a duplicate interest).

| ACCEPTANCE T3 clause           | Test                                                          | Setup -> expected |
|--------------------------------|---------------------------------------------------------------|-------------------|
| due task + note + interest     | test_due_task_note_interest_gives_study_and_discovery         | task+note+interest -> study (task, note) and discovery (interest, resource) |
| completion                     | test_completed_task_leaves_study                              | task done -> no study card |
| interest deactivation          | test_deactivated_interest_removes_its_evidence                | interest off -> no interest evidence, no discovery |
| no tasks gives discovery only  | test_no_tasks_gives_discovery_only                            | interest only -> one discovery card |
| no notes still allows study    | test_no_notes_still_gives_study                               | task only -> study with the task as its only evidence |
| no matching catalog resource   | test_no_matching_catalog_resource_gives_no_discovery          | interest matches no tag -> no discovery, study stays |
| empty user                     | test_empty_user_gets_empty_list                               | no rows -> [] |
| user isolation                 | test_two_users_overlapping_keywords_never_share_evidence      | same keywords, two users -> each cites only its own rows |
| note deletion                  | test_deleted_note_never_appears_as_evidence                   | cited note deleted -> not cited |
| missing catalog                | test_missing_catalog_is_actionable_503                        | file absent -> 503 naming the file |
| malformed catalog              | test_malformed_catalog_is_actionable_503                      | not a list / bad JSON -> 503 naming the problem |
| (engine rule)                  | test_at_most_one_card_per_type                                | 3 tasks, 3 interests -> one study, one discovery |
| (demo-day reality)             | test_overdue_task_still_gets_study                            | task due yesterday -> still eligible for study |
"""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.recommendations import live_sources
from tests.db_setup import require_test_database_url

CATALOG = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "resources.json"
CATALOG_DATA = json.loads(CATALOG.read_text(encoding="utf-8"))
CATALOG_IDS = {resource["id"] for resource in CATALOG_DATA}
CATALOG_URLS = {resource["url"] for resource in CATALOG_DATA}
CATALOG_TAGS = list(dict.fromkeys(tag for resource in CATALOG_DATA for tag in resource["tags"]))
# With no note overlap the engine picks the resource matching the most interests, lowest id first.
FIRST_PYTHON_RESOURCE = min(r["id"] for r in CATALOG_DATA if "python" in r["tags"])


@dataclass
class Api:
    """The test client bound to one dev user."""

    client: TestClient
    user: str

    @property
    def headers(self) -> dict[str, str]:
        return {"X-Dev-User": self.user}

    def task(self, title: str, days: int = 2, **extra) -> int:
        body = {"title": title, "due_date": (date.today() + timedelta(days=days)).isoformat(), **extra}
        response = self.client.post("/tasks", headers=self.headers, json=body)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def note(self, title: str, content: str) -> int:
        response = self.client.post("/notes", headers=self.headers, json={"title": title, "content": content})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def interest(self, name: str) -> int:
        response = self.client.post("/interests", headers=self.headers, json={"name": name})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def generate_response(self):
        return self.client.post("/recommendations/generate", headers=self.headers)

    def generate(self) -> list[dict]:
        response = self.generate_response()
        assert response.status_code == 200, response.text
        return response.json()["recommendations"]


def evidence(card: dict) -> list[tuple[str, object]]:
    return [(item["type"], item["id"]) for item in card["evidence"]]


def all_evidence(cards: list[dict]) -> set[tuple[str, object]]:
    return {pair for card in cards for pair in evidence(card)}


def of_type(cards: list[dict], kind: str) -> list[dict]:
    return [card for card in cards if card["type"] == kind]


@pytest.fixture
def engine(migrated_database: None):
    eng = make_engine(require_test_database_url())
    yield eng
    eng.dispose()


def _insert_user(engine, external_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (external_id, name) VALUES (:e, 'Scenario') ON CONFLICT (external_id) DO NOTHING"),
            {"e": external_id},
        )


@pytest.fixture
def api(engine, request):
    external_id = "scn-" + request.node.name.removeprefix("test_")
    _insert_user(engine, external_id)
    with TestClient(create_app(engine)) as client:
        yield Api(client, external_id)


def other_user(api: Api, suffix: str) -> Api:
    external_id = f"{api.user}-{suffix}"
    _insert_user(api.client.app.state.engine, external_id)
    return Api(api.client, external_id)


def test_due_task_note_interest_gives_study_and_discovery(api):
    assert "python" in CATALOG_TAGS
    task_id = api.task("Calculus problem set", days=2)
    note_id = api.note("Calculus derivative rules", "Calculus derivatives: power rule, product rule, chain rule.")
    interest_id = api.interest("python")

    cards = api.generate()

    study, discovery = of_type(cards, "study"), of_type(cards, "discovery")
    assert len(cards) == 2 and len(study) == 1 and len(discovery) == 1
    assert set(evidence(study[0])) == {("task", task_id), ("note", note_id)}
    assert study[0]["action"] == {"type": "open_task", "target": task_id}
    assert set(evidence(discovery[0])) == {("interest", interest_id), ("resource", FIRST_PYTHON_RESOURCE)}
    assert FIRST_PYTHON_RESOURCE in CATALOG_IDS
    assert discovery[0]["action"]["type"] == "open_url"
    assert discovery[0]["action"]["target"] in CATALOG_URLS


def test_completed_task_leaves_study(api):
    task_id = api.task("Calculus problem set")
    assert ("task", task_id) in all_evidence(api.generate())  # it is suggested first

    done = api.client.patch(f"/tasks/{task_id}", headers=api.headers, json={"status": "done"})
    assert done.status_code == 200

    assert api.generate() == []


def test_deactivated_interest_removes_its_evidence(api):
    task_id = api.task("Calculus problem set")
    interest_id = api.interest("python")
    before = api.generate()
    assert ("interest", interest_id) in all_evidence(before)

    off = api.client.patch(f"/interests/{interest_id}", headers=api.headers, json={"active": False})
    assert off.status_code == 200

    after = api.generate()
    assert ("interest", interest_id) not in all_evidence(after)
    assert of_type(after, "discovery") == []
    assert [evidence(card) for card in of_type(after, "study")] == [[("task", task_id)]]


def test_no_tasks_gives_discovery_only(api):
    interest_id = api.interest("python")
    note_id = api.note("Python lists", "Python lists, slicing and comprehensions.")

    cards = api.generate()

    assert [card["type"] for card in cards] == ["discovery"]
    assert {("interest", interest_id), ("note", note_id)} <= set(evidence(cards[0]))
    assert any(kind == "resource" and value in CATALOG_IDS for kind, value in evidence(cards[0]))
    assert cards[0]["action"]["type"] == "open_url" and cards[0]["action"]["target"] in CATALOG_URLS


def test_no_notes_still_gives_study(api):
    task_id = api.task("Statistics homework two", days=3)

    cards = api.generate()

    assert [card["type"] for card in cards] == ["study"]
    assert evidence(cards[0]) == [("task", task_id)]
    assert cards[0]["action"] == {"type": "open_task", "target": task_id}


def test_no_matching_catalog_resource_gives_no_discovery(api):
    assert "underwater basket weaving" not in CATALOG_TAGS
    task_id = api.task("Calculus problem set")
    api.interest("underwater basket weaving")

    cards = api.generate()

    assert of_type(cards, "discovery") == []
    assert [evidence(card) for card in of_type(cards, "study")] == [[("task", task_id)]]


def test_empty_user_gets_empty_list(api):
    response = api.generate_response()
    assert response.status_code == 200
    assert response.json() == {"recommendations": []}


def test_two_users_overlapping_keywords_never_share_evidence(api):
    mine, theirs = api, other_user(api, "b")
    rows = {}
    for who in (mine, theirs):
        rows[who.user] = {
            ("task", who.task("Calculus problem set")),
            ("note", who.note("Calculus derivative rules", "Calculus derivatives: power rule, chain rule.")),
            ("interest", who.interest("python")),
        }
    assert not rows[mine.user] & rows[theirs.user]

    for who in (mine, theirs):
        cards = who.generate()
        assert len(of_type(cards, "study")) == 1
        # catalog resources are shared by design; only saved rows must be per user
        cited = {pair for pair in all_evidence(cards) if pair[0] != "resource"}
        assert cited == rows[who.user], (who.user, cited)
        assert not cited & rows[next(u for u in rows if u != who.user)]


def test_deleted_note_never_appears_as_evidence(api):
    api.task("Calculus problem set")
    # The first note shares more keywords with the task title, so it is the one cited.
    note_id = api.note("Calculus derivative rules", "Calculus problem set: derivatives, power rule, chain rule.")
    fallback_id = api.note("Calculus integration", "Integrals and antiderivatives.")
    assert ("note", note_id) in all_evidence(api.generate())  # cited while it exists

    assert api.client.delete(f"/notes/{note_id}", headers=api.headers).status_code == 204

    cards = api.generate()
    assert ("note", note_id) not in all_evidence(cards)
    assert ("note", fallback_id) in all_evidence(of_type(cards, "study"))  # retrieval still works


def _seed_for_catalog_load(api: Api) -> None:
    api.task("Calculus problem set")
    api.interest("python")  # the catalog is only read for a user with an active interest


def test_missing_catalog_is_actionable_503(api, monkeypatch, tmp_path):
    missing = tmp_path / "resources.json"
    monkeypatch.setattr(live_sources, "CATALOG_PATH", missing)
    _seed_for_catalog_load(api)

    response = api.generate_response()

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("Recommendation catalog unavailable:")
    assert str(missing) in detail and "not found" in detail


@pytest.mark.parametrize(
    "content, fragment",
    [('{"not": "a list"}', "must be a JSON list"), ("[\n {", "invalid JSON")],
    ids=["not-a-list", "invalid-json"],
)
def test_malformed_catalog_is_actionable_503(api, monkeypatch, tmp_path, content, fragment):
    bad = tmp_path / "resources.json"
    bad.write_text(content, encoding="utf-8")
    monkeypatch.setattr(live_sources, "CATALOG_PATH", bad)
    _seed_for_catalog_load(api)

    response = api.generate_response()

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("Recommendation catalog unavailable:")
    assert str(bad) in detail and fragment in detail


def test_at_most_one_card_per_type(api):
    task_ids = [api.task(f"Scenario task {n}", days=n + 1) for n in range(3)]
    interest_ids = [api.interest(tag) for tag in CATALOG_TAGS[:3]]

    cards = api.generate()

    assert len(of_type(cards, "study")) == 1 and len(of_type(cards, "discovery")) == 1
    assert len(cards) == 2
    # the earliest due date wins the study card
    assert of_type(cards, "study")[0]["action"]["target"] == task_ids[0]
    discovery = of_type(cards, "discovery")[0]
    cited_interests = {value for kind, value in evidence(discovery) if kind == "interest"}
    assert cited_interests == set(interest_ids)  # one resource matches all three interests
    assert discovery["action"]["type"] == "open_url" and discovery["action"]["target"] in CATALOG_URLS


def test_overdue_task_still_gets_study(api):
    task_id = api.task("Calculus problem set", days=-1)

    cards = api.generate()

    study = of_type(cards, "study")
    assert [card["action"]["target"] for card in study] == [task_id]
    assert "overdue by 1 day" in study[0]["reason"]
