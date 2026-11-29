"""Run every scenario through the live HTTP API with two configurations. Usage: python scripts/e2e.py [url]"""
import sys
import time

import httpx

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
client = httpx.Client(base_url=base, timeout=60)
for _ in range(40):
    try:
        client.get("/api/dashboard").raise_for_status()
        break
    except httpx.HTTPError:
        time.sleep(0.5)

failed = 0
for scenario in client.get("/api/scenarios").json()["scenarios"]:
    presets = list(scenario["presets"])
    for label, body in (("default, 100k budget", {"max_runs": 100_000}),
                        (f"{presets[0] if presets else 'second seed'} + tuning",
                         {"max_runs": 1000, "seed": 7, "preset": presets[0] if presets else None,
                          "tune": True, "tune_trials": 10})):
        r = client.post("/api/experiments", json={"scenario_id": scenario["id"],
                                                  "name": f"{scenario['name']}: {label}", **body})
        r.raise_for_status()
        eid = r.json()["id"]
        while (e := client.get(f"/api/experiments/{eid}").json())["status"] in ("queued", "running"):
            time.sleep(1)
        res = e["results"]
        if not res or e["status"] not in ("converged", "not_converged"):
            print("FAIL", scenario["id"], label, e["status"], e["error"])
            failed += 1
            continue
        for s in res["strategies"]:
            t = client.get(f"/api/experiments/{eid}/trace", params={"strategy": s})
            t.raise_for_status()
            assert t.json()["movers"] or t.json()["gauges"], (scenario["id"], s)  # map-free topics only have gauges
        top = res["ranking"][0]["id"]
        winner = top if res["ranking"][0]["qualifies"] else "none-qualify"
        gap = res.get("top_two")
        print(f"{scenario['id']:24s} {label:28s} {e['status']:13s} n={res['runs_per_strategy']:>6,} "
              f"{res['elapsed_s']:6.1f}s winner={winner:14s} success={res['summaries'][top]['success']['mean']:.3f} "
              f"{'' if not gap else 'separated' if gap['separated'] else 'tie'}", flush=True)
        if e["status"] == "not_converged":
            for f in res["assessment"]["failing"][:3]:
                print(f"      unmet: {f['strategy']}/{f['metric']} half={f['half_width']:.4f} drift={f['drift']:.4f}")
sys.exit(1 if failed else 0)
