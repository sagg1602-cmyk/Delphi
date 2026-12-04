"""Scoring rules for the fixture Recall@5 check. Pure functions: no database needed
except the guard test, which only checks that a non-_test URL is refused."""

import pytest

from app.services.memory import recall_check
from app.services.memory.recall_check import (
    FIXTURE_SCENARIOS,
    fixture_revision,
    is_hit,
    summarize,
)
from app.services.memory.sample_data import test_database_url as database_url_guard


@pytest.mark.parametrize(
    "expected, found, hit",
    [
        ({3}, [3, 5], True),
        ({3}, [5, 6], False),
        ({3}, [], False),
        ({11, 12}, [12, 1, 11], True),  # a pair needs both
        ({11, 12}, [11, 1], False),
        (set(), [], True),  # no-match query: an empty result is the hit
        (set(), [4], False),
    ],
)
def test_is_hit(expected, found, hit):
    assert is_hit(expected, found) is hit


def test_summarize_counts_hits_and_formats_the_final_line():
    line = summarize(hits=9, total=12, revision="abc1234")
    assert line == "Recall@5 = 9/12 = 0.75 (fixtures abc1234)"


def test_summarize_rounds_to_two_places():
    assert summarize(hits=2, total=3, revision="x") == "Recall@5 = 2/3 = 0.67 (fixtures x)"


def test_summarize_refuses_zero_scenarios():
    with pytest.raises(ValueError, match="no scenarios"):
        summarize(hits=0, total=0, revision="x")


def test_fixture_scenarios_cover_the_required_kinds():
    assert len(FIXTURE_SCENARIOS) >= 12
    expected_sets = [expected for _, expected in FIXTURE_SCENARIOS]
    assert any(len(e) == 0 for e in expected_sets), "needs a no-match query"
    assert any(len(e) == 2 for e in expected_sets), "needs a near-duplicate pair"
    assert all(e <= set(range(1, 26)) for e in expected_sets), "expected ids must be fixture ids 1-25"
    queries = [q for q, _ in FIXTURE_SCENARIOS]
    assert len(set(queries)) == len(queries), "duplicate query"


def test_fixture_revision_is_unknown_outside_a_git_checkout(tmp_path):
    assert fixture_revision(tmp_path) == "unknown (not in a git checkout)"


def test_fixture_revision_names_a_short_hash_for_the_repo_fixtures():
    revision = fixture_revision(recall_check.DEFAULT_FIXTURES)
    assert len(revision) >= 7 and all(c in "0123456789abcdef" for c in revision), revision


def test_a_database_not_ending_in_test_is_refused(monkeypatch):
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/delphi")
    with pytest.raises(RuntimeError, match="_test"):
        database_url_guard()


def test_a_fixtures_dir_with_no_notes_is_an_error_not_a_low_score(tmp_path):
    # Raised before any database use, so no connection is needed.
    with pytest.raises(RuntimeError, match="no notes"):
        recall_check.run_fixture_check(None, 1, tmp_path)


def test_a_missing_fixtures_dir_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="no notes"):
        recall_check.run_fixture_check(None, 1, tmp_path / "does-not-exist")
