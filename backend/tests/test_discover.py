"""GET /discover: catalog resources ranked by the caller's active interests and note titles.

Raw score = 1.0 for each active interest whose name equals one of the resource's tags, plus
0.25 for each word shared by the resource's title or description and the caller's note titles.
Scores are divided by the best raw score so the top result is 1.0; resources scoring 0 are
left out; ties go to the lower resource id. Pure scoring is tested directly; the API tests use
the real app on the _test database with their own users (not re-runnable in one pytest session).
"""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.discover import rank_resources
from app.core.database import make_engine
from app.main import create_app
from app.services.recommendations import live_sources
from tests.db_setup import require_test_database_url


def res(id, title="Untitled", description="", tags=()):
    return {"id": id, "title": title, "url": f"https://example.org/{id}", "description": description,
            "content_type": "documentation", "estimated_minutes": 10, "tags": list(tags)}


def interest(name):
    return {"name": name}


def test_an_interest_match_ranks_first_and_the_top_score_is_one():
    catalog = [res("r1", tags=["history"]), res("r2", tags=["python"]), res("r3", tags=["python", "regression"])]
    ranked = rank_resources(catalog, [interest("python"), interest("regression")], [], limit=20)
    assert [row["resource"]["id"] for row in ranked] == ["r3", "r2"]
    assert ranked[0]["score"] == 1.0
    assert ranked[0]["matched_interests"] == ["python", "regression"]
    assert ranked[1]["score"] == 0.5  # 1.0 raw against the best raw of 2.0


def test_note_title_words_add_a_quarter_each_and_are_named():
    catalog = [res("r1", title="Linear regression basics", description="Fit a line to data")]
    ranked = rank_resources(catalog, [], [{"title": "Regression notes"}, {"title": "Fit a curve"}], limit=20)
    assert len(ranked) == 1
    assert ranked[0]["matched_terms"] == ["fit", "regression"]
    assert ranked[0]["matched_interests"] == []
    assert ranked[0]["score"] == 1.0  # the only scored resource is the best, so it normalises to 1


def test_interest_matches_outrank_word_overlap():
    catalog = [res("words", title="regression regression"), res("tag", tags=["regression"])]
    ranked = rank_resources(catalog, [interest("regression")], [{"title": "Regression"}], limit=20)
    assert [row["resource"]["id"] for row in ranked][0] == "tag"


def test_tags_match_case_insensitively_and_the_interest_keeps_its_name():
    ranked = rank_resources([res("r1", tags=["Python"])], [interest("PYTHON")], [], limit=20)
    assert ranked[0]["matched_interests"] == ["PYTHON"]


def test_resources_with_no_match_are_left_out():
    assert rank_resources([res("r1", tags=["history"])], [interest("python")], [{"title": "Calculus"}], limit=20) == []


def test_ties_are_broken_by_resource_id():
    catalog = [res("b", tags=["python"]), res("a", tags=["python"]), res("c", tags=["python"])]
    ranked = rank_resources(catalog, [interest("python")], [], limit=20)
    assert [row["resource"]["id"] for row in ranked] == ["a", "b", "c"]


def test_limit_is_respected_after_ranking():
    catalog = [res(f"r{i}", tags=["python"]) for i in range(5)]
    assert len(rank_resources(catalog, [interest("python")], [], limit=2)) == 2


def test_the_resource_is_returned_as_it_is_in_the_catalog():
    entry = res("r1", tags=["python"])
    assert rank_resources([entry], [interest("python")], [], limit=20)[0]["resource"] == entry


def test_nothing_in_nothing_out():
    assert rank_resources([], [], [], limit=20) == []
    assert rank_resources([res("r1", tags=["python"])], [], [], limit=20) == []


# ---- the API ----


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
        client.headers.update({"X-Dev-User": external_id})
        yield client, engine
    engine.dispose()


def test_api_returns_ranked_resources_for_an_interest(api):
    client, _ = api
    client.post("/interests", json={"name": "python"})
    response = client.get("/discover")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert rows and rows[0]["score"] == 1.0
    assert set(rows[0]) == {"resource", "matched_interests", "matched_terms", "score"}
    assert all("python" in row["matched_interests"] for row in rows)
    assert all(0 < row["score"] <= 1 for row in rows)
    scores = [row["score"] for row in rows]
    assert scores == sorted(scores, reverse=True)


def test_api_a_deactivated_interest_stops_matching(api):
    client, _ = api
    interest_id = client.post("/interests", json={"name": "python"}).json()["id"]
    assert client.get("/discover").json()
    client.patch(f"/interests/{interest_id}", json={"active": False})
    assert client.get("/discover").json() == []


def test_api_an_empty_user_gets_an_empty_list(api):
    client, _ = api
    response = client.get("/discover")
    assert response.status_code == 200 and response.json() == []


def test_api_limit_is_respected_and_validated(api):
    client, _ = api
    client.post("/interests", json={"name": "python"})
    assert len(client.get("/discover", params={"limit": 3}).json()) == 3
    assert len(client.get("/discover").json()) <= 20
    assert client.get("/discover", params={"limit": 0}).status_code == 422
    assert client.get("/discover", params={"limit": 101}).status_code == 422


def test_api_another_users_interest_does_not_count(api):
    client, engine = api
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (external_id, name) VALUES ('discover-other', 'Other') ON CONFLICT (external_id) DO NOTHING"))
    client.post("/interests", headers={"X-Dev-User": "discover-other"}, json={"name": "python"})
    assert client.get("/discover").json() == []


def test_api_note_titles_add_matches(api):
    client, _ = api
    client.post("/notes", json={"title": "Regression and residuals", "content": "x"})
    rows = client.get("/discover").json()
    assert rows and all(row["matched_interests"] == [] and row["matched_terms"] for row in rows)


def test_api_a_bad_catalog_is_the_same_actionable_503_as_generate(api, monkeypatch, tmp_path):
    client, _ = api
    missing = tmp_path / "resources.json"
    monkeypatch.setattr(live_sources, "CATALOG_PATH", missing)
    response = client.get("/discover")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("Recommendation catalog unavailable:") and str(missing) in detail
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"not": "a list"}))
    monkeypatch.setattr(live_sources, "CATALOG_PATH", bad)
    assert "must be a JSON list" in client.get("/discover").json()["detail"]


def test_api_an_unknown_user_is_a_404(api):
    client, _ = api
    response = client.get("/discover", headers={"X-Dev-User": "nobody-here"})
    assert response.status_code == 404
