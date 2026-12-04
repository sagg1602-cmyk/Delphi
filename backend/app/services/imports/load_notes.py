#!/usr/bin/env python3
"""Load the fixture notes into the Delphi API through POST /notes.

Safe to run more than once: it first reads GET /notes and skips any note whose
title already exists for the user (the API only lists the dev user's notes).

Every run ends with the counts line and a "File ID -> database ID" block that maps each
fixture's file id (line 2 of the .md) to the saved note's id, for created and skipped
notes alike. In a --dry-run only notes that already exist are mapped.

Usage (from backend/, with the API running):
    python -m app.services.imports.load_notes
    python -m app.services.imports.load_notes --dry-run
    python -m app.services.imports.load_notes --header "X-Dev-User: dev-user-2"
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DEFAULT_NOTES = Path(__file__).resolve().parents[3] / "test_data" / "notes"


def parse_note(path: Path) -> dict:
    """Fixture format: '# Title', a note-number line, a blank line, then the body."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise ValueError(f"{path.name}: first line must be '# Title'")
    title = lines[0][2:].strip()
    body = lines[1:]
    if body and body[0].strip().isdigit():  # drop the note-number line
        body = body[1:]
    content = "\n".join(body).strip()
    if not title:
        raise ValueError(f"{path.name}: empty title")
    return {
        "title": title,
        "content": content,
        "source_type": "manual",
        "source_path": path.name,
    }


def read_file_id(path: Path) -> str:
    """The fixture's own note number (line 2), or "?" when the file has none."""
    lines = path.read_text(encoding="utf-8").splitlines()
    value = lines[1].strip() if len(lines) > 1 else ""
    # isdecimal + isascii: '²'.isdigit() is True, but int('²') would crash the mapping sort
    return value if value.isascii() and value.isdecimal() else "?"


@dataclass
class LoadResult:
    file_id: str
    title: str
    status: Literal["created", "skipped", "failed"]
    db_id: int | None
    detail: str


def format_mapping(results: list[LoadResult]) -> list[str]:
    """The "File ID -> database ID" block, one line per note, ordered by file id."""

    def order(result: LoadResult):
        return (0, int(result.file_id)) if result.file_id.isascii() and result.file_id.isdecimal() else (1, 0)

    lines = ["File ID -> database ID"]
    for result in sorted(results, key=order):
        if result.status == "failed":
            lines.append(f"  {result.file_id} -> failed ({result.detail})")
        else:
            lines.append(f"  {result.file_id} -> {result.db_id}   {result.title} ({result.status})")
    return lines


def call(method: str, url: str, headers: dict, payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def norm(title: str) -> str:
    return " ".join(title.split()).casefold()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--fixtures", default=str(DEFAULT_NOTES))
    ap.add_argument("--header", action="append", default=[], metavar="'Name: value'",
                    help="extra request header (repeatable)")
    ap.add_argument("--dry-run", action="store_true", help="show what would be posted, post nothing")
    args = ap.parse_args(argv)

    headers = {}
    for h in args.header:
        name, _, value = h.partition(":")
        headers[name.strip()] = value.strip()

    files = sorted(Path(args.fixtures).glob("note_*.md"))
    if not files:
        print(f"No note_*.md files found in {args.fixtures}", file=sys.stderr)
        return 1
    notes = [(read_file_id(f), parse_note(f)) for f in files]

    base = args.base_url.rstrip("/")
    try:
        _, existing = call("GET", f"{base}/notes", headers)
    except (urllib.error.URLError, OSError) as exc:
        print(f"Could not reach {base}/notes: {exc}", file=sys.stderr)
        return 1
    seen = {norm(n["title"]) for n in existing}
    db_ids: dict[str, int] = {}
    for n in existing:  # several notes can share a title; map to the oldest one
        key = norm(n["title"])
        db_ids[key] = min(db_ids.get(key, n["id"]), n["id"])

    results: list[LoadResult] = []
    created = skipped = failed = 0
    for file_id, note in notes:
        key = norm(note["title"])
        if key in seen:
            print(f"skip    {note['title']}")
            results.append(LoadResult(file_id, note["title"], "skipped", db_ids.get(key), ""))
            skipped += 1
            continue
        if args.dry_run:
            print(f"would post  {note['title']}")
            continue
        try:
            status, saved = call("POST", f"{base}/notes", headers, note)
            print(f"created {note['title']}  (id {saved.get('id')}, HTTP {status})")
            seen.add(key)  # also guards against duplicate titles within one run
            db_ids[key] = saved.get("id")
            results.append(LoadResult(file_id, note["title"], "created", saved.get("id"), ""))
            created += 1
        except urllib.error.HTTPError as exc:
            body = " ".join(exc.read().decode().split())[:200]  # one line, even for pretty-printed JSON
            print(f"FAILED  {note['title']}: HTTP {exc.code} {body}", file=sys.stderr)
            results.append(LoadResult(file_id, note["title"], "failed", None, f"HTTP {exc.code}: {body}"))
            failed += 1
        except (urllib.error.URLError, OSError) as exc:
            print(f"FAILED  {note['title']}: {exc}", file=sys.stderr)
            results.append(LoadResult(file_id, note["title"], "failed", None, str(exc)))
            failed += 1

    print(f"\nDone: {created} created, {skipped} skipped, {failed} failed.")
    print()
    print("\n".join(format_mapping(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
