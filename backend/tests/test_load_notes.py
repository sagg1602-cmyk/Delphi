"""load_notes prints counts and a complete file-ID -> database-ID mapping on every run.

The API is replaced by a small in-memory fake (the module's `call` function), so these
tests need no server and no database.
"""

import io
import urllib.error

import pytest

from app.services.imports import load_notes
from app.services.imports.load_notes import LoadResult, format_mapping, read_file_id


def test_read_file_id_from_line_two(tmp_path):
    path = tmp_path / "note_03_binary_search.md"
    path.write_text("# Binary Search\n3\n\nBody.\n", encoding="utf-8")
    assert read_file_id(path) == "3"


def test_read_file_id_missing_is_a_question_mark(tmp_path):
    path = tmp_path / "note_x.md"
    path.write_text("# No Number\n\nBody.\n", encoding="utf-8")
    assert read_file_id(path) == "?"


def test_format_mapping_covers_created_skipped_and_failed():
    lines = format_mapping([
        LoadResult("3", "Binary Search", "skipped", 41, ""),
        LoadResult("7", "Linear Regression", "failed", None, "HTTP 422: title too short"),
        LoadResult("1", "Photosynthesis", "created", 52, ""),
    ])
    assert lines == [
        "File ID -> database ID",
        "  1 -> 52   Photosynthesis (created)",
        "  3 -> 41   Binary Search (skipped)",
        "  7 -> failed (HTTP 422: title too short)",
    ]


def test_mapping_is_sorted_by_numeric_file_id():
    lines = format_mapping([
        LoadResult("10", "Ten", "created", 1, ""),
        LoadResult("9", "Nine", "created", 2, ""),
        LoadResult("?", "Unnumbered", "created", 3, ""),
    ])
    assert [line.split()[0] for line in lines[1:]] == ["9", "10", "?"]


class FakeApi:
    """GET /notes lists what was posted; POST /notes saves and returns an id."""

    def __init__(self, reject_title=None):
        self.notes = []
        self.next_id = 100
        self.reject_title = reject_title

    def __call__(self, method, url, headers, payload=None):
        if method == "GET":
            return 200, [dict(n) for n in self.notes]
        if payload["title"] == self.reject_title:
            raise urllib.error.HTTPError(url, 422, "bad", {}, io.BytesIO(b'{"detail":"nope"}'))
        saved = {"id": self.next_id, "title": payload["title"]}
        self.next_id += 1
        self.notes.append(saved)
        return 201, saved


def run(capsys, api, monkeypatch, *argv):
    monkeypatch.setattr(load_notes, "call", api)
    code = load_notes.main(["--base-url", "http://fake", *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def mapping_lines(out):
    block = out.split("File ID -> database ID\n", 1)[1]
    return [line for line in block.splitlines() if line.strip()]


def test_two_runs_no_duplicates_and_a_complete_mapping_both_times(capsys, monkeypatch):
    api = FakeApi()
    code1, out1, _ = run(capsys, api, monkeypatch)
    code2, out2, _ = run(capsys, api, monkeypatch)

    assert code1 == 0 and code2 == 0
    assert "Done: 25 created, 0 skipped, 0 failed." in out1
    assert "Done: 0 created, 25 skipped, 0 failed." in out2
    assert len(api.notes) == 25  # no duplicates
    first, second = mapping_lines(out1), mapping_lines(out2)
    assert len(first) == len(second) == 25
    assert [line.replace("(created)", "(skipped)") for line in first] == second  # same file -> same db id
    assert first[0].startswith("  1 -> 100   Photosynthesis")


def test_failed_note_appears_in_the_mapping_and_counts_and_exit_code(capsys, monkeypatch):
    api = FakeApi(reject_title="Binary Search")
    code, out, err = run(capsys, api, monkeypatch)

    assert code == 1
    assert "Done: 24 created, 0 skipped, 1 failed." in out
    assert any(line.startswith("  3 -> failed (HTTP 422") for line in mapping_lines(out))
    assert "FAILED  Binary Search: HTTP 422" in err


def test_dry_run_posts_nothing_and_still_maps_existing_notes(capsys, monkeypatch):
    api = FakeApi()
    run(capsys, api, monkeypatch)  # load once
    before = len(api.notes)
    code, out, _ = run(capsys, api, monkeypatch, "--dry-run")

    assert code == 0 and len(api.notes) == before
    assert len(mapping_lines(out)) == 25


def test_dry_run_on_an_empty_user_posts_nothing(capsys, monkeypatch):
    api = FakeApi()
    code, out, _ = run(capsys, api, monkeypatch, "--dry-run")
    assert code == 0 and api.notes == []
    assert out.count("would post") == 25


def test_a_non_ascii_digit_on_line_two_is_not_a_file_id(tmp_path):
    path = tmp_path / "note_x.md"
    path.write_text("# Title\n²\n\nBody.\n", encoding="utf-8")
    assert read_file_id(path) == "?"  # '²'.isdigit() is True but int('²') would crash the mapping


def test_a_multi_line_error_body_stays_on_one_mapping_line(capsys, monkeypatch):
    class PrettyErrorApi(FakeApi):
        def __call__(self, method, url, headers, payload=None):
            if method == "POST" and payload["title"] == "Binary Search":
                raise urllib.error.HTTPError(url, 422, "bad", {}, io.BytesIO(b'{\n  "detail": "nope"\n}'))
            return super().__call__(method, url, headers, payload)

    _, out, _ = run(capsys, PrettyErrorApi(), monkeypatch)
    failed = [line for line in mapping_lines(out) if "failed" in line]
    assert failed == ['  3 -> failed (HTTP 422: { "detail": "nope" })']
