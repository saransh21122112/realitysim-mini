import asyncio
import copy
import uuid

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy import func, select

from simulation_engine import registry
from simulation_engine.base import Recorder
from simulation_engine.monte_carlo import world
from simulation_engine.recipe import Recipe
from simulation_engine.scenario_generator import EVAL, apply_preset, rng_for

from ..models.db import AuditEvent, Experiment
from ..llm.providers import ProviderError, get_provider, load_config
from ..schemas.experiment import ApproveIn, ChatIn, CommandIn, DesignIn, ExperimentIn, RenameIn
from ..services.command import interpret
from ..services import auth as auth_service
from ..services import diagnostics
from ..services.audit import record
from .auth import who
from ..services.computer import build_context
from ..services.live import serve_live
from ..services.runner import ACTIVE

router = APIRouter()
DISCLAIMER = ("Probabilities are frequencies inside a simulation under documented model assumptions. "
              "They are not verified real-world probabilities.")


def invalid(errors: list[dict]):
    raise HTTPException(422, detail=errors)


def best_of(results: dict | None, scenario_id: str) -> dict | None:
    if not results or not results.get("ranking"):
        return None
    top = results["ranking"][0]
    if top.get("qualifies") is False:  # results saved before limits existed have no flag
        return {"id": None, "name": "No acceptable strategy", "acceptable": False, "success": None}
    scenario = registry.all_scenarios().get(scenario_id)
    name = next((s.name for s in scenario.strategies if s.id == top["id"]), top["id"]) if scenario else top["id"]
    return {"id": top["id"], "name": name, "success": results["summaries"][top["id"]]["success"]["mean"],
            "acceptable": True, "borderline": top.get("borderline", False)}


def row_summary(e: Experiment) -> dict:
    return {"id": e.id, "name": e.name, "scenario_id": e.scenario_id, "status": e.status,
            "created_at": e.created_at.isoformat(), "elapsed_s": e.elapsed_s, "total_runs": e.total_runs,
            "runs_per_strategy": (e.results or {}).get("runs_per_strategy", 0),
            "best": best_of(e.results, e.scenario_id),
            "parent_id": e.config.get("parent_id"), "branch": e.config.get("branch", "")}


@router.get("/api/scenarios")
def scenarios():
    return {"domains": registry.all_domains(), "disclaimer": DISCLAIMER,
            "scenarios": [s.describe() for s in registry.all_scenarios().values()]}


@router.get("/api/dashboard")
def dashboard(request: Request):
    with request.app.state.sessions() as s:
        total = s.scalar(select(func.coalesce(func.sum(Experiment.total_runs), 0)))
        active = s.scalar(select(func.count()).select_from(Experiment).where(Experiment.status.in_(ACTIVE)))
        average = s.scalar(select(func.avg(Experiment.elapsed_s))
                           .where(Experiment.status.in_(("converged", "not_converged"))))
        latest = s.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(8)).all()
        count = s.scalar(select(func.count()).select_from(Experiment))
    return {"total_strategy_runs": total, "active": active, "experiments": count,
            "average_execution_s": average, "latest": [row_summary(e) for e in latest]}


@router.get("/api/experiments")
def list_experiments(request: Request, limit: int = Query(200, ge=1, le=1000)):
    with request.app.state.sessions() as s:
        rows = s.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(limit)).all()
    return [row_summary(e) for e in rows]


@router.post("/api/experiments", status_code=201)
def create_experiment(body: ExperimentIn, request: Request):
    try:
        scenario = registry.get_scenario(body.scenario_id)
    except ValueError as exc:
        invalid([{"field": "scenario_id", "message": str(exc)}])
    strategies = body.strategies or [s.id for s in scenario.strategies]
    known = {s.id for s in scenario.strategies}
    if len(set(strategies)) != len(strategies) or not set(strategies) <= known:
        invalid([{"field": "strategies", "message": f"Choose distinct strategies from {sorted(known)}"}])
    try:
        effective = apply_preset(scenario, body.params, body.preset)
    except ValidationError as exc:
        invalid([{"field": ".".join(map(str, e["loc"])) or "settings", "message": e["msg"]} for e in exc.errors()])
    except ValueError as exc:
        invalid([{"field": "preset", "message": str(exc)}])
    try:
        events = scenario.validate_events([e.model_dump() for e in body.events],
                                          scenario.duration(scenario.Params(**effective)))
    except ValueError as exc:
        invalid([{"field": "events", "message": str(exc)}])
    runner = request.app.state.runner
    if len(runner.cancels) >= 10:
        raise HTTPException(429, "Too many experiments queued. Wait or cancel one.")
    config = body.model_dump()
    config["strategies"], config["events"] = strategies, events
    # store the settings actually simulated (preset already applied) so re-runs are exact
    config["base_params"], config["params"] = config["params"], effective
    experiment_id = uuid.uuid4().hex
    name = body.name.strip() or f"{scenario.name} #{experiment_id[:4]}"
    with request.app.state.sessions.begin() as s:
        s.add(Experiment(id=experiment_id, name=name, scenario_id=scenario.id, status="queued", config=config))
    record(request.app.state.sessions, "experiment.started", experiment_id,
           f"Started experiment “{name}”: {len(strategies)} strategies, up to {body.max_runs:,} runs each",
           {"scenario_id": scenario.id, "strategies": strategies, "max_runs": body.max_runs, "limits": config.get("limits")}, actor=who(request))
    runner.submit(experiment_id, {**config, "preset": None})
    return {"id": experiment_id}


