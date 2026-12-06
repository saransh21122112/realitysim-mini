"""Scenario D: fleet operations with wear-out breakdowns, maintenance bays and limited drivers."""
import math

import numpy as np
import simpy
from pydantic import Field

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)

WEAR_SHAPE = 2.5   # Weibull shape > 1: failure risk rises with use, so preventive work can pay off
CYCLES = 40        # pre-drawn failure thresholds and repair times per vehicle


class Params(ScenarioParams):
    horizon_days: int = Field(30, ge=5, le=120, title="Horizon (days)")
    vehicles: int = Field(12, ge=1, le=100, title="Vehicles")
    drivers: int = Field(13, ge=1, le=150, title="Drivers")
    driver_absence: float = Field(0.05, ge=0, le=0.5, title="Daily driver absence probability")
    orders_per_day: float = Field(30, ge=1, le=300, title="Jobs (orders) per day")
    job_hours: float = Field(3.0, ge=0.5, le=9, title="Mean hours per job")
    speed_kmh: float = Field(30, ge=5, le=100, title="Average route speed (km/h)")
    shift_hours: float = Field(10, ge=6, le=16, title="Shift length (hours)")
    traffic_uncertainty: float = Field(0.2, ge=0, le=1, title="Traffic uncertainty")
    mtbf_hours: float = Field(90, ge=20, le=5000, title="Mean operating hours between breakdowns")
    maintenance_bays: int = Field(2, ge=1, le=20, title="Maintenance bays")
    service_hours: float = Field(3, ge=0.5, le=48, title="Planned service duration (hours)")
    repair_hours: float = Field(14, ge=1, le=200, title="Mean breakdown repair (hours)")
    fuel_price: float = Field(1.6, ge=0, le=10, title="Fuel price (per litre)")
    litres_per_100km: float = Field(22, ge=3, le=80, title="Fuel use (L/100 km)")
    driver_day_cost: float = Field(200, ge=0, le=2000, title="Driver cost per day")
    vehicle_day_cost: float = Field(60, ge=0, le=2000, title="Fixed vehicle cost per day")
    service_cost: float = Field(150, ge=0, le=100_000, title="Planned service cost")
    repair_cost: float = Field(900, ge=0, le=100_000, title="Breakdown repair cost")
    missed_job_penalty: float = Field(220, ge=0, le=100_000, title="Penalty per missed job")
    budget: float = Field(160_000, ge=0, le=1e9, title="Operating budget (horizon)")
    target_completion: float = Field(0.95, ge=0, le=1, title="Target job completion rate")


