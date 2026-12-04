"""GET /graph: a lightweight knowledge graph built from the caller's own rows.

Nodes are every note, every to-do task and every active interest. Edges join nodes that
share keywords (query_words, so the search stopwords apply, plus the task filler words for
task titles). weight is the Jaccard overlap; edges under 0.1 are dropped and each node keeps
at most its 5 strongest. The pure builder is tested directly; the API tests use the real app
on the _test database with their own users (not re-runnable inside one pytest session).
"""

import random
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.graph import MAX_EDGES_PER_NODE, MIN_WEIGHT, build_graph
from tests.db_setup import require_test_database_url


def note(id, title, content=""):
    return {"id": id, "title": title, "content": content}


def task(id, title):
    return {"id": id, "title": title}


def interest(id, name):
    return {"id": id, "name": name}


def test_shape_and_node_ids():
    graph = build_graph([note(3, "Binary Search", "sorted list")], [task(1, "Finish sorting")], [interest(2, "python")])
    assert set(graph) == {"nodes", "edges"}
    assert graph["nodes"] == [
        {"id": "interest-2", "type": "interest", "ref_id": 2, "label": "python"},
        {"id": "note-3", "type": "note", "ref_id": 3, "label": "Binary Search"},
        {"id": "task-1", "type": "task", "ref_id": 1, "label": "Finish sorting"},
    ]


def test_a_note_and_a_task_with_shared_words_are_linked_with_their_terms():
    graph = build_graph(
        [note(3, "Binary Search", "Halve a sorted list each step")],
        [task(1, "Practice binary search in Python")],
        [],
    )
    assert len(graph["edges"]) == 1
    edge = graph["edges"][0]
    assert (edge["source"], edge["target"]) == ("note-3", "task-1")
    assert edge["terms"] == ["binary", "search"]
    # note words: binary search halve sorted list each step (7); task words: binary search python (3), filler dropped
    assert edge["weight"] == pytest.approx(2 / 8, abs=0.001)


def test_weight_is_the_jaccard_overlap_rounded_to_three_places():
    graph = build_graph([note(1, "alpha beta gamma"), note(2, "alpha beta delta")], [], [])
    assert graph["edges"][0]["weight"] == 0.5  # 2 shared of 4 distinct


def test_edges_under_the_minimum_weight_are_dropped():
    words_a = " ".join(f"a{i}" for i in range(19)) + " shared"
    words_b = " ".join(f"b{i}" for i in range(19)) + " shared"
    assert MIN_WEIGHT == 0.1
    assert build_graph([note(1, words_a), note(2, words_b)], [], [])["edges"] == []  # 1 shared of 39 distinct


def test_stopwords_and_task_filler_words_do_not_link():
    # "problem" and "set" are filler in a task title; "the" is a search stopword
    graph = build_graph([note(1, "The trolley problem set")], [task(1, "Calculus problem set")], [])
    assert graph["edges"] == []


def test_filler_words_still_count_in_note_text_and_interests():
    graph = build_graph([note(1, "problem solving")], [], [interest(1, "problem")])
    assert [edge["terms"] for edge in graph["edges"]] == [["problem"]]


def test_each_node_keeps_at_most_five_edges():
    hub = note(1, "alpha beta")
    spokes = [note(i, f"alpha beta s{i}") for i in range(2, 12)]  # ten notes that all overlap the hub
    graph = build_graph([hub, *spokes], [], [])
    degree = {}
    for edge in graph["edges"]:
        for end in (edge["source"], edge["target"]):
            degree[end] = degree.get(end, 0) + 1
    assert MAX_EDGES_PER_NODE == 5
    assert degree and max(degree.values()) <= 5
    assert degree["note-1"] == 5


def test_output_is_deterministic_whatever_the_input_order():
    notes = [note(i, f"topic{i % 3} shared words {i}") for i in range(1, 9)]
    tasks = [task(1, "topic1 shared"), task(2, "topic2 words")]
    interests = [interest(1, "shared"), interest(2, "topic0")]
    expected = build_graph(notes, tasks, interests)
    for seed in range(5):
        rng = random.Random(seed)
        shuffled = [notes[:], tasks[:], interests[:]]
        for group in shuffled:
            rng.shuffle(group)
        assert build_graph(*shuffled) == expected


def test_edges_are_sorted_by_weight_then_source_then_target():
    graph = build_graph([note(1, "alpha beta"), note(2, "alpha beta"), note(3, "alpha gamma")], [], [])
    keys = [(-edge["weight"], edge["source"], edge["target"]) for edge in graph["edges"]]
    assert keys == sorted(keys)


def test_empty_input_is_an_empty_graph():
    assert build_graph([], [], []) == {"nodes": [], "edges": []}


# ---- the API, through the real app on the _test database ----


@pytest.fixture
def api(migrated_database, request):
    engine = make_engine(require_test_database_url())
    external_id = "graph-" + request.node.name.removeprefix("test_")
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (external_id, name) VALUES (:e, 'Graph') ON CONFLICT (external_id) DO NOTHING"),
            {"e": external_id},
        )
    with TestClient(create_app(engine)) as client:
        client.headers.update({"X-Dev-User": external_id})
        yield client, engine
    engine.dispose()


