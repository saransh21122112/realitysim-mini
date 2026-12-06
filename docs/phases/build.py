"""Builds docs/phases/*.html from the PHASES list below.

Run:  python3 docs/phases/build.py
Adding a phase = append one dict to PHASES (and any new node to NODES), then re-run. Open index.html.
"""
from html import escape
from pathlib import Path

OUT = Path(__file__).parent

# id: (label, file, column, row). Columns are 0-5, rows are 0-3: browser UI, live scene and libraries, network, backend.
NODES = {
    # lane 0: navigation and the live workbench
    "navrail": ("Nav rail", "Shell.jsx", 0, 0), "home": ("Home", "Shell.jsx", 1, 0), "library": ("Library", "Shell.jsx", 2, 0),
    "workbench": ("Workbench", "docked panels · App.jsx", 3, 0), "results": ("Results report", "Results.jsx", 4, 0),
    # lane 1: experiment, decision and governance pages
    "studio": ("Model Studio", "DesignStudio.jsx", 0, 1), "lab": ("Experiment Lab", "Shell.jsx", 1, 1),
    "decisions": ("Decision Intelligence", "Shell.jsx", 2, 1), "audit": ("Audit history", "Shell.jsx", 3, 1),
    "signin": ("Sign-in + Accounts", "Auth.jsx", 4, 1), "diagnostics": ("System diagnostics", "Shell.jsx", 5, 1),
    # lane 2: scene and libraries
    "chamber": ("Chamber + World", "Three.js, mounted once", 0, 2), "live": ("LiveLink", "live.js", 1, 2),
    "charts": ("Charts", "charts.js", 2, 2), "report": ("Decision brief", "report.js", 3, 2),
    "api": ("API client", "api.js", 4, 2), "progress": ("Progress", "useProgress.js", 5, 2),
    # lane 3: network
    "ws": ("WS /ws/live", "live frames", 1, 3), "rest": ("REST /api", "scenarios · experiments", 4, 3),
    "xws": ("WS /ws/experiments", "progress", 5, 3), "health": ("GET /api/health", "open: ok or degraded", 2, 3),
    # lane 4: server
    "engine": ("Simulation engine", "unchanged", 1, 4), "runner": ("Experiment runner", "Monte Carlo workers", 4, 4),
    "domains": ("Domains", "3 topic packages", 2, 4), "auditdb": ("Audit log", "audit_events table", 5, 4),
    "authsvc": ("Auth guard", "accounts, roles, sessions", 3, 4), "db": ("Database", "SQLite file or Turso", 0, 4), "container": ("Docker image", "non-root, health check", 0, 3),
}
EDGES = [("navrail", "home"), ("home", "api"), ("library", "api"), ("workbench", "chamber"), ("workbench", "live"),
         ("results", "charts"), ("results", "report"), ("results", "api"), ("studio", "api"), ("lab", "api"), ("decisions", "api"), ("audit", "api"), ("rest", "auditdb"), ("signin", "api"), ("authsvc", "db"), ("auditdb", "db"), ("diagnostics", "api"), ("container", "health"), ("health", "db"), ("rest", "db"), ("rest", "authsvc"), ("ws", "authsvc"), ("decisions", "charts"), ("decisions", "report"), ("lab", "progress"), ("live", "ws"), ("api", "rest"),
         ("progress", "xws"), ("ws", "engine"), ("rest", "runner"), ("runner", "engine"), ("domains", "engine")]

