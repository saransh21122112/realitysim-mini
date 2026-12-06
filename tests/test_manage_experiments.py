import time

from fastapi.testclient import TestClient

from backend.main import create_app

PW = "correct horse battery"
BODY = {"scenario_id": "logistics.warehouse", "max_runs": 100}


def finish(client, eid):
    for _ in range(300):
        if client.get(f"/api/experiments/{eid}").json()["status"] not in ("queued", "running"):
            return
        time.sleep(0.1)
    raise AssertionError("experiment did not finish")


def test_rename_and_delete_are_recorded(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'm.db'}", workers=1)) as c:
        eid = c.post("/api/experiments", json=BODY).json()["id"]
        finish(c, eid)
        assert c.patch(f"/api/experiments/{eid}", json={"name": "  Q4 plan  "}).json()["name"] == "Q4 plan"
        assert c.get(f"/api/experiments/{eid}").json()["name"] == "Q4 plan"
        assert c.patch(f"/api/experiments/{eid}", json={"name": "   "}).status_code == 422
        assert c.patch(f"/api/experiments/{eid}", json={"name": "x" * 121}).status_code == 422
        assert c.patch("/api/experiments/missing", json={"name": "a"}).status_code == 404
        assert c.delete(f"/api/experiments/{eid}").json() == {"deleted": True}
        assert c.get(f"/api/experiments/{eid}").status_code == 404 and c.delete(f"/api/experiments/{eid}").status_code == 404
        actions = [r["action"] for r in c.get("/api/audit").json()]
        assert actions[:2] == ["experiment.deleted", "experiment.renamed"]


def test_a_running_experiment_must_be_cancelled_before_it_is_deleted(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'r.db'}", workers=1)) as c:
        eid = c.post("/api/experiments", json={**BODY, "max_runs": 100000}).json()["id"]
        time.sleep(0.3)
        assert c.delete(f"/api/experiments/{eid}").status_code == 409
        assert c.get(f"/api/experiments/{eid}").status_code == 200
        c.post(f"/api/experiments/{eid}/cancel")
        finish(c, eid)
        assert c.delete(f"/api/experiments/{eid}").status_code == 200


def test_analysts_may_rename_but_only_admins_may_delete(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'p.db'}", workers=1)) as admin:
        admin.post("/api/auth/setup", json={"username": "ada", "password": PW})
        admin.post("/api/users", json={"username": "alan", "password": PW, "role": "analyst"})
        admin.post("/api/users", json={"username": "vera", "password": PW, "role": "viewer"})
        def as_user(name):
            other = TestClient(admin.app)
            other.post("/api/auth/login", json={"username": name, "password": PW})
            return other
        analyst, viewer = as_user("alan"), as_user("vera")
        eid = analyst.post("/api/experiments", json=BODY).json()["id"]
        finish(admin, eid)
        assert viewer.patch(f"/api/experiments/{eid}", json={"name": "no"}).status_code == 403
        assert analyst.patch(f"/api/experiments/{eid}", json={"name": "mine"}).status_code == 200
        assert analyst.delete(f"/api/experiments/{eid}").status_code == 403
        assert viewer.delete(f"/api/experiments/{eid}").status_code == 403
        assert admin.get(f"/api/experiments/{eid}").json()["name"] == "mine"
        assert admin.delete(f"/api/experiments/{eid}").status_code == 200
        entry = next(r for r in admin.get("/api/audit").json() if r["action"] == "experiment.renamed")
        assert entry["actor"] == "alan"
