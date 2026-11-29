from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from simulation_engine import evaluators
from simulation_engine.adaptive_controller import checkpoints, run_experiment
from simulation_engine.base import MetricSpec
from simulation_engine.monte_carlo import concat, run_batch
from simulation_engine.registry import all_scenarios, get_scenario
from simulation_engine.scenario_generator import apply_preset

LOGISTICS = ["logistics.demand", "logistics.fleet", "logistics.routing", "logistics.supply_chain",
             "logistics.warehouse"]


def strategies_of(sid):
    return {s.id: s.defaults() for s in get_scenario(sid).strategies}


def test_all_five_logistics_scenarios_registered_with_three_strategies():
    assert set(LOGISTICS) <= set(all_scenarios())
    assert all(len(get_scenario(s).strategies) >= 3 for s in LOGISTICS)


@pytest.mark.parametrize("sid", sorted(all_scenarios()))
def test_batching_cannot_change_results_and_seed_matters(sid):
    params = get_scenario(sid).Params().model_dump()
    strategies = strategies_of(sid)
    whole = run_batch(sid, params, strategies, 7, 0, 12)
    split = concat([run_batch(sid, params, strategies, 7, 0, 5), run_batch(sid, params, strategies, 7, 5, 7)])
    for strategy in strategies:
        for key, values in whole[strategy].items():
            assert np.array_equal(values, split[strategy][key]), (strategy, key)
            assert np.isfinite(values).all()
    other = run_batch(sid, params, strategies, 8, 0, 12)
    key = get_scenario(sid).objective_key()
    assert any(not np.array_equal(whole[s][key], other[s][key]) for s in strategies)


@pytest.mark.parametrize("sid", sorted(all_scenarios()))
def test_rates_stay_in_range_and_trace_matches_the_statistics(sid):
    from simulation_engine.base import Recorder
    from simulation_engine.monte_carlo import world
    from simulation_engine.scenario_generator import EVAL, rng_for
    scenario = get_scenario(sid)
    params = scenario.Params().model_dump()
    out = run_batch(sid, params, strategies_of(sid), 3, 0, 10)
    for data in out.values():
        for m in scenario.all_metrics():
            if m.unit == "%" or m.kind == "proportion":
                assert ((data[m.key] >= 0) & (data[m.key] <= 1 + 1e-9)).all(), m.key
    sc, p, ctx = world(sid, params, 3)
    first = scenario.strategies[0]
    rec = Recorder()
    replay = sc.simulate(p, ctx, sc.sample_environment(p, ctx, rng_for(3, EVAL, 4)), first.id, first.defaults(), rec)
    assert replay[sc.objective_key()] == pytest.approx(out[first.id][sc.objective_key()][4])
    trace = rec.export(sc.duration(p), sc.time_unit)
    ids = {n["id"] for n in trace["nodes"]}
    assert ids or trace["gauges"]  # a topic may have no map at all, but it must show something
    assert all({s["from"], s["to"]} <= ids and s["t1"] >= s["t0"] for m in trace["movers"] for s in m["segments"])


def test_wilson_known_value():
    lo, hi = evaluators.wilson(50, 100)
    assert (lo, hi) == (pytest.approx(0.4038, abs=1e-4), pytest.approx(0.5962, abs=1e-4))


def test_tail_and_worst_follow_metric_direction():
    values = np.arange(100.0)
    assert evaluators.summarize(values, MetricSpec("c", "c", direction="min"))["worst"] == 99
    assert evaluators.summarize(values, MetricSpec("s", "s", direction="max"))["worst"] == 0


def test_near_constant_metric_can_be_summarised():
    values = np.full(100, 348.123456)
    values[::2] = np.nextafter(348.123456, 999)
    assert sum(evaluators.summarize(values, MetricSpec("d", "d"))["histogram"]["counts"]) == 100


@pytest.mark.parametrize("sid", sorted(all_scenarios()))
def test_every_scenario_completes_a_full_experiment(sid):
    result = run_experiment({"scenario_id": sid, "seed": 42, "max_runs": 100})
    assert result["status"] == "not_converged" and len(result["ranking"]) >= 3


