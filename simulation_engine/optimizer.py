"""Optuna tuning of strategy settings, on random worlds that are never used for evaluation."""
import optuna

from .monte_carlo import run_batch
from .registry import get_scenario
from .scenario_generator import TUNING

optuna.logging.set_verbosity(optuna.logging.WARNING)


def tune_strategy(scenario_id: str, params: dict, strategy_id: str, seed: int,
                  trials: int = 20, runs_per_trial: int = 60, events: tuple = ()) -> dict:
    """Minimise the mean objective cost. Top-level so it can run in a worker process."""
    scenario = get_scenario(scenario_id)
    spec = scenario.strategy(strategy_id)
    if not spec.knobs:
        return {"knobs": {}, "tuned": False}
    key = scenario.objective_key()

    def loss(trial):
        knobs = {n: trial.suggest_int(n, int(k.low), int(k.high)) if k.integer
                 else trial.suggest_float(n, k.low, k.high) for n, k in spec.knobs.items()}
        return float(run_batch(scenario_id, params, {strategy_id: knobs}, seed, 0, runs_per_trial,
                               TUNING, events)[strategy_id][key].mean())

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed % 2**32))
    study.enqueue_trial(spec.defaults())  # defaults compete too, so tuning never does worse on its own sample
    study.optimize(loss, n_trials=trials)
    return {"knobs": study.best_params, "tuned": True, "tuning_loss": study.best_value,
            "default_loss": study.trials[0].value, "trials": trials, "runs_per_trial": runs_per_trial}
