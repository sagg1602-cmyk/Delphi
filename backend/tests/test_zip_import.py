"""POST /notes/import/zip: import a Markdown export safely.

Limits: upload 5 MB, decompressed 20 MB, 200 entries, path depth 5. Rejected outright (415):
a non-ZIP or corrupt file, an absolute path, '..', a symlink. Limit breaches are 413. Only
.md/.markdown entries are imported; everything else is skipped. Every archive is built in
code (no binary fixtures). The app runs on the _test database with its own users.
"""

import io
import stat
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import make_engine
from app.main import create_app
from app.services.imports.zip_import import ZipRejected, read_entry_capped
from tests.db_setup import require_test_database_url


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    """entries: {name: bytes | str | ZipInfo-tuple}; a (ZipInfo, bytes) tuple writes that exact info."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, data in entries.items():
            if isinstance(data, tuple):
                archive.writestr(*data)
            else:
                archive.writestr(name, data)
    return buffer.getvalue()


def symlink_entry(name, target="/etc/passwd"):
    info = zipfile.ZipInfo(name)
    info.create_system = 3  # Unix
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    return (info, target)


@pytest.fixture
def api(migrated_database, request):
    engine = make_engine(require_test_database_url())
    external_id = "zip-" + request.node.name.removeprefix("test_")  # the full name: no collisions between parametrized cases
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (external_id, name) VALUES (:e, 'Zip') ON CONFLICT (external_id) DO NOTHING"),
            {"e": external_id},
        )
    with TestClient(create_app(engine)) as client:
        client.headers.update({"X-Dev-User": external_id})
        yield client, engine, external_id
    engine.dispose()


def post_zip(client, data, name="export.zip", headers=None):
    return client.post("/notes/import/zip", files={"file": (name, data, "application/zip")}, headers=headers or {})


def rejected(res, status, fragment):
    assert res.status_code == status, res.text
    assert fragment in res.json()["detail"], res.json()
    assert "Traceback" not in res.text


def test_a_mixed_archive_creates_skips_and_fails_per_entry(api):
    client, _, _ = api
    data = make_zip({
        "course/week1.md": "# Week One\n\nIntro to limits.",
        "course/week2.markdown": "No heading, plain text.",
        "course/img/diagram.png": b"\x89PNG\r\n\x1a\n",
        "course/readme.txt": "not markdown",
        "course/": b"",
        "__MACOSX/course/._week1.md": b"\x00\x05\x16\x07",
        "course/empty.md": "",
        "course/binary.md": b"a\x00b",
        "course/latin.md": b"# Caf\xe9\n\n\xff\xfe",
    })
    res = post_zip(client, data)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [(n["title"], n["source_path"]) for n in body["created"]] == [
        ("Week One", "course/week1.md"),
        ("week2", "course/week2.markdown"),
    ]
    assert all(isinstance(n["id"], int) for n in body["created"])
    assert {(s["path"], s["reason"]) for s in body["skipped"]} == {
        ("course/img/diagram.png", "Not a Markdown file"),
        ("course/readme.txt", "Not a Markdown file"),
        ("__MACOSX/course/._week1.md", "macOS metadata"),
    }
    assert {(f["path"], f["reason"]) for f in body["failed"]} == {
        ("course/empty.md", "File is empty"),
        ("course/binary.md", "File looks binary, upload a Markdown file"),
        ("course/latin.md", "File is not UTF-8 text"),
    }
    saved = client.get("/notes").json()
    assert {(n["title"], n["source_type"], n["source_path"]) for n in saved} == {
        ("Week One", "markdown", "course/week1.md"),
        ("week2", "markdown", "course/week2.markdown"),
    }


def test_an_archive_with_no_markdown_is_a_200_with_everything_skipped(api):
    client, _, _ = api
    res = post_zip(client, make_zip({"a.txt": "x", "b.png": b"x"}))
    assert res.status_code == 200
    assert res.json()["created"] == [] and len(res.json()["skipped"]) == 2


def test_a_title_that_already_exists_is_skipped(api):
    client, _, _ = api
    client.post("/notes", json={"title": "Binary Search", "content": "existing"})
    data = make_zip({"a.md": "# binary   search\n\nsame title, different case and spacing", "b.md": "# Other\n\nx", "c.md": "# Other\n\ny"})
    body = post_zip(client, data).json()
    assert [n["title"] for n in body["created"]] == ["Other"]
    reasons = {s["path"]: s["reason"] for s in body["skipped"]}
    assert "already exists" in reasons["a.md"]
    assert "already exists" in reasons["c.md"]  # a duplicate inside the same archive
    assert len(client.get("/notes").json()) == 2


@pytest.mark.parametrize(
    "name",
    ["/etc/passwd.md", "\\evil.md", "../evil.md", "a/../../evil.md", "..\\evil.md", "a\\..\\..\\evil.md", "C:/evil.md", "c:\\evil.md"],
)
def test_unsafe_paths_reject_the_whole_archive(api, name):
    client, _, _ = api
    data = make_zip({"fine.md": "# Fine\n\nx", name: "# Evil\n\nx"})
    rejected(post_zip(client, data), 415, "not allowed")
    assert client.get("/notes").json() == []  # nothing was imported, not even the safe entry


def test_a_symlink_entry_rejects_the_archive(api):
    client, _, _ = api
    rejected(post_zip(client, make_zip({"link.md": symlink_entry("link.md")})), 415, "symlink")
    assert client.get("/notes").json() == []


def test_a_non_zip_file_is_415(api):
    client, _, _ = api
    rejected(post_zip(client, b"# just markdown", "notes.zip"), 415, "not a ZIP archive")


def test_a_corrupt_zip_is_415(api):
    client, _, _ = api
    data = make_zip({"a.md": "# A\n\n" + "x" * 5000})
    rejected(post_zip(client, data[: len(data) // 2]), 415, "ZIP")


def test_upload_over_5_mb_is_413(api):
    client, _, _ = api
    rejected(post_zip(client, b"PK\x03\x04" + b"a" * 5_000_100), 413, "larger than 5 MB")


def test_more_than_200_entries_is_413(api):
    client, _, _ = api
    ok = make_zip({f"n{i}.md": f"# N{i}\n\nx" for i in range(200)})
    assert post_zip(client, ok).status_code == 200
    rejected(post_zip(client, make_zip({f"n{i}.md": f"# N{i}\n\nx" for i in range(201)})), 413, "200 entries")


def test_path_depth_limit_is_5(api):
    client, _, _ = api
    assert post_zip(client, make_zip({"a/b/c/d/e.md": "# Five\n\nx"})).status_code == 200
    rejected(post_zip(client, make_zip({"a/b/c/d/e/f.md": "# Six\n\nx"})), 413, "5 levels")


def test_decompressed_size_over_20_mb_is_413_without_reading_it_all(api):
    client, _, _ = api
    bomb = make_zip({"big.md": b"a" * (21 * 1024 * 1024)})  # compresses to a few KB
    assert len(bomb) < 100_000
    rejected(post_zip(client, bomb), 413, "20 MB")


def test_the_capped_reader_stops_at_the_budget():
    archive = zipfile.ZipFile(io.BytesIO(make_zip({"a.md": b"a" * 5000})))
    info = archive.infolist()[0]
    with pytest.raises(ZipRejected):
        read_entry_capped(archive, info, budget=1000)
    assert len(read_entry_capped(archive, info, budget=5000)) == 5000


def test_a_header_that_understates_the_size_cannot_expand_the_read():
    # The standard library bounds a read by the header's size, then fails the CRC check.
    archive = zipfile.ZipFile(io.BytesIO(make_zip({"a.md": b"a" * 5000})))
    info = archive.infolist()[0]
    info.file_size = 10
    with pytest.raises(zipfile.BadZipFile):
        read_entry_capped(archive, info, budget=1_000_000)


def test_an_entry_the_archive_cannot_read_fails_alone(api):
    client, _, _ = api
    data = bytearray(make_zip({"ok.md": "# Ok\n\nx", "broken.md": "# Broken\n\n" + "y" * 400}, compression=zipfile.ZIP_STORED))
    at = bytes(data).rfind(b"yyyy")  # flip a stored byte of the second entry so its CRC fails
    assert at > 0
    data[at] = ord("z") if data[at] != ord("z") else ord("q")
    body = post_zip(client, bytes(data)).json()
    assert [n["title"] for n in body["created"]] == ["Ok"]
    assert [f["path"] for f in body["failed"]] == ["broken.md"]
    assert "cannot be read" in body["failed"][0]["reason"]


def test_entries_are_imported_for_the_caller_only(api):
    client, engine, _ = api
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (external_id, name) VALUES ('zip-other', 'Other') ON CONFLICT (external_id) DO NOTHING"))
    res = post_zip(client, make_zip({"mine.md": "# Mine\n\nx"}), headers={"X-Dev-User": "zip-other"})
    assert res.status_code == 200
    note_id = res.json()["created"][0]["id"]
    assert client.get(f"/notes/{note_id}", headers={"X-Dev-User": "zip-other"}).status_code == 200
    assert client.get(f"/notes/{note_id}").status_code == 404
    # the same title for another user is not a duplicate
    assert len(post_zip(client, make_zip({"mine.md": "# Mine\n\nx"})).json()["created"]) == 1


def test_control_characters_in_an_entry_name_are_removed_from_source_path(api):
    client, _, _ = api
    body = post_zip(client, make_zip({"dir/esc\x1b[0m.md": "# Esc\n\nx"})).json()
    assert body["created"][0]["source_path"] == "dir/esc[0m.md"


def test_an_entry_name_that_becomes_dotdot_after_cleaning_is_rejected(api):
    client, _, _ = api
    # (a NUL would be cut off by the zipfile module itself, so use another control character)
    rejected(post_zip(client, make_zip({"a/.\x01./evil.md": "# E\n\nx"})), 415, "not allowed")


def test_an_encrypted_entry_fails_individually(api):
    client, _, _ = api
    data = bytearray(make_zip({"ok.md": "# Ok\n\nx", "secret.md": "# Secret\n\ny"}))
    at = 0
    while True:  # set the "encrypted" bit in the central-directory record of secret.md
        at = bytes(data).find(b"PK\x01\x02", at)
        name_length = int.from_bytes(data[at + 28:at + 30], "little")
        if bytes(data[at + 46:at + 46 + name_length]) == b"secret.md":
            data[at + 8] |= 0x1
            break
        at += 4
    body = post_zip(client, bytes(data)).json()
    assert [n["title"] for n in body["created"]] == ["Ok"]
    assert [f["path"] for f in body["failed"]] == ["secret.md"]


def test_a_missing_file_field_is_a_422(api):
    client, _, _ = api
    assert client.post("/notes/import/zip").status_code == 422


# ---- review follow-ups: memory, odd archives, drive letters ----


def corrupt_entry(data: bytes, name: str) -> bytes:
    """Flip one byte inside the compressed body of the named entry."""
    archive = zipfile.ZipFile(io.BytesIO(data))
    info = archive.getinfo(name)
    # local header: 30 bytes + name + extra, then the data
    body = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    out = bytearray(data)
    out[body + 4] ^= 0xFF
    return bytes(out)


def test_an_entry_over_1_mb_fails_alone_without_being_read(api, monkeypatch):
    client, _, _ = api
    from app.services.imports import zip_import

    real_read = zip_import.read_entry_capped
    seen = []

    def spy(archive, info, budget):
        seen.append(info.filename)
        return real_read(archive, info, budget)

    monkeypatch.setattr(zip_import, "read_entry_capped", spy)
    data = make_zip({"ok.md": "# Ok\n\nx", "big.md": b"ab\n" * 400_000})  # 1.2 MB, deflates to a few KB
    body = post_zip(client, data).json()
    assert [n["title"] for n in body["created"]] == ["Ok"]
    assert body["failed"] == [{"path": "big.md", "reason": "Markdown file is larger than 1 MB"}]
    assert seen == ["ok.md"]  # big.md was refused from its header, never decompressed


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA], ids=["bzip2", "lzma"])
def test_a_corrupt_entry_in_any_compression_fails_alone(api, method):
    client, _, _ = api
    data = make_zip({"ok.md": "# Ok\n\nx", "broken.md": "# Broken\n\n" + "words and more words " * 200}, compression=method)
    res = post_zip(client, corrupt_entry(data, "broken.md"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert [n["title"] for n in body["created"]] == ["Ok"]
    assert [f["path"] for f in body["failed"]] == ["broken.md"]


def test_an_archive_with_an_undecodable_entry_name_is_415_not_500(api):
    client, _, _ = api
    data = bytearray(make_zip({"aaaa.md": "# A\n\nx"}))
    assert data.count(b"aaaa.md") == 2  # local header and central directory
    data = bytearray(bytes(data).replace(b"aaaa.md", b"\xff\xfe\xfd\xfc.md"))
    central = bytes(data).find(b"PK\x01\x02")
    data[central + 9] |= 0x08  # flag 0x800: the name is UTF-8, and it is not
    rejected(post_zip(client, bytes(data)), 415, "ZIP")


def test_a_name_with_a_colon_that_is_not_a_drive_letter_is_fine(api):
    client, _, _ = api
    body = post_zip(client, make_zip({"Q: What is a limit.md": "# Limits\n\nx"})).json()
    assert [n["source_path"] for n in body["created"]] == ["Q: What is a limit.md"]


def test_a_real_drive_letter_is_still_rejected(api):
    client, _, _ = api
    for name in ("C:/x.md", "C:\\x.md", "C:"):
        rejected(post_zip(client, make_zip({name: "# X\n\nx"})), 415, "not allowed")
