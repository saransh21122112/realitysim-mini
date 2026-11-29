"""Model correctness: hand calculations, invariants and directional checks."""
import numpy as np
import pytest
from pydantic import ValidationError

from domains.logistics.routing import plan_trips
from simulation_engine.base import Recorder
from simulation_engine.monte_carlo import run_batch, world
from simulation_engine.registry import get_scenario
from simulation_engine.scenario_generator import EVAL, rng_for


def means(sid, strategy, n=150, knobs=None, **params):
    scenario = get_scenario(sid)
    knobs = knobs or scenario.strategy(strategy).defaults()
    out = run_batch(sid, scenario.Params(**params).model_dump(), {strategy: knobs}, 11, 0, n)[strategy]
    return {k: v.mean() for k, v in out.items()}


def test_zero_noise_single_stop_route_matches_hand_calculation():
    sc = get_scenario("logistics.routing")
    p = sc.Params(vehicles=1, warehouses=1, orders=5, traffic_uncertainty=0, peak_congestion=0,
                  service_minutes=0, vehicle_capacity=400)
    _, p, ctx = world(sc.id, p.model_dump(), 2)
    env = sc.sample_environment(p, ctx, rng_for(2, EVAL, 0))
    knobs = sc.strategy("nearest").defaults()
    result = sc.simulate(p, ctx, env, "nearest", knobs)
    (depot, stops), = plan_trips(p, ctx, "nearest", knobs)
    path = [depot, *stops, depot]
    km = sum(ctx["dist"][a, b] for a, b in zip(path, path[1:]))
    assert result["distance_km"] == pytest.approx(km)
    assert result["duration_h"] == pytest.approx(km / p.speed_kmh + 0.25)  # 15 min loading
    load = sum(ctx["demand"].values())
    fuel = 0.0
    for a, b in zip(path, path[1:]):
        fuel += ctx["dist"][a, b] * 0.12 * (1 + 0.3 * load / 400)
        load -= ctx["demand"].get(b, 0)
    assert result["fuel_l"] == pytest.approx(fuel)


@pytest.mark.parametrize("strategy", ["nearest", "deadline", "savings"])
def test_planners_respect_capacity_and_visit_every_stop_once(strategy):
    sc = get_scenario("logistics.routing")
    _, p, ctx = world(sc.id, sc.Params(orders=60, vehicle_capacity=20, warehouses=3).model_dump(), 5)
    trips = plan_trips(p, ctx, strategy, sc.strategy(strategy).defaults())
    assert all(sum(ctx["demand"][c] for c in stops) <= 20 for _, stops in trips)
    assert sorted(c for _, stops in trips for c in stops) == sorted(ctx["demand"])


def test_routing_directions():
    # Only holds when most stops have slack: with tight deadlines, extra spread can also rescue late stops.
    calm = means("logistics.routing", "nearest", traffic_uncertainty=0.0, deadline_hours=6.0)
    wild = means("logistics.routing", "nearest", traffic_uncertainty=0.9, deadline_hours=6.0)
    assert wild["ontime_rate"] <= calm["ontime_rate"]
    assert means("logistics.routing", "savings", fuel_price=4)["operating_cost"] > \
        means("logistics.routing", "savings", fuel_price=1)["operating_cost"]
    assert means("logistics.routing", "savings", vehicles=2)["ontime_rate"] <= \
        means("logistics.routing", "savings", vehicles=8)["ontime_rate"]


def test_warehouse_never_exceeds_capacity():
    sc = get_scenario("logistics.warehouse")
    _, p, ctx = world(sc.id, sc.Params(storage_capacity=600, initial_inventory=300).model_dump(), 4)
    for spec in sc.strategies:
        rec = Recorder()
        sc.simulate(p, ctx, sc.sample_environment(p, ctx, rng_for(4, EVAL, 0)), spec.id, spec.defaults(), rec)
        levels = [v for _, v in rec.gauges["Inventory"]["points"]]
        assert 0 <= min(levels) and max(levels) <= 600


