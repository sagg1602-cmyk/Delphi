"""scripts/resource_catalog_check_urls.py: shape and unique-id validation before any URL is opened.

The script runs as a subprocess. No test here touches the network: shape failures exit
before any request, and --shape-only never makes one. Entries use http://127.0.0.1:9/
(a closed port) so that an accidental request would show up as a failure, not a pass.
"""

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "resource_catalog_check_urls.py"
CATALOG = REPO / "shared" / "fixtures" / "resources.json"
CLOSED_PORT_URL = "http://127.0.0.1:9/"


def entry(**overrides):
    base = {
        "id": "r1",
        "title": "A resource",
        "url": CLOSED_PORT_URL,
        "description": "Something to read.",
        "content_type": "documentation",
        "estimated_minutes": 10,
        "tags": ["python"],
    }
    base.update(overrides)
    return base


def run(*args, cwd=REPO):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True, timeout=60
    )


def write(tmp_path, data):
    path = tmp_path / "resources.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_repo_catalog_shape_only_passes_and_reports_the_count():
    count = len(json.loads(CATALOG.read_text(encoding="utf-8")))
    done = run("--shape-only")
    assert done.returncode == 0, done.stderr
    assert f"{count} resources, shape OK" in done.stdout
    assert count >= 10


def test_shape_only_makes_no_request(tmp_path):
    done = run("--shape-only", "--file", write(tmp_path, [entry()]))
    assert done.returncode == 0, done.stderr
    assert "1 resources, shape OK" in done.stdout
    assert "BAD" not in done.stdout


def test_duplicate_ids_exit_2_and_name_the_duplicate(tmp_path):
    path = write(tmp_path, [entry(), entry(url="http://127.0.0.1:9/b")])
    done = run("--shape-only", "--file", path)
    assert done.returncode == 2
    assert "duplicate id" in done.stdout + done.stderr
    assert "r1" in done.stdout + done.stderr


def test_missing_file_exits_2_and_names_the_path(tmp_path):
    missing = str(tmp_path / "nope.json")
    done = run("--shape-only", "--file", missing)
    assert done.returncode == 2
    assert missing in done.stdout + done.stderr
    assert "not found" in done.stdout + done.stderr


def test_wrong_typed_field_exits_2_and_names_the_field(tmp_path):
    done = run("--shape-only", "--file", write(tmp_path, [entry(tags=None)]))
    assert done.returncode == 2
    assert "tags must be a list" in done.stdout + done.stderr


def test_every_problem_is_printed_not_just_the_first_five(tmp_path):
    entries = [entry(id=f"r{i}", url="ftp://nope") for i in range(8)]
    done = run("--shape-only", "--file", write(tmp_path, entries))
    assert done.returncode == 2
    problem_lines = [line for line in (done.stdout + done.stderr).splitlines() if "url must start with" in line]
    assert len(problem_lines) == 8
    assert all(f"'r{i}'" in "\n".join(problem_lines) for i in range(8))


def test_shape_failure_exits_before_any_url_is_checked(tmp_path):
    # Full mode (no --shape-only): the duplicate id must stop the run before the closed-port URL is tried.
    path = write(tmp_path, [entry(), entry()])
    done = run("--file", path, "--timeout", "1")
    assert done.returncode == 2
    assert "URLs OK" not in done.stdout
    assert "BAD" not in done.stdout


def test_runs_from_another_working_directory(tmp_path):
    done = run("--shape-only", "--file", str(CATALOG), cwd=tmp_path)
    assert done.returncode == 0, done.stderr
