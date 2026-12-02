"""Scenario E: demand forecasting methods, each judged by the inventory outcomes it produces."""
import numpy as np
from pydantic import Field, field_validator

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)
from simulation_engine.scenario_generator import EVAL, rng_for

SEASON = 7


class Params(ScenarioParams):
    history_days: int = Field(364, ge=56, le=1460, title="Synthetic history length (days)")
    forecast_days: int = Field(90, ge=14, le=365, title="Forecast horizon (days)")
    base_demand: float = Field(200, ge=1, le=100_000, title="Base daily demand")
    annual_trend: float = Field(0.1, ge=-0.5, le=1, title="Yearly demand trend")
    weekly_amplitude: float = Field(0.2, ge=0, le=0.8, title="Weekly seasonality")
    annual_amplitude: float = Field(0.15, ge=0, le=0.8, title="Annual seasonality")
    noise: float = Field(0.12, ge=0, le=0.8, title="Day-to-day noise")
    autocorrelation: float = Field(0.5, ge=0, le=0.95, title="Noise persistence")
    market_uncertainty: float = Field(0.1, ge=0, le=0.6, title="Market uncertainty (future level drift)")
    lead_time_days: int = Field(5, ge=1, le=30, title="Replenishment lead time (days)")
    review_days: int = Field(7, ge=1, le=30, title="Order review interval (days)")
    storage_capacity: float = Field(6000, ge=1, le=1e8, title="Storage capacity (units)")
    holding_cost: float = Field(0.1, ge=0, le=100, title="Holding cost (per unit per day)")
    shortage_cost: float = Field(6, ge=0, le=10_000, title="Shortage cost (per lost unit)")
    order_cost: float = Field(200, ge=0, le=100_000, title="Fixed cost per order")
    budget: float = Field(25_000, ge=0, le=1e10, title="Inventory budget (horizon)")
    target_fill_rate: float = Field(0.95, ge=0, le=1, title="Target fill rate")
    history_csv: list[float] | None = Field(None, title="Your own daily demand history (optional)",
                                            min_length=56, max_length=3650)

    @field_validator("history_csv")
    @classmethod
    def non_negative(cls, v):
        if v is not None and (min(v) < 0 or max(v) > 1e8 or sum(v) == 0):
            raise ValueError("history values must be between 0 and 1e8 and not all zero")
        return v


def design(t, weekly_only: bool):
    cols = [np.ones_like(t, float), t / 365.0] + [(t % SEASON == k).astype(float) for k in range(1, SEASON)]
    if not weekly_only:
        cols += [np.sin(2 * np.pi * t / 365), np.cos(2 * np.pi * t / 365)]
    return np.column_stack(cols)


def fit_process(history: np.ndarray) -> dict:
    """OLS on trend + weekday (+ annual wave if 2+ years), AR(1) residuals, relative to the fitted level."""
    t = np.arange(len(history))
    weekly_only = len(history) < 730
    x = design(t, weekly_only)
    coef = np.linalg.lstsq(x, history, rcond=None)[0]
    fitted = np.maximum(x @ coef, 1e-6)
    resid = history / fitted - 1
    rho = float(np.clip(np.corrcoef(resid[:-1], resid[1:])[0, 1], 0, 0.95)) if resid.std() > 0 else 0.0
    return {"coef": coef, "weekly_only": weekly_only, "rho": rho, "sd": float(resid.std())}


def forecast(strategy_id, knobs, series: list, horizon: int, state=None):
    """Forecast the next `horizon` days from `series` (list of floats). Returns an array."""
    if strategy_id == "moving_average":
        window = series[-int(knobs["window"]):]
        return np.full(horizon, sum(window) / len(window))
    level, trend, season, n = state
    if strategy_id == "exp_smoothing":
        return np.full(horizon, level)
    steps = np.arange(1, horizon + 1)
    return np.maximum(0, level + steps * trend + np.array([season[(n + h - 1) % SEASON] for h in steps]))


def initial_state(series):
    first, second = np.mean(series[:SEASON]), np.mean(series[SEASON:2 * SEASON])
    return [float(first), float(second - first) / SEASON, [float(v - first) for v in series[:SEASON]], 0]