def load(request, experiment_id) -> Experiment:
    with request.app.state.sessions() as s:
        row = s.get(Experiment, experiment_id)
    if not row:
        raise HTTPException(404, "Experiment not found")
    return row


@router.get("/api/experiments/{experiment_id}")
def get_experiment(experiment_id: str, request: Request):
    e = load(request, experiment_id)
    return {**row_summary(e), "config": e.config, "results": e.results, "error": e.error,
            "live": request.app.state.runner.snapshot(experiment_id), "disclaimer": DISCLAIMER}


@router.patch("/api/experiments/{experiment_id}")
def rename_experiment(experiment_id: str, body: RenameIn, request: Request):
    name = body.name.strip()
    if not name:
        invalid([{"field": "name", "message": "Give the experiment a name"}])
    with request.app.state.sessions.begin() as s:
        row = s.get(Experiment, experiment_id)
        if not row:
            raise HTTPException(404, "Experiment not found")
        old, row.name = row.name, name
    record(request.app.state.sessions, "experiment.renamed", experiment_id, f"Renamed experiment “{old}” to “{name}”",
           {"from": old, "to": name}, actor=who(request))
    return {"id": experiment_id, "name": name}


@router.delete("/api/experiments/{experiment_id}")
def delete_experiment(experiment_id: str, request: Request):
    """Permanent. A queued or running experiment must be cancelled first, so a worker is never writing to a deleted row."""
    with request.app.state.sessions.begin() as s:
        row = s.get(Experiment, experiment_id)
        if not row:
            raise HTTPException(404, "Experiment not found")
        if row.status in ACTIVE or experiment_id in request.app.state.runner.cancels:
            raise HTTPException(409, "Cancel this experiment before deleting it")
        name, scenario_id, runs = row.name, row.scenario_id, row.total_runs
        s.delete(row)
    record(request.app.state.sessions, "experiment.deleted", experiment_id, f"Deleted experiment “{name}”",
           {"scenario_id": scenario_id, "strategy_runs": runs}, actor=who(request))
    return {"deleted": True}


@router.post("/api/experiments/{experiment_id}/cancel")
def cancel_experiment(experiment_id: str, request: Request):
    e = load(request, experiment_id)
    if not request.app.state.runner.cancel(experiment_id):
        raise HTTPException(409, "Experiment is not running")
    record(request.app.state.sessions, "experiment.cancelled", experiment_id, f"Cancelled experiment “{e.name}”", actor=who(request))
    return {"cancelling": True}


@router.get("/api/experiments/{experiment_id}/trace")
def trace(experiment_id: str, request: Request, strategy: str, run: int = Query(0, ge=0, le=99_999)):
    """Replay one real evaluation run with a recorder attached."""
    e = load(request, experiment_id)
    live = request.app.state.runner.snapshot(experiment_id) or {}
    knobs_by_strategy = (e.results or {}).get("strategies") or live.get("strategies")
    if not knobs_by_strategy:
        raise HTTPException(409, "Strategy settings are not ready yet")
    if strategy not in knobs_by_strategy:
        raise HTTPException(404, "Strategy was not part of this experiment")
    scenario, p, ctx = world(e.scenario_id, e.config["params"], e.config["seed"])
    recorder = Recorder()
    env = scenario.sample_environment(p, ctx, rng_for(e.config["seed"], EVAL, run))
    metrics = scenario.simulate(p, ctx, env, strategy, knobs_by_strategy[strategy], recorder,
                                events=tuple(e.config.get("events", [])))
    return {**recorder.export(scenario.duration(p), scenario.time_unit), "run": run, "strategy": strategy,
            "metrics": {k: float(v) for k, v in metrics.items()}}


@router.get("/api/audit")
def audit_history(request: Request, limit: int = Query(200, ge=1, le=1000)):
    with request.app.state.sessions() as s:
        rows = s.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).all()
    return [{"id": r.id, "at": r.at.isoformat(), "actor": r.actor, "action": r.action, "subject_id": r.subject_id,
             "summary": r.summary, "detail": r.detail} for r in rows]


@router.get("/api/diagnostics")
def instance_diagnostics(request: Request):
    return diagnostics.snapshot(request.app)


@router.post("/api/interpret")
def interpret_command(body: CommandIn):
    """Turn a typed request into a configuration. It proposes; nothing runs until the user confirms."""
    return interpret(body.text, registry.all_scenarios())


