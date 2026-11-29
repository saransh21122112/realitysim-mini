# RealitySim Mini

A browser-based "holodeck" simulation lab. First domain: logistics and supply chain.
The simulation itself runs locally with free, open-source software. Designing a new topic with AI is optional and uses an AI service.

> Probabilities shown are frequencies **inside a simulation under documented assumptions**.
> They are not verified real-world probabilities.

**Status: proof of concept.** Engine, API, live sessions and typed commands are covered by `pytest`; the
interface was checked with automated browser scripts. Docker and PostgreSQL are untested.

## Run

Needs Python 3.12+ with `uv`, and Node 22+.

```bash
uv venv --python 3.14 .venv && uv pip install -r requirements.txt
(cd frontend && npm install && npm run build)
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Libraries and fonts are bundled by the build, so the running app
works offline. For interface development run `npm run dev` in `frontend/` (port 5173) beside the server. Docker: `docker compose up --build` (not yet tested).

There is no authentication. Keep it bound to your own machine.

## Use
The 3D world fills the screen. The bottom bar is all you need to start.

- **Speak or type** in the command bar, e.g. *"play"*, *"run experiments"*, *"add rush orders 20"*,
  *"switch to fleet management"*, or describe a new simulation and say *"confirm"*. **?** lists the commands.
- **Play** and the timeline control simulated time. **Run experiments** compares strategies over thousands of runs.
- **Settings**: *Setup*, *Live changes* (alter the world mid-run) and *What-if* (branches and comparison).
- **Results**: progress, the winner, alerts, event log and the full analysis.
- The sun/moon button switches themes. Drag the world to rotate it, scroll to zoom, double-click to reset.

### The Computer
Type or say anything that isn't a short command, e.g. *"why did that strategy win?"* or *"what happens in a storm
with two more vans?"*. It asks questions, explains results and proposes changes. **It asks you to confirm**
before changing anything or running experiments. Each AI reply uses your plan or API key.

### AI-designed simulations
Press the sparkle button (or say *"design a simulation for …"*). An AI researches the topic and drafts a model;
you check the inputs and sources, then approve it. By default this uses your signed-in `claude` command.
**Cited does not mean verified**, and models are not validated against real outcomes. See [docs/AI.md](docs/AI.md)
for providers (Claude, OpenAI, Gemini, Grok, local) and safety.

### Voice
Voice control uses the browser's speech recognition (Chrome, Edge, Safari; not Firefox). **Some browsers,
including Chrome, send audio to their vendor's servers to transcribe it**, so voice is not local-only. The
microphone is off until you turn it on. Typed commands stay on your machine. It has been tested with a
simulated speech engine, **not with a real microphone**.

## Speed
Older measurement, taken before timed changes were added to the models. On a 10-core Mac (9 workers), 100,000 runs per strategy took 9 to 53 s for four scenarios and about
7.5 minutes for fleet (`scripts/benchmark.py`). Default settings usually converge at 20,000 or fewer.

## How the winner is chosen
The cheapest strategy (mean cost including penalties) that has **success at least 80%** and **serious failures at
most 5%** wins. Change both limits in *Settings* before an experiment. If none qualifies there is **no winner**;
strategies are listed closest to the limits first, without a recommendation. "Borderline" means the result is
within statistical uncertainty of a limit. The rule is in `rank_strategies()` in
`simulation_engine/evaluators.py`. Pass/fail uses the estimates, and tail cost is not part of the rule.

## Not included
Authentication, multiple users, real maps or traffic data, a distributed job queue, WebGPU (WebGL only),
AI-written Python models, topic-specific 3D layouts, cloud hosting.

Start here (open in a browser): [how to use it](docs/guide.html) and [how it is built](docs/architecture.html).
More: [model assumptions](docs/MODELS.md), [adding a topic](docs/ADDING_A_DOMAIN.md).

## Test

```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/e2e.py     # every scenario through a running server
(cd frontend && npm test)           # voice command matching
```

## Layout

| Folder | Contents |
|---|---|
| `simulation_engine/` | Topic-neutral core: plugin contract, Monte Carlo, adaptive controller, Optuna tuning, statistics |
| `domains/` | One folder per topic. `logistics/` has five scenarios; `service_desk/` is a non-logistics sample |
| `backend/` | FastAPI, SQLite storage, background workers, live session, typed-command parser |
| `frontend/` | React (Vite) voice-first interface over a Three.js holodeck; light and dark themes; Ionicons; Plotly |

- The server owns the live simulation clock and positions. The browser sends commands and draws frames.
- Short commands use local rules. Longer messages go to the AI (the Computer); AI also designs new models.
- City buildings are scenery. Roads, stops and vehicles come from the simulation.
