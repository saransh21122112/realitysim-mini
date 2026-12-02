"""Scenario B: single-warehouse inventory with replenishment, storage limit and picking capacity."""
import numpy as np
import simpy
from pydantic import Field, model_validator

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)

WEEKDAY = np.array([1.1, 1.05, 1.0, 1.0, 1.15, 0.85, 0.85])


class Params(ScenarioParams):
    horizon_days: int = Field(90, ge=14, le=365, title="Horizon (days)")
    orders_per_day: float = Field(40, ge=1, le=2000, title="Incoming orders per day")
    units_per_order: float = Field(3.0, ge=1, le=50, title="Mean units per order")
    demand_volatility: float = Field(0.25, ge=0, le=1, title="Demand fluctuation")
    initial_inventory: int = Field(900, ge=0, le=1_000_000, title="Initial inventory (units)")
    storage_capacity: int = Field(1800, ge=10, le=1_000_000, title="Storage capacity (units)")
    lead_time_days: float = Field(4.0, ge=1, le=60, title="Mean replenishment lead time (days)")
    lead_time_cv: float = Field(0.3, ge=0, le=1, title="Lead-time variability")
    pickers: int = Field(4, ge=1, le=200, title="Pickers")
    orders_per_picker_day: float = Field(14, ge=1, le=500, title="Orders per picker per day")
    holding_cost: float = Field(0.15, ge=0, le=100, title="Holding cost (per unit per day)")
    shortage_cost: float = Field(8.0, ge=0, le=1000, title="Shortage cost (per lost unit)")
    order_cost: float = Field(150, ge=1, le=100_000, title="Fixed cost per replenishment")
    overflow_cost: float = Field(2.0, ge=0, le=1000, title="Cost per unit rejected (no space)")
    picker_day_cost: float = Field(140, ge=0, le=2000, title="Picker cost per day")
    budget: float = Field(75_000, ge=0, le=1e9, title="Operating budget (horizon)")
    target_fill_rate: float = Field(0.95, ge=0, le=1, title="Target fill rate")

    @model_validator(mode="after")
    def feasible(self):
        if self.initial_inventory > self.storage_capacity:
            raise ValueError("initial_inventory cannot exceed storage_capacity")
        if self.orders_per_day * self.units_per_order > self.storage_capacity:
            raise ValueError("storage_capacity is below one day of mean demand")
        return self


def policy_numbers(p, knobs) -> tuple[float, float, float]:
    """Mean daily demand, and the demand SD over (review + lead time) used for safety stock."""
    d = p.orders_per_day * p.units_per_order
    # Poisson order/unit noise plus multiplicative day-to-day volatility
    var_d = p.orders_per_day * p.units_per_order ** 2 + (d * p.demand_volatility) ** 2
    var_l = (p.lead_time_days * p.lead_time_cv) ** 2
    return d, var_d, var_l


