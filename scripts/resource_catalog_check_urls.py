#!/usr/bin/env python3
"""Check shared/fixtures/resources.json: shape and unique ids first, then that every URL answers.

Usage (from the repo root):
    python scripts/resource_catalog_check_urls.py                  # shape, then URLs
    python scripts/resource_catalog_check_urls.py --shape-only     # shape and ids only, no network
    python scripts/resource_catalog_check_urls.py --file shared/fixtures/resources.json --timeout 15

The shape rules are the API's own (backend/app/services/recommendations/catalog.py), so
the checker and POST /recommendations/generate agree on what a valid catalog is: every
required field, correct types, unique ids, http(s) urls. Every problem is printed, one
per line, and nothing is requested over the network until the shape is valid.

Exit codes: 0 all good, 1 some URL does not answer, 2 the catalog shape is invalid or the
file cannot be read. This only checks that a URL answers; a person still has to open
each one and confirm it is the right resource.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.recommendations.catalog import (  # noqa: E402
    CatalogError,
    load_catalog,
    validate_catalog,
)

UA = {"User-Agent": "Mozilla/5.0 (Delphi resource checker)"}


def status_of(url: str, timeout: float) -> tuple[bool, str]:
    """Try HEAD first, then GET (some sites reject HEAD). Redirects are followed."""
    last = "unknown error"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= resp.status < 300:
                    return True, str(resp.status)
                last = f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last = f"{type(exc).__name__}: {exc}"
    return False, last


def shape_problems(path: Path, error: CatalogError) -> list[str]:
    """Every problem in the file, not just the first five load_catalog reports."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [str(error)]  # missing, unreadable, not UTF-8 or not JSON: the message already says which
    return [f"{path}: {problem}" for problem in validate_catalog(data)] or [str(error)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", default="shared/fixtures/resources.json")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--shape-only", action="store_true", help="validate shape and unique ids, make no requests")
    args = ap.parse_args()

    path = Path(args.file)
    try:
        resources = load_catalog(path)
    except CatalogError as exc:
        problems = shape_problems(path, exc)
        print(f"CATALOG INVALID ({len(problems)} problem{'s' if len(problems) != 1 else ''}):", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    print(f"{len(resources)} resources, shape OK")
    if args.shape_only:
        return 0

    bad = 0
    for r in resources:
        ok, info = status_of(r["url"], args.timeout)
        if not ok:
            bad += 1
            print(f"BAD  {r.get('id')}  {r['url']}  ({info})")
    print(f"\n{len(resources) - bad} of {len(resources)} URLs OK, {bad} failing.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
