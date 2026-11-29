import sys
sys.path.insert(0, ".")
from simulation_engine.monte_carlo import run_batch
from simulation_engine.registry import get_scenario
def show(sid, **kw):
    sc = get_scenario(sid)
    out = run_batch(sid, sc.Params(**kw).model_dump(), {s.id: s.defaults() for s in sc.strategies}, 42, 0, 200)
    print(sid.split(".")[1], kw, " | ".join(f"{k}: ok={a['success'].mean():.2f} fail={a['failure'].mean():.2f} cost={a['operating_cost'].mean():.0f}" for k, a in out.items()))
show("logistics.routing", vehicles=4, deadline_hours=5.0, traffic_uncertainty=0.35)
show("logistics.routing", vehicles=3, deadline_hours=5.0, traffic_uncertainty=0.35, orders=50)
show("logistics.routing", vehicles=4, deadline_hours=4.5, traffic_uncertainty=0.35, orders=50)
show("logistics.fleet", orders_per_day=29)
show("logistics.fleet", orders_per_day=30, mtbf_hours=90)
print("--- defaults"); show("logistics.routing"); show("logistics.fleet")
