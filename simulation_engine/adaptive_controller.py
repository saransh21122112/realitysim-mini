"""Adaptive execution: run to a checkpoint, test statistical criteria, decide whether to buy more runs."""
import time
from concurrent.futures import Executor, Future
from dataclasses import asdict, dataclass

from . import evaluators
from .monte_carlo import concat, run_batch
from .optimizer import tune_strategy
from .registry import get_scenario
from .scenario_generator import EVAL, apply_preset

HARD_MAX_RUNS = 100_000


@dataclass(frozen=True)
class Criteria:
    proportion_half_width: float = 0.01   # absolute, e.g. +/-1 percentage point
    relative_half_width: float = 0.01     # means: CI half-width / |mean|
    stability: float = 0.01               # max drift between checks (same units as above)


def checkpoints(max_runs: int) -> list[int]:
    points = [1000, *range(10_000, HARD_MAX_RUNS + 1, 10_000)]
    return [c for c in points if c < max_runs] + [max_runs]


def assess(arrays: dict, previous_n: int, specs, criteria: Criteria) -> dict:
    """Check every converge-flagged metric of every strategy. Pure function of the data."""
    failing, worst = [], 0.0
    for sid, data in arrays.items():
        for m in (m for m in specs if m.converge):
            values = data[m.key]
            mean, before = float(values.mean()), float(values[:previous_n].mean())
            if m.kind == "proportion":
                lo, hi = evaluators.wilson(float(values.sum()), len(values))
                half, drift = (hi - lo) / 2, abs(mean - before)
                limit, drift_limit = criteria.proportion_half_width, criteria.stability
            else:
                lo, hi = evaluators.mean_ci(values)
                scale = max(abs(mean), 1e-9)
                half, drift = (hi - lo) / 2 / scale, abs(mean - before) / scale
                limit, drift_limit = criteria.relative_half_width, criteria.stability
            ratio = max(half / limit, drift / drift_limit)
            worst = max(worst, ratio)
            if ratio > 1:
                failing.append({"strategy": sid, "metric": m.key, "half_width": half, "limit": limit,
                                "drift": drift, "drift_limit": drift_limit})
    return {"converged": not failing, "failing": failing, "worst_ratio": worst}


class Cancelled(Exception):
    pass


class _Inline(Executor):
    def submit(self, fn, /, *args, **kwargs):
        f = Future()
        try:
            f.set_result(fn(*args, **kwargs))
        except BaseException as exc:
            f.set_exception(exc)
        return f


def _gather(futures: list, should_cancel) -> list:
    results = []
    for f in futures:
        if should_cancel():
            for other in futures:
                other.cancel()
            raise Cancelled
        results.append(f.result())
    return results