def update(strategy_id, knobs, state, y):
    """One-step recursive update for exponential smoothing / additive Holt-Winters."""
    level, trend, season, n = state
    if strategy_id == "exp_smoothing":
        state[0] = level + knobs["alpha"] * (y - level)
    elif strategy_id == "holt_winters":
        a, b, g = knobs["alpha"], knobs["beta"], knobs["gamma"]
        i = n % SEASON
        new_level = a * (y - season[i]) + (1 - a) * (level + trend)
        state[1] = b * (new_level - level) + (1 - b) * trend
        season[i] = g * (y - new_level) + (1 - g) * season[i]
        state[0] = new_level
    state[3] = n + 1


def warm_up(strategy_id, knobs, series):
    state = initial_state(series)
    errors = []
    for i, y in enumerate(series):
        if i >= 2 * SEASON:
            errors.append(y - forecast(strategy_id, knobs, series[max(0, i - 60):i], 1, state)[0])
        update(strategy_id, knobs, state, y)
    return state, float(np.std(errors))


class DemandScenario(Scenario):
    id = "logistics.demand"
    name = "Demand Forecasting"
    description = "Forecast future demand from history and test the inventory plan each forecast leads to."
    objective = "Estimate future demand and evaluate inventory strategies."
    Params = Params
    time_unit = "days"
    metrics = (
        MetricSpec("total_cost", "Cost incl. shortage penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Inventory operating cost", "$", role="cost"),
        MetricSpec("service_days", "Days with all demand met", "%", "max", role="completion"),
        MetricSpec("fill_rate", "Fill rate (units served)", "%", "max", converge=True, role="service"),
        MetricSpec("utilization", "Average storage utilisation", "%", "max", role="utilization"),
        MetricSpec("wape", "1-day forecast error (WAPE)", "%", converge=True),
        MetricSpec("total_demand", "Total demand over horizon", "units"),
    )
    _z = Knob(0.0, 3.5, 1.65, False, "Safety factor")
    strategies = (
        StrategySpec("moving_average", "Moving average", "Average of the last N days.",
                     {"window": Knob(3, 60, 28, True, "Window (days)"), "z": _z}),
        StrategySpec("exp_smoothing", "Exponential smoothing", "Recent days weighted more heavily.",
                     {"alpha": Knob(0.01, 0.8, 0.2, False, "Alpha"), "z": _z}),
        StrategySpec("holt_winters", "Holt-Winters (seasonal)", "Level, trend and weekly season.",
                     {"alpha": Knob(0.01, 0.6, 0.2, False, "Alpha"), "beta": Knob(0.0, 0.2, 0.02, False, "Beta"),
                      "gamma": Knob(0.01, 0.5, 0.1, False, "Gamma"), "z": _z}),
    )
    presets = {"turbulent_market": {"market_uncertainty": 2.5, "noise": 1.4},
               "strong_seasonality": {"weekly_amplitude": 2.0}}
    assumptions = [
        "Without uploaded data the history is synthetic: trend x (weekly + annual waves) x AR(1) noise.",
        "With uploaded data, future demand is generated from a fitted trend + weekday model with AR(1) errors "
        "(annual wave only with 2+ years of history). The future is assumed to resemble the past.",
        "Market uncertainty adds a random-walk drift to the future level that is not visible in history.",
        "Safety stock = z x historical 1-day forecast error SD x sqrt(lead + review), assuming independent errors.",
        "Periodic order-up-to policy, fixed lead time, lost sales. Orders are capped by free storage space.",
        "Starting stock equals the forecast demand for lead plus review time.",
        "Success: fill rate at target within budget. Critical failure: fill rate under 80%.",
    ]

    interventions = (
        Intervention("demand", "Actual demand (x forecast world)", 0.2, 4, 1.3),
        Intervention("supplier_delay", "Extra replenishment delay (days)", 0, 30, 4),
    )
    order = 5
    preview = "curve"
    visuals = {'scenery': 'none', 'nodes': {'warehouse': {'shape': 'hall', 'color': '#3d8bff'}, 'supplier': {'shape': 'towers', 'color': '#a67cff'}, 'facility': {'shape': 'block', 'color': '#22c1b5'}, 'customer': {'shape': 'block', 'color': '#22c1b5'}}, 'movers': {'flow': {'shape': 'truck', 'color': '#ffd60a', 'idle': 'hide'}, 'shipment': {'shape': 'packet', 'color': '#ff5fd2', 'idle': 'hide'}}, 'props': [
        {'type': 'racks', 'label': 'Stock on shelves', 'gauge': 'Inventory', 'unit': 'box', 'at': 'WH', 'offset': [-3, 7], 'color': '#3d8bff'},
        {'type': 'line', 'label': 'Customers buying today', 'gauge': 'Demand', 'unit': 'shopper', 'at': 'MKT', 'offset': [-2, 7], 'color': '#ffd60a', 'shape': 'person'},
    ]}
    constraints = ('budget', 'target_fill_rate', 'storage_capacity')
    example = 'forecast seasonal demand for 60 days'
    keywords = ("forecast", "forecasting", "demand forecasting", "seasonal", "historical demand")
    aliases = {"base_demand": ("units per day", "daily demand"), "forecast_days": ("days",), "budget": ("budget",),
               "storage_capacity": ("storage capacity",), "lead_time_days": ("day lead time",)}
    phrases = (
        (r"(volatile|uncertain|turbulent) market|market uncertainty", {"params": {"market_uncertainty": 0.3}}),
        (r"season(al|ality)", {"params": {"weekly_amplitude": 0.35}}),
        (r"demand (surge|spike|increase)", {"event": {"type": "demand", "value": 1.3, "at": 0.3}}),
    )

    def duration(self, params):
        return params.forecast_days

    def prepare(self, p, rng):
        if p.history_csv:
            history = np.array(p.history_csv, float)
            model = fit_process(history)
        else:
            t = np.arange(p.history_days)
            history = self._synthetic_mean(p, t) * np.maximum(
                0, 1 + _ar1(p.noise, p.autocorrelation, len(t), rng))
            history = np.rint(history)
            model = None
        return {"history": [float(v) for v in history], "model": model, "warm": {}}

    @staticmethod
    def _synthetic_mean(p, t):
        weekly = 1 + p.weekly_amplitude * np.sin(2 * np.pi * (t % SEASON) / SEASON)
        annual = 1 + p.annual_amplitude * np.sin(2 * np.pi * t / 365)
        return p.base_demand * (1 + p.annual_trend * t / 365) * weekly * annual

    def sample_environment(self, p, ctx, rng):
        n, h = len(ctx["history"]), p.forecast_days
        t = np.arange(n, n + h)
        if ctx["model"]:
            m = ctx["model"]
            mean = np.maximum(0, design(t, m["weekly_only"]) @ m["coef"])
            sd, rho = m["sd"], m["rho"]
        else:
            mean, sd, rho = self._synthetic_mean(p, t), p.noise, p.autocorrelation
        drift = np.exp(np.cumsum(rng.normal(0, p.market_uncertainty / np.sqrt(90), h)))
        return np.rint(np.maximum(0, mean * drift * (1 + _ar1(sd, rho, h, rng)))).tolist()

    def simulate(self, p, ctx, demand, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)
        demand = [round(d * cond.value("demand", day, 1.0)) for day, d in enumerate(demand)]
        key = (strategy_id, tuple(sorted(knobs.items())))
        if key not in ctx["warm"]:
            ctx["warm"][key] = warm_up(strategy_id, knobs, ctx["history"])
        base_state, sigma = ctx["warm"][key]
        state = [base_state[0], base_state[1], list(base_state[2]), base_state[3]]
        series = ctx["history"][-60:]
        cover = p.lead_time_days + p.review_days
        safety = knobs["z"] * sigma * np.sqrt(cover)
        stock = min(p.storage_capacity, float(forecast(strategy_id, knobs, series, cover, state).sum()) + safety)
        pipeline: dict[int, float] = {}
        served = lost = holding = stock_sum = abs_error = 0.0
        orders = ok_days = 0
        if rec:
            for nid, x, kind, label in (("SUP", 6, "supplier", "Supplier"), ("WH", 20, "warehouse", "Warehouse"),
                                        ("MKT", 34, "customer", "Market")):
                rec.node(nid, x, 20, kind, label)
            rec.edge("SUP", "WH")
            rec.edge("WH", "MKT")
        for day, actual in enumerate(demand):
            stock = min(p.storage_capacity, stock + pipeline.pop(day, 0.0))
            predicted = forecast(strategy_id, knobs, series, 1, state)[0]
            abs_error += abs(actual - predicted)
            sold = min(stock, actual)
            stock -= sold
            served += sold
            lost += actual - sold
            ok_days += sold >= actual
            series.append(actual)
            update(strategy_id, knobs, state, actual)
            if day % p.review_days == 0:
                target = float(forecast(strategy_id, knobs, series[-60:], cover, state).sum()) + safety
                on_order = sum(pipeline.values())
                qty = min(max(0.0, target - stock - on_order), max(0.0, p.storage_capacity - stock - on_order))
                if qty >= 1:
                    arrival = day + p.lead_time_days + int(round(cond.value("supplier_delay", day, 0.0)))
                    pipeline[arrival] = pipeline.get(arrival, 0.0) + qty
                    orders += 1
                    if rec:
                        rec.move(f"PO{orders}", "shipment", "SUP", "WH", day, arrival)
                        rec.event(day, f"Ordered {qty:,.0f} units", "WH")
            holding += stock * p.holding_cost
            stock_sum += stock
            if rec:
                rec.move(f"OUT{day % 5}", "flow", "WH", "MKT", day + 0.1, day + 0.9)
                rec.gauge("Inventory", day, stock, p.storage_capacity, "WH", low=0.05)
                rec.gauge("Demand", day, actual, max(demand) or 1, "MKT", high=None)
                if sold < actual:
                    rec.event(day, f"Stockout: {actual - sold:,.0f} units lost", "WH", "bad")
        total = sum(demand)
        operating = holding + orders * p.order_cost
        fill = served / total if total else 1.0
        return {
            "total_cost": operating + lost * p.shortage_cost, "operating_cost": operating,
            "service_days": ok_days / len(demand), "fill_rate": fill,
            "utilization": stock_sum / len(demand) / p.storage_capacity,
            "wape": abs_error / total if total else 0.0, "total_demand": total,
            "success": float(fill >= p.target_fill_rate and operating <= p.budget),
            "failure": float(fill < 0.8),
        }

    def diagnostics(self, p, ctx, strategies, seed):
        history = ctx["history"]
        n = len(history)
        paths = np.array([self.sample_environment(p, ctx, rng_for(seed, EVAL, i)) for i in range(1000)])
        lo, mid, hi = np.percentile(paths, [5, 50, 95], axis=0)
        future = list(range(n, n + p.forecast_days))
        shown = min(n, 180)
        outlook = {"title": "Demand outlook (first 1,000 simulated futures)", "x_label": "Day",
                   "y_label": "Units per day",
                   "series": [{"name": "History", "x": list(range(n - shown, n)), "y": history[-shown:]},
                              {"name": "Median simulated", "x": future, "y": mid.tolist(),
                               "band": {"low": lo.tolist(), "high": hi.tolist(), "name": "5-95% range"}}]}
        # Backtest: fit nothing on the last 20% of history, then forecast it in one go.
        cut = int(n * 0.8)
        series = [{"name": "Actual", "x": list(range(cut, n)), "y": history[cut:]}]
        for sid, knobs in strategies.items():
            state, _ = warm_up(sid, knobs, history[:cut])
            pred = forecast(sid, knobs, history[max(0, cut - 60):cut], n - cut, state)
            error = float(np.abs(pred - history[cut:]).sum() / max(sum(history[cut:]), 1e-9))
            series.append({"name": f"{self.strategy(sid).name} (WAPE {error:.1%})",
                           "x": list(range(cut, n)), "y": pred.tolist()})
        return [outlook, {"title": f"Holdout backtest: last {n - cut} days of history, multi-step forecast",
                          "x_label": "Day", "y_label": "Units per day", "series": series}]


def _ar1(sd: float, rho: float, n: int, rng) -> np.ndarray:
    """Stationary AR(1) noise with marginal standard deviation `sd`."""
    shocks = rng.normal(0, sd * np.sqrt(1 - rho * rho), n)
    out = np.empty(n)
    prev = rng.normal(0, sd)
    for i in range(n):
        prev = rho * prev + shocks[i]
        out[i] = prev
    return out
