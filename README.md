# RealitySim Mini

A browser-based "holodeck" simulation lab. First domain: logistics and supply chain.
Everything runs locally with free, open-source software. No API keys.

> Probabilities shown are frequencies **inside a simulation under documented assumptions**.
> They are not verified real-world probabilities.

**Status: proof of concept, under active development.** Engine, API and live-session logic are covered by
`pytest`. The holodeck interface has had only early browser checks.

## Run

```bash
uv venv --python 3.14 .venv && uv pip install -r requirements.txt
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The page loads Three.js, GSAP, Plotly and fonts from public CDNs, so it needs
internet access. Docker: `docker compose up --build` (not yet tested).

There is no authentication. Keep it bound to your own machine.

## Test

```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/e2e.py     # every scenario through a running server
```

## Layout

| Folder | Contents |
|---|---|
| `simulation_engine/` | Topic-neutral core: plugin contract, Monte Carlo, adaptive controller, Optuna tuning, statistics |
| `domains/` | One folder per topic. `logistics/` has five scenarios; `service_desk/` is a non-logistics sample |
| `backend/` | FastAPI, SQLite storage, background workers, live session, typed-command parser |
| `frontend/` | Vanilla JS and Three.js holodeck |

- The server owns the live simulation clock and positions. The browser sends commands and draws frames.
- Typed commands use local keyword rules. This is **not** a language model.
- City buildings are scenery. Roads, stops and vehicles come from the simulation.
