"""build_task_query drops words that describe the kind of task, not its topic.

Reproduced defect: a task "Calculus problem set" with no calculus note cited
"Utilitarianism vs Kantian Ethics" because "problem" matched "trolley problem".
General note search (/notes/search) is unchanged: filler words only matter for task titles.
"""

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.memory.retrieval import TASK_FILLER_WORDS, build_task_query, query_words
from tests.db_setup import require_test_database_url


def test_filler_removed():
    assert build_task_query("Calculus problem set") == "calculus"


def test_topic_words_kept():
    assert build_task_query("Practice binary search in Python") == "binary search python"


def test_interests_appended():
    assert build_task_query("Finish essay", [{"name": "history", "active": True}]) == "essay history"


def test_only_filler_is_empty():
    assert build_task_query("Finish problem set") == ""


def test_filler_words_are_exactly_the_agreed_list():
    assert TASK_FILLER_WORDS == frozenset({
        "problem", "problems", "set", "sets", "practice", "review", "finish", "work",
        "homework", "assignment", "task", "due", "draft", "prepare", "start",
    })


def test_interest_named_like_a_filler_word_is_kept():
    # Filler words are about task titles; an interest the student chose is a topic.
    assert build_task_query("Calculus", [{"name": "practice", "active": True}]) == "calculus practice"


def test_inactive_interest_is_still_left_out():
    assert build_task_query("Essay", [{"name": "chess", "active": False}]) == "essay"


def test_duplicates_across_title_and_interest_collapse():
    assert build_task_query("Python basics", ["python"]) == "python basics"


def test_general_search_keeps_filler_words():
    assert query_words("problem set practice") == ["problem", "set", "practice"]


def _generate_for(external_id, note_title, note_content, task_title="Calculus problem set"):
    engine = make_engine(require_test_database_url())
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (external_id, name) VALUES (:e, 'Scenario') ON CONFLICT (external_id) DO NOTHING"),
                {"e": external_id},
            )
        headers = {"X-Dev-User": external_id}
        with TestClient(create_app(engine)) as client:
            due = (date.today() + timedelta(days=2)).isoformat()
            task = client.post("/tasks", headers=headers, json={"title": task_title, "due_date": due})
            note = client.post("/notes", headers=headers, json={"title": note_title, "content": note_content})
            assert task.status_code == 201 and note.status_code == 201
            response = client.post("/recommendations/generate", headers=headers)
        assert response.status_code == 200, response.text
        study = [c for c in response.json()["recommendations"] if c["type"] == "study"]
        assert len(study) == 1
        return [item["type"] for item in study[0]["evidence"]]
    finally:
        engine.dispose()


def test_live_matching_note_is_cited_positive_control(migrated_database):
    # Same task, but the note is about calculus: it must still be cited, so the next test
    # cannot pass just because note evidence stopped working.
    kinds = _generate_for("scn-task-query-control", "Calculus derivative rules", "Calculus derivatives: power rule.")
    assert kinds == ["task", "note"]


def test_live_unrelated_note_not_cited(migrated_database):
    engine = make_engine(require_test_database_url())
    external_id = "scn-task-query-filler"
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (external_id, name) VALUES (:e, 'Scenario') ON CONFLICT (external_id) DO NOTHING"),
                {"e": external_id},
            )
        headers = {"X-Dev-User": external_id}
        with TestClient(create_app(engine)) as client:
            due = (date.today() + timedelta(days=2)).isoformat()
            task = client.post("/tasks", headers=headers, json={"title": "Calculus problem set", "due_date": due})
            note = client.post(
                "/notes",
                headers=headers,
                json={
                    "title": "Utilitarianism vs Kantian Ethics",
                    "content": "Utilitarianism judges actions by consequences. Kant judges by duty. "
                    "The trolley problem tests both views.",
                },
            )
            assert task.status_code == 201 and note.status_code == 201
            response = client.post("/recommendations/generate", headers=headers)
        assert response.status_code == 200, response.text
        cards = response.json()["recommendations"]
        study = [card for card in cards if card["type"] == "study"]
        assert len(study) == 1
        assert [item["type"] for item in study[0]["evidence"]] == ["task"]
    finally:
        engine.dispose()