def test_checkpoints():
    assert checkpoints(500) == [500]
    assert checkpoints(1000) == [1000]
    assert checkpoints(25_000) == [1000, 10_000, 20_000, 25_000]
    assert checkpoints(100_000)[-1] == 100_000


def run(sid="logistics.warehouse", **config):
    base = {"scenario_id": sid, "strategies": ["s_S", "eoq"], "seed": 1, "max_runs": 1000}
    return run_experiment({**base, **config})


def test_controller_converges_with_loose_tolerance():
    result = run(criteria={"proportion_half_width": 0.2, "relative_half_width": 0.2, "stability": 0.2})
    assert result["status"] == "converged" and result["runs_per_strategy"] == 1000


def test_controller_expands_then_reports_not_converged():
    result = run(max_runs=1500, criteria={"proportion_half_width": 1e-5, "relative_half_width": 1e-5,
                                          "stability": 1e-5})
    assert result["status"] == "not_converged" and result["runs_per_strategy"] == 1500
    assert [d["action"] for d in result["decisions"]] == ["start", "expand", "budget_exhausted"]


def test_small_budget_is_never_certified():
    assert run(max_runs=200, criteria={"proportion_half_width": 0.2, "relative_half_width": 0.2,
                                       "stability": 0.2})["status"] == "not_converged"


def test_controller_cancel_keeps_partial_results():
    seen = []
    result = run_experiment({"scenario_id": "logistics.warehouse", "seed": 1, "max_runs": 5000},
                            on_event=seen.append, should_cancel=lambda: any(e["type"] == "progress" for e in seen))
    assert result["status"] == "cancelled" and 0 < result["runs_per_strategy"] < 5000 and "summaries" in result


def test_parallel_waves_give_identical_results():
    config = {"scenario_id": "logistics.warehouse", "seed": 5, "max_runs": 400}
    serial = run_experiment(config)
    with ThreadPoolExecutor(3) as pool:
        parallel = run_experiment({**config, "batch_size": 37}, pool, parallelism=3)
    assert serial["summaries"] == parallel["summaries"]


def test_tuning_applies_knobs_and_never_loses_to_default_on_tuning_sample():
    result = run(tune=True, tune_trials=6, max_runs=200)
    for info in result["tuning"].values():
        assert info["tuning_loss"] <= info["default_loss"] + 1e-9


def test_preset_changes_settings_and_respects_bounds():
    scenario = get_scenario("logistics.routing")
    out = apply_preset(scenario, {"orders": 590}, "demand_surge")
    assert out["orders"] == 600
    with pytest.raises(ValueError):
        apply_preset(scenario, {}, "nope")


def test_engine_core_knows_nothing_about_any_domain():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    files = [*root.glob("simulation_engine/*.py"), *root.glob("backend/**/*.py"),
             *root.glob("frontend/src/**/*.js"), *root.glob("frontend/src/**/*.jsx"), *root.glob("frontend/*.html")]
    for path in files:
        text = path.read_text().lower()
        assert "from domains" not in text, path
        for word in ("logistics", "warehouse", "inventory", "supplier", "customer", "routing", "supply_chain",
                     "service_desk", "weather", "public_health"):
            assert word not in text, (path, word)


def test_every_topic_uses_only_shapes_the_viewer_implements():
    from pathlib import Path
    from simulation_engine.base import EFFECTS, MOVER_SHAPES, NODE_SHAPES
    viewer = (Path(__file__).resolve().parents[1] / "frontend/src/three/world.js").read_text()
    assert all(f"  {shape}: () =>" in viewer for shape in NODE_SHAPES + MOVER_SHAPES)
    for scenario in all_scenarios().values():
        assert {v["shape"] for v in scenario.visuals.get("nodes", {}).values()} <= set(NODE_SHAPES), scenario.id
        assert {v["shape"] for v in scenario.visuals.get("movers", {}).values()} <= set(MOVER_SHAPES), scenario.id
        assert {i.effect for i in scenario.interventions if i.effect} <= set(EFFECTS), scenario.id
        assert set(scenario.constraints) <= set(scenario.Params.model_fields), scenario.id
