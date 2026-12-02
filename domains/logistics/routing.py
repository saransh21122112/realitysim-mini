"""Scenario A: multi-depot capacitated vehicle routing with deadlines and uncertain traffic."""
import numpy as np
import simpy
from pydantic import Field, model_validator

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)

from . import network

SHIFT_START = 8.0
MAX_ORDER_UNITS = 8
MAX_SURGE_ORDERS = 60  # reserve stops that only exist if a demand surge is introduced


class Params(ScenarioParams):
    vehicles: int = Field(5, ge=1, le=30, title="Delivery vehicles")
    warehouses: int = Field(2, ge=1, le=6, title="Warehouses")
    orders: int = Field(40, ge=5, le=600, title="Orders (customer stops)")
    vehicle_capacity: int = Field(40, ge=MAX_ORDER_UNITS, le=400, title="Vehicle capacity (units)")
    deadline_hours: float = Field(6.0, ge=2, le=14, title="Latest delivery deadline (hours after 08:00)")
    max_shift_hours: float = Field(12.0, ge=4, le=16, title="Maximum shift length (hours)")
    traffic_uncertainty: float = Field(0.35, ge=0, le=1, title="Traffic uncertainty")
    peak_congestion: float = Field(0.5, ge=0, le=2, title="Rush-hour congestion strength")
    speed_kmh: float = Field(35.0, ge=10, le=100, title="Free-flow speed (km/h)")
    service_minutes: float = Field(8.0, ge=0, le=60, title="Mean unloading time (minutes)")
    docks_per_warehouse: int = Field(2, ge=1, le=20, title="Loading docks per warehouse")
    fuel_price: float = Field(1.6, ge=0, le=10, title="Fuel price (per litre)")
    driver_wage: float = Field(25.0, ge=0, le=200, title="Driver wage (per hour)")
    vehicle_day_cost: float = Field(80.0, ge=0, le=2000, title="Fixed cost per vehicle used")
    late_penalty: float = Field(40.0, ge=0, le=10000, title="Penalty per late delivery")
    undelivered_penalty: float = Field(150.0, ge=0, le=10000, title="Penalty per undelivered order")
    breakdown_probability: float = Field(0.0, ge=0, le=1, title="Breakdown chance per vehicle per day")
    budget: float = Field(2500.0, ge=0, le=1_000_000, title="Operating budget")
    target_ontime: float = Field(0.9, ge=0, le=1, title="Target on-time rate")

    @model_validator(mode="after")
    def deadline_within_shift(self):
        if self.deadline_hours > self.max_shift_hours:
            raise ValueError("deadline_hours cannot exceed max_shift_hours")
        return self


def prepare_world(p, rng) -> dict:
    depots = network.spread_points(p.warehouses, rng)
    total = p.orders + MAX_SURGE_ORDERS
    customers = rng.uniform(0.03, 0.97, (total, 2)) * network.AREA_KM
    points = np.vstack([depots, customers])
    dist = network.distance_matrix(points)
    nd = p.warehouses
    return {
        "points": points, "dist": dist, "zones": network.zones(points), "n_depots": nd,
        "demand": {nd + i: int(u) for i, u in enumerate(rng.integers(1, MAX_ORDER_UNITS + 1, total)[:p.orders])},
        "deadline": {nd + i: float(h) for i, h in
                     enumerate(rng.uniform(0.4 * p.deadline_hours, p.deadline_hours, p.orders))},
        "home": {nd + i: int(dist[nd + i, :nd].argmin()) for i in range(total)},
        "surge": [(nd + p.orders + i, int(u), float(h)) for i, (u, h) in enumerate(zip(
            rng.integers(1, MAX_ORDER_UNITS + 1, MAX_SURGE_ORDERS), rng.uniform(1.5, 4.0, MAX_SURGE_ORDERS)))],
        "plans": {},
    }


