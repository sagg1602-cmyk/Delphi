"""POST /notes/import: save one uploaded Markdown file as a note for the dev user.

Multipart field `file`, a `.md` or `.markdown` file of at most 1,000,000 bytes. The note
keeps the original file name as `source_path`, takes its title from the first heading (or
the file-name stem), and has `source_type` "markdown". Rejections:

    415 File looks binary, upload a Markdown file   (NUL byte, or not a .md/.markdown name)
    413 File is larger than 1 MB
    422 File is empty                               (also whitespace only, or just a BOM)
    422 File is not UTF-8 text

A note whose text is over the 50,000-character note limit is a 422 from the note schema.
The parser for the shared layout ('# Title', then the note id) lives in markdown_notes.py.
"""

import re
import tempfile
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import ValidationError

from sqlalchemy.engine import Connection

from app.api.deps import get_current_user_id, get_db
from app.repositories.notes import create_note
from app.schemas import NoteCreate, NoteOut
from app.services.imports.markdown_notes import Note, NoteFormatError

router = APIRouter()

MAX_UPLOAD_BYTES = 1_000_000
BINARY_DETAIL = "File looks binary, upload a Markdown file"
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")


def clean_filename(name: str | None) -> str:
    """The client's file name made safe to store: no directory part, no control characters.

    Both / and \\ separate directories (browsers on Windows send either). Control and
    format characters (NUL, ESC, bidi overrides) are removed: Postgres rejects NUL in text,
    and the name becomes source_path and, without a heading, the note title.
    """
    visible = "".join(ch for ch in (name or "") if unicodedata.category(ch)[0] != "C")
    return re.split(r"[\\/]", visible)[-1].strip() or "upload.md"


def _as_text(raw: bytes) -> str | None:
    """Decoded text, or None if the file is empty, binary or not UTF-8."""
    if not raw.strip() or b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def check_markdown_bytes(raw: bytes) -> None:
    """Raise HTTPException for bytes that cannot be a Markdown note, in the contract's order:
    empty (422), binary (415), not UTF-8 (422), then empty once invisible characters are
    ignored (422). Shared by the single-file route and the ZIP import."""
    if not raw.replace(b"\xef\xbb\xbf", b"", 1).strip():
        raise HTTPException(status_code=422, detail="File is empty")
    if b"\x00" in raw:
        raise HTTPException(status_code=415, detail=BINARY_DETAIL)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="File is not UTF-8 text") from None
    if not text.replace("\ufeff", "").strip():  # Unicode whitespace: NBSP, U+2028, extra BOMs
        raise HTTPException(status_code=422, detail="File is empty")


def parse_markdown(raw: bytes, filename: str) -> tuple[str, str]:
    """Return (title, content) for an uploaded Markdown file.

    A file in the shared note layout ('# Title', then the note ID) goes through
    the Week 1 loader. Any other readable Markdown takes its title from the
    first heading, and from the file name if there is no heading.
    """
    if not raw.replace(b"\xef\xbb\xbf", b"", 1).strip():  # empty, or just an invisible BOM
        raise HTTPException(status_code=422, detail="File is empty")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "upload.md"  # fixed name: the loader needs a .md path
        path.write_bytes(raw)
        try:
            note = Note.mdReader(path)
            return note.title, note.content
        except NoteFormatError as exc:
            text = _as_text(raw)
            if text is None:  # the route checks these first; kept as a safety net
                raise HTTPException(status_code=422, detail="File is not UTF-8 text") from exc
            for line in text.splitlines():
                match = HEADING.match(line)
                if match:
                    return match.group(1), text.strip()
            return Path(filename).stem, text.strip()


def build_note(raw: bytes, filename: str, source_path: str) -> NoteCreate:
    """Validate an uploaded Markdown file and return the note to save.

    `filename` names the file for the title fallback; `source_path` is stored (the file name
    for a single upload, the archive path for a ZIP entry). Raises HTTPException (422 or 415).
    """
    check_markdown_bytes(raw)
    title, content = parse_markdown(raw, filename)
    fields = {"title": title, "content": content, "source_type": "markdown", "source_path": source_path}
    try:
        return NoteCreate(**fields)
    except ValidationError as exc:  # e.g. a heading over 200 characters
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise HTTPException(status_code=422, detail=f"{source_path}: {problems}") from exc


@router.post("/notes/import", status_code=201, response_model=NoteOut)
def import_note(
    file: UploadFile = File(...),
    db: Connection = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> dict:
    filename = clean_filename(file.filename)
    if Path(filename).suffix.lower() not in {".md", ".markdown"}:
        raise HTTPException(status_code=415, detail=BINARY_DETAIL)

    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 1 MB")
    body = build_note(raw, filename, filename)

    return create_note(
        db,
        user_id,
        body.title,
        body.content,
        body.source_type,
        body.source_path,
    )


@router.post("/notes/import/zip")
def import_notes_zip(
    file: UploadFile = File(...),
    db: Connection = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> dict:
    """Import the Markdown files in a ZIP export. See app/services/imports/zip_import.py."""
    from app.services.imports.zip_import import MAX_UPLOAD_BYTES as MAX_ZIP_BYTES
    from app.services.imports.zip_import import ZipRejected, import_zip

    raw = file.file.read(MAX_ZIP_BYTES + 1)
    if len(raw) > MAX_ZIP_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB")
    try:
        return import_zip(db, user_id, raw)
    except ZipRejected as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from None