PHASES = [
    dict(slug="phase-1-app-shell", n="1", title="App shell, Home, Library and docked Workbench", pr="#1", date="2026-12-02",
         summary="RealitySim stops looking like a demo and starts looking like a product: a persistent navigation rail, a real home page, a simulation library and a three-panel workbench around the 3D world.",
         built=["A left navigation rail: Home, Simulation Library, Workbench, Saved runs, Model Studio, with a Local instance status.",
                "Home: “What would you like to simulate today?”, Create with AI, recent experiments and topic cards from real API data.",
                "Library: simulations grouped by domain, searchable, tagged Implemented, AI-designed or Toy model.",
                "Docked Workbench on screens 1100px and wider: settings on the left, results on the right, command bar and timeline under the 3D world.",
                "Bug fix: a run where no strategy qualifies now says “No qualifying strategy” instead of “Winner”."],
         why=["The old interface was a full-screen 3D scene with floating panels. It showed what was happening but gave no place to start, choose or continue work.",
              "A decision tool needs a stable frame: where am I, what can I open next, what is my live state."],
         impact=["New shell layer on top of the app: the nav rail picks a page, and the Workbench is the only page that shows the 3D scene.",
                 "The Chamber, World and LiveLink are still created once at the root, so switching pages never restarts the simulation or drops the WebSocket.",
                 "No backend change. Home and Library read the existing /api/scenarios and /api/experiments."],
         new=["navrail", "home", "library"], changed=["workbench"],
         files=["frontend/src/components/Shell.jsx", "frontend/src/shell.css", "frontend/src/App.jsx", "frontend/src/components/ResultsSheet.jsx"],
         checked=["All nine simulations load and play, pause and step", "Dark and light themes", "Run experiments, AI confirm flow, 820px layout"],
         open_=["Settings is still the old form, not an entity tree with an inspector"]),
    dict(slug="phase-2-decision-brief", n="2", title="Exportable decision brief", pr="#3", date="2026-12-02",
         summary="A finished experiment can now be handed to someone else as a plain document that states the outcome, the evidence and the limits.",
         built=["“Export decision brief” on the results screen downloads a Markdown file.",
                "It contains the executive outcome, strategy ranking, comparison table with 95% intervals, run count, and assumptions.",
                "A run with no qualifying strategy is written as “No qualifying strategy”, never as a recommendation.",
                "A notice that figures are simulated estimates, not verified real-world outcomes.",
                "Three node tests cover the generator."],
         why=["Decisions are made in meetings, not in the app. A result that cannot leave the screen cannot support a decision.",
              "Keeping the report generator a pure function makes the safety rule (never name an unqualified winner) testable."],
         impact=["One new pure module, report.js, between the Results screen and the API client. It reads data already loaded.",
                 "No new endpoint and no backend change."],
         new=["report"], changed=["results"],
         files=["frontend/src/lib/report.js", "frontend/tests-report.test.js", "frontend/src/components/Results.jsx"],
         checked=["Export produced the right brief for a real saved run", "Node tests: 13 of 13 pass"], open_=["Markdown only: no PDF or print layout"]),
    dict(slug="phase-3-model-studio-flow", n="3", title="Staged Model Studio", pr="#2", date="2026-12-02",
         summary="Creating an AI-designed model is now a visible four-stage process, and the review step separates what is sourced from what is guessed.",
         built=["A stage bar: Describe the system, Research and construct, Validate the model, Review and approve.",
                "The stage follows the real job state, not a fake animation.",
                "Review inputs are split into Source-backed (cited, not verified), AI-estimated and Specified by you.",
                "A clear note that nothing runs until you approve; approval behaviour is unchanged."],
         why=["Users need to trust a model before they decide with it. Showing where each number came from is the main trust signal.",
              "Human approval stays the gate between a draft and a running model."],
         impact=["Presentation change inside Model Studio only. Same endpoints, same approval call."],
         new=[], changed=["studio"],
         files=["frontend/src/components/DesignStudio.jsx", "frontend/src/shell.css"],
         checked=["The stage bar renders with stage 1 active"],
         open_=["The grouped review table was not checked, because that needs a real AI design run"]),
    dict(slug="phase-4-tradeoff-chart", n="4", title="Cost and success trade-off chart", pr="#4", date="2026-12-02",
         summary="One picture answers the core question of a decision: what does each strategy cost, and does it meet the success target?",
         built=["A scatter chart on the results screen: one point per strategy, with 95% intervals on both axes.",
                "A dashed line at your success limit, so qualifying strategies are visibly above it.",
                "Only appears when the scenario has both a cost and a success metric."],
         why=["The comparison table has the numbers but makes the trade-off hard to see. The best strategy is rarely best on everything."],
         impact=["One new chart builder in charts.js, drawn by the existing Chart component. No new dependency and no backend change."],
         new=[], changed=["charts", "results"],
         files=["frontend/src/lib/charts.js", "frontend/src/components/Results.jsx"],
         checked=["Rendered on a real saved Delivery run in dark theme"], open_=["Light theme and an automated test (the chart module imports Plotly)"]),
    dict(slug="phase-5-whatif-tree", n="5", title="What-if branch tree", pr="#5", date="2026-12-02",
         summary="Branches used to be a flat list of names. They are now a tree that shows which branch was made from which, so a chain of what-ifs is easy to follow before you compare outcomes.",
         built=["The What-if tab shows branches as an indented tree, with each branch labelled “from” its parent.",
                "The parent is worked out from the branch's own events, so no stored data or backend change is needed.",
                "Select a branch to open it in the 3D world, delete it, or compare all branches, exactly as before.",
                "Two node tests cover the tree rules, including a branch whose new change happens earlier in time than its parent's."],
         why=["A what-if is rarely a single change. Users stack changes (more traffic, then bad weather) and need to see the chain to trust a comparison.",
              "The old list looked the same whether a branch came from the original or from another branch."],
         impact=["A small pure module, branches.js, feeds the What-if tab inside the Workbench settings panel. It is not a diagram box because it has no runtime of its own.",
                 "The branch state and the compare flow in App.jsx are unchanged, and nothing changes on the server."],
         new=[], changed=["workbench"],
         files=["frontend/src/lib/branches.js", "frontend/tests-branches.test.js", "frontend/src/components/SettingsSheet.jsx", "frontend/src/shell.css"],
         checked=["Created three branches in the browser, one nested under another", "Node tests: 15 of 15 pass"],
         open_=["Light theme not checked", "The Compare screen itself is unchanged"]),
    dict(slug="phase-6-live-trend", n="6", title="Live measures-over-time chart", pr="#6", date="2026-12-02",
         summary="Some simulations have no moving objects to watch, only numbers that rise and fall. A live chart now draws every measure over simulated time, so those systems read as a curve instead of a flickering bar.",
         built=["A “Measures over time” chart in the Results panel: every measure the simulation reports, as a share of its maximum, against simulated time.",
                "It fills in as the simulation plays, and rewinding or resetting trims the line instead of doubling it back.",
                "It restarts when the world is rebuilt (new scenario, strategy, run or live change).",
                "Three node tests cover the history rules."],
         why=["The brief asks for data-first views where 3D adds little, such as outbreak, demand and queue systems.",
              "Every topic already has its own 3D layout; the missing piece was seeing how a measure evolves, not just where it is now."],
         impact=["The chart reads the live frames the Workbench already receives from LiveLink. It adds no request, no socket and no server change.",
                 "A small pure module, trend.js, keeps the history; the Results panel draws it with the existing Plotly chart component."],
         new=[], changed=["workbench"],
         files=["frontend/src/lib/trend.js", "frontend/tests-trend.test.js", "frontend/src/components/ResultsSheet.jsx", "frontend/src/App.jsx"],
         checked=["Outbreak played to day 180: the epidemic curve drew in full", "Node tests: 18 of 18 pass"],
         open_=["Only checked on Outbreak, not on the other domains or in light theme",
                "Domain-specific 3D renderers beyond the existing layouts are still not started"]),
    dict(slug="phase-7-experiment-why", n="7", title="Experiment Lab: why this many runs", pr="#7", date="2026-12-02",
         summary="While an experiment runs, the panel now says in plain words why more runs were requested and where it is in the convergence check, instead of hiding that in a collapsed log.",
         built=["A “Why this much?” line under the progress numbers, showing the adaptive controller's latest reason, for example which estimate is still too uncertain and how far the budget will expand.",
                "A checkpoint line: which stage the run is at and how many runs per strategy remain before the next convergence check."],
         why=["The experiment engine keeps adding runs until results are stable. Without the reason, a growing run count looks like the app is stuck or wasting time.",
              "The reasons were already sent by the server, but were only visible inside a collapsed section."],
         impact=["Presentation only: the panel reads decisions and progress that the experiment WebSocket already delivers. No new request, field or server change."],
         new=[], changed=["results", "xws"],
         files=["frontend/src/components/ResultsSheet.jsx", "frontend/src/shell.css"],
         checked=["A live Delivery run showed the reason and moved from checkpoint 1 to checkpoint 2", "Node tests: 18 of 18 pass"],
         open_=["Not a full Experiment Lab page: strategies, worker utilization and a convergence plot are still in the old panel layout",
                "Domain-specific 3D renderers were reviewed and not changed: every topic already has its own layout"]),
    dict(slug="phase-8-explorer-inspector", n="8", title="Workbench explorer and inspector", pr="pending", date="2026-12-02",
         summary="The Workbench now lets you pick a specific object in the world and see its details, instead of only watching the whole scene.",
         built=["An Objects tab in the settings panel: every place and moving unit in the world, grouped by kind, as compact chips. Big groups (such as 40 customers) start collapsed.",
                "Selecting an object fills an Inspector in the Results panel with its live details (kind, status, speed, position, delay factor, out-of-service) and keeps its label up in the 3D scene.",
                "Clicking an object in the 3D world selects it too; dragging to orbit the camera does not.",
                "Selection clears when the scenario or run changes. Two node tests cover the grouping."],
         why=["A decision tool has to answer “what is this one thing doing?”, not just show the whole system.",
              "The brief calls for an entity hierarchy on the left and an object inspector on the right of the 3D world."],
         impact=["The 3D World gains a click-to-select hook and a selected-label rule. Everything else reads data the Workbench already receives from the live frames.",
                 "No new request, socket or server change."],
         new=[], changed=["workbench", "chamber"],
         files=["frontend/src/three/world.js", "frontend/src/lib/explorer.js", "frontend/tests-explorer.test.js", "frontend/src/components/SettingsSheet.jsx", "frontend/src/components/ResultsSheet.jsx", "frontend/src/App.jsx"],
         checked=["Selecting vehicles and warehouses from the explorer filled the inspector with live values and kept the 3D label up", "Node tests: 20 of 20 pass"],
         open_=["Clicking an object directly in 3D was not confirmed in the headless browser: the handler fires but I could not land a click on a moving truck",
                "No highlight ring around the selected object, only its label", "Only checked on the Delivery scenario"]),
    dict(slug="phase-9-experiment-lab", n="9", title="Experiment Lab page", pr="#9", date="2026-12-02",
         summary="Running experiments now has its own page: what is being tested, how the run is going, why more runs were requested, and the last result, all in one place.",
         built=["A new Experiment Lab entry in the navigation rail.",
                "Configuration: strategies, run budget, success and failure thresholds, seed, tuning.",
                "Live run: runs completed against the budget for each strategy, throughput, batch size and workers, time to the next check, the checkpoint stage, and the plain-language reason for more runs, plus Cancel.",
                "The last result, with “No qualifying strategy” when none qualifies, and a button to open the full analysis.",
                "A Run experiments button, so a run can be started and watched without leaving the page."],
         why=["The brief wants an experiment control room, not a progress bar in a side panel.",
              "People trust a long-running computation more when they can see its settings and its reasoning."],
         impact=["A new page in the shell, fed by the same experiment progress WebSocket and API client as before. It reuses the running-panel component from the Results panel.",
                 "No new request, field or server change. Worker utilization is not shown, because the server reports the worker count but not how busy each worker is."],
         new=["lab"], changed=[],
         files=["frontend/src/components/Shell.jsx", "frontend/src/components/ResultsSheet.jsx", "frontend/src/App.jsx"],
         checked=["Started a Delivery run from the Lab page and saw live numbers, the checkpoint and the reason", "The last result showed “No qualifying strategy”", "Node tests: 20 of 20 pass"],
         open_=["Worker utilization is not shown: the server reports the worker count, not how busy each worker is", "Convergence chart and estimates table were added in phase 12"]),
    dict(slug="phase-10-decision-intelligence", n="10", title="Decision Intelligence page", pr="#10", date="2026-12-02",
         summary="The full analysis of a saved experiment is now a page in the app, not a pop-up, so a result can be read, compared and exported the way a report is.",
         built=["A Decision Intelligence entry in the navigation rail.",
                "A picker for any saved experiment, then the whole analysis below it: executive outcome, ranking, comparison table with 95% intervals, the cost and success trade-off chart, distributions, failure and risk figures, the adaptive controller log, assumptions and limitations.",
                "A run where no strategy qualifies reads “No qualifying strategy”, and the closest candidate is named separately as not a recommendation.",
                "Export decision brief and Download JSON sit at the top, and a notice says the figures are simulated estimates, not verified outcomes."],
         why=["The brief asks for results that read like a research report, not a dashboard.",
              "A page can be scrolled, linked from the navigation and read at length; an overlay cannot."],
         impact=["A new page in the shell. It reuses the existing analysis component, the trade-off chart and the brief exporter, and the same experiment API. No server change.",
                 "The old overlay still exists for opening a result from other places."],
         new=["decisions"], changed=[],
         files=["frontend/src/components/Shell.jsx", "frontend/src/components/Observatory.jsx", "frontend/src/App.jsx", "frontend/src/shell.css"],
         checked=["Opened the page, picked the latest saved experiment and saw every section and the trade-off chart", "Node tests: 20 of 20 pass"],
         open_=["No sensitivity analysis: the model does not produce one", "Only checked on Delivery, dark theme"]),
    dict(slug="phase-11-selection-ring", n="11", title="Selection ring in the 3D world", pr="pending", date="2026-12-02",
         summary="The object you select now has a glowing ring on the ground beneath it, so you can find it in a busy scene without reading labels.",
         built=["A flat cyan ring that follows the selected place or moving unit every frame, drawn over buildings so it is never hidden.",
                "Places get a larger ring than vehicles.",
                "The ring is removed when the selection is cleared, and rebuilt with the world when the scenario changes."],
         why=["Phase 8 let you select an object, but in a city of hundreds of buildings its label alone was easy to lose.",
              "The brief asks for selected-object highlighting in the 3D view."],
         impact=["A small addition inside the 3D World class, driven by the same selection the explorer and inspector already share. No new request, no server change, no new dependency."],
         new=[], changed=["chamber"],
         files=["frontend/src/three/world.js"],
         checked=["Ring around a selected warehouse", "Ring at a moving vehicle's position, following it as the simulation plays", "Node tests: 20 of 20 pass"],
         open_=["The vehicle label covering its ring was fixed in phase 12", "Checked on Delivery in dark theme; light theme and other domains were checked in phase 12"]),
    dict(slug="phase-12-gaps-closed", n="12", title="Closing the gaps: checks, convergence, readable labels", pr="#12", date="2026-12-02",
         summary="A pass over everything the earlier phases left open: the checks that were skipped, one real bug, and the convergence data the Experiment Lab was missing.",
         built=["Experiment Lab: an “Estimates so far” table (every monitored measure per strategy at the latest checkpoint) and a Convergence chart showing how each strategy's success estimate settles from checkpoint to checkpoint.",
                "The browser now keeps the run's final progress message, which carries the last checkpoints, so the Lab still shows them after the run ends.",
                "The 3D label of a selected vehicle sits higher, so it no longer covers the selection ring.",
                "Verified: clicking each moving vehicle in 3D selects it, dragging to orbit does not; every one of the nine domains was checked for the explorer, inspector, trend chart and Lab; light theme was checked for the Workbench, the Lab and Decision Intelligence."],
         why=["Several earlier pages said “not verified” or “not available”. Some of those were checks I had skipped, and one claim (“the server does not stream convergence data”) turned out to be wrong: it does.",
              "A convergence view is what makes the adaptive run count believable."],
         impact=["The Lab reads the experiment WebSocket's existing checkpoint estimates. No server change."],
         new=[], changed=["lab", "chamber", "xws"],
         files=["frontend/src/components/Shell.jsx", "frontend/src/lib/useProgress.js", "frontend/src/App.jsx", "frontend/src/three/world.js"],
         checked=["A Delivery run showed checkpoints at 1,000 and 10,000 runs, an estimates table and a flat convergence chart", "Click-to-select on 4 of 4 moving vehicles; drag did not select", "Node tests: 20 of 20 pass"],
         open_=["Worker utilization: the server reports the worker count only", "Sensitivity analysis: the model does not compute one", "Places cannot be selected by clicking in 3D, only from the explorer",
                "Delivery shows no “Measures over time” chart because it reports no gauges"]),
    dict(slug="phase-13-library-previews", n="13", title="Library previews and honest tags", pr="#14", date="2026-12-02",
         summary="Each simulation card in the library now shows a small schematic of its 3D world and says plainly whether it is implemented, a sample, or AI-designed.",
         built=["A schematic per topic: a street grid with a route for delivery, shelving for the warehouse, a supplier network, depot spokes for the fleet, a forecast curve for demand, a queue for support, and an outbreak curve.",
                "AI-designed models get a neutral spark glyph, because their world is built from their own recipe.",
                "Tags: Implemented, Sample (the support desk domain), Sample · toy model (the outbreak), AI-designed.",
                "Each topic declares its own preview shape and the server sends it in the catalog, so the frontend never names a domain. A first version hard-coded topic names; a guard test caught it and it was fixed in a follow-up."],
         why=["The brief asks for domain-specific imagery and a clear split between implemented and sample domains.",
              "A card that only shows text gives no sense of what each simulation looks like."],
         impact=["The Library page draws a schematic chosen by a new `preview` field that each topic declares and the catalog already carries. The schematics are drawn shapes with no data, so they cannot imply results. No new request; one new field on the existing catalog."],
         new=[], changed=["library"],
         files=["frontend/src/components/Shell.jsx", "frontend/src/shell.css", "simulation_engine/base.py", "tests/test_previews.py"],
         checked=["All nine library cards show a glyph and the right tag", "Backend tests: 182 of 182 pass, including the guard that keeps domain names out of the frontend", "Light theme", "Node tests: 20 of 20 pass"],
         open_=["Schematics are static drawings, not live thumbnails of the 3D scene", "No future-domain cards: there is no roadmap data to show, and inventing one would be misleading", "Dark theme not re-checked after the glyphs were added"]),
    dict(slug="phase-14-audit-history", n="14", title="Audit history (Release 3 begins)", pr="#16", date="2026-12-02",
         summary="The app now keeps a permanent record of the decisions people make through it, and shows it in a new page. It is the first piece of the enterprise release.",
         built=["A new append-only audit table. The server records when an experiment is started or cancelled, and when an AI-designed model is approved, with a plain-language summary and the settings involved.",
                "A rejected request (an unknown scenario, a missing experiment) leaves no record.",
                "A new endpoint, GET /api/audit, newest first.",
                "An Audit history page in the navigation rail.",
                "Three backend tests, including the approval record, and the full suite stays green (184 passed)."],
         why=["Enterprise users need to answer “who decided this, and when?”. Approving an AI model and starting a long experiment are exactly those decisions.",
              "It needs no product decision, and it is the foundation for roles and sign-in later."],
         impact=["The server gains one table, one small recorder and one endpoint, and three existing endpoints write to it. The browser gains one page.",
                 "There are no accounts yet, so every entry names the local instance. Real attribution needs sign-in, which is the next step."],
         new=["audit", "auditdb"], changed=["rest"],
         files=["backend/models/db.py", "backend/services/audit.py", "backend/api/routes.py", "tests/test_audit.py", "tests/test_ai.py", "frontend/src/components/Shell.jsx"],
         checked=["Started and cancelled a run from the Lab and saw both entries, newest first", "Backend tests: 184 of 184 pass", "Frontend tests: 20 of 20 pass"],
         open_=["No sign-in or roles: nothing says which person acted", "Experiment completion is not recorded, only the human actions",
                "The audit table is never pruned, and there is no export", "Existing databases get the new table on the next start; no past events are back-filled"]),
    dict(slug="phase-15-local-sign-in", n="15", title="Local sign-in, roles and named audit trail", pr="#17", date="2026-12-02",
         summary="People can now be required to sign in with a username and password. Each account has a role, and the audit history names who did what.",
         built=["Sign-in is off until the first account is created from the Accounts page (“Protect this instance”). That account is the admin, and from then on every request needs a signed-in session.",
                "Three roles: viewer (read only), analyst (also run experiments and design or approve models), admin (also manage accounts and see the audit history). The server enforces them; the interface hides what a role cannot use and disables Run for viewers.",
                "Passwords are hashed with scrypt from the Python standard library, with a per-account salt, at least 10 characters. Sessions are random tokens in an httpOnly cookie, stored on the server only as a hash, and last 12 hours.",
                "Five wrong passwords for one username in five minutes lock it for the rest of that window. A wrong username and a wrong password give the same message.",
                "Disabling an account, changing its role or resetting its password ends its sessions. The last active admin cannot be removed or demoted.",
                "The live and experiment sockets need a session too. The audit history now records sign-ins, failed sign-ins and account changes, each with the person's name.",
                "Eight new backend tests; the full suite passes (192)."],
         why=["The brief's enterprise release needs people, permissions and accountability, and you chose local username and password.",
              "Switching on only with the first account keeps the existing local, open behaviour for anyone who does not want sign-in, and means no default password ever exists."],
         impact=["The server gains users and sessions tables, an auth guard that runs before every API request and every socket, and account endpoints. The simulation engine is untouched.",
                 "The browser gains a sign-in gate around the whole app, an Accounts page and a user chip with Sign out."],
         new=["signin", "authsvc"], changed=["rest", "ws", "audit"],
         files=["backend/services/auth.py", "backend/api/auth.py", "backend/main.py", "backend/api/routes.py", "backend/models/db.py", "tests/test_auth.py", "frontend/src/components/Auth.jsx", "frontend/src/components/Shell.jsx", "README.md"],
         checked=["Created the first account through the real form and was signed in", "Wrong password gave one generic message and cleared the field; the right one signed in", "A viewer could read but got 403 on run, audit and users, and the UI hid Audit and Accounts", "The admin's audit trail named each person and showed the failed sign-in", "Backend 192 and frontend 20 tests pass"],
         open_=["No HTTPS: passwords travel in plain text unless you put a TLS proxy in front, and the session cookie is only marked Secure over HTTPS",
                "No password recovery or change-your-own-password page; an admin resets passwords", "The lockout is per process and in memory, so it resets on restart",
                "No single sign-on, and no separate workspaces: everyone sees the same experiments",
                "Not tested with several browsers or users at once beyond the automated tests"]),
    dict(slug="phase-16-turso-and-account-limits", n="16", title="Turso database option and sign-in limits fixed", pr="#19, #20, #21", date="2026-12-06",
         summary="The app can store its data in a Turso database instead of a local file, and the sign-in gaps listed after phase 15 are closed where they can be.",
         built=["Turso option: set REALITYSIM_TURSO_URL and REALITYSIM_TURSO_TOKEN and the app opens that database; otherwise it uses the local file as before. DATABASE_URL still wins.",
                "The variable names are deliberately specific. Other tools use TURSO_DATABASE_URL, and this app ignores those, so it can never write into another project's database. A test proves it.",
                "Change my password: a My account page and endpoint. It checks the current password, is throttled, ends your other sessions and keeps this one.",
                "The login lockout now lives in the database, so restarting the server no longer resets it.",
                "Secure cookies behind an HTTPS proxy: with TRUST_PROXY=1 the cookie is marked Secure when the proxy reports HTTPS; otherwise the header is ignored so it cannot be faked.",
                "Security review finding fixed: while sign-in was off, the accounts endpoint was open and could be used to plant an admin. It is now refused until setup creates the first account (PR #18).",
                "A second server process sharing the database no longer stays open after the first account is created. A follow-up fixed two review findings: the lockout now counts an attempt before checking the password, so simultaneous guesses cannot beat it, and each counter has its own namespace so one person cannot lock another out of changing a password. The README explains Turso (with a one-command launcher, scripts/run-turso.sh) and running behind Caddy for HTTPS. Backend tests: 200 pass."],
         why=["A hosted database lets the data outlive one machine and is the step towards several people sharing one instance.",
              "Each gap was something a real user would hit: forgetting a password, restarting to dodge a lockout, or running behind HTTPS."],
         impact=["The database layer chooses its target in one function (explicit URL, DATABASE_URL, Turso, local file). Nothing above it changes: the same tables and queries run on either.",
                 "The server gains one table for login failures. The browser gains a My account page."],
         new=["db"], changed=["authsvc", "auditdb", "signin"],
         files=["backend/models/db.py", "backend/services/auth.py", "backend/api/auth.py", "backend/main.py", "requirements-turso.txt", "tests/test_database_target.py", "tests/test_auth.py", "frontend/src/components/Auth.jsx", "README.md"],
         checked=["Sign-in, lockout and audit ran identically on a local libSQL file and on SQLite (Python 3.13)", "Against a hosted Turso database: tables created, sign-in setup, lockout, an experiment and the audit history all worked, and every test row was removed afterwards", "New tests: password change, throttled guessing, lockout across a restart, proxy cookie, database target choice", "A second server process on the same database now notices the first account instead of staying open", "Backend 200 and frontend 20 tests pass"],
         open_=["Existing local data is not copied to Turso: it starts empty", "The libSQL driver has no Python 3.14 build, so Turso needs Python 3.13 or older",
                "Still no single sign-on, no email password recovery and no separate workspaces"]),
    dict(slug="phase-17-system-diagnostics", n="17", title="System diagnostics and a health check", pr="#22", date="2026-12-06",
         summary="An admin can now see what this instance is actually running on, and a load balancer or uptime monitor can ask whether it is alive, without exposing anything sensitive.",
         built=["GET /api/health: open to everyone, answers only “ok” or “degraded” (and HTTP 503 when the database does not answer). For load balancers and uptime checks.",
                "GET /api/diagnostics (admins, or anyone while sign-in is off): uptime, Python and platform, which database is in use (local file or Turso, its host, whether it answers and how fast), counts of experiments, audit events, accounts and sessions, simulation workers and runs in progress, and whether sign-in is required with accounts by role.",
                "A System diagnostics page, also showing this browser's 3D support (WebGL), quality setting and theme.",
                "It never shows a password, token, connection secret or file path. Tests check that, and a check against the hosted Turso database confirmed the token is absent.",
                "Five new backend tests; the full suite passes (205)."],
         why=["The brief lists System Diagnostics in the navigation, and an enterprise deployment needs a health endpoint and a way to see what it is connected to.",
              "Now that the database can be local or hosted, “which one am I on?” is a question people will ask."],
         impact=["The server gains a small diagnostics module and two endpoints. The health route sits outside the sign-in check on purpose and returns nothing but its status. The browser gains one page."],
         new=["diagnostics", "health"], changed=["rest", "db"],
         files=["backend/services/diagnostics.py", "backend/main.py", "backend/api/routes.py", "backend/services/auth.py", "tests/test_diagnostics.py", "frontend/src/components/Shell.jsx"],
         checked=["The page showed real values from the local database, including the warning that sign-in is not required", "Against the hosted Turso database: kind, host, reachable and a 254 ms response, with no token", "Backend 205 and frontend 20 tests pass"],
         open_=["No metrics history or alerting: it is a snapshot", "Response time is one query, not a benchmark", "Counts are not shown per account or per experiment status"]),
    dict(slug="phase-18-docker-deployment", n="18", title="Docker deployment, tested", pr="#23", date="2026-12-06",
         summary="The app can now be started with one Docker command, and it has been built and run for real. The README used to say Docker was untested.",
         built=["Dockerfile updated: Python 3.13, a built-in health check that asks /api/health, a non-root user, and the interface built inside the image.",
                "docker-compose.yml: loads an optional .env, keeps data in a named volume, and is reachable from this machine only.",
                "Turso inside Docker is opt-in (a build argument), because the libSQL driver has no prebuilt Linux ARM version and compiling it failed here. The x86 driver was confirmed to exist.",
                "README: a Docker section with exactly what was and was not tested."],
         why=["Enterprise deployment means other people can start the app without setting up Python. A deployment path that was never run is not a deployment path.",
              "The health check and diagnostics from phase 17 make a container observable."],
         impact=["No application code changed. The image packages the server and the built interface; the container's health check and an orchestrator would use the open health endpoint."],
         new=["container"], changed=["health"],
         files=["Dockerfile", "docker-compose.yml", "README.md"],
         checked=["The image built (639 MB) and reported healthy, running as the non-root user", "Inside it: first-account setup, a real experiment on the worker pool, anonymous requests refused", "After restarting the container: sign-in still required, login works, the experiment and audit trail are still there", "The compose file validates"],
         open_=["The Turso image on x86 was not built: it needs emulation and a long build on this machine",
                "docker compose up itself was not run, because port 8000 was in use by the local server; the same image was run directly on another port",
                "No multi-container setup: several app containers would each need the shared Turso database, and the experiment queue is still in-process"]),
    dict(slug="phase-19-manage-experiments", n="19", title="Rename and delete saved experiments", pr="pending", date="2026-12-06",
         summary="Saved experiments can now be renamed and deleted, so the saved-runs list stays useful instead of only ever growing.",
         built=["Rename in place from the Saved experiments table: type a new name and save.",
                "Delete in two clicks (“Delete”, then “Delete for good?”), with a Keep button. A running or queued experiment cannot be deleted until it is cancelled.",
                "Roles: viewers cannot change anything, analysts can rename, only admins can delete, because nothing can be un-deleted. The interface hides what a role cannot do, and the server enforces it.",
                "Both actions are recorded in the audit history with the person's name and the old and new name.",
                "Three new backend tests; the full suite passes (208)."],
         why=["In the first audit of the API, rename and delete did not exist. Experiments accumulate quickly (an adaptive run is one click), and a long unlabelled list hides the ones that matter.",
              "Deleting is the first permanent action in the app, so it needed a confirmation step, a role rule and a record."],
         impact=["Two endpoints (PATCH and DELETE on an experiment) and one new rule in the access check. No schema change, so existing databases keep working."],
         new=[], changed=["rest", "auditdb"],
         files=["backend/api/routes.py", "backend/schemas/experiment.py", "backend/services/auth.py", "tests/test_manage_experiments.py", "frontend/src/components/Observatory.jsx"],
         checked=["In the browser, on a throwaway database: renamed a run, chose Keep (nothing happened), then deleted it; the table emptied", "The audit history showed started, renamed and deleted in order", "Backend 208 and frontend 20 tests pass"],
         open_=["No undo and no trash: a delete is permanent", "No bulk select: experiments are deleted one at a time", "Branches made from a deleted experiment keep working but lose their parent link"]),
]

