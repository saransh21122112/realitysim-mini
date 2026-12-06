# RealitySim Mini

A browser-based "holodeck" simulation lab. Describe or pick a system, watch it play out in 3D, then test
different plans thousands of times to see which hold up. It starts with logistics, and new topics can be added or
designed with AI. The simulation runs locally with free, open-source software; AI features are optional.

> **Read this first.** "90% success" means a plan succeeded in 90% of runs **inside the model, under its
> assumptions**. It is not a verified real-world probability. Do not use results for medical, safety, legal or
> money decisions without expert review and real data.

**Status:** proof of concept. Tested with `pytest`, `node --test`, live end-to-end runs and automated browser
checks. Not tested: a real microphone, PostgreSQL, and AI providers other than Claude Code.

![The fleet simulation: a depot, vehicles on jobs, waiting jobs and workshop bays](docs/images/world.jpg)

**Contents:** [Architecture](#architecture) · [How it works](#how-it-works) · [Setup](#setup) ·
[Use it end to end](#use-it-end-to-end) · [Read the results](#read-the-results) · [Topics](#topics) ·
[Voice and AI](#voice-and-ai) · [Safety](#safety) · [Development](#development)

## Architecture

Dotted lines can leave your computer. Everything else stays on it.

```mermaid
flowchart TB
    you(["You: click, type or speak"])

    subgraph browser["1 · Browser"]
        direction LR
        console["Command console<br/>text and voice"]
        panels["Panels, analysis<br/>settings, results"]
        chamber["3D chamber<br/>draws server values"]
        approve["Approval rules<br/>AI changes wait for you"]
    end

    subgraph server["2 · Local server"]
        direction LR
        live["Live session<br/>owns time and positions"]
        runner["Experiment runner<br/>background job queue"]
        computer["Computer chat<br/>answers and proposes"]
        designer["Model designer<br/>drafts, you approve"]
    end

    subgraph engine["3 · Engine"]
        direction LR
        controller["Adaptive controller<br/>more runs or stop, tuning"]
        workers["Monte Carlo workers<br/>many processor cores"]
        stats["Statistics and winner<br/>cheapest within limits"]
        contract{{"Shared topic<br/>contract"}}
        controller --> workers --> stats
        workers --> contract
    end

    subgraph disk["4 · On your disk"]
        direction LR
        builtin["Built-in topics<br/>logistics<br/>and samples"]
        recipes["Approved AI recipes<br/>data, not code"]
        db[("Saved experiments<br/>SQLite")]
    end

    subgraph outside["Outside (optional)"]
        direction LR
        speech["Browser speech service"]
        ai["AI service<br/>Claude Code by default"]
        web["Web search<br/>design only"]
    end

    you <--> browser
    chamber <-->|"commands,<br/>live values"| live
    panels <-->|"experiments,<br/>progress"| runner
    approve <-->|"chat,<br/>proposals"| computer
    approve <-->|"draft,<br/>approval"| designer
    live -->|"one run"| contract
    runner -->|"many runs"| controller
    contract -->|"loads"| builtin
    contract -->|"loads"| recipes
    runner -->|"results"| db
    console -. "audio if<br/>mic is on" .-> speech
    computer <-. "AI only" .-> ai
    designer <-. "AI only" .-> ai
    ai <-.-> web

    classDef ext stroke:#7c4dbe,stroke-width:2px,stroke-dasharray:6 4
    class speech,ai,web ext
```

| Layer | What it does |
|---|---|
| **Browser** | Shows things and sends your commands. It never calculates results. The approval rules make AI changes wait for you |
| **Local server** | Checks every request, owns simulated time and positions, runs experiments in the background |
| **Engine** | Knows no topic. Monte Carlo on many cores, adaptive run count, optional tuning, statistics and winner |
| **Shared topic contract** | What every topic provides: settings, random world, plans, measures, 3D description |
| **On your disk** | Built-in topics, approved AI recipes (data, not code), saved experiments in SQLite |

## How it works

### Running experiments

```mermaid
sequenceDiagram
    actor U as You
    participant B as Browser
    participant S as Server
    participant E as Engine (worker processes)
    U->>B: Run experiments
    B->>S: settings, plans, seed, winner limits
    S->>S: check inputs and save
    loop until stable or run limit reached
        S->>E: next batch (same random worlds for every plan)
        E-->>S: outcomes
        S-->>B: progress and the reason to stop or add runs
    end
    S->>S: winner = cheapest plan within your limits, or none
    S-->>B: converged, not converged or cancelled
```

Runs start at 1,000 per plan, go to 10,000, then grow in steps up to your limit (at most 100,000).

### Talking to the Computer

```mermaid
flowchart TD
    say["You type or speak"] --> short{"Short command?<br/>e.g. pause"}
    short -- yes --> local["Handled locally,<br/>runs at once"]
    short -- no --> ai["AI gets message,<br/>chat, settings<br/>and results.<br/>No tools"]
    ai --> check["Server drops<br/>bad values"]
    check --> kind{"Only viewing or playback?"}
    kind -- yes --> now["Runs at once"]
    kind -- no --> wait["Confirmation card"]
    wait -- Confirm --> do["Change is made"]
    wait -- Discard --> none["Nothing changes"]
```

### AI designs a new topic

```mermaid
flowchart LR
    d["You describe the system<br/>and the decision"] --> r["AI researches<br/>with web search"]
    r --> j["AI fills in a recipe<br/>(data, not code)"]
    j --> v["App checks and<br/>test-runs it,<br/>drops unseen<br/>citations"]
    v --> you{"You review inputs<br/>and sources"}
    you -- "edit, approve" --> save["Saved and runnable"]
    you -- discard --> drop["Deleted draft"]
```

## Setup

Needs Python 3.12+ with [`uv`](https://docs.astral.sh/uv/), and Node 22+.

```bash
git clone https://github.com/saransh21122112/realitysim-mini.git && cd realitysim-mini
uv venv --python 3.14 .venv && uv pip install -r requirements.txt
(cd frontend && npm install && npm run build)
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. After the first time, only the last command is needed. `Ctrl+C` stops it.
Sign-in is **off until you create the first account** (Accounts page, "Protect this instance"): then every person needs a username and
password, with roles viewer, analyst and admin, and an audit history that names who did what. Accounts are stored in the local database.
Keep the server on your own computer or a network you trust: it has no HTTPS of its own, and passwords travel in plain text without it.

### Optional: Turso as the database

By default everything is stored in `data/realitysim.db`. To use a [Turso](https://turso.tech) database instead:

```bash
turso db create realitysim                       # once
# put these two lines in .env (gitignored, never commit it):
#   REALITYSIM_TURSO_URL=libsql://<your-db>.turso.io
#   REALITYSIM_TURSO_TOKEN=<output of: turso db tokens create realitysim>
uv venv .venv-turso --python 3.13                # the libSQL driver has no Python 3.14 build yet
uv pip install --python .venv-turso/bin/python -r requirements.txt -r requirements-turso.txt
scripts/run-turso.sh                             # starts the server on Turso
```

The variable names are specific on purpose: other tools use `TURSO_DATABASE_URL`, and this app never reads those, so it cannot write into
another project's database. `DATABASE_URL` (any SQLAlchemy URL) still takes priority. Tables are created on first start.
Tested against a hosted Turso database (sign-in, lockout, an experiment and the audit history). Existing local data is not copied across.

### Optional: Docker

```bash
docker compose up --build        # http://127.0.0.1:8000, data in a Docker volume
```

The image runs as a non-root user and has a health check (`/api/health`). Sign-in works the same way: create the first account on the
Accounts page. Tested: the image builds, starts healthy, runs experiments on its worker pool, and keeps its data and sign-in across a restart.

Turso inside Docker: the libSQL driver has no prebuilt Linux ARM version, so it is left out by default. On an x86 machine, or with
emulation, build with `docker build --platform linux/amd64 --build-arg WITH_TURSO=1 .` and pass `REALITYSIM_TURSO_URL` and
`REALITYSIM_TURSO_TOKEN` in `.env` (compose reads it). The x86 Turso image was not built here.

### Optional: HTTPS behind a proxy

The server speaks plain HTTP. For anything beyond your own machine, put a TLS proxy in front, for example Caddy:

```
realitysim.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

and start the server with `TRUST_PROXY=1 ALLOWED_HOSTS=realitysim.example.com`. The session cookie is then marked `Secure` when the proxy says the
request was HTTPS. Without `TRUST_PROXY=1` that header is ignored, so a client cannot fake it.

## Use it end to end

```mermaid
flowchart LR
    a["1 Choose<br/>a topic"] --> b["2 Press play<br/>and watch"] --> c["3 Change<br/>settings"] --> d["4 Set winner<br/>limits"] --> e["5 Run<br/>experiments"] --> f["6 Read<br/>results"]
    f --> g["7 Try what-if"] --> e
    f --> h["8 Revisit saved<br/>experiments"]
```

**Example: how many delivery vans?**

1. Choose **Delivery Route Optimization** at the top.
2. Press **play**. Red roads are slow. Hover a van for its status and speed.
3. **Settings → Setup**: set vans, warehouses and orders, then **Update 3D world**.
4. Under **To win, a strategy needs**, keep or change the limits (default: success ≥ 80%, serious failures ≤ 5%).
5. **Run experiments.** Results shows progress and why runs are added. You can cancel.
6. Read the winner, or **No acceptable strategy**, and open the full analysis to see why.
7. Change one thing, or use **Settings → Live changes** and **What-if** (branches, then *Compare outcomes*).
8. Find it again under **Results → Saved experiments**. Open it in the chamber or download it.

The same settings and seed give the same results.

| On screen | What it does |
|---|---|
| Top middle | Pick the topic. "Watching" names the plan shown in 3D |
| Top right | Design with AI, reset 3D view, light/dark theme, command help |
| Left | Live numbers and the most important alert |
| Bottom | Microphone and typing box; play, timeline, step, reset, replay, speed |
| Buttons | **Settings**, **Run experiments**, **Results** |
| 3D world | Drag to rotate, scroll to zoom, double-click to reset |

The 3D world shows **one** run; experiments summarise many. A figure may stand for several items, and its label
gives the scale and exact number. Positions in schematic views, including crowds, are not real locations.

## Read the results

![Results panel reporting no acceptable strategy](docs/images/results.jpg)

| Word | Plain meaning |
|---|---|
| **Winner** | The cheapest plan, counting penalties, that meets both limits |
| **No acceptable strategy** | Every plan missed a limit. This is a real answer, not an error |
| Success / failure | Share of runs meeting the goals / having a serious failure, as the topic defines them |
| 95% interval | Uncertainty from a limited number of runs. It does not cover mistakes in the model |
| Borderline | So close to a limit that more runs could change pass or fail |
| Converged | Numbers stopped moving much. It does **not** mean the model is right |
| Not converged | The run limit came first. Treat close differences with care |

The winner rule is `rank_strategies()` in `simulation_engine/evaluators.py`. It uses the estimates; tail cost is
not part of it. Tuning lowers average cost and does not aim at your limits.

## Topics

![The toy outbreak topic: a coloured crowd and beds over capacity](docs/images/layouts.jpg)

| Topic | Question it helps explore | 3D view |
|---|---|---|
| Delivery routing | How should routes be planned? | City map, vehicles, traffic |
| Warehouse | When and how much to reorder? | Shelves and picking queue |
| Supply chain | Which sourcing plan copes with disruption? | Suppliers, shipments, stock shelves |
| Fleet | When to service vehicles? | Depot, job queue, workshop bays |
| Demand forecasting | Which forecast gives better stock decisions? (CSV upload) | Shelves and shoppers |
| Support desk *(sample)* | How to queue and staff tickets? | Waiting line and agents |
| Outbreak *(toy sample, not medical guidance)* | How do simple responses affect bed demand? | Crowd and hospital beds |

A new topic needs no change to the engine, server or interface unless it needs a new kind of shape:
[how to add one](docs/ADDING_A_DOMAIN.md). Formulas and limits of each model: [model notes](docs/MODELS.md).

## Voice and AI

| Say or type | Result (handled by the app) |
|---|---|
| play, pause, step, reset, replay, speed 4 | Control time |
| run experiments, cancel run, show results | Experiments |
| add rush orders 20 *(routing)* | Live change |
| switch to fleet management | Open a topic |
| light mode, dark mode, reset view, help | Screen |
| design a simulation for … | Open the AI design screen |

Anything else goes to the **Computer**, which can answer, ask a question or propose changes. Its explanations can
be wrong.

![The Computer proposing changes and waiting for confirmation](docs/images/computer.jpg)

**AI-designed topics:** press the sparkle button, describe the system and decision, then review every input.
"Cited, not verified" means the page was retrieved, **not** that it says what is claimed. "AI estimate" is a guess.

![Review screen showing where each input came from](docs/images/ai-review.jpg)

By default AI uses your signed-in `claude` command and your plan. Claude API, OpenAI, Gemini, Grok and local
models can be configured ([details](docs/AI.md)); only Claude Code has been tested live, and the OpenAI-style
connections cannot search the web.

**Privacy:** voice uses the browser's speech feature (Chrome, Edge, Safari; not Firefox). Some browsers,
**including Chrome, send your audio to their maker's servers**. The microphone is off until you turn it on. Short
commands are handled locally; **longer typed or spoken messages and design requests go to your AI service**.

**Medicine and biology:** the app **cannot** tell whether a vaccine, drug or treatment works in any species, from
genetics or otherwise, or how to change it.

## Safety

| Risk | Protection | Still your job |
|---|---|---|
| Another website controls the app | Cross-site writes and live connections are rejected; local host names only | Create accounts to require sign-in; keep it off the open internet |
| Web pages try to run something | Design uses web search only by default; recipes are data, never code | Check the inputs |
| AI changes things on its own | Only a short viewing/playback list runs without confirmation | Read the card |
| Invented sources | Citations must match a retrieved page | Open the link |

## If something goes wrong

| Problem | Try |
|---|---|
| "Build the interface first" | `cd frontend && npm install && npm run build`, then restart |
| "Reconnecting" | Check the server terminal is still running |
| 3D view looks odd | Reset view or double-click; reload after updating |
| Slow or stuck | Check the computer is awake; choose low 3D quality |
| AI unavailable | Check `claude` is installed and signed in, or your provider key |

## Development

```bash
.venv/bin/python -m pytest -q          # engine, server, AI safety, layouts
(cd frontend && npm test)              # voice commands, approval rules, 3D maths
.venv/bin/python scripts/e2e.py        # every topic through a running server (adds saved experiments)
```

For interface work, run `npm run dev` in `frontend/` (port 5173) beside the server.

| Folder | Contents |
|---|---|
| `simulation_engine/` | Topic-neutral engine and safe recipe runner |
| `domains/` | One folder per topic |
| `backend/` | FastAPI, SQLite, background runs, live session, AI connections |
| `frontend/` | React, Three.js, Plotly |
| `docs/` | Notes, [diagram source](docs/architecture.mmd), HTML pages |

The same material is available as styled pages, `docs/guide.html` and `docs/architecture.html` (with a
[picture version of the diagram](docs/architecture.svg)). GitHub shows HTML as source, so open those two after
downloading.

**Speed (older measurement, before timed changes were added):** on a 10-core Mac, 100,000 runs per plan took 9 to
53 s for four topics and about 7.5 minutes for fleet.

**Not built:** single sign-on, password recovery by email, built-in HTTPS (use a proxy), per-workspace data separation, real maps or traffic data, a distributed job queue, WebGPU, AI-written
Python models, cloud hosting. PostgreSQL is untested.
