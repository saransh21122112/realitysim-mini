"""Every 3D piece must show something the simulation really records."""
from pathlib import Path

import pytest
from recipe_fixture import coffee

from backend.schemas.experiment import LiveLoad
from backend.services.live import LiveSim
from simulation_engine.base import PROP_TYPES
from simulation_engine.recipe import Recipe, RecipeScenario
from simulation_engine.registry import all_scenarios, get_scenario

WITH_PIECES = sorted(s for s, sc in all_scenarios().items() if sc.visuals.get("props"))


def test_every_domain_has_its_own_layout():
    domains = {s.split(".")[0] for s in all_scenarios()}
    for domain in domains:
        mine = [sc for sid, sc in all_scenarios().items() if sid.startswith(domain + ".")]
        assert any(sc.visuals.get("props") or sc.visuals.get("scenery") == "city" for sc in mine), domain
    # delivery routing keeps its city map; every other built-in scenario has pieces of its own
    assert set(all_scenarios()) - set(WITH_PIECES) == {"logistics.routing"}


def test_viewer_implements_every_piece():
    viewer = (Path(__file__).resolve().parents[1] / "frontend/src/three/props.js").read_text()
    assert all(f"  {kind}(" in viewer for kind in PROP_TYPES)


@pytest.mark.parametrize("sid", WITH_PIECES)
def test_pieces_are_bound_to_recorded_values_and_real_places(sid):
    sc = get_scenario(sid)
    sim = LiveSim(LiveLoad(scenario_id=sid))
    gauges = {g["label"]: g for g in sim.trace["gauges"]}
    nodes = {n["id"] for n in sim.trace["nodes"]}
    sizes = sim.world_message()["sizes"]
    for piece in sc.visuals["props"]:
        assert piece["type"] in PROP_TYPES and piece["unit"]
        wanted = [g["gauge"] for g in piece["groups"]] if piece["type"] == "crowd" else [piece["gauge"]]
        assert set(wanted) <= set(gauges), (piece["label"], sorted(gauges))
        assert all(gauges[w]["points"] for w in wanted)
        assert piece.get("at") is None or piece["at"] in nodes
        for key in ("capacity", "total"):
            if key in piece:
                assert sizes[piece[key]] >= 1


def test_busy_counts_never_exceed_the_stations_that_exist():
    for sid, label, key in (("logistics.fleet", "Bays in use", "maintenance_bays"),
                            ("service_desk.support_queue", "Busy agents", "agents")):
        for strategy in get_scenario(sid).strategies:
            sim = LiveSim(LiveLoad(scenario_id=sid, strategy=strategy.id))
            points = next(g for g in sim.trace["gauges"] if g["label"] == label)["points"]
            extra = 1 if strategy.id == "flex" else 0
            assert 0 <= min(v for _, v in points) and max(v for _, v in points) <= sim.params[key] + extra
            assert max(v for _, v in points) > 0
            assert [t for t, _ in points] == sorted(t for t, _ in points)


def test_crowd_groups_never_add_up_to_more_than_the_population():
    sim = LiveSim(LiveLoad(scenario_id="public_health.outbreak"))
    series = {g["label"]: dict(g["points"]) for g in sim.trace["gauges"]}
    assert all(series["Active cases"][t] + series["Still susceptible"][t] <= sim.params["population"] + 1
               for t in series["Active cases"])


def test_ai_recipes_can_use_pieces_and_bad_references_are_rejected():
    good = coffee(layout=[{"type": "line", "label": "Queue", "unit": "customer", "gauge": "Queue"}])
    assert RecipeScenario(Recipe(**good), "ai.x").visuals["props"][0]["gauge"] == "Queue"
    assert RecipeScenario(Recipe(**coffee()), "ai.x").visuals == {}  # older recipes still load
    for bad in ({"type": "line", "label": "Q", "gauge": "Nope"},
                {"type": "slots", "label": "Q", "gauge": "Queue", "capacity": "nope"},
                {"type": "crowd", "label": "Q", "groups": ["Queue"], "total": "nope"},
                {"type": "hologram", "label": "Q", "gauge": "Queue"}):
        with pytest.raises(ValueError):
            RecipeScenario(Recipe(**coffee(layout=[bad])), "ai.x")
