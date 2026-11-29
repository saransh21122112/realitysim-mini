"""Live session: the server owns simulation time and state. The browser only sends commands and draws frames.

A run is deterministic for (settings, seed, run, strategy, timed changes), so the server computes it once,
then plays it on its own clock. A change made at time t recomputes the run; history before t is unaffected.
"""
import asyncio
import json
import math
import time

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from simulation_engine import registry
from simulation_engine.base import EFFECTS, Recorder
from simulation_engine.monte_carlo import world
from simulation_engine.scenario_generator import EVAL, apply_preset, rng_for

from ..schemas.experiment import LiveLoad

PLAY_SECONDS = 60.0  # wall seconds for a whole run at 1x
TICK = 0.1


class LiveSim:
    def __init__(self, load: LiveLoad):
        self.scenario = registry.get_scenario(load.scenario_id)
        self.params = apply_preset(self.scenario, load.params, load.preset)
        self.spec = self.scenario.strategy(load.strategy or self.scenario.strategies[0].id)
        self.knobs = self.spec.defaults()
        for name, value in (load.knobs or {}).items():
            knob = self.spec.knobs.get(name)
            if knob is None or not knob.low <= value <= knob.high:
                raise ValueError(f"Invalid strategy setting '{name}'")
            self.knobs[name] = int(value) if knob.integer else value
        self.seed, self.run = load.seed, load.run
        self.limit = self.scenario.duration(self.scenario.Params(**self.params))
        self.events = self.scenario.validate_events([e.model_dump() for e in load.events], self.limit)
        self.base_events = list(self.events)  # "reset" returns to these
        self.t, self.playing, self.speed = 0.0, False, 1.0
        self.compute()

    def compute(self):
        scenario, p, ctx = world(self.scenario.id, self.params, self.seed)
        env = scenario.sample_environment(p, ctx, rng_for(self.seed, EVAL, self.run))
        recorder = Recorder()
        metrics = scenario.simulate(p, ctx, env, self.spec.id, self.knobs, recorder, events=tuple(self.events))
        self.trace = recorder.export(self.limit, scenario.time_unit)
        self.metrics = {k: float(v) for k, v in metrics.items()}
        self.nodes = {n["id"]: n for n in self.trace["nodes"]}
        last_change = max((e["t"] for e in self.events), default=0.0)
        self.duration = max(self.trace["duration"], last_change)
        self.t = min(self.t, self.duration)

    # -- commands
    def intervene(self, type_: str, value: float):
        if len(self.events) >= 50:
            raise ValueError("Too many changes in one run")
        event = self.scenario.validate_events([{"t": min(self.t, self.limit), "type": type_, "value": value}],
                                              self.limit)
        self.events = sorted(self.events + event, key=lambda e: e["t"])
        self.compute()

    def reset(self):
        self.t, self.playing = 0.0, False
        self.events = list(self.base_events)
        self.compute()

    def seek(self, t: float):
        if not math.isfinite(t):
            raise ValueError("time must be a number")
        self.t = min(max(t, 0.0), self.duration)

    def step(self):
        self.playing = False
        self.seek(self.t + self.duration / 100)

    def advance(self, wall_seconds: float):
        if self.playing:
            self.seek(self.t + wall_seconds * self.speed * self.duration / PLAY_SECONDS)
            if self.t >= self.duration:
                self.playing = False

    # -- state sent to the viewer
    def world_message(self) -> dict:
        return {"type": "world", "scenario_id": self.scenario.id, "visuals": self.scenario.visuals,
                # strategy settings may set capacities (for example how many desks this strategy staffs)
                "sizes": {**{k: v for k, v in self.params.items() if isinstance(v, (int, float))},
                          **getattr(self.scenario, "lever_values", lambda _id, _k: {})(self.spec.id, self.knobs)},
                "time_unit": self.scenario.time_unit, "duration": self.duration, "change_limit": self.limit,
                "strategy": self.spec.id, "knobs": self.knobs, "params": self.params, "seed": self.seed,
                "run": self.run, "changes": self.events, "nodes": self.trace["nodes"],
                "edges": self.trace["edges"],
                "has_visuals": bool(self.trace["nodes"] or self.trace["gauges"] or self.trace["movers"]),
                "effects": {name: [e for e in self.events
                                   if any(i.id == e["type"] and i.effect == name for i in self.scenario.interventions)]
                            for name in EFFECTS},
                "timeline": [{"t": e["t"], "level": e["level"], "text": e["text"]}
                             for e in self.trace["events"] if e["level"] != "info"][:600]}

    def agents(self) -> list[dict]:
        t, out = self.t, []
        broken = {s["id"]: s["text"] for s in self.trace["statuses"] if s["t"] <= t}
        for m in self.trace["movers"]:
            segment, last = None, None
            for s in m["segments"]:
                if s["t0"] <= t < s["t1"]:
                    segment = s
                    break
                if s["t1"] <= t:
                    last = s
            agent = {"id": m["id"], "kind": m["kind"], "speed": None, "congestion": 1.0}
            if segment:
                a, b = self.nodes[segment["from"]], self.nodes[segment["to"]]
                f = (t - segment["t0"]) / max(segment["t1"] - segment["t0"], 1e-9)
                agent.update(x=a["x"] + (b["x"] - a["x"]) * f, y=a["y"] + (b["y"] - a["y"]) * f,
                             tx=b["x"], ty=b["y"], road=[segment["from"], segment["to"]],
                             congestion=segment["congestion"], moving=True,
                             status=f"En route to {b['label']}")
                if self.scenario.km_per_unit:
                    km = math.dist((a["x"], a["y"]), (b["x"], b["y"])) * self.scenario.km_per_unit
                    agent["speed"] = km / max(segment["t1"] - segment["t0"], 1e-9)
            else:
                # an idle mover stays where it stopped only if its topic says so
                if self.scenario.visuals.get("movers", {}).get(m["kind"], {}).get("idle") != "stay":
                    continue
                node = self.nodes[last["to"] if last else m["segments"][0]["from"]]
                agent.update(x=node["x"], y=node["y"], moving=False,
                             status=broken.get(m["id"], f"At {node['label']}"),
                             down=m["id"] in broken, speed=0.0 if self.scenario.km_per_unit else None)
            out.append(agent)
        return out

    def state_message(self) -> dict:
        t = self.t
        past = [e for e in self.trace["events"] if e["t"] <= t]
        gauges, risks = [], []
        for g in self.trace["gauges"]:
            value = next((v for at, v in reversed(g["points"]) if at <= t), None)
            if value is None:
                continue
            history = [pt for pt in g["points"] if pt[0] <= t]
            stride = max(1, len(history) // 60)
            gauges.append({"label": g["label"], "node": g["node"], "value": value, "max": g["max"],
                           "high": g["high"], "low": g["low"], "trail": history[::-1][::stride][::-1]})
            if g["high"] is not None and value >= g["high"] * g["max"]:
                risks.append({"level": "warn", "text": f"{g['label']} near its limit ({value:,.0f})"})
            elif g["low"] is not None and value <= g["low"] * g["max"]:
                risks.append({"level": "bad", "text": f"{g['label']} very low ({value:,.0f})"})
        window = self.duration / 20
        recent = [e for e in past if e["level"] != "info" and t - e["t"] <= window]
        risks += [{"level": e["level"], "text": e["text"]} for e in recent[-5:]]
        agents = self.agents()
        congested = sum(a["congestion"] >= 1.6 for a in agents if a.get("moving"))
        if congested:
            risks.append({"level": "warn", "text": f"{congested} moving unit(s) in heavy congestion or delay"})
        finished = t >= self.duration - 1e-9
        return {"type": "state", "t": t, "duration": self.duration, "playing": self.playing, "speed": self.speed,
                "agents": agents, "gauges": gauges, "risks": risks[:8], "events": past[-12:],
                "problem_count": sum(e["level"] != "info" for e in past),
                # the run's final result is only reported once simulated time has reached the end
                "outcome": self.metrics if finished else None}


def _message(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'settings'}: {e['msg']}" for e in exc.errors()[:5])
    return str(exc)


async def serve_live(socket: WebSocket):
    sim: LiveSim | None = None
    inbox: asyncio.Queue = asyncio.Queue(maxsize=100)

    async def reader():
        try:
            while True:
                await inbox.put(await socket.receive_text())
        except (WebSocketDisconnect, RuntimeError):
            await inbox.put(None)

    task = asyncio.create_task(reader())
    last = time.monotonic()
    try:
        while True:
            try:
                raw = await asyncio.wait_for(inbox.get(), TICK if sim and sim.playing else None)
            except TimeoutError:
                raw = ""
            now = time.monotonic()
            if sim:
                sim.advance(min(now - last, 0.5))
            last = now
            if raw is None:
                return
            if raw:
                try:
                    if len(raw) > 200_000:
                        raise ValueError("Message too large")
                    msg = json.loads(raw)
                    command = msg.pop("cmd")
                    if command == "load":
                        sim = await asyncio.to_thread(lambda: LiveSim(LiveLoad(**msg)))
                        await socket.send_json(sim.world_message())
                    elif sim is None:
                        raise ValueError("No simulation loaded")
                    elif command == "refresh":
                        pass  # just resend the current state
                    elif command == "play":
                        if sim.t >= sim.duration:
                            sim.t = 0.0
                        sim.playing = True
                    elif command == "pause":
                        sim.playing = False
                    elif command == "speed":
                        sim.speed = min(max(float(msg["value"]), 0.1), 16.0)
                    elif command == "seek":
                        sim.seek(float(msg["t"]))
                    elif command == "step":
                        sim.step()
                    elif command in ("reset", "intervene"):
                        if command == "reset":
                            await asyncio.to_thread(sim.reset)
                        else:
                            await asyncio.to_thread(sim.intervene, str(msg["type"]), float(msg["value"]))
                        await socket.send_json(sim.world_message())
                    else:
                        raise ValueError("Unknown command")
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    await socket.send_json({"type": "error", "message": _message(exc)})
            if sim:
                await socket.send_json(sim.state_message())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        task.cancel()