def _order_trip(stops, depot, ctx, urgency, speed):
    """Sequence stops: each next stop minimises travel time + urgency * its deadline."""
    route, here, left = [], depot, list(stops)
    while left:
        nxt = min(left, key=lambda c: ctx["dist"][here, c] / speed + urgency * ctx["deadline"][c])
        route.append(nxt)
        left.remove(nxt)
        here = nxt
    return route


def plan_trips(p, ctx, strategy_id, knobs) -> list:
    """Planning uses only information known before the day starts. Returns [(depot, [stops])]."""
    max_stops = int(knobs["max_stops"])
    dist, demand = ctx["dist"], ctx["demand"]
    trips = []
    for depot in range(ctx["n_depots"]):
        mine = [c for c in demand if ctx["home"][c] == depot]
        if strategy_id == "nearest":
            left = list(mine)
            while left:
                route, here, load = [], depot, 0
                while len(route) < max_stops:
                    fits = [c for c in left if load + demand[c] <= p.vehicle_capacity]
                    if not fits:
                        break
                    here = min(fits, key=lambda c: dist[here, c])
                    route.append(here)
                    load += demand[here]
                    left.remove(here)
                trips.append((depot, route))
        elif strategy_id == "deadline":
            group, load = [], 0
            for c in sorted(mine, key=ctx["deadline"].get):
                if group and (load + demand[c] > p.vehicle_capacity or len(group) >= max_stops):
                    trips.append((depot, _order_trip(group, depot, ctx, knobs["urgency"], p.speed_kmh)))
                    group, load = [], 0
                group.append(c)
                load += demand[c]
            if group:
                trips.append((depot, _order_trip(group, depot, ctx, knobs["urgency"], p.speed_kmh)))
        else:  # Clarke-Wright savings (parallel version)
            route_of = {c: [c] for c in mine}
            savings = sorted(((dist[depot, i] + dist[depot, j] - knobs["shape"] * dist[i, j], i, j)
                              for i in mine for j in mine if i < j), reverse=True)
            for s, i, j in savings:
                a, b = route_of[i], route_of[j]
                if s <= 0 or a is b or len(a) + len(b) > max_stops:
                    continue
                if sum(demand[c] for c in a + b) > p.vehicle_capacity:
                    continue
                if i not in (a[0], a[-1]) or j not in (b[0], b[-1]):
                    continue
                if a[-1] != i:
                    a.reverse()
                if b[0] != j:
                    b.reverse()
                a.extend(b)
                for c in b:
                    route_of[c] = a
            seen = []
            for r in route_of.values():
                if all(r is not other for other in seen):
                    seen.append(r)
            for r in seen:
                # drive the loop in the direction that reaches urgent stops sooner
                if ctx["deadline"][r[-1]] < ctx["deadline"][r[0]]:
                    r.reverse()
                trips.append((depot, r))
    trips.sort(key=lambda t: min(ctx["deadline"][c] for c in t[1]))
    return trips