class FleetScenario(Scenario):
    id = "logistics.fleet"
    name = "Fleet Management"
    description = "Run daily jobs with a fleet that wears out, a limited workshop and drivers who may be absent."
    objective = "Minimise operational cost and maximise fleet utilisation."
    Params = Params
    metrics = (
        MetricSpec("total_cost", "Cost incl. missed-job penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Operating cost", "$", role="cost"),
        MetricSpec("completion_rate", "Job completion rate", "%", "max", converge=True, role="completion"),
        MetricSpec("availability", "Vehicle availability", "%", "max", role="service"),
        MetricSpec("utilization", "Fleet utilisation (driving time)", "%", "max", converge=True, role="utilization"),
        MetricSpec("breakdowns", "Breakdowns", ""),
        MetricSpec("services", "Planned services", ""),
        MetricSpec("downtime_h", "Workshop downtime incl. queueing", "h"),
    )
    strategies = (
        StrategySpec("reactive", "Run to failure", "Repair only after a breakdown."),
        StrategySpec("calendar", "Calendar-based preventive", "Service each vehicle every N days.",
                     {"interval_days": Knob(3, 30, 10, True, "Service interval (days)")}),
        StrategySpec("usage", "Usage-based preventive", "Service after a share of mean time between failures.",
                     {"threshold": Knob(0.2, 1.2, 0.6, False, "Service at x MTBF")}),
    )
    presets = {"ageing_fleet": {"mtbf_hours": 0.6, "repair_hours": 1.3}, "peak_workload": {"orders_per_day": 1.25},
               "driver_shortage": {"drivers": 0.8, "driver_absence": 2.0}}
    assumptions = [
        "Time is counted in working hours; days are back-to-back shifts. The workshop works only these hours.",
        "Breakdown thresholds are Weibull (shape 2.5, wear-out). Repair or service resets wear to as-good-as-new.",
        "A job interrupted by a breakdown returns to the queue. Jobs not started within 2 days are missed.",
        "A job is assigned only if it can start within the current shift; it may finish in overtime.",
        "Job durations are gamma distributed and scaled by a daily median-1 lognormal traffic factor; "
        "route distance = duration x speed.",
        "Calendar services are staggered so vehicles are not all due on the same day.",
        "Success: completion at target within budget. Critical failure: completion under 80%.",
    ]

    interventions = (
        Intervention("vehicle_breakdown", "Break down vehicle number (after its current job)", 1, 100, 1, integer=True),
        Intervention("demand", "Jobs per day (x normal)", 0.2, 3, 1.3),
        Intervention("traffic", "Traffic level (x normal)", 0.5, 3, 1.5),
        Intervention("weather", "Bad weather severity", 0, 1, 0.6, effect="rain"),
    )
    order = 4
    preview = "hub"
    visuals = {'scenery': 'none', 'nodes': {'warehouse': {'shape': 'hall', 'color': '#3d8bff'}, 'supplier': {'shape': 'towers', 'color': '#a67cff'}, 'facility': {'shape': 'block', 'color': '#22c1b5'}, 'customer': {'shape': 'beacon', 'color': '#e6eefc'}}, 'movers': {'vehicle': {'shape': 'truck', 'color': '#ffd60a', 'idle': 'stay'}}, 'props': [
        {'type': 'line', 'label': 'Jobs waiting', 'gauge': 'Jobs waiting', 'unit': 'job', 'at': 'DEPOT', 'offset': [-13, 14], 'color': '#ff5fd2'},
        {'type': 'slots', 'label': 'Workshop bays', 'gauge': 'Bays in use', 'unit': 'bay', 'at': 'SHOP', 'offset': [11, 1], 'capacity': 'maintenance_bays', 'color': '#ffd60a'},
    ]}
    constraints = ('budget', 'target_completion')
    example = 'fleet maintenance for 25 trucks and 28 drivers'
    keywords = ("fleet", "maintenance", "utilisation", "utilization", "drivers")
    aliases = {"vehicles": ("vehicles", "trucks", "vans"), "drivers": ("drivers",), "budget": ("budget",),
               "orders_per_day": ("jobs per day", "orders per day", "jobs a day"),
               "maintenance_bays": ("maintenance bays", "bays"), "fuel_price": ("fuel price",),
               "horizon_days": ("days",)}
    phrases = (
        (r"breakdowns?|ageing|aging|old vehicles", {"params": {"mtbf_hours": 55}}),
        (r"driver shortages?|absent drivers", {"params": {"driver_absence": 0.15}}),
        (r"(heavy |bad )?traffic|congestion", {"params": {"traffic_uncertainty": 0.4}}),
        (r"bad weather|storm|snow", {"event": {"type": "weather", "value": 0.6, "at": 0.0}}),
    )

    def duration(self, params):
        return params.horizon_days * params.shift_hours

    def sample_environment(self, p, ctx, rng):
        scale = p.mtbf_hours / math.gamma(1 + 1 / WEAR_SHAPE)
        counts = rng.poisson(p.orders_per_day, p.horizon_days)
        traffic = rng.lognormal(0, p.traffic_uncertainty, p.horizon_days)
        hours = rng.gamma(4.0, p.job_hours / 4.0, int(counts.sum()))
        return {
            "counts": counts.tolist(), "traffic": traffic.tolist(), "hours": hours.tolist(),
            "wear": (rng.weibull(WEAR_SHAPE, (p.vehicles, CYCLES)) * scale).tolist(),
            "repair": rng.gamma(3.0, p.repair_hours / 3.0, (p.vehicles, CYCLES)).tolist(),
            "absent": rng.binomial(p.drivers, p.driver_absence, p.horizon_days).tolist(),
            "extra": rng.gamma(4.0, p.job_hours / 4.0, 4000).tolist(),  # jobs that exist only if demand is raised
        }

    def simulate(self, p, ctx, w, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)
        env = simpy.Environment()
        shift, horizon = p.shift_hours, p.horizon_days * p.shift_hours
        queue = simpy.PriorityStore(env)
        drivers = simpy.PriorityResource(env, p.drivers)
        bays = simpy.Resource(env, p.maintenance_bays)
        s = {"done": 0, "driving": 0.0, "km": 0.0, "breakdowns": 0, "services": 0, "down": 0.0, "next_job": 0,
             "jobs": 0, "extra": 0}
        hours_of, areas = list(w["hours"]), 12
        forced = {}
        for e in cond.of("vehicle_breakdown"):
            forced.setdefault(int(e["value"]) - 1, []).append(e["t"])
        if rec:
            rec.node("DEPOT", 20, 20, "warehouse", "Fleet depot")
            rec.node("SHOP", 20, 6, "facility", "Workshop")
            rec.gauge("Bays in use", 0, 0, p.maintenance_bays, "SHOP", high=None)
            rec.edge("DEPOT", "SHOP")
            for i in range(areas):
                angle = 2 * math.pi * i / areas
                rec.node(f"J{i + 1}", 20 + 17 * math.cos(angle), 23 + 13 * math.sin(angle), "customer",
                         f"Service area {i + 1}")
                rec.edge("DEPOT", f"J{i + 1}", 1.0)

        def arrivals():
            for day in range(p.horizon_days):
                base = w["counts"][day]
                wanted = int(round(base * cond.value("demand", env.now, 1.0)))
                ids = list(range(s["next_job"], s["next_job"] + min(base, wanted)))
                s["next_job"] += base
                while len(ids) < wanted and s["extra"] < len(w["extra"]):
                    ids.append(len(hours_of))
                    hours_of.append(w["extra"][s["extra"]])
                    s["extra"] += 1
                s["jobs"] += len(ids)
                for j in ids:
                    queue.put((env.now, j, day))
                for _ in range(w["absent"][day]):
                    env.process(absence())
                if rec:
                    rec.gauge("Jobs waiting", env.now, len(queue.items), max(p.orders_per_day * 3, 1), "DEPOT")
                yield env.timeout(shift)

        def absence():
            with drivers.request(priority=-1) as slot:
                got = yield slot | env.timeout(shift)
                if slot in got:
                    yield env.timeout(shift - (env.now % shift or 0))

        def workshop(vid, hours, text):
            began = env.now
            if rec:
                rec.move(vid, "vehicle", "DEPOT", "SHOP", env.now, env.now + 0.3)
                rec.event(env.now, f"{vid} {text}", "SHOP", "bad" if "broke" in text else "info")
            with bays.request() as bay:
                yield bay
                if rec:
                    rec.gauge("Bays in use", env.now, bays.count, p.maintenance_bays, "SHOP", high=None)
                yield env.timeout(hours)
            if rec:
                rec.gauge("Bays in use", env.now, bays.count, p.maintenance_bays, "SHOP", high=None)
            if rec:
                rec.move(vid, "vehicle", "SHOP", "DEPOT", env.now, env.now + 0.3)
            s["down"] += min(env.now, horizon) - min(began, horizon)

        def vehicle(v):
            vid, wear, cycle = f"V{v + 1}", 0.0, 0
            # stagger first calendar service across the interval
            last_service_day = -(v % max(1, int(knobs.get("interval_days", 1))))
            while True:
                item = yield queue.get()
                arrived, j, day = item
                if env.now - arrived >= 2 * shift:
                    continue  # expired: counted as missed
                with drivers.request(priority=0) as driver:
                    yield driver
                    if env.now - arrived >= 2 * shift:
                        continue
                    today = min(int(env.now // shift), p.horizon_days - 1)
                    slowdown = w["traffic"][today] * cond.value("traffic", env.now, 1.0) \
                        * (1 + 0.5 * cond.value("weather", env.now, 0.0))
                    hours = hours_of[j] * slowdown
                    threshold = w["wear"][v][cycle]
                    broke = wear + hours > threshold
                    worked = max(0.0, threshold - wear) if broke else hours
                    if rec and v < 40:
                        area = f"J{j % areas + 1}"
                        rec.move(vid, "vehicle", "DEPOT", area, env.now, env.now + worked / 2, slowdown)
                        rec.move(vid, "vehicle", area, "DEPOT", env.now + worked / 2, env.now + worked, slowdown)
                    began = env.now
                    yield env.timeout(worked)
                    s["driving"] += min(env.now, horizon) - min(began, horizon)
                    s["km"] += worked * p.speed_kmh / slowdown
                    wear += worked
                    if not broke and env.now <= horizon:
                        s["done"] += 1
                if broke:
                    s["breakdowns"] += 1
                    queue.put(item)
                    yield env.process(workshop(vid, w["repair"][v][cycle], "broke down"))
                    wear, cycle = 0.0, min(cycle + 1, CYCLES - 1)
                    last_service_day = int(env.now // shift)
                    continue
                if any(t <= env.now for t in forced.get(v, [])):
                    forced[v] = [t for t in forced[v] if t > env.now]
                    s["breakdowns"] += 1
                    yield env.process(workshop(vid, w["repair"][v][cycle], "broke down"))
                    wear, cycle = 0.0, min(cycle + 1, CYCLES - 1)
                today = int(env.now // shift)
                due = (strategy_id == "calendar" and today - last_service_day >= knobs["interval_days"]) or \
                      (strategy_id == "usage" and wear >= knobs["threshold"] * p.mtbf_hours)
                if due:
                    s["services"] += 1
                    yield env.process(workshop(vid, p.service_hours, "in for planned service"))
                    wear, cycle = 0.0, min(cycle + 1, CYCLES - 1)
                    last_service_day = int(env.now // shift)

        env.process(arrivals())
        for v in range(p.vehicles):
            env.process(vehicle(v))
        env.run(until=horizon + 1e-6)

        total_jobs = s["jobs"]
        fuel = s["km"] * p.litres_per_100km / 100 * p.fuel_price
        operating = (fuel + p.horizon_days * (p.drivers * p.driver_day_cost + p.vehicles * p.vehicle_day_cost)
                     + s["services"] * p.service_cost + s["breakdowns"] * p.repair_cost)
        completion = s["done"] / total_jobs if total_jobs else 1.0
        capacity_h = p.vehicles * horizon
        return {
            "total_cost": operating + (total_jobs - s["done"]) * p.missed_job_penalty,
            "operating_cost": operating, "completion_rate": completion,
            "availability": max(0.0, 1 - s["down"] / capacity_h),
            "utilization": min(1.0, s["driving"] / capacity_h),
            "breakdowns": s["breakdowns"], "services": s["services"], "downtime_h": s["down"],
            "success": float(completion >= p.target_completion and operating <= p.budget),
            "failure": float(completion < 0.8),
        }
