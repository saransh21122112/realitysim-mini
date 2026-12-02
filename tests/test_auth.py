import time

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services import auth

PW = "correct horse battery"


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'a.db'}", workers=1)) as c:
        yield c


def signed_in(client, name, password=PW):
    other = TestClient(client.app)
    assert other.post("/api/auth/login", json={"username": name, "password": password}).status_code == 200
    return other


def setup_admin(client):
    assert client.post("/api/auth/setup", json={"username": "Ada", "password": PW}).status_code == 201


def test_open_until_the_first_account_then_sign_in_is_required(client):
    assert client.get("/api/scenarios").status_code == 200 and client.get("/api/auth/me").json()["setup_needed"]
    setup_admin(client)  # also signs the creator in
    assert client.get("/api/auth/me").json()["user"] == {"id": 1, "username": "ada", "role": "admin"}
    anonymous = TestClient(client.app)
    assert anonymous.get("/api/scenarios").status_code == 401 and anonymous.get("/api/auth/me").json()["auth_enabled"]
    assert client.post("/api/auth/setup", json={"username": "eve", "password": PW}).status_code == 409


def test_passwords_are_hashed_and_checked(client):
    setup_admin(client)
    with client.app.state.sessions() as s:
        from backend.models.db import User
        stored = s.get(User, 1).password_hash
    assert PW not in stored and stored.startswith("scrypt$")
    assert auth.verify_password(PW, stored) and not auth.verify_password("wrong", stored) and not auth.verify_password(PW, None)
    anonymous = TestClient(client.app)
    assert anonymous.post("/api/auth/login", json={"username": "ada", "password": "nope"}).status_code == 401
    assert anonymous.post("/api/auth/login", json={"username": "ghost", "password": PW}).status_code == 401  # same answer: no user enumeration


def test_weak_input_is_rejected(client):
    assert client.post("/api/auth/setup", json={"username": "ada", "password": "short"}).status_code == 422
    assert client.post("/api/auth/setup", json={"username": "a b", "password": PW}).status_code == 422
    assert client.get("/api/auth/me").json()["setup_needed"]


def test_roles_limit_what_each_person_can_do(client):
    setup_admin(client)
    for name, role in (("vera", "viewer"), ("alan", "analyst")):
        assert client.post("/api/users", json={"username": name, "password": PW, "role": role}).status_code == 201
    viewer, analyst = signed_in(client, "vera"), signed_in(client, "alan")
    body = {"scenario_id": "logistics.warehouse", "max_runs": 100}
    assert viewer.get("/api/scenarios").status_code == 200 and viewer.get("/api/experiments").status_code == 200
    assert viewer.post("/api/experiments", json=body).status_code == 403
    assert viewer.get("/api/audit").status_code == 403 and analyst.get("/api/audit").status_code == 403
    assert analyst.get("/api/users").status_code == 403
    assert analyst.post("/api/experiments", json=body).status_code == 201
    assert client.get("/api/audit").status_code == 200


def test_the_audit_history_names_the_person(client):
    setup_admin(client)
    client.post("/api/users", json={"username": "alan", "password": PW, "role": "analyst"})
    alan = signed_in(client, "alan")
    alan.post("/api/experiments", json={"scenario_id": "logistics.warehouse", "max_runs": 100})
    rows = client.get("/api/audit").json()
    started = next(r for r in rows if r["action"] == "experiment.started")
    assert started["actor"] == "alan" and any(r["action"] == "auth.login" and r["actor"] == "alan" for r in rows)
    assert any(r["action"] == "user.created" and r["actor"] == "ada" and r["subject_id"] == "alan" for r in rows)


def test_repeated_wrong_passwords_lock_the_username(client):
    setup_admin(client)
    anonymous = TestClient(client.app)
    for _ in range(5):
        assert anonymous.post("/api/auth/login", json={"username": "ada", "password": "wrong"}).status_code == 401
    assert anonymous.post("/api/auth/login", json={"username": "ada", "password": PW}).status_code == 429


def test_disabling_or_demoting_ends_sessions_and_the_last_admin_is_protected(client):
    setup_admin(client)
    client.post("/api/users", json={"username": "alan", "password": PW, "role": "analyst"})
    alan = signed_in(client, "alan")
    assert alan.get("/api/scenarios").status_code == 200
    assert client.patch("/api/users/2", json={"disabled": True}).status_code == 200
    assert alan.get("/api/scenarios").status_code == 401
    assert TestClient(client.app).post("/api/auth/login", json={"username": "alan", "password": PW}).status_code == 401
    assert client.patch("/api/users/1", json={"role": "viewer"}).status_code == 409
    assert client.patch("/api/users/1", json={"disabled": True}).status_code == 409


def test_sign_out_and_sockets_need_a_session(client):
    setup_admin(client)
    anonymous = TestClient(client.app)
    with pytest.raises(Exception):
        with anonymous.websocket_connect("/ws/live"):
            pass
    with client.websocket_connect("/ws/live"):
        pass
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/scenarios").status_code == 401


def test_accounts_cannot_be_created_through_the_open_endpoint_before_setup(client):
    body = {"username": "mallory", "password": PW, "role": "admin"}
    assert client.post("/api/users", json=body).status_code == 403
    assert client.get("/api/users").status_code == 403 and client.patch("/api/users/1", json={"role": "viewer"}).status_code == 403
    assert client.get("/api/auth/me").json()["setup_needed"]  # nothing was created, so setup is still the only way in
    setup_admin(client)
    assert client.post("/api/users", json=body).status_code == 201
