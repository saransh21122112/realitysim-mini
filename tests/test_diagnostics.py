import json

from fastapi.testclient import TestClient

from backend.main import create_app

PW = "correct horse battery"


def test_health_is_open_and_says_nothing_else(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'h.db'}", workers=1)) as c:
        assert c.get("/api/health").json() == {"status": "ok"}
        c.post("/api/auth/setup", json={"username": "ada", "password": PW})
        assert c.get("/api/health").json() == {"status": "ok"}
        anonymous = TestClient(c.app)
        assert anonymous.get("/api/health").status_code == 200 and anonymous.get("/api/diagnostics").status_code == 401


def test_diagnostics_are_for_admins_and_hold_no_secrets(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'secret-name.db'}", workers=1)) as c:
        c.post("/api/auth/setup", json={"username": "ada", "password": PW})
        c.post("/api/users", json={"username": "vera", "password": PW, "role": "viewer"})
        viewer = TestClient(c.app)
        viewer.post("/api/auth/login", json={"username": "vera", "password": PW})
        assert viewer.get("/api/diagnostics").status_code == 403
        body = c.get("/api/diagnostics").json()
        assert body["database"]["kind"] == "Local SQLite file" and body["database"]["reachable"] and body["database"]["where"] == "secret-name.db"
        assert body["counts"]["users"] == 2 and body["counts"]["signed_in_sessions"] == 2
        assert body["auth"] == {"enabled": True, "active_accounts_by_role": {"admin": 1, "viewer": 1}}
        assert body["runner"]["workers"] == 1 and body["uptime_s"] >= 0
        text = json.dumps(body).lower()
        assert PW not in text and "password_hash" not in text and "token" not in text and "scrypt" not in text and str(tmp_path).lower() not in text


def test_the_database_summary_never_contains_the_token(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.services import diagnostics
    engine = create_engine("sqlite://")
    fake = type("U", (), {"drivername": "sqlite+libsql", "host": "my-db-me.turso.io", "database": None})()
    monkeypatch.setattr(type(engine), "url", property(lambda self: fake), raising=False)
    assert diagnostics.database_summary(sessionmaker(engine))["where"] == "my-db-me.turso.io"
