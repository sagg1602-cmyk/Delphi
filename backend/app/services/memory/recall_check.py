"""Recall@5 over the fictional notes. Run from backend/:

    python -m app.services.memory.recall_check                       # the original 10 scenarios
    python -m app.services.memory.recall_check --fixtures [DIR]      # 16 scenarios over test_data/notes

Both modes use TEST_DATABASE_URL only (the name must end in _test), apply the Alembic
migration, load the notes for one check user inside a transaction, and roll it back, so
no rows are left behind. Nothing here changes retrieval: it measures what retrieval does.
"""

import argparse
import subprocess
from pathlib import Path

from app.core.database import make_engine, upgrade_database
from app.repositories import create_note
from app.services.imports.markdown_notes import load_folder
from app.services.memory.retrieval import build_task_query, retrieve_notes
from app.services.memory.sample_data import (
    NOTES_DIR as DEFAULT_FIXTURES,
    ensure_user,
    insert_sample_notes,
    test_database_url,
)

CHECK_USER_ID = 9001

# (query, expected Maddie note IDs)
SCENARIOS = [
    ("Calvin cycle and chloroplasts", {1}),
    ("Econ problem set on equilibrium price", {2}),
    (build_task_query("Practice sorted list algorithms", ["computer science"]), {3}),
    ("History essay on the Bastille and Napoleon", {4}),
    ("Physics quiz: force, mass and acceleration", {5}),
    ("Biology exam: cell division phases", {6}),
    (build_task_query("Stats homework on residuals", ["data science"]), {7}),
    ("English paper on revenge and madness", {8}),
    ("Chemistry: electronegativity across a period", {9}),
    ("Earthquakes and volcanoes at plate boundaries", {10}),
]


# Fixture-mode scenarios. Expected ids are fixture file ids (line 2 of each note), written
# down before the first run and never adjusted to the result. A scenario is a HIT when every
# expected id is in the top 5; an empty expected set is a HIT only when the result is [].
FIXTURE_SCENARIOS = [
    # title matches
    ("Photosynthesis Calvin cycle chloroplasts", {1}),
    ("Binary search sorted list", {3}),
    ("French Revolution Bastille Reign of Terror", {4}),
    # body-only matches (the words are not in the title)
    ("thylakoids stroma chlorophyll", {1}),
    ("electronegativity fluorine atomic radius", {9}),
    ("categorical imperative duty", {21}),
    # near-duplicate pair: Classical Conditioning (11) and Pavlov's Dogs (12)
    ("conditioned stimulus unconditioned response", {11, 12}),
    ("Pavlov bell dogs salivated", {12}),
    # the deliberately unrelated, non-academic note
    ("washers dryers quarters detergent", {25}),
    # task-style queries built the way the recommendation engine builds them
    (build_task_query("Practice sorted list algorithms", ["computer science"]), {3}),
    (build_task_query("Stats homework on residuals", ["data science"]), {7}),
    (build_task_query("Physics quiz on force mass and acceleration", []), {5}),
    # more single-topic lookups
    ("heart ventricles atria valves", {23}),
    ("Marbury Madison judicial review Supreme Court", {19}),
    ("preterite imperfect Spanish past tense", {22}),
    # a query with no matching note: the hit is an empty result
    ("quantum chromodynamics gluon confinement", set()),
]


def is_hit(expected, found):
    """HIT when every expected id was found; for no expected ids, only an empty result is a HIT."""
    if not expected:
        return not found
    return set(expected) <= set(found)


def summarize(hits, total, revision):
    if total == 0:
        raise ValueError("no scenarios to score")
    return f"Recall@5 = {hits}/{total} = {hits / total:.2f} (fixtures {revision})"


def fixture_revision(notes_dir):
    """Short git hash of the last commit that touched the fixture folder."""
    try:
        done = subprocess.run(
            ["git", "log", "-1", "--format=%h", "--", "."],
            cwd=str(notes_dir), capture_output=True, text=True, check=False,
        )
    except OSError:
        return "unknown (not in a git checkout)"
    revision = done.stdout.strip()
    if done.returncode != 0 or not revision:
        return "unknown (not in a git checkout)"
    return revision


def run_fixture_check(db, user_id, notes_dir):
    """Load every fixture note for user_id, run FIXTURE_SCENARIOS, return report lines and counts."""
    notes, errors = load_folder(Path(notes_dir))
    if errors:
        raise RuntimeError(f"Some fixture notes failed to load: {errors}")
    if not notes:
        raise RuntimeError(f"no notes found in {notes_dir}: pass a folder of note_*.md files")
    ensure_user(db, user_id, "retrieval-recall-check", "recall check")
    file_to_db = {}
    for note in notes:
        saved = create_note(db, user_id, note.title, note.content, "markdown")
        file_to_db[note.ID] = saved["id"]
    db_to_file = {db_id: file_id for file_id, db_id in file_to_db.items()}

    lines = [f"fixture id -> database id: {dict(sorted(file_to_db.items()))}"]
    hits = 0
    for query, expected in FIXTURE_SCENARIOS:
        results = retrieve_notes(db, user_id, query, limit=5)
        top5 = [db_to_file[r["note_id"]] for r in results]
        hit = is_hit(expected, top5)
        hits += hit
        lines.append(f"  {'HIT ' if hit else 'MISS'}  {query!r}  expected {sorted(expected)}  top-5 {top5}")
    return lines, hits, len(FIXTURE_SCENARIOS)


def recall_at_5(db, user_id, id_map):
    db_to_maddie = {db_id: m_id for m_id, db_id in id_map.items()}
    total = 0.0
    lines = []
    for query, expected in SCENARIOS:
        results = retrieve_notes(db, user_id, query, limit=5)
        found = {db_to_maddie[r["note_id"]] for r in results}
        recall = len(found & expected) / len(expected)
        total += recall
        lines.append(f"  {recall:.2f}  {query!r} expected {sorted(expected)} got {sorted(found)}")
    return total / len(SCENARIOS), lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="Recall@5 over the fictional notes (TEST_DATABASE_URL only).")
    parser.add_argument(
        "--fixtures", nargs="?", const=str(DEFAULT_FIXTURES), default=None, metavar="DIR",
        help="score FIXTURE_SCENARIOS over the notes in DIR (default backend/test_data/notes)",
    )
    args = parser.parse_args(argv)

    url = test_database_url()
    upgrade_database(url)
    engine = make_engine(url)
    with engine.connect() as db:
        tx = db.begin()
        try:
            if args.fixtures is None:
                ensure_user(db, CHECK_USER_ID, "retrieval-recall-check", "recall check")
                id_map = insert_sample_notes(db, CHECK_USER_ID)
                score, lines = recall_at_5(db, CHECK_USER_ID, id_map)
                report = "\n".join(lines) + f"\n\nRecall@5 over {len(SCENARIOS)} scenarios: {score:.2f}"
            else:
                lines, hits, total = run_fixture_check(db, CHECK_USER_ID, args.fixtures)
                report = "\n".join(lines) + "\n\n" + summarize(hits, total, fixture_revision(args.fixtures))
        finally:
            tx.rollback()
    engine.dispose()
    print(report)


if __name__ == "__main__":
    main()
