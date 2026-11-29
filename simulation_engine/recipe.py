"""A declarative stochastic time-step model ("recipe") turned into an ordinary Scenario.

A recipe is data, never code. It is validated field by field and its formulas go through `expressions`.
Each step: random inputs are read, variables are computed in order, then stocks are updated together.
"""
import math
import re
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

from .base import Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams, StrategySpec
from .expressions import FUNCTIONS, Formula

KEY = r"^[a-z][a-z0-9_]{0,39}$"
RESERVED = {"t", "step", "success", "failure", "_power", "seed", "history_csv", *FUNCTIONS}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(_Strict):
    url: str = Field(max_length=600, pattern=r"""^https?://[^\s"'<>]+$""")
    title: str = Field("", max_length=200)
    note: str = Field("", max_length=500)  # what the page was cited for


class Parameter(_Strict):
    key: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=80)
    unit: str = Field("", max_length=30)
    value: float
    minimum: float
    maximum: float
    role: Literal["resource", "environment", "constraint"] = "environment"
    basis: Literal["cited", "estimate", "user"] = "estimate"
    source: Source | None = None
    rationale: str = Field("", max_length=500)

    @model_validator(mode="after")
    def bounds(self):
        if not self.minimum <= self.value <= self.maximum:
            raise ValueError(f"{self.key}: value must lie between minimum and maximum")
        return self


class Random(_Strict):
    key: str = Field(pattern=KEY)
    distribution: Literal["normal", "lognormal", "uniform", "poisson", "exponential", "bernoulli", "triangular"]
    args: list[str] = Field(min_length=1, max_length=3)  # formulas of parameters only
    per: Literal["step", "run"] = "step"


class Variable(_Strict):
    key: str = Field(pattern=KEY)
    formula: str


class Stock(_Strict):
    key: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=60)
    initial: str
    change: str  # added each step
    minimum: float | None = 0.0
    maximum: float | None = None


class Lever(_Strict):
    key: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=60)
    default: float


class Tunable(_Strict):
    lever: str
    low: float
    high: float


class Strategy(_Strict):
    id: str = Field(pattern=KEY)
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(max_length=300)
    levers: dict[str, float]
    tunable: list[Tunable] = Field(default_factory=list, max_length=4)


class Metric(_Strict):
    key: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=60)
    unit: str = Field("", max_length=20)
    direction: Literal["min", "max"]
    of: str  # a variable or stock
    aggregate: Literal["sum", "mean", "max", "min", "final"]
    role: Literal["objective", "cost", "service", "completion", "utilization"] | None = None
    converge: bool = False


class Gauge(_Strict):
    label: str = Field(min_length=1, max_length=40)
    of: str
    maximum: str
    high: float | None = None
    low: float | None = None


class Piece(_Strict):
    """One 3D piece. Names must refer to this recipe's own gauges and parameters."""
    type: Literal["racks", "line", "slots", "crowd"]
    label: str = Field(min_length=1, max_length=40)
    unit: str = Field("item", min_length=1, max_length=20)
    gauge: str = ""                       # racks, line, slots
    capacity: str = ""                    # slots: parameter or lever holding the number of stations
    total: str = ""                       # crowd: parameter holding the population size
    groups: list[str] = Field(default_factory=list, max_length=4)  # crowd: gauge labels, each a part of total


class Change(_Strict):
    """A condition the user may alter mid-run: multiplies a random input, or a parameter that variables
    or stocks read each step, from that time on."""
    id: str = Field(pattern=KEY)
    label: str = Field(min_length=1, max_length=70)
    target: str
    low: float = Field(ge=0, le=100)
    high: float = Field(ge=0, le=100)
    default: float = Field(ge=0, le=100)


