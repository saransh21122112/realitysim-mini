import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.schemas.experiment import LiveLoad
from backend.services.command import interpret
from backend.services.live import LiveSim
from simulation_engine.registry import all_scenarios

SPEC_COMMAND = ("Simulate a logistics network with 20 vehicles, 5 warehouses and 500 orders. Introduce traffic "
                "congestion and unexpected vehicle breakdowns. Find the most efficient delivery strategy.")


def say(text):
    return interpret(text, all_scenarios())


def test_the_example_command():
    out = say(SPEC_COMMAND)
    assert out["scenario_id"] == "logistics.routing"
    p = out["params"]
    assert (p["vehicles"], p["warehouses"], p["orders"]) == (20, 5, 500)
    assert p["breakdown_probability"] > 0 and p["peak_congestion"] > 0.5
    assert p["budget"] == 22000 and out["assumed"][0]["label"] == "Operating budget"


@pytest.mark.parametrize("text,scenario", [
    ("manage warehouse inventory with 100 orders per day", "logistics.warehouse"),
    ("supply chain disruption with supplier failures", "logistics.supply_chain"),
    ("fleet maintenance for 25 trucks and 28 drivers", "logistics.fleet"),
    ("forecast seasonal demand for 60 days", "logistics.demand"),
    ("support desk with 5 agents and 30 tickets per hour", "service_desk.support_queue"),
])
def test_commands_reach_each_scenario(text, scenario):
    assert say(text)["scenario_id"] == scenario


@pytest.mark.parametrize("scenario", [s for s in all_scenarios().values() if s.example], ids=lambda s: s.id)
def test_every_suggested_example_is_understood(scenario):
    for text in (scenario.example, f"simulate a {scenario.example}"):
        out = say(text)
        assert (out["understood"], out["scenario_id"]) == (True, scenario.id), (text, out)


def test_negation_unknown_and_out_of_range_are_reported_not_guessed():
    out = say("delivery with 10 vehicles and no traffic")
    assert "peak_congestion" not in out["params"] and any("negated" in n for n in out["notes"])
    assert say("make me a sandwich")["understood"] is False
    assert say("deliveries with 5000 vehicles")["understood"] is False
    assert any("77" in n for n in say("delivery routes for 77 unicorns")["notes"])


def live(**kw):
    return LiveSim(LiveLoad(scenario_id="logistics.routing", seed=3, **kw))


def test_server_owns_time_and_positions():
    sim = live(strategy="savings")
    sim.advance(5)
    assert sim.t == 0  # paused time does not move
    sim.playing = True
    sim.advance(6)
    assert sim.t == pytest.approx(sim.duration / 10)
    moving = [a for a in sim.state_message()["agents"] if a["moving"]]
    assert moving and all(0 <= a["x"] <= 40 and a["speed"] > 0 for a in moving)
    assert sim.state_message()["outcome"] is None
    sim.seek(1e9)
    assert sim.state_message()["outcome"] == sim.metrics


def test_live_change_keeps_history_then_reset_restores():
    sim = live()
    sim.seek(1.5)
    before, original = sim.agents(), dict(sim.metrics)
    sim.intervene("traffic", 3)
    assert sim.events[0]["t"] == 1.5
    for a, b in zip(before, sim.agents()):
        assert (a["id"], a["x"], a["y"]) == (b["id"], pytest.approx(b["x"]), pytest.approx(b["y"]))
    assert sim.metrics != original
    with pytest.raises(ValueError):
        sim.intervene("traffic", 999)
    sim.reset()
    assert sim.t == 0 and sim.metrics == original


def test_live_socket_and_branch_experiment(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'x.db'}", workers=1)) as client:
        with client.websocket_connect("/ws/live") as ws:
            ws.send_json({"cmd": "play"})
            assert ws.receive_json()["type"] == "error"
            ws.send_json({"cmd": "load", "scenario_id": "logistics.fleet"})
            assert ws.receive_json()["type"] == "world"
            assert ws.receive_json()["t"] == 0
            ws.send_json({"cmd": "play"})
            assert ws.receive_json()["playing"]
            ws.send_json({"cmd": "refresh"})
            while not (frame := ws.receive_json())["playing"]:
                pass
            assert frame["playing"]  # redrawing the scene must not pause playback
            ws.send_json({"cmd": "pause"})
            while ws.receive_json()["playing"]:
                pass
            ws.send_json({"cmd": "step"})
            assert ws.receive_json()["t"] > 0
            ws.send_json({"cmd": "intervene", "type": "demand", "value": 2})
            assert ws.receive_json()["changes"][0]["type"] == "demand"
        body = {"scenario_id": "logistics.routing", "max_runs": 100, "branch": "Heavy traffic",
                "parent_id": "abc", "events": [{"t": 0, "type": "traffic", "value": 3}]}
        assert client.post("/api/experiments", json=body).status_code == 201
        assert client.get("/api/experiments").json()[0]["branch"] == "Heavy traffic"
        body["events"] = [{"t": 0, "type": "traffic", "value": 50}]
        assert client.post("/api/experiments", json=body).status_code == 422
        assert client.post("/api/interpret", json={"text": SPEC_COMMAND}).json()["understood"]
