"""Load and validate the resource catalog (shared/fixtures/resources.json).

One definition of a valid catalog, shared by the API and later by the catalog
checker script. A bad catalog is a configuration error: it raises CatalogError
with a message that names the file and the problem. There is no fallback list.
"""

import json
from pathlib import Path

REQUIRED_FIELDS = (
    "id",
    "title",
    "url",
    "description",
    "content_type",
    "estimated_minutes",
    "tags",
)

MAX_REPORTED_PROBLEMS = 5


class CatalogError(Exception):
    """The catalog file is missing, unreadable, or not a valid catalog."""


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_catalog(data: object) -> list[str]:
    """Return every problem found, as readable strings. An empty list means valid."""
    if not isinstance(data, list):
        return [f"catalog must be a JSON list of resources, got {type(data).__name__}"]

    problems: list[str] = []
    seen_ids: set[str] = set()
    for index, entry in enumerate(data):
        if not isinstance(entry, dict):
            problems.append(f"entry #{index} must be an object, got {type(entry).__name__}")
            continue

        entry_id = entry.get("id")
        label = f"entry {entry_id!r}" if isinstance(entry_id, str) and entry_id else f"entry #{index}"

        for field in REQUIRED_FIELDS:
            if field not in entry:
                problems.append(f"{label}: missing field '{field}'")

        if "id" in entry:
            if not isinstance(entry_id, str) or not entry_id.strip():
                problems.append(f"{label}: id must be a non-empty string")
            elif entry_id in seen_ids:
                problems.append(f"{label}: duplicate id '{entry_id}'")
            else:
                seen_ids.add(entry_id)

        if "url" in entry:
            url = entry["url"]
            if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                problems.append(f"{label}: url must start with http:// or https://, got {url!r}")

        # The engine reads these as text and as a list of text. A wrong type would
        # otherwise pass here and crash later with a bare 500.
        for field in ("title", "description", "content_type"):
            if field in entry and not _is_text(entry[field]):
                problems.append(f"{label}: {field} must be a non-empty string")

        if "tags" in entry:
            tags = entry["tags"]
            if not isinstance(tags, list):
                problems.append(f"{label}: tags must be a list, got {type(tags).__name__}")
            elif not all(_is_text(tag) for tag in tags):
                problems.append(f"{label}: tags must contain only non-empty strings")

        if "estimated_minutes" in entry:
            minutes = entry["estimated_minutes"]
            if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
                problems.append(f"{label}: estimated_minutes must be a positive integer")

    return problems


def load_catalog(path: Path) -> list[dict]:
    """Read and validate the catalog. Raises CatalogError starting with the path."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CatalogError(f"{path}: catalog file not found") from None
    except UnicodeDecodeError:
        raise CatalogError(f"{path}: not UTF-8 text") from None
    except OSError as exc:
        raise CatalogError(f"{path}: cannot be read ({exc.strerror or exc})") from None

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CatalogError(
            f"{path}: invalid JSON at line {exc.lineno} column {exc.colno} ({exc.msg})"
        ) from None

    problems = validate_catalog(data)
    if problems:
        shown = problems[:MAX_REPORTED_PROBLEMS]
        message = "; ".join(shown)
        hidden = len(problems) - len(shown)
        if hidden:
            message += f"; ... and {hidden} more"
        raise CatalogError(f"{path}: {message}")
    return data
