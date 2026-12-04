"""Upload checks for POST /notes/import (one Markdown file).

The app runs on the _test database (TEST_DATABASE_URL only). Every upload is made as the
default dev user.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.database import make_engine
from app.main import create_app
from app.schemas import NoteCreate
from tests.db_setup import require_test_database_url


@pytest.fixture()
def client(migrated_database):
    engine = make_engine(require_test_database_url())
    with TestClient(create_app(engine)) as test_client:
        yield test_client
    engine.dispose()


def upload(client, name: str, data: bytes, content_type: str = "text/markdown", headers=None):
    return client.post("/notes/import", files={"file": (name, data, content_type)}, headers=headers or {})


def rejected(res, status: int, detail: str):
    assert res.status_code == status, res.text
    assert res.json() == {"detail": detail}
    assert "Traceback" not in res.text


def test_happy_path_uses_first_heading(client):
    res = upload(client, "ml-basics.md", b"# Gradient Descent\n\nWalk downhill on the loss surface.\n")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["title"] == "Gradient Descent"
    assert body["source_type"] == "markdown"  # the contract says "markdown" (the draft test said "markdown_import")
    assert body["source_path"] == "ml-basics.md"
    assert "Walk downhill" in body["content"]
    assert client.get(f"/notes/{body['id']}").json()["title"] == "Gradient Descent"


def test_title_falls_back_to_file_name(client):
    res = upload(client, "linear-algebra-notes.md", b"No heading here, just text.\n")
    assert res.status_code == 201, res.text
    assert res.json()["title"] == "linear-algebra-notes"


def test_stored_note_has_import_source_fields(client):
    res = upload(client, "week3.md", b"# Week 3\n\nSome content.\n")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["source_type"] == "markdown"
    assert "source_path" in NoteCreate.model_fields
    assert body["source_path"] == "week3.md"


def test_plain_markdown_without_a_numeric_second_line_is_accepted(client):
    res = upload(client, "plain.md", b"# Plain\nsecond line is text, not an id\n\nBody.\n")
    assert res.status_code == 201, res.text
    assert res.json()["title"] == "Plain"
    assert "second line is text" in res.json()["content"]


def test_shared_note_layout_drops_the_numeric_id_line(client):
    res = upload(client, "note_03.md", b"# Binary Search\n3\n\nHalve the range each step.\n")
    assert res.status_code == 201, res.text
    assert res.json()["title"] == "Binary Search"
    assert res.json()["content"].startswith("Halve the range")


def test_markdown_extension_is_accepted_and_case_is_ignored(client):
    assert upload(client, "a.markdown", b"# A\n\nx").status_code == 201
    assert upload(client, "B.MD", b"# B\n\nx").status_code == 201


def test_a_path_in_the_file_name_is_reduced_to_the_name(client):
    res = upload(client, "../../etc/notes.md", b"# Sneaky\n\nx")
    assert res.status_code == 201, res.text
    assert res.json()["source_path"] == "notes.md"


def test_empty_file_is_rejected_cleanly(client):
    rejected(upload(client, "empty.md", b""), 422, "File is empty")


def test_whitespace_only_and_bom_only_files_are_empty(client):
    rejected(upload(client, "blank.md", b"  \n\n \t\n"), 422, "File is empty")
    rejected(upload(client, "bom.md", b"\xef\xbb\xbf"), 422, "File is empty")


def test_binary_file_is_rejected_cleanly(client):
    res = upload(client, "image.md", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00")
    rejected(res, 415, "File looks binary, upload a Markdown file")


def test_non_utf8_file_is_rejected_cleanly(client):
    rejected(upload(client, "latin.md", b"# Caf\xe9\n\n\xff\xfe\xfa bad bytes"), 422, "File is not UTF-8 text")


def test_wrong_extension_is_rejected(client):
    detail = "File looks binary, upload a Markdown file"
    rejected(upload(client, "notes.pdf", b"# Title\n\ntext", "application/pdf"), 415, detail)
    rejected(upload(client, "README", b"# Title\n\ntext"), 415, detail)


def test_oversized_file_is_rejected_cleanly(client):
    rejected(upload(client, "big.md", b"# Big\n\n" + b"a" * 1_100_000), 413, "File is larger than 1 MB")


def test_the_one_megabyte_boundary(client):
    over = upload(client, "over.md", b"a" * 1_000_001)
    rejected(over, 413, "File is larger than 1 MB")
    exactly = upload(client, "exact.md", b"a" * 1_000_000)
    # Within the byte limit, so not a 413. A single 50,000-character-plus note is still too long to save.
    assert exactly.status_code == 422, exactly.text
    assert "content" in exactly.json()["detail"]


def test_a_missing_file_field_is_a_422(client):
    res = client.post("/notes/import")
    assert res.status_code == 422


def test_the_note_belongs_to_the_dev_user_who_uploaded_it(client):
    from sqlalchemy import text

    with client.app.state.engine.begin() as conn:
        conn.execute(text("INSERT INTO users (external_id, name) VALUES ('import-other', 'Other') ON CONFLICT (external_id) DO NOTHING"))
    res = upload(client, "mine.md", b"# Mine\n\nPrivate.", headers={"X-Dev-User": "import-other"})
    assert res.status_code == 201, res.text
    note_id = res.json()["id"]
    assert client.get(f"/notes/{note_id}", headers={"X-Dev-User": "import-other"}).status_code == 200
    assert client.get(f"/notes/{note_id}").status_code == 404  # the default dev user cannot see it