class Recipe(_Strict):
    name: str = Field(min_length=3, max_length=70)
    description: str = Field(max_length=500)
    objective: str = Field(max_length=300)
    keywords: list[str] = Field(min_length=1, max_length=8)
    time_unit: str = Field(max_length=20)
    steps: int = Field(ge=5, le=1000)
    parameters: list[Parameter] = Field(min_length=1, max_length=40)
    randoms: list[Random] = Field(default_factory=list, max_length=20)
    levers: list[Lever] = Field(default_factory=list, max_length=8)
    stocks: list[Stock] = Field(default_factory=list, max_length=15)
    variables: list[Variable] = Field(default_factory=list, max_length=40)
    metrics: list[Metric] = Field(min_length=2, max_length=10)
    strategies: list[Strategy] = Field(min_length=3, max_length=6)
    changes: list[Change] = Field(default_factory=list, max_length=6)
    gauges: list[Gauge] = Field(min_length=1, max_length=6)
    layout: list[Piece] = Field(default_factory=list, max_length=3)
    success: str  # formula over metric keys and parameters, true = run met the goals
    failure: str  # formula over metric keys and parameters, true = critical breach
    assumptions: list[str] = Field(min_length=1, max_length=15)
    limitations: list[str] = Field(default_factory=list, max_length=15)


