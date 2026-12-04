"""Catalog validation and the 503 the API returns when the catalog is unusable.

The generate tests use TEST_DATABASE_URL only (names must end in _test).
"""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.database import make_engine
from app.main import create_app
from app.services.recommendations import live_sources
from app.services.recommendations.catalog import (
    CatalogError,
    load_catalog,
    validate_catalog,
)
from tests.db_setup import require_test_database_url, truncate_user_data

REPO_CATALOG = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "resources.json"


def _entry(**overrides):
    entry = {
        "id": "r1",
        "title": "A resource",
        "url": "https://example.org/a",
        "description": "Something to read.",
        "content_type": "documentation",
        "estimated_minutes": 10,
        "tags": ["python"],
    }
    entry.update(overrides)
    return entry


def _write(tmp_path: Path, data) -> Path:
    path = tmp_path / "resources.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_repo_catalog_is_valid():
    entries = load_catalog(REPO_CATALOG)
    assert len(entries) >= 10
    assert validate_catalog(entries) == []


def test_missing_file(tmp_path):
    path = tmp_path / "nope.json"
    with pytest.raises(CatalogError) as exc:
        load_catalog(path)
    message = str(exc.value)
    assert message.startswith(str(path))
    assert "not found" in message


def test_invalid_json(tmp_path):
    path = tmp_path / "resources.json"
    path.write_text('[\n  {"id": "r1",\n', encoding="utf-8")
    with pytest.raises(CatalogError) as exc:
        load_catalog(path)
    message = str(exc.value)
    assert message.startswith(str(path))
    assert "invalid JSON" in message
    assert "line 3" in message


def test_not_utf8_text(tmp_path):
    path = tmp_path / "resources.json"
    path.write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(CatalogError, match="not UTF-8 text"):
        load_catalog(path)


def test_not_a_list(tmp_path):
    with pytest.raises(CatalogError, match="must be a JSON list"):
        load_catalog(_write(tmp_path, {"a": 1}))


def test_entry_missing_field_names_entry_and_field(tmp_path):
    bad = _entry()
    del bad["url"]
    with pytest.raises(CatalogError) as exc:
        load_catalog(_write(tmp_path, [bad]))
    message = str(exc.value)
    assert "r1" in message
    assert "url" in message


def test_duplicate_ids(tmp_path):
    with pytest.raises(CatalogError) as exc:
        load_catalog(_write(tmp_path, [_entry(), _entry(url="https://example.org/b")]))
    message = str(exc.value)
    assert "duplicate id" in message
    assert "r1" in message


def test_non_http_url_rejected(tmp_path):
    with pytest.raises(CatalogError) as exc:
        load_catalog(_write(tmp_path, [_entry(url="javascript:alert(1)")]))
    assert "url" in str(exc.value)


def test_validate_catalog_reports_every_problem():
    problems = validate_catalog([_entry(url="ftp://x"), "not an object"])
    assert len(problems) >= 2


def test_long_problem_list_is_truncated(tmp_path):
    entries = [_entry(id=f"r{i}", url="ftp://x") for i in range(20)]
    with pytest.raises(CatalogError) as exc:
        load_catalog(_write(tmp_path, entries))
    assert "more" in str(exc.value)
    assert str(exc.value).count("url") <= 8


def _seed_and_generate(monkeypatch, catalog_path: Path | None):
    url = require_test_database_url()
    truncate_user_data(url)
    if catalog_path is not None:
        monkeypatch.setattr(live_sources, "CATALOG_PATH", catalog_path)
    engine = make_engine(url)
    try:
        with TestClient(create_app(engine)) as client:
            assert client.post("/interests", json={"name": "python"}).status_code == 201
            task = client.post(
                "/tasks",
                json={
                    "title": "Practice binary search in Python",
                    "due_date": (date.today() + timedelta(days=2)).isoformat(),
                    "status": "todo",
                },
            )
            assert task.status_code == 201
            return client.post("/recommendations/generate")
    finally:
        engine.dispose()


def test_generate_503_when_catalog_missing(migrated_database, monkeypatch, tmp_path):
    missing = tmp_path / "missing.json"
    response = _seed_and_generate(monkeypatch, missing)
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("Recommendation catalog unavailable:")
    assert str(missing) in detail
    assert "not found" in detail


def test_generate_503_when_catalog_malformed(migrated_database, monkeypatch, tmp_path):
    response = _seed_and_generate(monkeypatch, _write(tmp_path, {"a": 1}))
    assert response.status_code == 503
    assert "must be a JSON list" in response.json()["detail"]


def test_generate_200_with_repo_catalog(migrated_database, monkeypatch):
    response = _seed_and_generate(monkeypatch, None)
    assert response.status_code == 200, response.text
    assert response.json()["recommendations"]