class WarehouseScenario(Scenario):
    id = "logistics.warehouse"
    name = "Warehouse Management"
    description = "Stock a warehouse against fluctuating orders, uncertain lead times and limited space and pickers."
    objective = "Optimise inventory levels and reduce storage and shortage costs."
    Params = Params
    time_unit = "days"
    metrics = (
        MetricSpec("total_cost", "Cost incl. shortage penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Operating cost", "$", role="cost"),
        MetricSpec("order_completion", "Orders picked on the day received", "%", "max", role="completion"),
        MetricSpec("fill_rate", "Fill rate (units served)", "%", "max", converge=True, role="service"),
        MetricSpec("utilization", "Average storage utilisation", "%", "max", role="utilization"),
        MetricSpec("stockout", "Probability of any stockout", "", kind="proportion", converge=True),
        MetricSpec("stockout_days", "Days with a stockout", "days"),
        MetricSpec("overflow_units", "Units rejected for lack of space", "units"),
    )
    strategies = (
        StrategySpec("s_S", "(s, S) min-max", "When stock position falls to s, order up to S.",
                     {"z": Knob(0.0, 3.5, 1.65, False, "Safety factor"),
                      "cover_days": Knob(1, 20, 6, False, "Days of demand between s and S")}),
        StrategySpec("periodic", "Periodic review", "Every R days, order up to a target level.",
                     {"z": Knob(0.0, 3.5, 1.65, False, "Safety factor"),
                      "review_days": Knob(1, 21, 7, True, "Review interval (days)")}),
        StrategySpec("eoq", "EOQ + safety stock", "Order the economic order quantity at the reorder point.",
                     {"z": Knob(0.0, 3.5, 1.65, False, "Safety factor"),
                      "q_scale": Knob(0.5, 2.5, 1.0, False, "EOQ multiplier")}),
    )
    presets = {"peak_season": {"orders_per_day": 1.3, "demand_volatility": 1.5},
               "slow_suppliers": {"lead_time_days": 1.75, "lead_time_cv": 1.5}}
    assumptions = [
        "Daily orders are Poisson with a weekday pattern and a median-1 lognormal shock; extra units per order are Poisson.",
        "Unmet units are lost sales, not backorders.",
        "Lead time is gamma distributed and drawn per replenishment, so deliveries can cross.",
        "Goods arriving beyond storage capacity are rejected and charged an overflow cost; stock never exceeds capacity.",
        "Picking is a daily capacity (pickers x orders per picker) with a carry-over queue. It affects the "
        "same-day completion metric, not stock.",
        "Policies know the mean demand and variability settings, i.e. an idealised forecast. Product cost is excluded.",
        "Success: fill rate at target and operating cost within budget. Critical failure: fill rate under 80%.",
    ]

    interventions = (
        Intervention("demand", "Customer demand (x normal)", 0.2, 4, 1.4),
        Intervention("inventory_loss", "Write off share of current stock", 0, 1, 0.5),
        Intervention("supplier_delay", "Replenishment lead time (x normal)", 0.5, 5, 2),
        Intervention("picker_shortage", "Share of pickers absent", 0, 0.9, 0.4),
    )
    order = 2
    preview = "shelves"
    visuals = {'scenery': 'none', 'nodes': {'warehouse': {'shape': 'hall', 'color': '#3d8bff'}, 'supplier': {'shape': 'towers', 'color': '#a67cff'}, 'facility': {'shape': 'block', 'color': '#22c1b5'}, 'customer': {'shape': 'block', 'color': '#22c1b5'}}, 'movers': {'flow': {'shape': 'truck', 'color': '#ffd60a', 'idle': 'hide'}, 'shipment': {'shape': 'packet', 'color': '#ff5fd2', 'idle': 'hide'}}, 'props': [
        {'type': 'racks', 'label': 'Stock on shelves', 'gauge': 'Inventory', 'unit': 'box', 'at': 'WH', 'offset': [0, 7], 'color': '#3d8bff'},
        {'type': 'line', 'label': 'Orders waiting to be picked', 'gauge': 'Picking backlog', 'unit': 'parcel', 'at': 'PICK', 'offset': [1, 7], 'color': '#ff5fd2'},
    ]}
    constraints = ('budget', 'target_fill_rate', 'storage_capacity')
    example = 'warehouse with 100 orders per day and 6 pickers'
    keywords = ("warehouse management", "warehouse with", "warehouse simulation", "inventory", "stockout", "replenishment", "storage", "picking")
    aliases = {"orders_per_day": ("orders per day", "orders a day", "daily orders"), "pickers": ("pickers",),
               "storage_capacity": ("storage capacity", "units of storage"), "budget": ("budget",),
               "initial_inventory": ("units in stock", "initial inventory"),
               "lead_time_days": ("day lead time", "lead time"), "horizon_days": ("days",)}
    phrases = (
        (r"demand (surge|spike|increase)|peak season", {"event": {"type": "demand", "value": 1.4, "at": 0.3}}),
        (r"(slow|late|delayed) (suppliers?|deliveries)|supplier delays?", {"params": {"lead_time_days": 7, "lead_time_cv": 0.5}}),
        (r"(volatile|fluctuating) demand|demand fluctuations?", {"params": {"demand_volatility": 0.5}}),
    )

    def duration(self, params):
        return params.horizon_days

    def sample_environment(self, p, ctx, rng):
        h, v = p.horizon_days, p.demand_volatility
        rate = p.orders_per_day * WEEKDAY[np.arange(h) % 7] * rng.lognormal(-v * v / 2, v, h)
        orders = rng.poisson(rate)
        units = orders + rng.poisson(orders * (p.units_per_order - 1))
        # lead_times[k] belongs to the k-th replenishment, whichever day a strategy places it
        if p.lead_time_cv > 0:
            shape = 1 / p.lead_time_cv ** 2
            lead = rng.gamma(shape, p.lead_time_days / shape, h)
        else:
            lead = np.full(h, p.lead_time_days)
        return {"orders": orders.tolist(), "units": units.tolist(), "lead": np.maximum(1.0, lead).tolist()}

    def simulate(self, p, ctx, w, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)
        env = simpy.Environment()
        d, var_d, var_l = policy_numbers(p, knobs)
        review = int(knobs.get("review_days", 1))
        cover = p.lead_time_days + (review if strategy_id == "periodic" else 0)
        reorder_point = d * cover + knobs["z"] * np.sqrt(cover * var_d + d * d * var_l)
        eoq = np.sqrt(2 * d * p.order_cost / max(p.holding_cost, 1e-6))
        s = {"stock": p.initial_inventory, "on_order": 0, "replenishments": 0, "served": 0, "lost": 0,
             "overflow": 0, "holding": 0.0, "stock_sum": 0.0, "stockout_days": 0, "backlog": 0.0,
             "same_day": 0.0, "demand_total": 0, "order_total": 0}
        if rec:
            for nid, x, kind, label in (("SUP", 4, "supplier", "Supplier"), ("WH", 20, "warehouse", "Warehouse"),
                                        ("PICK", 30, "facility", "Picking"), ("CUST", 38, "customer", "Customers")):
                rec.node(nid, x, 20, kind, label)
            for a, b in (("SUP", "WH"), ("WH", "PICK"), ("PICK", "CUST")):
                rec.edge(a, b)

        def delivery(qty, lead, number):
            if rec:
                rec.move(f"PO{number}", "shipment", "SUP", "WH", env.now, env.now + lead)
            yield env.timeout(lead)
            accepted = min(qty, p.storage_capacity - s["stock"])
            s["stock"] += accepted
            s["on_order"] -= qty
            s["overflow"] += qty - accepted
            if rec:
                rec.event(env.now, f"Received {accepted:,} units" +
                          (f", rejected {qty - accepted:,}" if accepted < qty else ""), "WH",
                          "warn" if accepted < qty else "info")

        def operations():
            for day in range(p.horizon_days):
                surge = cond.value("demand", day, 1.0)
                demand, orders = int(round(w["units"][day] * surge)), int(round(w["orders"][day] * surge))
                s["demand_total"] += demand
                s["order_total"] += orders
                served = min(demand, s["stock"])
                s["stock"] -= served
                s["served"] += served
                s["lost"] += demand - served
                if served < demand:
                    s["stockout_days"] += 1
                    if rec:
                        rec.event(env.now, f"Stockout: {demand - served:,} units lost", "WH", "bad")
                capacity = max(1.0, p.pickers * (1 - cond.value("picker_shortage", day, 0.0))
                               * p.orders_per_picker_day)
                carried = min(s["backlog"], capacity)
                today = min(orders, capacity - carried)
                s["same_day"] += today
                s["backlog"] += orders - carried - today
                if rec and orders:
                    rec.move(f"OUT{day % 6}", "flow", "PICK", "CUST", env.now + 0.2, env.now + 0.9,
                             1 + min(1.0, s["backlog"] / capacity))

                position = s["stock"] + s["on_order"]
                qty = 0
                if strategy_id == "s_S" and position <= reorder_point:
                    qty = reorder_point + knobs["cover_days"] * d - position
                elif strategy_id == "periodic" and day % review == 0:
                    qty = reorder_point - position
                elif strategy_id == "eoq" and position <= reorder_point:
                    q = eoq * knobs["q_scale"]
                    qty = q * max(1, np.ceil((reorder_point - position) / q))
                qty = int(max(0, round(qty)))
                if qty:
                    lead = w["lead"][s["replenishments"]] * cond.value("supplier_delay", day, 1.0)
                    s["replenishments"] += 1
                    s["on_order"] += qty
                    env.process(delivery(qty, lead, s["replenishments"]))
                s["holding"] += s["stock"] * p.holding_cost
                s["stock_sum"] += s["stock"]
                if rec:
                    rec.gauge("Inventory", env.now, s["stock"], p.storage_capacity, "WH", low=0.05)
                    rec.gauge("Picking backlog", env.now, s["backlog"], max(capacity * 3, 1), "PICK")
                yield env.timeout(1)

        def stock_loss(event):
            yield env.timeout(event["t"])
            lost = int(s["stock"] * event["value"])
            s["stock"] -= lost
            if rec:
                rec.event(env.now, f"{lost:,} units of stock written off", "WH", "bad")

        for event in cond.of("inventory_loss"):
            env.process(stock_loss(event))
        env.process(operations())
        env.run(until=p.horizon_days)

        operating = (s["holding"] + s["replenishments"] * p.order_cost + s["overflow"] * p.overflow_cost
                     + p.pickers * p.picker_day_cost * p.horizon_days)
        demand_total, order_total = s["demand_total"], s["order_total"]
        fill = s["served"] / demand_total if demand_total else 1.0
        return {
            "total_cost": operating + s["lost"] * p.shortage_cost, "operating_cost": operating,
            "order_completion": s["same_day"] / order_total if order_total else 1.0, "fill_rate": fill,
            "utilization": s["stock_sum"] / p.horizon_days / p.storage_capacity,
            "stockout": float(s["stockout_days"] > 0), "stockout_days": s["stockout_days"],
            "overflow_units": s["overflow"],
            "success": float(fill >= p.target_fill_rate and operating <= p.budget),
            "failure": float(fill < 0.8),
        }
