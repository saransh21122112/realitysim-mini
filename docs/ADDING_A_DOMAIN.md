# Adding a topic

Create `domains/<topic>/__init__.py` with `DOMAIN_NAME = "..."`, add one module with a `Scenario` subclass, and
restart. Nothing in `simulation_engine/`, `backend/` or `frontend/` changes (no interface rebuild either).
`domains/public_health/` is an example with **no map and no moving objects**; `domains/service_desk/` has both. `scripts/core_hash.sh` fingerprints the core so you can confirm it stayed untouched.

| You declare | The platform provides |
|---|---|
| `Params` (Pydantic, with bounds and titles) | configuration form, validation errors |
| `metrics` (`MetricSpec`, one with `role="objective"`) | statistics, stopping rule, comparison tables, charts |
| `strategies` with `Knob` ranges | comparison, Optuna tuning |
| `sample_environment` + deterministic `simulate` | Monte Carlo, background workers, reproducibility |
| `Recorder` calls inside `simulate` | live 3D session, replay, risks, events |
| `interventions`, handled with `Conditions(events)` | live changes, timeline markers, branches |
| `keywords`, `aliases`, `phrases` | typed commands |
| `assumptions`, `presets`, `diagnostics` | shown in the UI |

## How the chamber draws your topic
Pick from a fixed, neutral vocabulary. Anything undeclared gets a default shape.

```python
visuals = {"scenery": "none",   # or "city" for geographic maps
           "nodes":  {"clinic": {"shape": "hall", "color": "#2f7cff"}},
           "movers": {"patient": {"shape": "person", "color": "#58d8ff", "idle": "hide"}}}
```
- Node shapes: `block hall towers stack beacon orb`. More than 30 of a kind are instanced without labels.
- Mover shapes: `truck packet orb person dart`. `idle: "stay"` keeps it visible where it stopped.
- `rec.node(id, None, None, kind)` places things without a location on a circle.
- `rec.gauge(label, t, value, maximum, node=None, high=0.9, low=None)`: with a node it stands beside it;
  without one it becomes a holographic column. A topic with **only** gauges also gets history curves.
- `Intervention(..., effect="rain")` switches on a chamber effect.
- `constraints` (limit settings), `order` (menu position), `example` (typed-command hint).
- Calling no recorder methods is allowed: the chamber says so, and experiments and analysis still work.

## 3D pieces for your topic's own layout
Add `"props"` to `visuals`. Each piece shows values you record with `rec.gauge`, and states its scale on screen.

```python
{"type": "slots", "label": "Agents", "unit": "agent", "gauge": "Busy agents", "capacity": "agents",
 "at": "DESK", "offset": [3, 7], "color": "#22c1b5"}
```
- `racks`: a stock level filling shelves. `line`: items or people waiting (`shape: "person"` for figures).
- `slots`: stations that are free or busy; `capacity` names the parameter holding how many exist.
- `crowd`: a population; `total` names its parameter, `groups` are non-overlapping gauges, `rest` is the remainder.
- `at` places a piece relative to a node. The camera frames the topic automatically.
- AI recipes use an optional `layout` list of the same pieces; unknown references are rejected.
`tests/test_layouts.py` checks that every piece is bound to values the model really records.

New shapes, pieces or effects are the one thing that needs viewer code.

## Rules
Draw **all** randomness in `sample_environment`; a timed change must not affect anything before its time
(copy the prefix test in `tests/test_models.py`); map coordinates range from 0 to 40.
Set `km_per_unit` only if coordinates are real distances.