def other_user(client, engine, name):
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (external_id, name) VALUES (:e, 'Graph') ON CONFLICT (external_id) DO NOTHING"),
            {"e": name},
        )
    return {"X-Dev-User": name}


def due():
    return (date.today() + timedelta(days=2)).isoformat()


def test_api_links_a_note_and_a_task(api):
    client, _ = api
    note_id = client.post("/notes", json={"title": "Binary Search", "content": "Halve a sorted list."}).json()["id"]
    task_id = client.post("/tasks", json={"title": "Practice binary search", "due_date": due()}).json()["id"]
    graph = client.get("/graph")
    assert graph.status_code == 200, graph.text
    body = graph.json()
    assert {n["id"] for n in body["nodes"]} == {f"note-{note_id}", f"task-{task_id}"}
    assert [(e["source"], e["target"], e["terms"]) for e in body["edges"]] == [
        (f"note-{note_id}", f"task-{task_id}", ["binary", "search"])
    ]


def test_api_never_shows_another_users_rows(api):
    client, engine = api
    theirs = other_user(client, engine, "graph-other-owner")
    client.post("/notes", headers=theirs, json={"title": "Secret binary search", "content": "private"})
    mine = client.post("/notes", json={"title": "Binary Search", "content": "public"}).json()["id"]
    body = client.get("/graph").json()
    assert [n["id"] for n in body["nodes"]] == [f"note-{mine}"]
    assert "Secret" not in client.get("/graph").text


def test_api_a_deleted_note_disappears(api):
    client, _ = api
    note_id = client.post("/notes", json={"title": "Binary Search", "content": "x"}).json()["id"]
    assert [n["id"] for n in client.get("/graph").json()["nodes"]] == [f"note-{note_id}"]
    assert client.delete(f"/notes/{note_id}").status_code == 204
    assert client.get("/graph").json() == {"nodes": [], "edges": []}


def test_api_completed_tasks_and_inactive_interests_are_left_out(api):
    client, _ = api
    task_id = client.post("/tasks", json={"title": "Calculus review", "due_date": due()}).json()["id"]
    interest_id = client.post("/interests", json={"name": "python"}).json()["id"]
    assert len(client.get("/graph").json()["nodes"]) == 2
    client.patch(f"/tasks/{task_id}", json={"status": "done"})
    client.patch(f"/interests/{interest_id}", json={"active": False})
    assert client.get("/graph").json() == {"nodes": [], "edges": []}


def test_api_an_empty_user_gets_an_empty_graph(api):
    client, _ = api
    response = client.get("/graph")
    assert response.status_code == 200
    assert response.json() == {"nodes": [], "edges": []}


def test_api_two_calls_are_equal(api):
    client, _ = api
    for n in range(6):
        client.post("/notes", json={"title": f"Search topic {n}", "content": "binary search sorted list"})
    client.post("/tasks", json={"title": "binary search", "due_date": due()})
    assert client.get("/graph").json() == client.get("/graph").json()


# ---- the optimised builder must equal the plain all-pairs version ----


def brute_force_graph(notes, tasks, interests):
    """The original all-pairs algorithm, kept as a reference for the inverted-index builder."""
    from app.services.graph import _node
    from app.services.memory.retrieval import TASK_FILLER_WORDS, query_words

    nodes = [_node("note", r["id"], r["title"], set(query_words(f"{r['title']} {r.get('content') or ''}"))) for r in notes]
    nodes += [_node("task", r["id"], r["title"], set(query_words(r["title"])) - TASK_FILLER_WORDS) for r in tasks]
    nodes += [_node("interest", r["id"], r["name"], set(query_words(r["name"]))) for r in interests]
    nodes.sort(key=lambda n: n["id"])
    candidates = []
    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            shared = a["_words"] & b["_words"]
            if not shared:
                continue
            raw = len(shared) / len(a["_words"] | b["_words"])
            if raw + 1e-9 < MIN_WEIGHT:
                continue
            candidates.append({"source": a["id"], "target": b["id"], "weight": round(raw, 3), "terms": sorted(shared)})
    candidates.sort(key=lambda e: (-e["weight"], e["source"], e["target"]))
    degree, edges = {}, []
    for e in candidates:
        if degree.get(e["source"], 0) < MAX_EDGES_PER_NODE and degree.get(e["target"], 0) < MAX_EDGES_PER_NODE:
            edges.append(e)
            degree[e["source"]] = degree.get(e["source"], 0) + 1
            degree[e["target"]] = degree.get(e["target"], 0) + 1
    return {"nodes": [{k: v for k, v in n.items() if k != "_words"} for n in nodes], "edges": edges}


@pytest.mark.parametrize("seed", range(8))
def test_the_fast_builder_matches_the_all_pairs_reference(seed):
    rng = random.Random(seed)
    vocab = [f"w{i}" for i in range(40)]

    def text(n):
        return " ".join(rng.choice(vocab) for _ in range(n))

    notes = [note(i, text(3), text(rng.randint(5, 30))) for i in range(1, rng.randint(10, 40))]
    tasks = [task(i, text(4)) for i in range(1, rng.randint(2, 8))]
    interests = [interest(i, rng.choice(vocab)) for i in range(1, rng.randint(2, 5))]
    fast = build_graph(notes, tasks, interests)
    assert fast == brute_force_graph(notes, tasks, interests)
    assert fast["edges"], "the random data should produce some edges"