@router.get("/api/ai/status")
def ai_status():
    try:
        provider = get_provider(load_config())
    except (ProviderError, OSError, ValueError, KeyError) as exc:
        return {"available": False, "reason": f"AI settings problem: {exc}"}
    reason = provider.unavailable()
    return {"available": reason is None, "reason": reason, "provider": provider.name,
            "model": provider.options.get("model") or "provider default", "web_research": provider.web}


@router.post("/api/ai/design", status_code=202)
def start_design(body: DesignIn, request: Request):
    try:
        return {"id": request.app.state.designer.start(body.description.strip())}
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None


def design_job(request: Request, job_id: str) -> dict:
    job = request.app.state.designer.get(job_id)
    if not job:
        raise HTTPException(404, "Design not found (drafts are lost when the server restarts)")
    return job


@router.get("/api/ai/design/{job_id}")
def get_design(job_id: str, request: Request):
    return design_job(request, job_id)


@router.post("/api/ai/design/{job_id}/cancel")
def cancel_design(job_id: str, request: Request):
    design_job(request, job_id)
    request.app.state.designer.cancel(job_id)
    return {"cancelling": True}


@router.post("/api/ai/design/{job_id}/approve", status_code=201)
def approve_design(job_id: str, body: ApproveIn, request: Request):
    """The only way an AI draft becomes a runnable model: an explicit approval, with the user's edits."""
    job = design_job(request, job_id)
    if job["scenario_id"]:
        return {"scenario_id": job["scenario_id"]}
    if job["status"] != "ready":
        raise HTTPException(409, "This design is not ready to approve")
    data = copy.deepcopy(job["draft"]["recipe"])
    inputs = {p["key"]: p for p in data["parameters"]}
    if unknown := set(body.values) - set(inputs):
        invalid([{"field": "values", "message": f"Unknown inputs: {sorted(unknown)}"}])
    for key, value in body.values.items():
        if value != inputs[key]["value"]:
            inputs[key].update(value=value, basis="user", source=None, rationale="Edited by the user before approval.")
            inputs[key]["minimum"] = min(inputs[key]["minimum"], value)
            inputs[key]["maximum"] = max(inputs[key]["maximum"], value)
    try:
        job["scenario_id"] = registry.save_recipe(Recipe.model_validate(data))
    except (ValidationError, ValueError) as exc:
        invalid([{"field": "values", "message": str(exc)[:500]}])
    record(request.app.state.sessions, "model.approved", job["scenario_id"],
           f"Approved AI-designed model “{data['name']}”, edited {len(body.values)} of {len(inputs)} inputs",
           {"edited_inputs": sorted(body.values)}, actor=who(request))
    return {"scenario_id": job["scenario_id"]}


@router.post("/api/ai/chat")
def chat(body: ChatIn, request: Request):
    """One Computer turn. It returns words and proposed actions; it changes nothing."""
    if len(str(body.live)) > 6000:
        invalid([{"field": "live", "message": "too large"}])
    experiment = None
    if body.experiment_id:  # results are read from storage, so the browser cannot make them up
        with request.app.state.sessions() as s:
            row = s.get(Experiment, body.experiment_id)
        if row:
            experiment = {"scenario_id": row.scenario_id, "status": row.status, "results": row.results}
    context = build_context(body.scenario_id, body.inputs, body.live, experiment)
    try:
        return request.app.state.computer.turn(body.message, [t.model_dump() for t in body.history], context,
                                               body.scenario_id)
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/api/ai/chat/stop")
def stop_chat(request: Request):
    request.app.state.computer.stop()
    return {"stopping": True}


def allowed(socket: WebSocket) -> bool:
    """Same site, and signed in when accounts exist. Sockets only read and play simulations, so any role may connect."""
    if not same_origin(socket):
        return False
    if not socket.app.state.auth_enabled:
        return True
    return auth_service.user_for(socket.app.state.sessions, socket.cookies.get(auth_service.COOKIE)) is not None


def same_origin(socket: WebSocket) -> bool:
    origin = socket.headers.get("origin")  # block other websites from driving or reading local simulations
    return not origin or origin.split("://", 1)[-1] == socket.headers.get("host")


@router.websocket("/ws/live")
async def live_socket(socket: WebSocket):
    if not allowed(socket):
        await socket.close(code=1008)
        return
    await socket.accept()
    await serve_live(socket)


@router.websocket("/ws/experiments/{experiment_id}")
async def progress_socket(socket: WebSocket, experiment_id: str):
    if not allowed(socket):
        await socket.close(code=1008)
        return
    await socket.accept()
    runner, version = socket.app.state.runner, -1
    try:
        while True:
            state = runner.snapshot(experiment_id)
            if state is None:
                await socket.send_json({"status": "unknown"})
                break
            if state["version"] != version:
                version = state["version"]
                await socket.send_json(state)
            if state["phase"] == "finished":
                break
            await asyncio.sleep(0.25)
        await socket.close()
    except (WebSocketDisconnect, RuntimeError):
        pass