def test_eoq_matches_classic_formula_in_near_deterministic_case():
    """Long run, low noise: yearly order count should approach demand / EOQ."""
    sc = get_scenario("logistics.warehouse")
    params = sc.Params(horizon_days=365, orders_per_day=100, units_per_order=1, demand_volatility=0,
                       lead_time_cv=0, lead_time_days=2, storage_capacity=100_000, initial_inventory=1000,
                       order_cost=500, holding_cost=0.1)
    _, p, ctx = world(sc.id, params.model_dump(), 1)
    rec = Recorder()
    sc.simulate(p, ctx, sc.sample_environment(p, ctx, rng_for(1, EVAL, 0)), "eoq", {"z": 2.0, "q_scale": 1.0}, rec)
    orders = len(rec.movers.keys() & {m for m in rec.movers if m.startswith("PO")})
    eoq = np.sqrt(2 * 100 * 500 / 0.1)  # 1000 units
    assert orders == pytest.approx(365 * 100 / eoq, rel=0.12)


@pytest.mark.parametrize("sid,strategy,param,low,high,metric", [
    ("logistics.warehouse", "s_S", "lead_time_cv", 0.0, 1.0, "stockout_days"),
    ("logistics.supply_chain", "single", "primary_outage_days", 3, 40, "longest_outage"),
    ("logistics.fleet", "reactive", "mtbf_hours", 600, 40, "breakdowns"),
    ("logistics.demand", "holt_winters", "market_uncertainty", 0.0, 0.5, "wape"),
])
def test_more_stress_makes_the_stress_metric_worse(sid, strategy, param, low, high, metric):
    assert means(sid, strategy, **{param: high})[metric] > means(sid, strategy, **{param: low})[metric]


def test_dual_sourcing_is_more_resilient_when_primary_is_fragile():
    fragile = {"primary_mtbf_days": 40, "primary_outage_days": 25}
    assert means("logistics.supply_chain", "dual", **fragile)["fill_rate"] > \
        means("logistics.supply_chain", "single", **fragile)["fill_rate"]


def test_fleet_work_cannot_exceed_driver_hours():
    m = means("logistics.fleet", "reactive", n=40, drivers=3, vehicles=12)
    assert m["utilization"] <= 3 / 12 * 1.15  # small allowance for jobs running into overtime


def test_holt_winters_beats_moving_average_on_strongly_seasonal_demand():
    kw = {"weekly_amplitude": 0.5, "noise": 0.05, "market_uncertainty": 0.0}
    assert means("logistics.demand", "holt_winters", n=50, **kw)["wape"] < \
        means("logistics.demand", "moving_average", n=50, **kw)["wape"]


def test_uploaded_history_is_used():
    history = [100 + 10 * (i % 7) for i in range(200)]
    m = means("logistics.demand", "holt_winters", n=20, history_csv=history, market_uncertainty=0.0)
    assert m["total_demand"] == pytest.approx(90 * np.mean(history), rel=0.05)


@pytest.mark.parametrize("sid,bad", [
    ("logistics.routing", {"deadline_hours": 14, "max_shift_hours": 8}),
    ("logistics.routing", {"vehicles": 0}),
    ("logistics.routing", {"fuel_price": float("nan")}),
    ("logistics.routing", {"unknown": 1}),
    ("logistics.warehouse", {"initial_inventory": 5000, "storage_capacity": 1000}),
    ("logistics.demand", {"history_csv": [1.0] * 10}),
])
def test_invalid_settings_are_rejected(sid, bad):
    with pytest.raises(ValidationError):
        get_scenario(sid).Params(**bad)


def test_queue_matches_erlang_c_waiting_time():
    """M/M/c check of the discrete-event approach: long day, moderate load, compare with theory."""
    from math import factorial
    lam, mu, c = 20.0, 12.0, 3   # per hour
    a = lam / mu
    tail = a ** c / factorial(c) / (1 - a / c)
    p_wait = tail / (sum(a ** k / factorial(k) for k in range(c)) + tail)
    expected_minutes = 60 * p_wait / (c * mu - lam)
    sc = get_scenario("service_desk.support_queue")
    # 24h days: the empty start and closing cut-off bias the wait slightly low
    p = sc.Params(arrivals_per_hour=lam, handle_minutes=60 / mu, agents=c, hours=24)
    out = run_batch(sc.id, p.model_dump(), {"fifo": {}}, 3, 0, 1500)["fifo"]
    assert out["mean_wait"].mean() == pytest.approx(expected_minutes, rel=0.08)


EVENT_SCENARIOS = ["logistics.routing", "logistics.warehouse", "logistics.supply_chain", "logistics.fleet",
                   "logistics.demand"]


