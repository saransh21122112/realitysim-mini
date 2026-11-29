"""Batched Monte Carlo execution. `run_batch` is a top-level function so worker processes can call it."""
import json
from functools import lru_cache

import numpy as np

from .registry import get_scenario
from .scenario_generator import EVAL, WORLD, rng_for


@lru_cache(maxsize=8)
def _world(scenario_id: str, params_json: str, seed: int):
    scenario = get_scenario(scenario_id)
    params = scenario.Params(**json.loads(params_json))
    return scenario, params, scenario.prepare(params, rng_for(seed, WORLD))


def world(scenario_id: str, params: dict, seed: int):
    return _world(scenario_id, json.dumps(params, sort_keys=True), seed)


def run_batch(scenario_id: str, params: dict, strategies: dict, seed: int,
              start: int, count: int, stream: int = EVAL, events: tuple = ()) -> dict:
    """Run indices [start, start+count) for every strategy. strategies = {id: knobs}.

    Returns {strategy_id: {metric_key: np.ndarray}}. All strategies see the same environment per index.
    """
    scenario, p, ctx = world(scenario_id, params, seed)
    keys = [m.key for m in scenario.all_metrics()]
    out = {sid: {k: np.empty(count) for k in keys} for sid in strategies}
    for i in range(count):
        env = scenario.sample_environment(p, ctx, rng_for(seed, stream, start + i))
        for sid, knobs in strategies.items():
            result = scenario.simulate(p, ctx, env, sid, knobs, events=events)
            for k in keys:
                out[sid][k][i] = result[k]
    return out


def concat(batches: list[dict]) -> dict:
    return {sid: {k: np.concatenate([b[sid][k] for b in batches]) for k in batches[0][sid]}
            for sid in batches[0]}
