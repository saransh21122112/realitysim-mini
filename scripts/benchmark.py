import sys, time
sys.path.insert(0, ".")
from concurrent.futures import ProcessPoolExecutor
from simulation_engine.adaptive_controller import run_experiment
if __name__ == "__main__":
    tight = {"proportion_half_width": 1e-5, "relative_half_width": 1e-5, "stability": 1e-5}
    with ProcessPoolExecutor(9) as pool:
        for sid in ("logistics.warehouse", "logistics.routing", "logistics.supply_chain", "logistics.demand", "logistics.fleet"):
            r = run_experiment({"scenario_id": sid, "max_runs": 100_000, "criteria": tight}, pool, parallelism=9)
            print(f"{sid}: {r['status']} n={r['runs_per_strategy']:,} x {len(r['strategies'])} strategies in {r['elapsed_s']:.0f}s", flush=True)