CSS = """
:root{--bg:#0b0f17;--panel:#131923;--line:#283142;--text:#e8edf5;--muted:#9aa7bb;--cyan:#38d4f0;--violet:#a78bfa;--good:#4ade94;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Inter",system-ui,sans-serif}
a{color:var(--cyan)}main{max-width:1040px;margin:0 auto;padding:48px 24px 96px}
.eyebrow{letter-spacing:.18em;text-transform:uppercase;font-size:.72rem;color:var(--muted)}
h1{font-size:2.2rem;line-height:1.15;margin:.3rem 0 .6rem;letter-spacing:-.02em}h2{font-size:.8rem;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:48px 0 12px}
.lede{font-size:1.15rem;color:#c9d3e3;max-width:760px}.meta{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}
.pill{border:1px solid var(--line);border-radius:999px;padding:2px 12px;font-size:.8rem;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:20px 22px}.card h3{margin:0 0 8px;font-size:1rem}
ul{margin:0;padding-left:1.1rem}li{margin:6px 0}.card.link{display:block;text-decoration:none;color:inherit}.card.link:hover{border-color:var(--cyan)}
.card .n{color:var(--cyan);font-weight:700;font-size:.8rem;letter-spacing:.12em}
.diagram{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;overflow-x:auto}.diagram svg{width:100%;min-width:760px;height:auto;display:block}
.legend{display:flex;gap:20px;flex-wrap:wrap;margin:12px 4px 0;font-size:.85rem;color:var(--muted)}.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
code{background:#0b0f17;border:1px solid var(--line);border-radius:4px;padding:1px 6px;font-size:.85em}nav.top{margin-bottom:32px;font-size:.9rem}
.lane{fill:#10151f;stroke:#1d2636}.lanelabel{fill:#5f6d84;font-size:11px;letter-spacing:.14em;text-transform:uppercase}
.box{fill:#161d2a;stroke:#2a3447;stroke-width:1}g.dim{opacity:.9}.box.new{fill:#0f2a33;stroke:#38d4f0;stroke-width:1.6}.box.changed{fill:#211c3a;stroke:#a78bfa;stroke-width:1.6}
.t1{fill:#e8edf5;font-size:13px;font-weight:600}.t2{fill:#8793a8;font-size:10.5px}.dim .t1{fill:#a9b4c6}.dim .t2{fill:#7d8aa0}
.edge{fill:none;stroke:#34405a;stroke-width:1.2;opacity:.8}.edge.hot{stroke:#38d4f0;stroke-width:1.8}
"""

