"""CORS origins come from CORS_ALLOW_ORIGINS. Preflights never touch the database,
but the tests build the app on the _test database the same way the rest of the suite does."""

import pytest
from fastapi.testclient import TestClient

from app.core.cors import DEFAULT_CORS_ORIGINS, parse_cors_origins
from app.core.database import make_engine
from app.main import create_app
from tests.db_setup import require_test_database_url

PREFLIGHT_HEADERS = {
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "x-dev-user,content-type",
}


def _preflight(client: TestClient, origin: str):
    return client.options("/tasks", headers={"Origin": origin, **PREFLIGHT_HEADERS})


@pytest.fixture
def engine():
    eng = make_engine(require_test_database_url())
    yield eng
    eng.dispose()


def test_default_when_unset():
    assert DEFAULT_CORS_ORIGINS == ("http://localhost:3000",)
    default = ["http://localhost:3000"]
    assert parse_cors_origins(None) == default
    assert parse_cors_origins("") == default
    assert parse_cors_origins(" , ") == default


def test_trims_strips_slash_and_dedupes():
    raw = " http://localhost:3001, http://localhost:3000/ ,http://localhost:3001"
    assert parse_cors_origins(raw) == ["http://localhost:3001", "http://localhost:3000"]


@pytest.mark.parametrize("raw", ["*", "http://localhost:3000,*"])
def test_rejects_wildcard(raw):
    with pytest.raises(ValueError, match="CORS_ALLOW_ORIGINS"):
        parse_cors_origins(raw)


def test_preflight_allows_configured_origin(engine):
    app = create_app(engine, cors_origins=["http://localhost:3003"])
    with TestClient(app) as client:
        response = _preflight(client, "http://localhost:3003")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3003"


def test_preflight_refuses_other_origin(engine):
    app = create_app(engine, cors_origins=["http://localhost:3003"])
    with TestClient(app) as client:
        response = _preflight(client, "http://evil.example")
    assert "access-control-allow-origin" not in response.headers


def test_env_var_is_read(engine, monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://localhost:3002")
    with TestClient(create_app(engine)) as client:
        allowed = _preflight(client, "http://localhost:3002")
        refused = _preflight(client, "http://localhost:3999")
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3002"
    assert "access-control-allow-origin" not in refused.headers


def test_env_unset_gives_default(monkeypatch, tmp_path):
    from app.core import cors

    # setenv first so monkeypatch restores the variable after load_dotenv touches it
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "placeholder")
    monkeypatch.delenv("CORS_ALLOW_ORIGINS")
    monkeypatch.setattr(cors, "ENV_PATH", tmp_path / "missing.env")
    assert cors.cors_origins_from_env() == ["http://localhost:3000"]


def test_dotenv_file_is_read(monkeypatch, tmp_path):
    from app.core import cors

    env_file = tmp_path / ".env"
    env_file.write_text("CORS_ALLOW_ORIGINS=http://localhost:3005, http://localhost:3006\n")
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "placeholder")
    monkeypatch.delenv("CORS_ALLOW_ORIGINS")
    monkeypatch.setattr(cors, "ENV_PATH", env_file)
    assert cors.cors_origins_from_env() == ["http://localhost:3005", "http://localhost:3006"]