class RoutingScenario(Scenario):
    id = "logistics.routing"
    name = "Delivery Route Optimization"
    description = "Vehicles load at warehouses and deliver to customers under deadlines and uncertain traffic."
    objective = "Minimise delivery cost and time while maximising on-time deliveries."
    Params = Params
    metrics = (
        MetricSpec("total_cost", "Cost incl. penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Operating cost", "$", converge=True, role="cost"),
        MetricSpec("completion_rate", "Delivery completion rate", "%", "max", role="completion"),
        MetricSpec("ontime_rate", "On-time delivery rate", "%", "max", converge=True, role="service"),
        MetricSpec("utilization", "Vehicle time utilisation", "%", "max", role="utilization"),
        MetricSpec("duration_h", "Time until fleet finishes", "h"),
        MetricSpec("distance_km", "Distance driven", "km"),
        MetricSpec("fuel_l", "Fuel used", "L"),
    )
    _stops = Knob(4, 30, 20, True, "Max stops per trip")
    strategies = (
        StrategySpec("nearest", "Nearest neighbour", "Always drive to the closest customer that still fits.",
                     {"max_stops": _stops}),
        StrategySpec("deadline", "Deadline first", "Group by earliest deadline, then sequence by urgency and distance.",
                     {"max_stops": Knob(4, 30, 8, True, "Max stops per trip"),
                      "urgency": Knob(0.0, 0.5, 0.1, False, "Deadline weight")}),
        StrategySpec("savings", "Clarke-Wright savings", "Merge trips that save the most distance.",
                     {"max_stops": _stops, "shape": Knob(0.4, 1.6, 1.0, False, "Savings shape factor")}),
    )
    presets = {"rush_hour": {"peak_congestion": 2.0, "traffic_uncertainty": 1.5},
               "demand_surge": {"orders": 1.4}, "fuel_spike": {"fuel_price": 1.5}}
    assumptions = [
        "Synthetic 40x40 km map generated from the seed; road distance is 1.3x straight-line distance.",
        "Stops, order sizes (1-8 units) and deadlines are fixed per experiment; traffic and unloading time vary per run.",
        "Travel time = distance / speed x rush-hour curve x city-wide, zonal and per-road median-1 lognormal factors.",
        "Unloading time is gamma distributed. Each trip loads 15 minutes at a dock; docks can queue.",
        "Fuel is 0.12 L/km, up to +30% with a full load and +35% per unit of excess congestion.",
        "Routes are planned in advance and not re-planned during the day. No driver breaks or breakdowns.",
        "Success: operating cost within budget, on-time rate at target and everything delivered. "
        "Critical failure: under 90% delivered or under 60% on time.",
    ]

    def prepare(self, params, rng):
        return prepare_world(params, rng)

    interventions = (
        Intervention("traffic", "Traffic level (x normal)", 0.5, 4, 2),
        Intervention("weather", "Bad weather severity", 0, 1, 0.6, "0 clear, 1 storm", effect="rain"),
        Intervention("vehicle_breakdown", "Disable vehicle number", 1, 30, 1, integer=True),
        Intervention("demand_surge", "Add rush orders", 1, MAX_SURGE_ORDERS // 2, 10, integer=True),
    )
    km_per_unit = network.ROAD_FACTOR
    order = 1
    preview = "grid"
    visuals = {'scenery': 'city', 'nodes': {'warehouse': {'shape': 'hall', 'color': '#3d8bff'}, 'customer': {'shape': 'beacon', 'color': '#e6eefc'}}, 'movers': {'vehicle': {'shape': 'truck', 'color': '#ffd60a', 'idle': 'stay'}}}
    constraints = ('budget', 'target_ontime', 'deadline_hours', 'max_shift_hours')
    example = 'delivery network with 20 vehicles, 5 warehouses and 500 orders with traffic congestion'
    keywords = ("deliver", "delivery", "route", "routing", "logistics network", "last mile")
    aliases = {"vehicles": ("delivery vehicles", "vehicles", "trucks", "vans"), "warehouses": ("warehouses", "depots"),
               "orders": ("customer orders", "new orders", "orders", "deliveries", "customers", "stops", "destinations"),
               "fuel_price": ("fuel price",), "budget": ("budget",),
               "vehicle_capacity": ("vehicle capacity", "capacity"), "deadline_hours": ("hour deadline", "deadline")}
    phrases = (
        (r"(heavy |bad )?traffic|congestion", {"params": {"peak_congestion": 1.1, "traffic_uncertainty": 0.55}}),
        (r"breakdowns?|break down", {"params": {"breakdown_probability": 0.15}}),
        (r"bad weather|storm|rain|snow", {"event": {"type": "weather", "value": 0.6, "at": 0.0}}),
        (r"demand (surge|spike|increase)|rush orders", {"event": {"type": "demand_surge", "value": 15, "at": 0.15}}),
    )

    def suggest(self, params, given):
        if "budget" in given or "orders" not in given and "vehicles" not in given:
            return {}
        budget = round(40 * params["orders"] + 100 * params["vehicles"], -2)
        return {"budget": (float(budget), "scaled to the number of orders and vehicles ($40 per order + $100 per vehicle)")}

    def duration(self, params):
        return params.max_shift_hours

    def sample_environment(self, p, ctx, rng):
        n = len(ctx["points"])
        traffic = network.sample_traffic(n, p.traffic_uncertainty, rng)
        traffic["service"] = rng.gamma(4.0, p.service_minutes / 60 / 4.0, n) if p.service_minutes else np.zeros(n)
        broken = rng.random(p.vehicles) < p.breakdown_probability
        traffic["breakdown_at"] = np.where(broken, rng.uniform(0.5, 6.0, p.vehicles), np.inf)
        return traffic

    def simulate(self, p, ctx, traffic, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)
        plan_key = (strategy_id, tuple(sorted(knobs.items())))
        if plan_key not in ctx["plans"]:
            ctx["plans"][plan_key] = plan_trips(p, ctx, strategy_id, knobs)
        pending = list(ctx["plans"][plan_key])
        nd, dist, zone = ctx["n_depots"], ctx["dist"], ctx["zones"]
        env = simpy.Environment()
        docks = [simpy.Resource(env, p.docks_per_warehouse) for _ in range(nd)]
        demand, deadline = dict(ctx["demand"]), dict(ctx["deadline"])
        surges = cond.of("demand_surge")
        waiting_for_surge = [len(surges)]
        surge_used = [0]
        disabled_at = {}
        for e in cond.of("vehicle_breakdown"):
            index = int(e["value"]) - 1
            disabled_at[index] = min(e["t"], disabled_at.get(index, np.inf))
        wake = [env.event()]
        on_trip = [0]  # vehicles out with a load; any of them could still hand stops back

        def wake_idle():
            wake[0].succeed()
            wake[0] = env.event()
        tally = {"delivered": 0, "ontime": 0, "fuel": 0.0, "km": 0.0, "wage_h": 0.0, "busy": 0.0, "used": 0,
                 "finish": 0.0}

        def name(i):
            return f"W{i + 1}" if i < nd else f"C{i - nd + 1}"

        def drive(vehicle, a, b, load):
            if a == b:
                return
            congestion = (network.rush_factor(SHIFT_START + env.now, p.peak_congestion) * traffic["day"]
                          * (traffic["zone"][zone[a]] + traffic["zone"][zone[b]]) / 2 * traffic["leg"][a, b])
            weather = cond.value("weather", env.now, 0.0)
            congestion *= cond.value("traffic", env.now, 1.0) * (1 + 0.8 * weather)
            hours = dist[a, b] / p.speed_kmh * congestion
            tally["km"] += dist[a, b]
            tally["fuel"] += dist[a, b] * 0.12 * (1 + 0.3 * load / p.vehicle_capacity) \
                * (1 + 0.35 * max(0.0, congestion - 1))
            if rec:
                rec.move(vehicle, "vehicle", name(a), name(b), env.now, env.now + hours, congestion)
            yield env.timeout(hours)

        def fail_time(index):
            return min(float(traffic["breakdown_at"][index]), disabled_at.get(index, np.inf))

        def surge(event):
            """New rush orders appear mid-day; each gets a deadline relative to when it arrived."""
            yield env.timeout(event["t"])
            new = ctx["surge"][surge_used[0]:surge_used[0] + int(event["value"])]
            surge_used[0] += len(new)
            by_depot = {}
            for c, units, slack in new:
                demand[c], deadline[c] = units, env.now + slack
                by_depot.setdefault(ctx["home"][c], []).append(c)
            for depot, stops in by_depot.items():
                trip, load = [], 0
                for c in stops:
                    if trip and load + demand[c] > p.vehicle_capacity:
                        pending.insert(0, (depot, trip))
                        trip, load = [], 0
                    trip.append(c)
                    load += demand[c]
                pending.insert(0, (depot, trip))
            waiting_for_surge[0] -= 1
            if rec:
                rec.event(env.now, f"{len(new)} rush orders received", None, "warn")
            wake_idle()

        def vehicle(index):
            vid, here, used, worked_until = f"V{index + 1}", index % nd, False, 0.0
            while env.now < p.max_shift_hours and env.now < fail_time(index):
                if not pending:
                    if not waiting_for_surge[0] and not on_trip[0]:
                        break
                    yield wake[0] | env.timeout(p.max_shift_hours - env.now)
                    continue
                # next most urgent trip, preferring one at the current warehouse if equally urgent
                trip = next((t for t in pending[:nd] if t[0] == here), pending[0])
                pending.remove(trip)
                on_trip[0] += 1
                depot, stops = trip
                used = True
                load = sum(demand[c] for c in stops)
                assert load <= p.vehicle_capacity, "planner exceeded vehicle capacity"
                yield env.process(drive(vid, here, depot, 0))
                here = depot
                with docks[depot].request() as dock:
                    yield dock
                    yield env.timeout(0.25)
                for position, c in enumerate(stops):
                    if env.now >= fail_time(index):
                        pending.insert(0, (depot, stops[position:]))  # another vehicle must reload these
                        wake_idle()
                        break
                    yield env.process(drive(vid, here, c, load))
                    here = c
                    if env.now > p.max_shift_hours:
                        break  # shift is over: the rest of this load is undelivered
                    tally["delivered"] += 1
                    on_time = env.now <= deadline[c]
                    tally["ontime"] += on_time
                    if rec:
                        rec.event(env.now, f"{vid} delivered {name(c)}" + ("" if on_time else " LATE"),
                                  name(c), "info" if on_time else "warn")
                    yield env.timeout(traffic["service"][c] * (1 + 0.3 * cond.value("weather", env.now, 0.0)))
                    load -= demand[c]
                worked_until = env.now
                if env.now < fail_time(index):
                    yield env.process(drive(vid, here, depot, load))
                    here = depot
                    worked_until = env.now
                on_trip[0] -= 1
                if not on_trip[0] and not pending:
                    wake_idle()  # nothing can come back now, so waiting vehicles may finish
            if env.now >= fail_time(index) and rec:
                rec.event(env.now, f"{vid} broke down and is out of service", name(here), "bad")
                rec.status(vid, env.now, "Broken down")
            if used:
                tally["used"] += 1
                tally["busy"] += worked_until
                tally["finish"] = max(tally["finish"], worked_until)

        for event in surges:
            env.process(surge(event))
        for i in range(p.vehicles):
            env.process(vehicle(i))
        env.run()

        total = len(demand)
        undelivered = total - tally["delivered"]
        late = tally["delivered"] - tally["ontime"]
        operating = tally["fuel"] * p.fuel_price + tally["busy"] * p.driver_wage + tally["used"] * p.vehicle_day_cost
        completion, ontime = tally["delivered"] / total, tally["ontime"] / total
        if rec:
            shown = set(range(nd)) | set(demand)
            for i, (x, y) in enumerate(ctx["points"]):
                if i in shown:
                    rec.node(name(i), x, y, "warehouse" if i < nd else "customer")
            used_edges = {tuple(sorted((s["from"], s["to"]))): s["congestion"]
                          for m in rec.movers.values() for s in m["segments"]}
            for (a, b), congestion in used_edges.items():
                rec.edge(a, b, congestion)
        return {
            "total_cost": operating + late * p.late_penalty + undelivered * p.undelivered_penalty,
            "operating_cost": operating, "completion_rate": completion, "ontime_rate": ontime,
            "utilization": min(1.0, tally["busy"] / (p.vehicles * p.max_shift_hours)),
            "duration_h": tally["finish"], "distance_km": tally["km"], "fuel_l": tally["fuel"],
            "success": float(operating <= p.budget and ontime >= p.target_ontime and undelivered == 0),
            "failure": float(completion < 0.9 or ontime < 0.6),
        }
