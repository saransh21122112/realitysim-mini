"""Scenario C: supplier outages, transport delays, material shortages and demand spikes."""
import numpy as np
import simpy
from pydantic import Field

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)


class Params(ScenarioParams):
    horizon_days: int = Field(180, ge=30, le=365, title="Horizon (days)")
    daily_demand: float = Field(100, ge=1, le=100_000, title="Mean daily demand (units)")
    demand_volatility: float = Field(0.2, ge=0, le=1, title="Demand fluctuation")
    spike_probability: float = Field(0.02, ge=0, le=0.5, title="Unexpected demand spike chance per day")
    spike_multiplier: float = Field(2.0, ge=1, le=6, title="Demand spike multiplier")
    primary_mtbf_days: float = Field(90, ge=10, le=3650, title="Primary supplier: mean days between failures")
    primary_outage_days: float = Field(14, ge=1, le=180, title="Primary supplier: mean outage (days)")
    primary_lead_days: int = Field(6, ge=1, le=60, title="Primary lead time (days)")
    backup_lead_days: int = Field(9, ge=1, le=60, title="Alternative supplier lead time (days)")
    backup_premium: float = Field(0.2, ge=0, le=3, title="Alternative supplier price premium")
    backup_capacity: float = Field(0.9, ge=0.1, le=3, title="Alternative capacity (x mean demand)")
    regional_event_probability: float = Field(0.002, ge=0, le=0.05, title="Regional event (hits both) chance/day")
    delay_probability: float = Field(0.1, ge=0, le=1, title="Shipment delay probability")
    delay_days: float = Field(5, ge=0, le=60, title="Mean transport delay (days)")
    shortage_probability: float = Field(0.01, ge=0, le=0.2, title="Material shortage onset chance/day")
    unit_cost: float = Field(10, ge=0, le=10_000, title="Unit purchase cost")
    holding_cost: float = Field(0.05, ge=0, le=100, title="Holding cost (per unit per day)")
    shortage_cost: float = Field(15, ge=0, le=10_000, title="Shortage cost (per lost unit)")
    budget: float = Field(215_000, ge=0, le=1e10, title="Operating budget (horizon)")
    target_fill_rate: float = Field(0.95, ge=0, le=1, title="Target fill rate")


def outage_timeline(days, mtbf, mean_outage, rng) -> np.ndarray:
    """Two-state Markov up/down process, one boolean per day (True = operating)."""
    up, state, out = rng.random(days), True, np.empty(days, bool)
    for t in range(days):
        if state and up[t] < 1 / mtbf:
            state = False
        elif not state and up[t] < 1 / mean_outage:
            state = True
        out[t] = state
    return out