LANES = ["Browser: navigation and workbench", "Browser: experiments, decisions, governance", "Live scene and libraries", "Network", "Server"]
W, H, BW, BH = 960, 640, 140, 52


def pos(i):
    _, _, col, row = NODES[i]
    return 20 + col * 155, 56 + row * 122


def diagram(new=(), changed=()):
    hot = set(new) | set(changed)
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Architecture diagram"><defs>'
             '<marker id="a" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">'
             '<path d="M0 0L8 4L0 8z" fill="#3a465c"/></marker><marker id="h" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">'
             '<path d="M0 0L8 4L0 8z" fill="#38d4f0"/></marker></defs>']
    for r, name in enumerate(LANES):
        parts.append(f'<rect class="lane" x="8" y="{20 + r * 122}" width="{W - 16}" height="112" rx="8"/>'
                     f'<text class="lanelabel" x="18" y="{34 + r * 122}">{name}</text>')
    for a, b in EDGES:
        (x1, y1), (x2, y2) = pos(a), pos(b)
        cls = "edge hot" if a in hot or b in hot else "edge"
        mark = "h" if "hot" in cls else "a"
        if y1 == y2:  # same row: straight when neighbours, otherwise a U under the boxes
            lo, hi = sorted((x1, x2))
            if hi - lo <= 155:
                d = f"M{lo + BW} {y1 + BH / 2} L{hi} {y1 + BH / 2}" if x1 < x2 else f"M{hi} {y1 + BH / 2} L{lo + BW} {y1 + BH / 2}"
            else:
                d = f"M{x1 + BW / 2} {y1 + BH} C{x1 + BW / 2} {y1 + BH + 34} {x2 + BW / 2} {y1 + BH + 34} {x2 + BW / 2} {y2 + BH}"
        else:
            down = y2 > y1
            sx, sy, ex, ey = x1 + BW / 2, y1 + (BH if down else 0), x2 + BW / 2, y2 + (0 if down else BH)
            m = (sy + ey) / 2
            d = f"M{sx} {sy} C{sx} {m} {ex} {m} {ex} {ey}"
        parts.append(f'<path class="{cls}" d="{d}" marker-end="url(#{mark})"/>')
    for i, (label, sub, _, _) in NODES.items():
        x, y = pos(i)
        cls = "new" if i in new else "changed" if i in changed else "dim" if hot else ""
        parts.append(f'<g class="box {cls}"><rect class="box {cls}" x="{x}" y="{y}" width="{BW}" height="{BH}" rx="6"/>'
                     f'<text class="t1" x="{x + 10}" y="{y + 22}">{escape(label)}</text><text class="t2" x="{x + 10}" y="{y + 39}">{escape(sub)}</text></g>')
    return "".join(parts) + "</svg>"