def run_experiment(config: dict, executor: Executor | None = None, on_event=lambda e: None,
                   should_cancel=lambda: False, parallelism: int = 1) -> dict:
    """config: scenario_id, params, strategies (ids), seed, max_runs, tune, tune_trials, preset, criteria, limits, batch_size."""
    executor = executor or _Inline()
    scenario = get_scenario(config["scenario_id"])
    sid_list = config.get("strategies") or [s.id for s in scenario.strategies]
    params = apply_preset(scenario, config.get("params", {}), config.get("preset"))
    seed = int(config.get("seed", 42))
    max_runs = min(int(config.get("max_runs", 10_000)), HARD_MAX_RUNS)
    criteria = Criteria(**config.get("criteria", {}))
    events = tuple(scenario.validate_events(config.get("events") or [],
                                            scenario.duration(scenario.Params(**params))))
    specs = scenario.all_metrics()
    strategies = {sid: scenario.strategy(sid).defaults() for sid in sid_list}
    decisions, tuning = [], {}
    started = time.perf_counter()

    def decide(n, action, reason, **extra):
        entry = {"at_runs": n, "action": action, "reason": reason,
                 "elapsed_s": round(time.perf_counter() - started, 2), **extra}
        decisions.append(entry)
        on_event({"type": "decision", "decision": entry})

    arrays, batches, done, status, assessment = None, [], 0, "not_converged", None
    try:
        if config.get("tune"):
            on_event({"type": "phase", "phase": "tuning"})
            futures = [executor.submit(tune_strategy, scenario.id, params, sid, seed,
                                       int(config.get("tune_trials", 20)), 60, events) for sid in sid_list]
            for sid, result in zip(sid_list, _gather(futures, should_cancel)):
                tuning[sid] = result
                strategies[sid] = {**strategies[sid], **result["knobs"]}
            decide(0, "tuned", "Strategy settings tuned on a separate set of random worlds; "
                               "evaluation uses fresh ones.")
        on_event({"type": "phase", "phase": "simulating", "strategies": strategies, "params": params})
        plan = checkpoints(max_runs)
        decide(0, "start", f"Starting with {plan[0]:,} runs per strategy (budget {max_runs:,}).")
        previous = 0
        sim_started = time.perf_counter()
        for batch_number, target in enumerate(plan):
            size = int(config.get("batch_size") or max(50, min(500, (target - done) // 20 or 50)))
            size = min(size, 500)
            while done < target:
                if should_cancel():
                    raise Cancelled
                # One wave per worker, then report progress and re-check cancellation.
                wave, cursor = [], done
                while len(wave) < max(1, parallelism) and cursor < target:
                    count = min(size, target - cursor)
                    wave.append(executor.submit(run_batch, scenario.id, params, strategies, seed, cursor, count, EVAL, events))
                    cursor += count
                batches.extend(_gather(wave, should_cancel))
                done = cursor
                rate = done / (time.perf_counter() - sim_started)
                on_event({"type": "progress", "completed": done, "checkpoint": target, "max_runs": max_runs,
                          "stage": batch_number + 1, "batch_size": size,
                          "runs_per_second": rate,
                          "simulations_per_second": rate * len(strategies),
                          "eta_checkpoint_s": (target - done) / rate,
                          "eta_budget_s": (max_runs - done) / rate})
            arrays = concat(batches)
            batches = [arrays]
            half = previous or max(1, done // 2)  # first check compares against the first half
            assessment = assess(arrays, half, specs, criteria)
            summaries = evaluators.summarize_all(arrays, specs)
            on_event({"type": "interim", "completed": done, "estimates": {
                sid: {m.key: s[m.key]["mean"] for m in specs if m.converge} for sid, s in summaries.items()}})
            if done >= 1000 and assessment["converged"]:
                status = "converged"
                decide(done, "stop", "All monitored intervals are within tolerance and estimates are stable.")
                break
            if done >= max_runs:
                why = (f"{len(assessment['failing'])} monitored estimate(s) still outside tolerance"
                       if not assessment["converged"] else "fewer than the 1,000 runs needed to certify convergence")
                decide(done, "budget_exhausted", f"Convergence NOT established within budget: {why}.",
                       failing=assessment["failing"][:8])
                break
            worst = max(assessment["failing"], key=lambda f: max(f["half_width"] / f["limit"],
                                                               f["drift"] / f["drift_limit"]))
            decide(done, "expand",
                   f"{len(assessment['failing'])} estimate(s) not yet precise or stable "
                   f"(worst: {worst['strategy']} / {worst['metric']}). Expanding to {plan[batch_number + 1]:,}.",
                   failing=assessment["failing"][:8])
            previous = done
    except Cancelled:
        status = "cancelled"
        if batches:
            arrays = concat(batches)
        decide(done, "cancelled", "Cancelled by user. Any results shown are partial.")

    result = {"status": status, "runs_per_strategy": done, "params": params, "events": list(events), "strategies": strategies,
              "tuning": tuning, "decisions": decisions, "criteria": asdict(criteria),
              "elapsed_s": time.perf_counter() - started}
    if arrays is not None:
        summaries = evaluators.summarize_all(arrays, specs)
        limits = {**evaluators.DEFAULT_LIMITS, **(config.get("limits") or {})}
        ranking = evaluators.rank_strategies(summaries, specs, limits)
        result.update(summaries=summaries, ranking=ranking, assessment=assessment, limits=limits)
        # the head-to-head cost comparison only means something between two acceptable strategies
        if len(ranking) > 1 and ranking[1]["qualifies"]:
            key = scenario.objective_key()
            first, second = ranking[0]["id"], ranking[1]["id"]
            gap = evaluators.paired_difference(arrays[first][key], arrays[second][key])
            result["top_two"] = {"first": first, "second": second, "metric": key, **gap}
        if status != "cancelled":
            from .monte_carlo import world
            _, p, ctx = world(scenario.id, params, seed)
            result["diagnostics"] = scenario.diagnostics(p, ctx, strategies, seed)
    return result
