"""Non-logistics sample domain: a support desk queue. Proves a new topic needs no core changes."""
import numpy as np
import simpy
from pydantic import Field

from simulation_engine.base import Knob, MetricSpec, Scenario, ScenarioParams, StrategySpec


class Params(ScenarioParams):
    arrivals_per_hour: float = Field(18, ge=0.1, le=500, title="Tickets per hour")
    handle_minutes: float = Field(9, ge=0.5, le=240, title="Mean handling time (minutes)")
    agents: int = Field(3, ge=1, le=100, title="Agents")
    hours: float = Field(9, ge=1, le=24, title="Opening hours")
    wait_target_minutes: float = Field(10, ge=0, le=240, title="Wait target (minutes)")
    agent_hour_cost: float = Field(30, ge=0, le=1000, title="Agent cost per hour")
    breach_penalty: float = Field(8, ge=0, le=1000, title="Penalty per ticket over target")
    budget: float = Field(1100, ge=0, le=1e7, title="Daily staffing budget")
    target_within: float = Field(0.8, ge=0, le=1, title="Target share answered in time")


class SupportQueueScenario(Scenario):
    id = "service_desk.support_queue"
    name = "Support Desk Queue"
    description = "Tickets arrive at random and wait for a free agent."
    objective = "Answer tickets quickly without overstaffing."
    Params = Params
    metrics = (
        MetricSpec("total_cost", "Cost incl. breach penalties", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Staffing cost", "$", role="cost"),
        MetricSpec("answered", "Tickets started before closing", "%", "max", role="completion"),
        MetricSpec("within_target", "Answered within target", "%", "max", converge=True, role="service"),
        MetricSpec("utilization", "Agent utilisation", "%", "max", role="utilization"),
        MetricSpec("mean_wait", "Mean wait", "min"),
    )
    strategies = (
        StrategySpec("fifo", "First come, first served", "Answer in arrival order."),
        StrategySpec("shortest", "Shortest job first", "Answer the quickest ticket first (needs perfect triage)."),
        StrategySpec("flex", "Extra flex agent", "First come, first served with one more agent for part of the day.",
                     {"share": Knob(0.1, 1.0, 0.5, False, "Share of day the extra agent works")}),
    )
    presets = {"incident_day": {"arrivals_per_hour": 1.3}}
    assumptions = [
        "Poisson arrivals and exponential handling times; the desk starts empty each day.",
        "Tickets never abandon. Work in progress at closing is finished; waiting tickets are unanswered.",
        "Success: target share met within budget. Critical failure: under 50% answered within target.",
    ]

    order = 1
    preview = "queue"
    visuals = {'scenery': 'none', 'nodes': {'customer': {'shape': 'orb', 'color': '#e6eefc'}, 'facility': {'shape': 'block', 'color': '#22c1b5'}}, 'movers': {'ticket': {'shape': 'dart', 'color': '#ff5fd2', 'idle': 'hide'}}, 'props': [
        {'type': 'line', 'label': 'Tickets waiting', 'gauge': 'Waiting tickets', 'unit': 'ticket', 'at': 'DESK', 'offset': [-9, 5], 'color': '#ff5fd2', 'shape': 'person'},
        {'type': 'slots', 'label': 'Agents', 'gauge': 'Busy agents', 'unit': 'agent', 'at': 'DESK', 'offset': [3, 7], 'capacity': 'agents', 'color': '#22c1b5'},
    ]}
    constraints = ('budget', 'target_within', 'wait_target_minutes')
    example = 'support desk with 5 agents and 30 tickets per hour'
    keywords = ("support desk", "help desk", "tickets", "service desk", "queue")
    aliases = {"agents": ("agents",), "arrivals_per_hour": ("tickets per hour", "tickets an hour"), "budget": ("budget",)}

    def duration(self, params):
        return params.hours

    def sample_environment(self, p, ctx, rng):
        expected = p.arrivals_per_hour * p.hours
        gaps = rng.exponential(1 / p.arrivals_per_hour, int(expected + 8 * np.sqrt(expected) + 20))
        times = np.cumsum(gaps)
        times = times[times < p.hours]
        return {"arrive": times.tolist(), "handle": rng.exponential(p.handle_minutes / 60, len(times)).tolist()}

    def simulate(self, p, ctx, w, strategy_id, knobs, rec=None, events=()):
        env = simpy.Environment()
        queue = simpy.PriorityStore(env)
        waits, busy, serving = [], [0.0], [0]
        if rec:
            rec.node("IN", 12, 20, "customer", "Incoming tickets")
            rec.node("DESK", 28, 20, "facility", "Support desk")
            rec.gauge("Busy agents", 0, 0, p.agents + 1, "DESK", high=None)
            rec.edge("IN", "DESK")

        def arrivals():
            for i, at in enumerate(w["arrive"]):
                yield env.timeout(at - env.now)
                rank = w["handle"][i] if strategy_id == "shortest" else at
                queue.put((rank, i))
                if rec:
                    rec.move(f"T{i % 12}", "ticket", "IN", "DESK", env.now, env.now + 0.1)
                    rec.gauge("Waiting tickets", env.now, len(queue.items), 20, "DESK")

        def agent(until):
            while env.now < until:
                _, i = yield queue.get()
                if env.now >= until:
                    queue.put((w["handle"][i] if strategy_id == "shortest" else w["arrive"][i], i))
                    return
                waits.append(env.now - w["arrive"][i])
                busy[0] += max(0.0, min(env.now + w["handle"][i], p.hours) - env.now)
                serving[0] += 1
                if rec:
                    rec.gauge("Busy agents", env.now, serving[0], p.agents + 1, "DESK", high=None)
                yield env.timeout(w["handle"][i])
                serving[0] -= 1
                if rec:
                    rec.gauge("Busy agents", env.now, serving[0], p.agents + 1, "DESK", high=None)

        env.process(arrivals())
        for _ in range(p.agents):
            env.process(agent(p.hours))
        staffed = p.agents * p.hours
        if strategy_id == "flex":
            env.process(agent(p.hours * knobs["share"]))
            staffed += p.hours * knobs["share"]
        env.run(until=p.hours)
        total = len(w["arrive"])
        in_time = sum(x * 60 <= p.wait_target_minutes + 1e-9 for x in waits)
        within = in_time / total if total else 1.0
        operating = staffed * p.agent_hour_cost
        return {
            "total_cost": operating + (total - in_time) * p.breach_penalty, "operating_cost": operating,
            "answered": len(waits) / total if total else 1.0, "within_target": within,
            "utilization": min(1.0, busy[0] / staffed),
            "mean_wait": 60 * float(np.mean(waits)) if waits else 0.0,
            "success": float(within >= p.target_within and operating <= p.budget),
            "failure": float(within < 0.5),
        }
