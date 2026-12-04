"""A lightweight knowledge graph built from a user's own rows. No schema, no embeddings.

Nodes are notes, to-do tasks and active interests. Two nodes are linked when they share
keywords: the words come from query_words (the same stopwords as note search), and task
titles also drop TASK_FILLER_WORDS so "problem set" does not link everything. An edge's
weight is the Jaccard overlap of the two word sets. Edges under MIN_WEIGHT are dropped and
every node keeps at most MAX_EDGES_PER_NODE of its strongest edges. The result does not
depend on the order of the input rows.
"""

from app.services.memory.retrieval import TASK_FILLER_WORDS, query_words

MIN_WEIGHT = 0.1
MAX_EDGES_PER_NODE = 5


def _node(kind: str, ref_id: int, label: str, words: set[str]) -> dict:
    return {"id": f"{kind}-{ref_id}", "type": kind, "ref_id": ref_id, "label": label, "_words": words}


def build_graph(notes: list[dict], tasks: list[dict], interests: list[dict]) -> dict:
    nodes = []
    for row in notes:
        nodes.append(_node("note", row["id"], row["title"], set(query_words(f"{row['title']} {row.get('content') or ''}"))))
    for row in tasks:
        nodes.append(_node("task", row["id"], row["title"], set(query_words(row["title"])) - TASK_FILLER_WORDS))
    for row in interests:
        nodes.append(_node("interest", row["id"], row["name"], set(query_words(row["name"]))))
    nodes.sort(key=lambda node: node["id"])

    # An inverted index (word -> nodes) so only pairs that share a word are ever compared,
    # instead of every pair of nodes.
    by_word: dict[str, list[int]] = {}
    for index, node in enumerate(nodes):
        for word in node["_words"]:
            by_word.setdefault(word, []).append(index)
    shared_count: dict[tuple[int, int], int] = {}
    for members in by_word.values():  # members are in ascending node order
        for a, first in enumerate(members):
            for second in members[a + 1:]:
                shared_count[(first, second)] = shared_count.get((first, second), 0) + 1

    candidates = []
    for (i, j), count in shared_count.items():
        first, second = nodes[i], nodes[j]
        raw = count / (len(first["_words"]) + len(second["_words"]) - count)  # Jaccard
        if raw + 1e-9 < MIN_WEIGHT:
            continue
        candidates.append({
            "source": first["id"],
            "target": second["id"],
            "weight": round(raw, 3),
            "terms": sorted(first["_words"] & second["_words"]),
        })
    candidates.sort(key=lambda edge: (-edge["weight"], edge["source"], edge["target"]))

    degree: dict[str, int] = {}
    edges = []
    for edge in candidates:  # strongest first; an edge needs room at both ends
        if degree.get(edge["source"], 0) < MAX_EDGES_PER_NODE and degree.get(edge["target"], 0) < MAX_EDGES_PER_NODE:
            edges.append(edge)
            degree[edge["source"]] = degree.get(edge["source"], 0) + 1
            degree[edge["target"]] = degree.get(edge["target"], 0) + 1

    return {
        "nodes": [{key: value for key, value in node.items() if key != "_words"} for node in nodes],
        "edges": edges,
    }