def record(sid, events=(), run=0, strategy=None, **params):
    sc = get_scenario(sid)
    _, p, ctx = world(sid, sc.Params(**params).model_dump(), 9)
    spec = sc.strategy(strategy) if strategy else sc.strategies[0]
    rec = Recorder()
    metrics = sc.simulate(p, ctx, sc.sample_environment(p, ctx, rng_for(9, EVAL, run)), spec.id, spec.defaults(),
                          rec, events=events)
    return metrics, rec.export(sc.duration(p), sc.time_unit), sc.duration(p)


@pytest.mark.parametrize("sid", EVENT_SCENARIOS)
def test_a_timed_change_never_rewrites_the_past(sid):
    sc = get_scenario(sid)
    _, base, duration = record(sid)
    at = float(int(base["duration"] * 0.3)) or 1.5
    for spec in sc.interventions:
        _, changed, _ = record(sid, [{"t": at, "type": spec.id, "value": spec.default}])
        started_before = lambda tr: sorted((m["id"], s["from"], s["to"], round(s["t0"], 6))
                                           for m in tr["movers"] for s in m["segments"] if s["t0"] < at - 1e-6)
        assert started_before(base) == started_before(changed), spec.id
        past = lambda tr: [(round(e["t"], 6), e["text"]) for e in tr["events"] if e["t"] < at - 1e-6]
        assert past(base) == past(changed), spec.id


@pytest.mark.parametrize("sid,event,metric,worse", [
    ("logistics.routing", {"t": 0.5, "type": "traffic", "value": 3}, "total_cost", 1),
    ("logistics.routing", {"t": 0.5, "type": "weather", "value": 1}, "duration_h", 1),
    ("logistics.routing", {"t": 1.0, "type": "vehicle_breakdown", "value": 1}, "total_cost", 0),
    ("logistics.routing", {"t": 1.0, "type": "demand_surge", "value": 20}, "distance_km", 1),
    ("logistics.warehouse", {"t": 20, "type": "demand", "value": 2.5}, "fill_rate", -1),
    ("logistics.warehouse", {"t": 20, "type": "inventory_loss", "value": 1}, "total_cost", 0),
    ("logistics.supply_chain", {"t": 40, "type": "supplier_outage", "value": 1}, "fill_rate", -1),
    ("logistics.fleet", {"t": 20, "type": "demand", "value": 2.5}, "completion_rate", -1),
    ("logistics.demand", {"t": 10, "type": "demand", "value": 3}, "fill_rate", -1),
])
def test_timed_changes_move_outcomes_in_the_expected_direction(sid, event, metric, worse):
    before, _, _ = record(sid)
    after, _, _ = record(sid, [event])
    if worse:
        assert (after[metric] - before[metric]) * worse > 0
    else:  # direction depends on the run; it must at least reach the model
        assert after[metric] != before[metric]


def test_surge_orders_are_counted_and_breakdown_is_reported():
    metrics, trace, _ = record("logistics.routing", [{"t": 1.0, "type": "demand_surge", "value": 10},
                                                     {"t": 1.0, "type": "vehicle_breakdown", "value": 2}])
    assert sum(n["kind"] == "customer" for n in trace["nodes"]) == 50
    assert any("V2 broke down" in e["text"] for e in trace["events"])
    assert 0 <= metrics["completion_rate"] <= 1


def test_event_validation():
    sc = get_scenario("logistics.routing")
    for bad in ({"t": 1, "type": "nope", "value": 1}, {"t": 99, "type": "traffic", "value": 2},
                {"t": 1, "type": "traffic", "value": 99}):
        with pytest.raises(ValueError):
            sc.validate_events([bad], 12)


@pytest.mark.parametrize("strategy", ["nearest", "deadline", "savings"])
def test_stops_dropped_by_a_late_breakdown_are_picked_up_by_a_free_vehicle(strategy):
    """One vehicle lost at any time of day, with four healthy ones and hours of shift left: nothing is lost."""
    sc = get_scenario("logistics.routing")
    _, p, ctx = world(sc.id, sc.Params().model_dump(), 42)
    knobs = sc.strategy(strategy).defaults()
    for run in range(3):
        env = sc.sample_environment(p, ctx, rng_for(42, EVAL, run))
        for vehicle in range(1, 6):
            for step in range(1, 25):  # every quarter hour up to 6 h
                event = {"t": step / 4, "type": "vehicle_breakdown", "value": vehicle}
                result = sc.simulate(p, ctx, env, strategy, knobs, events=(event,))
                assert result["completion_rate"] == 1.0, (run, vehicle, step / 4, result["completion_rate"])