LEGEND = ('<div class="legend"><span><i style="background:#38d4f0"></i>New in this phase</span>'
          '<span><i style="background:#a78bfa"></i>Changed</span><span><i style="background:#2a3447"></i>Unchanged</span></div>')


def page(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><link rel="stylesheet" href="phases.css"></head><body><main>{body}</main></body></html>')


def items(xs):
    return "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in xs) + "</ul>"


def phase_page(p):
    files = "".join(f"<li><code>{escape(f)}</code></li>" for f in p["files"])
    return page(f'Phase {p["n"]}: {p["title"]}', f'''
<nav class="top"><a href="index.html">← All phases</a></nav>
<div class="eyebrow">RealitySim · Phase {p["n"]}</div><h1>{escape(p["title"])}</h1><p class="lede">{escape(p["summary"])}</p>
<div class="meta"><span class="pill">PR {escape(p["pr"])}</span><span class="pill">{p["date"]}</span></div>
<h2>Architecture impact</h2>
<div class="diagram">{diagram(p["new"], p["changed"])}</div>{LEGEND}
<div class="card" style="margin-top:16px">{items(p["impact"])}</div>
<div class="grid" style="margin-top:8px"><div><h2>What was built</h2><div class="card">{items(p["built"])}</div></div>
<div><h2>Why it was built</h2><div class="card">{items(p["why"])}</div></div></div>
<div class="grid"><div><h2>Verified</h2><div class="card">{items(p["checked"])}</div></div>
<div><h2>Not done or not verified</h2><div class="card">{items(p["open_"])}</div></div></div>
<h2>Files</h2><div class="card"><ul>{files}</ul></div>''')


def index_page():
    cards = "".join(f'<a class="card link" href="{p["slug"]}.html"><div class="n">PHASE {p["n"]}</div><h3>{escape(p["title"])}</h3>'
                    f'<p style="color:var(--muted);margin:0">{escape(p["summary"])}</p></a>' for p in PHASES)
    return page("RealitySim phases", f'''
<div class="eyebrow">RealitySim · Build log</div><h1>How RealitySim was built, phase by phase</h1>
<p class="lede">Each phase records what was built, why, and how the architecture changed. The diagram below is the current system; open a phase to see what that phase touched.</p>
<h2>Current architecture</h2><div class="diagram">{diagram()}</div>
<div class="legend"><span>Every phase page lights up what it added or changed.</span></div>
<h2>Phases</h2><div class="grid">{cards}</div>
<h2>Keeping this up to date</h2><div class="card"><p style="margin:0">Add one entry to <code>PHASES</code> in <code>docs/phases/build.py</code> for every phase, then run <code>python3 docs/phases/build.py</code>.</p></div>''')


(OUT / "phases.css").write_text(CSS.strip() + "\n")
(OUT / "index.html").write_text(index_page())
for p in PHASES:
    (OUT / f'{p["slug"]}.html').write_text(phase_page(p))
print("wrote", 2 + len(PHASES), "files")