class RecipeScenario(Scenario):
    """Compiles a validated Recipe. Raises ValueError with a readable reason if anything is inconsistent."""

    def __init__(self, recipe: Recipe, scenario_id: str):
        self.recipe, self.id = recipe, scenario_id
        self._compile()

    def _unique(self, names, what):
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate {what}")

    def _compile(self):
        r = self.recipe
        symbols = [x.key for group in (r.parameters, r.randoms, r.levers, r.stocks, r.variables) for x in group]
        self._unique(symbols, "name across parameters, randoms, levers, stocks and variables")
        if bad := RESERVED & set(symbols):
            raise ValueError(f"reserved names used: {sorted(bad)}")
        params = {p.key for p in r.parameters}
        levers = {x.key for x in r.levers}
        base = params | levers | {x.key for x in r.randoms} | {x.key for x in r.stocks} | {"t"}
        self._random_args = [[Formula(a, params) for a in x.args] for x in r.randoms]
        need = {"normal": 2, "lognormal": 2, "uniform": 2, "poisson": 1, "exponential": 1, "bernoulli": 1,
                "triangular": 3}
        for x in r.randoms:
            if len(x.args) != need[x.distribution]:
                raise ValueError(f"{x.key}: {x.distribution} needs {need[x.distribution]} argument(s)")
        self._initial = [Formula(s.initial, params | levers) for s in r.stocks]
        known = set(base)
        self._variables = []
        for v in r.variables:  # each variable may use only what is defined before it
            self._variables.append((v.key, Formula(v.formula, known)))
            known.add(v.key)
        self._changes_f = [(s.key, Formula(s.change, known), s.minimum, s.maximum) for s in r.stocks]
        series = {s.key for s in r.stocks} | {v.key for v in r.variables}
        for item in (*r.metrics, *r.gauges):
            if item.of not in series:
                raise ValueError(f"'{item.of}' is not a stock or variable")
        self._gauge_max = [Formula(g.maximum, params | levers) for g in r.gauges]
        self.visuals = {"scenery": "none", "props": self._pieces(params, levers)} if r.layout else {}
        keys = [m.key for m in r.metrics]
        self._unique(keys, "metric key")
        if RESERVED & set(keys) or set(keys) & params:
            raise ValueError("metric keys must differ from parameter keys and reserved names")
        if sum(m.role == "objective" for m in r.metrics) != 1:
            raise ValueError("exactly one metric must have role 'objective'")
        if next(m for m in r.metrics if m.role == "objective").direction != "min":
            raise ValueError("the objective metric must be a cost to minimise (direction 'min')")
        self._success = Formula(r.success, set(keys) | params)
        self._failure = Formula(r.failure, set(keys) | params)

        self._unique([s.id for s in r.strategies], "strategy id")
        specs = []
        for s in r.strategies:
            if set(s.levers) - levers:
                raise ValueError(f"strategy {s.id} sets unknown levers")
            knobs = {}
            for t in s.tunable:
                if t.lever not in levers:
                    raise ValueError(f"strategy {s.id} tunes unknown lever {t.lever}")
                value = self._lever_values(s)[t.lever]
                if not t.low <= value <= t.high:
                    raise ValueError(f"strategy {s.id}: {t.lever} default {value} is outside its tuning range")
                knobs[t.lever] = Knob(t.low, t.high, value, False,
                                      next(x.label for x in r.levers if x.key == t.lever))
            specs.append(StrategySpec(s.id, s.name, s.description, knobs))
        self.strategies = tuple(specs)

        randoms = {x.key for x in r.randoms}
        read_each_step = set().union(*[f.names for _, f in self._variables],
                                     *[f.names for _, f, _, _ in self._changes_f])
        changes = []
        for c in r.changes:
            # random draws are fixed before a run, so scaling a parameter that only shapes them would do nothing
            if c.target not in randoms and not (c.target in params and c.target in read_each_step):
                raise ValueError(f"change {c.id}: '{c.target}' would have no effect. Target a random input, or a "
                                 "parameter used directly by a variable or stock formula")
            if not c.low <= c.default <= c.high:
                raise ValueError(f"change {c.id}: default outside its range")
            changes.append(Intervention(c.id, c.label, c.low, c.high, c.default, f"multiplies {c.target}"))
        self.interventions = tuple(changes)

        fields = {p.key: (float, Field(p.value, ge=p.minimum, le=p.maximum,
                                       title=p.label + (f" ({p.unit})" if p.unit else ""))) for p in r.parameters}
        self.Params = create_model("RecipeParams", __base__=ScenarioParams, **fields)
        self.metrics = tuple(MetricSpec(m.key, m.label, m.unit, m.direction, "mean",
                                        m.converge or m.role == "objective", m.role) for m in r.metrics)
        self.name, self.description, self.objective = r.name, r.description, r.objective
        self.keywords = tuple(k.lower() for k in r.keywords)
        self.time_unit = r.time_unit
        self.aliases = {p.key: (p.label.lower(),) for p in r.parameters if p.role == "resource"}
        self.constraints = tuple(p.key for p in r.parameters if p.role == "constraint")
        self.example = r.keywords[0]
        cited = sum(p.basis == "cited" for p in r.parameters)
        self.assumptions = [
            f"AI-designed model. {cited} of {len(r.parameters)} inputs cite a web page; the rest are estimates or "
            "your own values. Citations were not checked against the page text, and the model structure has not "
            "been validated against real outcomes.", *r.assumptions, *[f"Limitation: {x}" for x in r.limitations]]

    def _pieces(self, params: set, levers: set) -> list[dict]:
        gauges = {g.label for g in self.recipe.gauges}
        colors = ("#3d8bff", "#ff5fd2", "#ffd60a", "#22c1b5")
        pieces, used = [], []
        for i, piece in enumerate(self.recipe.layout):
            wanted = piece.groups if piece.type == "crowd" else [piece.gauge]
            if not wanted or any(g not in gauges for g in wanted):
                raise ValueError(f"layout '{piece.label}' must refer to existing gauge labels")
            if set(wanted) & set(used):
                raise ValueError(f"layout '{piece.label}': a gauge can be shown by only one piece")
            used += wanted
            item = {"type": piece.type, "label": piece.label, "unit": piece.unit, "color": colors[i % 4]}
            if piece.type == "crowd":
                if piece.total not in params:
                    raise ValueError(f"layout '{piece.label}': total must be a parameter")
                item.update(total=piece.total, rest={"label": "Everyone else", "color": "#6b7688"}, groups=[
                    {"gauge": g, "label": g, "color": ("#ff3b52", "#3d8bff", "#ffd60a", "#35e08a")[k]}
                    for k, g in enumerate(piece.groups)])
            else:
                item["gauge"] = piece.gauge
                if piece.type == "slots":
                    if piece.capacity not in params | levers:
                        raise ValueError(f"layout '{piece.label}': capacity must be a parameter or lever")
                    item["capacity"] = piece.capacity
            pieces.append(item)
        return pieces

    def _lever_values(self, strategy) -> dict:
        return {**{x.key: x.default for x in self.recipe.levers}, **strategy.levers}

    def lever_values(self, strategy_id: str, knobs: dict) -> dict:
        strategy = next(s for s in self.recipe.strategies if s.id == strategy_id)
        return {**self._lever_values(strategy), **knobs}

    def describe(self) -> dict:
        data = super().describe()
        data["ai"] = True
        data["inputs"] = [p.model_dump() for p in self.recipe.parameters]
        return data

    def duration(self, params) -> float:
        return float(self.recipe.steps)

    def sample_environment(self, params, ctx, rng):
        """Every random number is drawn here, so all strategies face identical conditions."""
        values = params.model_dump()
        out = {}
        for spec, formulas in zip(self.recipe.randoms, self._random_args):
            a = [f(values) for f in formulas]
            n = self.recipe.steps if spec.per == "step" else 1
            kind = spec.distribution
            if kind == "normal":
                x = rng.normal(a[0], abs(a[1]), n)
            elif kind == "lognormal":  # arguments are the median and the sigma of the log
                x = max(a[0], 0.0) * rng.lognormal(0.0, min(abs(a[1]), 5.0), n)
            elif kind == "uniform":
                x = rng.uniform(min(a), max(a), n)
            elif kind == "poisson":
                x = rng.poisson(min(max(a[0], 0.0), 1e9), n)
            elif kind == "exponential":
                x = rng.exponential(max(a[0], 0.0), n)
            elif kind == "bernoulli":
                x = rng.random(n) < a[0]
            else:
                low, mode, high = sorted(a)
                x = rng.triangular(low, mode, high, n) if high > low else np.full(n, low)
            out[spec.key] = [float(v) for v in x]
        return out

    def simulate(self, params, ctx, env, strategy_id, knobs, rec=None, events=()):
        r = self.recipe
        base = params.model_dump()
        strategy = next(s for s in r.strategies if s.id == strategy_id)
        levers = {**self._lever_values(strategy), **knobs}
        cond = Conditions(events)
        values = {**base, **levers, "t": 0.0}
        for spec, formula in zip(r.stocks, self._initial):
            values[spec.key] = formula(values)
        tracked = {m.of for m in r.metrics}
        history = {name: [] for name in tracked}
        stride = max(1, r.steps // 200)
        gauge_max = [f(values) for f in self._gauge_max] if rec else []
        for t in range(r.steps):
            values["t"] = float(t)
            for spec in r.randoms:
                series = env[spec.key]
                values[spec.key] = series[t if spec.per == "step" else 0]
            for change in r.changes:
                original = base[change.target] if change.target in base else values[change.target]
                values[change.target] = original * cond.value(change.id, t, 1.0)
            for key, formula in self._variables:
                values[key] = formula(values)
            updates = []
            for key, formula, low, high in self._changes_f:
                new = values[key] + formula(values)
                if low is not None:
                    new = max(low, new)
                if high is not None:
                    new = min(high, new)
                updates.append((key, new))
            for key, new in updates:  # stocks change together, after every formula has been evaluated
                values[key] = new
            for name in tracked:
                history[name].append(values[name])
            if rec and t % stride == 0:
                for gauge, maximum in zip(r.gauges, gauge_max):
                    rec.gauge(gauge.label, t, values[gauge.of], max(maximum, 1e-9), high=gauge.high, low=gauge.low)
        result = {}
        for m in r.metrics:
            series = history[m.of]
            result[m.key] = {"sum": math.fsum(series), "mean": math.fsum(series) / len(series), "max": max(series),
                             "min": min(series), "final": series[-1]}[m.aggregate]
        scope = {**base, **result}
        result["success"] = float(bool(self._success(scope)))
        result["failure"] = float(bool(self._failure(scope)))
        return result


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "model"


def smoke_test(scenario: RecipeScenario, runs: int = 25) -> list[str]:
    """Execute a few seeded runs of every strategy. Returns warnings; raises if the model cannot run."""
    params = scenario.Params()
    outcomes = {s.id: [] for s in scenario.strategies}
    for i in range(runs):
        env = scenario.sample_environment(params, None, np.random.default_rng([1, i]))
        for s in scenario.strategies:
            outcomes[s.id].append(scenario.simulate(params, None, env, s.id, s.defaults()))
    warnings = []
    key = scenario.objective_key()
    rows = [tuple(o[key] for o in v) for v in outcomes.values()]
    if len(set(rows)) == 1:
        warnings.append("All strategies give identical costs, so comparing them is meaningless.")
    if len(set(rows[0])) == 1:
        warnings.append("Results do not vary between runs: the model has no effective randomness.")
    flat = [o for v in outcomes.values() for o in v]
    if all(o["failure"] == 1 - o["success"] for o in flat):
        warnings.append("In every test run, critical failure was simply 'not successful'. The failure limit then "
                        "acts as a second, usually stricter, success requirement.")
    if all(o["success"] for o in flat):
        warnings.append("Every test run succeeds. The success rule or inputs may be too lenient.")
    if not any(o["success"] for o in flat):
        warnings.append("No test run succeeds. The success rule or inputs may be too strict.")
    return warnings