class SupplyChainScenario(Scenario):
    id = "logistics.supply_chain"
    name = "Supply Chain Disruption"
    description = "Keep serving demand while suppliers fail, shipments slip and materials run short."
    objective = "Identify the most resilient supply chain strategy at acceptable cost."
    Params = Params
    time_unit = "days"
    metrics = (
        MetricSpec("total_cost", "Cost incl. shortage penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Operating cost", "$", role="cost"),
        MetricSpec("service_days", "Days with all demand met", "%", "max", role="completion"),
        MetricSpec("fill_rate", "Fill rate (units served)", "%", "max", converge=True, role="service"),
        MetricSpec("utilization", "Supplier capacity utilisation", "%", "max", role="utilization"),
        MetricSpec("longest_outage", "Longest stockout streak (time to recover)", "days"),
        MetricSpec("backup_share", "Volume bought from alternative", "%"),
    )
    _cover = Knob(0, 25, 4, False, "Safety stock (days of demand)")
    strategies = (
        StrategySpec("single", "Single source", "Buy only from the primary supplier.", {"cover_days": _cover}),
        StrategySpec("dual", "Dual source", "Split every order between both suppliers.",
                     {"cover_days": _cover, "primary_share": Knob(0.4, 0.95, 0.7, False, "Primary share")}),
        StrategySpec("buffer", "Single source + large buffer", "One supplier, protected by extra inventory.",
                     {"cover_days": Knob(5, 45, 18, False, "Safety stock (days of demand)")}),
        StrategySpec("reactive", "Reactive backup (recovery)",
                     "Switch to the alternative after detecting a primary outage; switch back on recovery.",
                     {"cover_days": _cover, "detect_days": Knob(1, 7, 2, True, "Detection delay (days)"),
                      "surge": Knob(1.0, 2.0, 1.4, False, "Recovery order multiplier")}),
    )
    presets = {"fragile_supplier": {"primary_mtbf_days": 0.5, "primary_outage_days": 1.8},
               "port_congestion": {"delay_probability": 3.0, "delay_days": 1.8},
               "volatile_market": {"spike_probability": 3.0, "demand_volatility": 1.6}}
    assumptions = [
        "Each supplier is a two-state up/down Markov process with geometric durations; the alternative fails half "
        "as often. Regional events take both down at once.",
        "Material shortages cut the primary supplier's daily capacity to 40% for a geometric period (mean 10 days).",
        "Primary capacity is 1.5x mean demand. A down supplier accepts no new orders; shipments in transit still arrive.",
        "Transport delays are independent per supplier per order day, with exponential extra time.",
        "Orders follow a daily order-up-to rule. Unmet demand is lost. Start stock covers lead time plus safety days.",
        "Purchase cost is charged on shipment, including stock left at the horizon.",
        "Success: fill rate at target within budget. Critical failure: fill rate under 80% or 14+ stockout days in a row.",
    ]

    interventions = (
        Intervention("supplier_outage", "Fail supplier for 14 days (1 primary, 2 alternative)", 1, 2, 1, integer=True),
        Intervention("demand", "Customer demand (x normal)", 0.2, 4, 1.4),
        Intervention("transport_delay", "Extra transport delay (days)", 0, 30, 5),
        Intervention("material_shortage", "Primary material shortage (share of capacity lost)", 0, 1, 0.6),
    )
    order = 3
    preview = "network"
    visuals = {'scenery': 'none', 'nodes': {'warehouse': {'shape': 'hall', 'color': '#3d8bff'}, 'supplier': {'shape': 'towers', 'color': '#a67cff'}, 'facility': {'shape': 'block', 'color': '#22c1b5'}, 'customer': {'shape': 'block', 'color': '#22c1b5'}}, 'movers': {'flow': {'shape': 'truck', 'color': '#ffd60a', 'idle': 'hide'}, 'shipment': {'shape': 'packet', 'color': '#ff5fd2', 'idle': 'hide'}}, 'props': [
        {'type': 'racks', 'label': 'Distribution centre stock', 'gauge': 'Inventory', 'unit': 'box', 'at': 'PLANT', 'offset': [0, 8], 'color': '#3d8bff'},
    ]}
    constraints = ('budget', 'target_fill_rate')
    example = 'supply chain with supplier failures and port delays'
    keywords = ("supply chain", "supplier", "disruption", "shortage", "resilien", "sourcing")
    aliases = {"daily_demand": ("units per day", "daily demand"), "budget": ("budget",),
               "primary_lead_days": ("day lead time",), "horizon_days": ("days",)}
    phrases = (
        (r"supplier (failures?|outages?)|suppliers? fails?|unreliable supplier", {"params": {"primary_mtbf_days": 50, "primary_outage_days": 21}}),
        (r"(transport(ation)?|shipping|port) (delays?|congestion)", {"params": {"delay_probability": 0.3, "delay_days": 8}}),
        (r"(material )?shortages?", {"params": {"shortage_probability": 0.03}}),
        (r"unexpected demand|demand (surge|spikes?|increase)", {"params": {"spike_probability": 0.06}}),
    )

    def duration(self, params):
        return params.horizon_days

    def sample_environment(self, p, ctx, rng):
        h, v = p.horizon_days, p.demand_volatility
        demand = p.daily_demand * rng.lognormal(-v * v / 2, v, h)
        demand = demand * np.where(rng.random(h) < p.spike_probability, p.spike_multiplier, 1.0)
        regional = outage_timeline(h, 1 / max(p.regional_event_probability, 1e-12), 7, rng)
        primary = outage_timeline(h, p.primary_mtbf_days, p.primary_outage_days, rng) & regional
        backup = outage_timeline(h, 2 * p.primary_mtbf_days, p.primary_outage_days, rng) & regional
        material = outage_timeline(h, 1 / max(p.shortage_probability, 1e-12), 10, rng)
        delay = np.where(rng.random((2, h)) < p.delay_probability, rng.exponential(1.0, (2, h)) * p.delay_days, 0)
        return {"demand": np.rint(demand).tolist(), "up": [primary.tolist(), backup.tolist()],
                "capacity_factor": np.where(material, 1.0, 0.4).tolist(), "delay": delay.tolist()}

    def simulate(self, p, ctx, w, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)
        env = simpy.Environment()
        d = p.daily_demand
        leads = (p.primary_lead_days, p.backup_lead_days)
        s = {"stock": d * (p.primary_lead_days + knobs["cover_days"]), "pipeline": 0.0, "served": 0.0,
             "lost": 0.0, "bought": [0.0, 0.0], "capacity": 0.0, "holding": 0.0, "streak": 0, "longest": 0,
             "ok_days": 0, "down_for": 0, "ship": 0, "demand_total": 0.0}
        s["pipeline"] = d * p.primary_lead_days
        names = ("SUP_A", "SUP_B")
        if rec:
            for nid, x, y, kind, label in (("SUP_A", 5, 29, "supplier", "Primary supplier"),
                                           ("SUP_B", 5, 11, "supplier", "Alternative supplier"),
                                           ("PLANT", 22, 20, "warehouse", "Distribution centre"),
                                           ("MKT", 37, 20, "customer", "Market")):
                rec.node(nid, x, y, kind, label)
            for a, b in (("SUP_A", "PLANT"), ("SUP_B", "PLANT"), ("PLANT", "MKT")):
                rec.edge(a, b)

        def shipment(qty, lead, delay, source):
            if rec:
                s["ship"] += 1
                rec.move(f"S{source}-{s['ship']}", "shipment", names[source], "PLANT", env.now,
                         env.now + lead + delay, 1 + delay / lead)
            yield env.timeout(lead + delay)
            s["stock"] += qty
            s["pipeline"] -= qty

        def pipeline_seed():
            # orders already in transit when the horizon starts: one day of demand arriving each day
            for _ in range(p.primary_lead_days):
                yield env.timeout(1)
                s["stock"] += d
                s["pipeline"] -= d

        def operations():
            was_up = [True, True]
            for day in range(p.horizon_days):
                up = [w["up"][0][day], w["up"][1][day]]
                for event in cond.of("supplier_outage"):  # forced 14-day outage of the chosen supplier
                    if event["t"] <= day < event["t"] + 14:
                        up[event["value"] - 1] = False
                if rec:
                    for i in (0, 1):
                        if up[i] != was_up[i]:
                            rec.event(env.now, f"{('Primary', 'Alternative')[i]} supplier {'recovered' if up[i] else 'FAILED'}", names[i],
                                      "info" if up[i] else "bad")
                was_up = list(up)
                s["down_for"] = 0 if up[0] else s["down_for"] + 1
                demand = w["demand"][day] * cond.value("demand", day, 1.0)
                s["demand_total"] += demand
                served = min(demand, s["stock"])
                s["stock"] -= served
                s["served"] += served
                s["lost"] += demand - served
                if served < demand - 1e-9:
                    s["streak"] += 1
                    s["longest"] = max(s["longest"], s["streak"])
                else:
                    s["streak"] = 0
                    s["ok_days"] += 1
                if rec and served:
                    rec.move(f"OUT{day % 5}", "flow", "PLANT", "MKT", env.now + 0.1, env.now + 0.9)

                switched = strategy_id == "reactive" and s["down_for"] >= knobs.get("detect_days", 99)
                lead = leads[1] if switched else leads[0]
                gap = d * (lead + 1 + knobs["cover_days"]) - s["stock"] - s["pipeline"]
                if gap > 0:
                    if strategy_id == "dual":
                        share = knobs["primary_share"]
                        wanted = [gap * share, gap * (1 - share)]
                        # route volume to the surviving supplier when one is down
                        if not up[0]:
                            wanted = [0, gap]
                        elif not up[1]:
                            wanted = [gap, 0]
                    elif switched:
                        wanted = [0, gap * knobs["surge"]]
                    else:
                        wanted = [gap, 0]
                    limits = (1.5 * d * min(w["capacity_factor"][day], 1 - cond.value("material_shortage", day, 0.0)),
                              p.backup_capacity * d)
                    for i in (0, 1):
                        qty = min(wanted[i], limits[i]) if up[i] else 0
                        if qty > 1e-9:
                            s["pipeline"] += qty
                            s["bought"][i] += qty
                            s["capacity"] += limits[i]
                            env.process(shipment(qty, leads[i], w["delay"][i][day] + cond.value("transport_delay", day, 0.0), i))
                s["holding"] += s["stock"] * p.holding_cost
                if rec:
                    rec.gauge("Inventory", env.now, s["stock"], d * 50, "PLANT", low=0.05)
                yield env.timeout(1)

        env.process(pipeline_seed())
        env.process(operations())
        env.run(until=p.horizon_days)

        operating = s["holding"] + p.unit_cost * (s["bought"][0] + s["bought"][1] * (1 + p.backup_premium))
        total_demand = s["demand_total"]
        fill = s["served"] / total_demand if total_demand else 1.0
        bought = sum(s["bought"])
        return {
            "total_cost": operating + s["lost"] * p.shortage_cost, "operating_cost": operating,
            "service_days": s["ok_days"] / p.horizon_days, "fill_rate": fill,
            "utilization": bought / s["capacity"] if s["capacity"] else 0.0,
            "longest_outage": s["longest"], "backup_share": s["bought"][1] / bought if bought else 0.0,
            "success": float(fill >= p.target_fill_rate and operating <= p.budget),
            "failure": float(fill < 0.8 or s["longest"] >= 14),
        }
