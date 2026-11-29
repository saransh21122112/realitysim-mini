import time

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    return f"sqlite:///{tmp_path_factory.mktemp('db') / 't.db'}"


@pytest.fixture(scope="module")
def client(url):
    with TestClient(create_app(url, workers=2)) as c:
        yield c


def wait(client, eid, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        body = client.get(f"/api/experiments/{eid}").json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(0.2)
    raise AssertionError("timeout")


def test_full_cycle_persists_and_traces(client, url):
    r = client.post("/api/experiments", json={"scenario_id": "logistics.warehouse", "max_runs": 400})
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    with client.websocket_connect(f"/ws/experiments/{eid}") as ws:
        while ws.receive_json().get("phase") != "finished":
            pass
    body = wait(client, eid)
    assert body["status"] == "not_converged" and body["results"]["runs_per_strategy"] == 400
    assert body["total_runs"] == 1200 and len(body["results"]["ranking"]) == 3
    trace = client.get(f"/api/experiments/{eid}/trace", params={"strategy": "eoq"}).json()
    assert trace["nodes"] and trace["movers"]
    dash = client.get("/api/dashboard").json()
    assert dash["total_strategy_runs"] >= 1200 and dash["latest"][0]["best"]
    with TestClient(create_app(url, workers=1)) as fresh:  # survives a restart
        assert fresh.get(f"/api/experiments/{eid}").json()["results"]["ranking"]


def test_cancel(client):
    eid = client.post("/api/experiments", json={"scenario_id": "logistics.fleet", "max_runs": 100_000}).json()["id"]
    time.sleep(1.5)
    assert client.post(f"/api/experiments/{eid}/cancel").status_code == 200
    body = wait(client, eid)
    assert body["status"] == "cancelled" and body["runs_per_strategy"] < 100_000
    assert client.post(f"/api/experiments/{eid}/cancel").status_code == 409


@pytest.mark.parametrize("payload,field", [
    ({"scenario_id": "nope.x"}, "scenario_id"),
    ({"scenario_id": "logistics.routing", "params": {"vehicles": -1}}, "vehicles"),
    ({"scenario_id": "logistics.routing", "strategies": ["bogus"]}, "strategies"),
    ({"scenario_id": "logistics.routing", "preset": "bogus"}, "preset"),
    ({"scenario_id": "logistics.routing", "max_runs": 1_000_000}, "max_runs"),
])
def test_invalid_requests_give_field_errors(client, payload, field):
    r = client.post("/api/experiments", json=payload)
    assert r.status_code == 422
    assert field in str(r.json())


def test_unknown_experiment_and_foreign_host(client):
    assert client.get("/api/experiments/missing").status_code == 404
    assert client.get("/api/dashboard", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://testserver:9999"])
def test_other_websites_cannot_start_or_cancel_work(client, origin):
    before = len(client.get("/api/experiments").json())
    body = '{"scenario_id": "logistics.warehouse", "max_runs": 100}'
    for headers in ({"origin": origin}, {"origin": origin, "content-type": "text/plain"}):
        assert client.post("/api/experiments", content=body, headers=headers).status_code == 403
    assert client.post("/api/experiments/any/cancel", headers={"origin": origin}).status_code == 403
    assert client.post("/api/interpret", json={"text": "delivery routes"}, headers={"origin": origin}).status_code == 403
    assert len(client.get("/api/experiments").json()) == before


def test_same_origin_writes_still_work(client):
    r = client.post("/api/interpret", json={"text": "delivery routes"}, headers={"origin": "http://testserver"})
    assert r.status_code == 200
