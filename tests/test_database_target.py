import pytest

from backend.models.db import database_target


def test_explicit_url_wins_then_database_url_then_turso_then_the_local_file(monkeypatch):
    for name in ("DATABASE_URL", "REALITYSIM_TURSO_URL", "REALITYSIM_TURSO_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    local, args = database_target()
    assert local.startswith("sqlite:///") and local.endswith("realitysim.db") and args == {"check_same_thread": False}
    monkeypatch.setenv("REALITYSIM_TURSO_URL", "libsql://my-db-me.turso.io")
    monkeypatch.setenv("REALITYSIM_TURSO_TOKEN", "secret-token")
    assert database_target() == ("sqlite+libsql://my-db-me.turso.io?secure=true", {"auth_token": "secret-token"})
    monkeypatch.setenv("DATABASE_URL", "sqlite:///other.db")
    assert database_target()[0] == "sqlite:///other.db"
    assert database_target("sqlite:///explicit.db")[0] == "sqlite:///explicit.db"


def test_another_projects_turso_variables_are_never_picked_up(monkeypatch):
    for name in ("DATABASE_URL", "REALITYSIM_TURSO_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TURSO_DATABASE_URL", "libsql://company-graph.turso.io")
    monkeypatch.setenv("TURSO_AUTH_TOKEN", "not-ours")
    url, args = database_target()
    assert "turso" not in url and "auth_token" not in args
