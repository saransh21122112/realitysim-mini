import time

from fastapi.testclient import TestClient

from backend.main import create_app


def test_actions_are_recorded_newest_first_and_never_edited(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'a.db'}", workers=1)) as client:
        assert client.get("/api/audit").json() == []
        eid = client.post("/api/experiments", json={"scenario_id": "logistics.warehouse", "max_runs": 100000}).json()["id"]
        time.sleep(0.3)
        assert client.post(f"/api/experiments/{eid}/cancel").status_code == 200
        rows = client.get("/api/audit").json()
        assert [r["action"] for r in rows] == ["experiment.cancelled", "experiment.started"]
        assert rows[0]["subject_id"] == rows[1]["subject_id"] == eid and rows[0]["actor"] == "local instance"
        assert rows[1]["detail"]["max_runs"] == 100000 and len(rows[1]["detail"]["strategies"]) == 3
        assert len(client.get("/api/audit", params={"limit": 1}).json()) == 1


def test_a_rejected_request_leaves_no_trace(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'b.db'}", workers=1)) as client:
        assert client.post("/api/experiments", json={"scenario_id": "nope"}).status_code == 422
        assert client.post("/api/experiments/missing/cancel").status_code == 404
        assert client.get("/api/audit").json() == []
