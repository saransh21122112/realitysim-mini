"""The domain-neutral contract every scenario implements. Nothing here knows about any topic."""
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict


class ScenarioParams(BaseModel):
    """Base for scenario settings. Unknown or non-finite values are rejected."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    unit: str = ""
    direction: str = "min"       # "min" or "max": which way is better
    kind: str = "mean"           # "mean" or "proportion" (per-run 0/1 outcome)
    converge: bool = False       # must satisfy the stopping rule
    role: str | None = None      # dashboard slot: objective | cost | service | completion | utilization


@dataclass(frozen=True)
class Knob:
    low: float
    high: float
    default: float
    integer: bool = False
    label: str = ""


@dataclass(frozen=True)
class StrategySpec:
    id: str
    name: str
    description: str
    knobs: dict[str, Knob] = field(default_factory=dict)

    def defaults(self) -> dict:
        return {k: (int(v.default) if v.integer else float(v.default)) for k, v in self.knobs.items()}


@dataclass(frozen=True)
class Intervention:
    """A condition the user may change at a chosen simulation time."""
    id: str
    label: str
    low: float
    high: float
    default: float
    hint: str = ""
    integer: bool = False


class Conditions:
    """Timed changes [{t, type, value}]. A change only affects what happens at or after its time."""

    def __init__(self, events=()):
        self.events = sorted(events, key=lambda e: e["t"])

    def value(self, type_: str, now: float, default: float) -> float:
        current = default
        for e in self.events:
            if e["t"] > now + 1e-9:
                break
            if e["type"] == type_:
                current = e["value"]
        return current

    def of(self, type_: str) -> list[dict]:
        return [e for e in self.events if e["type"] == type_]


# Every scenario reports these two per run; the engine appends their specs.
OUTCOME_METRICS = (
    MetricSpec("success", "Success probability", "", "max", "proportion", converge=True),
    MetricSpec("failure", "Critical failure probability", "", "min", "proportion", converge=True),
)


class Recorder:
    """Collects a generic, topic-neutral replay of ONE run for the 3D viewer."""

    def __init__(self, max_events: int = 4000):
        self.nodes: list[dict] = []
        self.edges: list[dict] = []
        self.movers: dict[str, dict] = {}
        self.events: list[dict] = []
        self.gauges: dict[str, dict] = {}
        self.statuses: list[dict] = []
        self._max_events = max_events

    def node(self, id: str, x: float, y: float, kind: str, label: str = ""):
        self.nodes.append({"id": id, "x": float(x), "y": float(y), "kind": kind, "label": label or id})

    def edge(self, a: str, b: str, congestion: float = 1.0):
        self.edges.append({"from": a, "to": b, "congestion": float(congestion)})

    def move(self, mover: str, kind: str, a: str, b: str, t0: float, t1: float, congestion: float = 1.0):
        m = self.movers.setdefault(mover, {"id": mover, "kind": kind, "segments": []})
        m["segments"].append({"from": a, "to": b, "t0": float(t0), "t1": float(t1),
                              "congestion": float(congestion)})

    def status(self, mover: str, t: float, text: str):
        self.statuses.append({"id": mover, "t": float(t), "text": text})

    def event(self, t: float, text: str, node: str | None = None, level: str = "info"):
        if len(self.events) < self._max_events:
            self.events.append({"t": float(t), "text": text, "node": node, "level": level})

    def gauge(self, label: str, t: float, value: float, maximum: float, node: str | None = None):
        g = self.gauges.setdefault(label, {"label": label, "node": node, "max": float(maximum), "points": []})
        g["points"].append([float(t), float(value)])

    def export(self, duration: float, time_unit: str) -> dict:
        ends = [s["t1"] for m in self.movers.values() for s in m["segments"]]
        return {"nodes": self.nodes, "edges": self.edges, "movers": list(self.movers.values()),
                "events": sorted(self.events, key=lambda e: e["t"]), "statuses": self.statuses, "gauges": list(self.gauges.values()),
                # end the replay shortly after the last movement instead of playing idle time
                "duration": float(max(ends) * 1.03 if ends else duration), "time_unit": time_unit}


class Scenario(ABC):
    id: ClassVar[str]                      # "<domain>.<name>"
    name: ClassVar[str]
    description: ClassVar[str]
    objective: ClassVar[str]
    assumptions: ClassVar[list[str]]
    Params: ClassVar[type[ScenarioParams]]
    metrics: ClassVar[tuple[MetricSpec, ...]]
    strategies: ClassVar[tuple[StrategySpec, ...]]
    presets: ClassVar[dict[str, dict]] = {}  # name -> {param: multiplier}
    time_unit: ClassVar[str] = "hours"
    km_per_unit: ClassVar[float | None] = None  # set only if map coordinates are real distances
    world_style: ClassVar[str] = "network"      # hint for the viewer: "city" (geographic) or "network" (flows)
    interventions: ClassVar[tuple[Intervention, ...]] = ()
    # Vocabulary for typed commands: scenario keywords, setting aliases, and phrases that imply a change.
    keywords: ClassVar[tuple[str, ...]] = ()
    aliases: ClassVar[dict[str, tuple[str, ...]]] = {}
    phrases: ClassVar[tuple[tuple[str, dict], ...]] = ()  # (regex, {"params": {...}} | {"event": {...}})

    def prepare(self, params, rng) -> Any:
        """Static world shared by every run of an experiment (map, order book, history)."""
        return None

    @abstractmethod
    def sample_environment(self, params, ctx, rng) -> Any:
        """Draw ALL randomness for one run. Must not depend on the strategy."""

    @abstractmethod
    def simulate(self, params, ctx, env, strategy_id: str, knobs: dict, rec: Recorder | None = None, events: tuple = ()) -> dict:
        """Deterministic given its arguments. Returns every metric key plus 'success' and 'failure'."""

    def diagnostics(self, params, ctx, strategies: dict, seed: int) -> list[dict]:
        """Optional extra charts: [{title, x_label, y_label, series:[{name,x,y,band?}]}]."""
        return []

    def suggest(self, params: dict, given: set) -> dict[str, tuple]:
        """Scale settings the user did not give. Returns {setting: (value, reason)}."""
        return {}

    def validate_events(self, events: list[dict], duration: float) -> list[dict]:
        known = {i.id: i for i in self.interventions}
        clean = []
        for e in events:
            spec = known.get(e["type"])
            if spec is None:
                raise ValueError(f"'{e['type']}' is not a change this scenario supports")
            if not spec.low <= e["value"] <= spec.high:
                raise ValueError(f"{spec.label}: value must be between {spec.low:g} and {spec.high:g}")
            if not 0 <= e["t"] <= duration:
                raise ValueError(f"{spec.label}: time must be between 0 and {duration:g}")
            value = int(round(e["value"])) if spec.integer else float(e["value"])
            clean.append({"t": float(e["t"]), "type": spec.id, "value": value})
        return sorted(clean, key=lambda e: e["t"])

    def duration(self, params) -> float:
        return 0.0

    # -- helpers used by the engine and API
    def all_metrics(self) -> tuple[MetricSpec, ...]:
        return (*self.metrics, *OUTCOME_METRICS)

    def strategy(self, strategy_id: str) -> StrategySpec:
        for s in self.strategies:
            if s.id == strategy_id:
                return s
        raise ValueError(f"Unknown strategy '{strategy_id}' for {self.id}")

    def objective_key(self) -> str:
        return next(m.key for m in self.metrics if m.role == "objective")

    def describe(self) -> dict:
        return {
            "id": self.id, "domain": self.id.split(".")[0], "name": self.name,
            "description": self.description, "objective": self.objective, "assumptions": self.assumptions,
            "params_schema": self.Params.model_json_schema(),
            "metrics": [asdict(m) for m in self.all_metrics()],
            "strategies": [asdict(s) for s in self.strategies],
            "presets": self.presets, "aliases": list(self.aliases),
            "interventions": [asdict(i) for i in self.interventions], "time_unit": self.time_unit,
        }
