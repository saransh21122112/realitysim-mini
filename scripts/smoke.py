"""Quick per-scenario speed and outcome check with default settings."""
import sys, time
sys.path.insert(0, ".")
from simulation_engine.monte_carlo import run_batch
from simulation_engine.registry import all_scenarios

for sid, sc in all_scenarios().items():
    strategies = {s.id: s.defaults() for s in sc.strategies}
    t = time.perf_counter()
    out = run_batch(sid, sc.Params().model_dump(), strategies, 42, 0, 200)
    ms = (time.perf_counter() - t) / 200 * 1000
    print(f"{sid}: {ms:.2f} ms per run (all strategies)")
    for k, a in out.items():
        print(f"   {k:15s} " + " ".join(f"{m.key}={a[m.key].mean():.4g}" for m in sc.all_metrics()))
