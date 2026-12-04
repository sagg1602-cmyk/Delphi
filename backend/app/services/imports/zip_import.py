"""Import the Markdown files in a ZIP export as notes, safely.

Limits: upload 5 MB (checked by the route), decompressed 20 MB, 200 entries, path depth 5.
The whole archive is rejected, importing nothing, for: a non-ZIP or corrupt file (415), an
absolute path, '..' or a symlink (415), and any limit breach (413). Otherwise each entry is
handled on its own: only .md/.markdown entries become notes; other files, directories and
macOS metadata are skipped; a bad Markdown file or a title the user already has is reported,
not fatal. Nothing is ever written to disk: entries are read into memory with a shared budget,
and the standard library already bounds each read by the entry's header size, so a header
cannot make an entry read past either limit.
"""

import io
import re
import stat
import unicodedata
import zipfile
import zlib
from pathlib import PurePosixPath

from fastapi import HTTPException
from sqlalchemy.engine import Connection

from app.repositories.notes import create_note, list_notes
from app.services.imports.notes_import import build_note

MAX_UPLOAD_BYTES = 5_000_000
MAX_DECOMPRESSED_BYTES = 20_000_000
MAX_ENTRIES = 200
MAX_DEPTH = 5
MARKDOWN_SUFFIXES = {".md", ".markdown"}


class ZipRejected(Exception):
    """The whole archive is refused. `status` is the HTTP status to answer with."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def read_entry_capped(archive: zipfile.ZipFile, info: zipfile.ZipInfo, budget: int) -> bytes:
    """Read one entry, never more than `budget` bytes, whatever its header claims."""
    with archive.open(info) as stream:
        data = stream.read(budget + 1)
    if len(data) > budget:
        raise ZipRejected(413, "ZIP expands to more than 20 MB")
    return data


def _clean_parts(name: str) -> list[str]:
    """The entry's path as safe components, or raise ZipRejected for an unsafe name."""
    visible = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    unsafe = ZipRejected(415, f"ZIP entry {visible!r} is not allowed (absolute or parent-directory path)")
    for candidate in (name, visible):
        if candidate.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", candidate):
            raise unsafe
        if ".." in re.split(r"[\\/]", candidate):
            raise unsafe
    return [part for part in re.split(r"[\\/]", visible) if part not in ("", ".")]


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK


def _norm(title: str) -> str:
    return " ".join(title.split()).casefold()


def open_archive(raw: bytes) -> zipfile.ZipFile:
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise ZipRejected(415, "File is not a ZIP archive")
    try:
        return zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ZipRejected(415, "ZIP archive is corrupt") from None


def validate_archive(archive: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, list[str]]]:
    """Check every entry before anything is imported. Returns (info, path parts) per entry."""
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ZipRejected(413, f"ZIP has more than {MAX_ENTRIES} entries")
    if sum(info.file_size for info in infos) > MAX_DECOMPRESSED_BYTES:
        raise ZipRejected(413, "ZIP expands to more than 20 MB")
    checked = []
    for info in infos:
        parts = _clean_parts(info.filename)
        if _is_symlink(info):
            raise ZipRejected(415, f"ZIP entry {info.filename!r} is a symlink, which is not allowed")
        if len(parts) > MAX_DEPTH:
            raise ZipRejected(413, f"ZIP entry {'/'.join(parts)!r} is deeper than {MAX_DEPTH} levels")
        checked.append((info, parts))
    return checked


def import_zip(db: Connection, user_id: int, raw: bytes) -> dict:
    archive = open_archive(raw)
    entries = validate_archive(archive)

    existing = {_norm(note["title"]) for note in list_notes(db, user_id)}
    created, skipped, failed = [], [], []
    budget = MAX_DECOMPRESSED_BYTES

    for info, parts in entries:
        if info.is_dir() or not parts:
            continue
        path = "/".join(parts)
        if parts[0] == "__MACOSX" or parts[-1].startswith("._"):
            skipped.append({"path": path, "reason": "macOS metadata"})
            continue
        if PurePosixPath(parts[-1]).suffix.lower() not in MARKDOWN_SUFFIXES:
            skipped.append({"path": path, "reason": "Not a Markdown file"})
            continue
        if info.flag_bits & 0x1:
            failed.append({"path": path, "reason": "ZIP entry is encrypted"})
            continue
        try:
            data = read_entry_capped(archive, info, budget)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError) as exc:
            failed.append({"path": path, "reason": f"ZIP entry cannot be read: {exc}"})
            continue
        budget -= len(data)
        try:
            note = build_note(data, parts[-1], path)
        except HTTPException as exc:
            failed.append({"path": path, "reason": exc.detail})
            continue
        if _norm(note.title) in existing:
            skipped.append({"path": path, "reason": f"A note titled {note.title!r} already exists"})
            continue
        saved = create_note(db, user_id, note.title, note.content, note.source_type, note.source_path)
        existing.add(_norm(note.title))
        created.append({"id": saved["id"], "title": saved["title"], "source_path": saved["source_path"]})

    return {"created": created, "skipped": skipped, "failed": failed}
