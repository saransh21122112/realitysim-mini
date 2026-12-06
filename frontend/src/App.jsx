import { useCallback, useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { IoAlertCircleOutline, IoClose } from "react-icons/io5";
import { api, errorText, store, stored } from "./lib/api.js";
import { LiveLink } from "./lib/live.js";
import { Chamber } from "./three/chamber.js";
import { World } from "./three/world.js";
import { defaultConfig, toRequest } from "./lib/config.js";
import { matchCommand } from "./lib/voice.js";
import { useVoice } from "./lib/useVoice.js";
import { useProgress } from "./lib/useProgress.js";
import { Button } from "./components/ui.jsx";
import TopBar from "./components/TopBar.jsx";
import Glance from "./components/Glance.jsx";
import Dock from "./components/Dock.jsx";
import SettingsSheet from "./components/SettingsSheet.jsx";
import ResultsSheet, { Activity } from "./components/ResultsSheet.jsx";
import Observatory from "./components/Observatory.jsx";
import { Accounts, MyAccount } from "./components/Auth.jsx";
import { NavRail, Home, Library, Lab, Decisions, Audit, Diagnostics } from "./components/Shell.jsx";
import Help from "./components/Help.jsx";
import DesignStudio from "./components/DesignStudio.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import { planActions, splitActions } from "./lib/actions.js";

const initialTheme = stored("realitysim.theme") ?? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
document.documentElement.dataset.theme = initialTheme;
const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function App() {
  const [catalog, setCatalog] = useState(null);
  const [config, setConfig] = useState(null);
  const [world, setWorld] = useState(null);
  const [sim, setSim] = useState(null);
  const [online, setOnline] = useState(true);
  const [branches, setBranches] = useState([]);
  const [active, setActive] = useState(0);
  const [watching, setWatching] = useState(null);
  const [finished, setFinished] = useState(null);
  const [computing, setComputing] = useState("Idle");
  const [comparing, setComparing] = useState(false);
  const [view, setView] = useState(null);
  const [toast, setToast] = useState(null);
  const [invalid, setInvalid] = useState([]);
  const [entered, setEntered] = useState(false);
  const [theme, setTheme] = useState(initialTheme);
  const [proposal, setProposal] = useState(null);
  const [heardStatus, setHeardStatus] = useState("");
  const [help, setHelp] = useState(false);
  const [sheets, setSheets] = useState({ settings: false, results: false });
  const [tab, setTab] = useState("setup");
  const [page, setPage] = useState("home");
  const [selected, setSelected] = useState(null);
  const [lastInterim, setLastInterim] = useState(null); // checkpoint estimates of the latest run, kept after it finishes
  // wide screens dock the settings and results panels permanently; narrow ones keep the slide-in drawers
  const [docked, setDocked] = useState(() => matchMedia("(min-width: 1100px)").matches);
  useEffect(() => { const m = matchMedia("(min-width: 1100px)"); const f = () => setDocked(m.matches); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, []);
  const [studio, setStudio] = useState(null); // null = closed, otherwise { text }
  const [designJob, setDesignJob] = useState(null);
  const [messages, setMessages] = useState([]);
  const [thinking, setThinking] = useState(false);
  const [pending, setPending] = useState(null); // actions the Computer proposed, awaiting confirmation
  const [chatOpen, setChatOpen] = useState(true);
  const ai = useRef({ available: false, turn: 0, latest: {} });
  const [quality, setQuality] = useState(stored("realitysim.quality") ?? "medium");
  const [chamberError, setChamberError] = useState(null);

  const chamberElement = useRef(null);
  const commandInput = useRef(null);
  const intro = useRef(null);
  const introTimeline = useRef(null);
  // mutable objects shared with socket callbacks; changing them must not re-render
  const scene = useRef({ chamber: null, world: null, link: null, current: null, fresh: true, snap: true, branch: 0 });

  // 3D chamber and live socket: created once. Frames go straight to the scene, not through React.
  useEffect(() => {
    const s = scene.current;
    try {
      s.chamber = new Chamber(chamberElement.current, stored("realitysim.quality") ?? "medium", initialTheme);
      s.world = new World(s.chamber);
      s.world.onSelect = (id) => setSelected(id);
    } catch (error) {
      console.error(error);
      setChamberError(error.message); // panels and analysis keep working without WebGL
    }
    s.link = new LiveLink({
      onLink: setOnline,
      onWorld: (data) => {
        s.current = data;
        s.world?.load(data, s.fresh);
        s.fresh = false;
        s.snap = true;
        setWorld(data);
        setSim(null);
        // show the settings actually simulated (any preset is already applied)
        setConfig((old) => old && old.scenario_id === data.scenario_id
          ? { ...old, preset: "", params: { ...old.params, ...data.params } } : old);
        setBranches((list) => list.map((b, i) => (i === s.branch ? { ...b, events: data.changes } : b)));
      },
      onState: (state) => {
        if (!s.current) return;
        s.world?.frame(state, s.snap);
        s.snap = false;
        setSim(state);
      },
      onError: (e) => setToast(e.message),
    });
    return () => { s.link.close(); s.chamber?.dispose(); };
  }, []);

  const loadCatalog = useCallback(async () => {
    const data = await api("/api/scenarios");
    data.byId = Object.fromEntries(data.scenarios.map((x) => [x.id, x]));
    data.scenarios.sort((a, b) => a.domain.localeCompare(b.domain) || a.order - b.order || a.name.localeCompare(b.name));
    setCatalog(data);
    return data;
  }, []);

  useEffect(() => {
    loadCatalog().then((data) => {
      // built-in topics come first; AI-designed ones are listed but never opened by default
      const preferred = data.byId[stored("realitysim.scenario")] ?? data.scenarios.find((x) => !x.ai) ?? data.scenarios[0];
      setConfig(defaultConfig(preferred));
    }, (e) => setToast(`RealitySim could not start: ${e.message}`));
  }, []);

  useEffect(() => { api("/api/ai/status").then((x) => { ai.current.available = x.available; }, () => {}); }, []);

  // a proposal made for one topic must never be confirmed against another
  useEffect(() => {
    if (pending && world && pending.scenario_id !== world.scenario_id) setPending(null);
  }, [world?.scenario_id]);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 7000);
    return () => clearTimeout(timer);
  }, [toast]);

  // opening sequence
  useEffect(() => {
    const instant = reducedMotion();
    introTimeline.current = scene.current.chamber?.activate(instant) ?? null;
    const core = intro.current.querySelector(".intro-core");
    if (!introTimeline.current) { core.style.opacity = 1; return; }
    introTimeline.current
      .fromTo(core, { opacity: 0, y: 24, scale: 0.96 }, { opacity: 1, y: 0, scale: 1, duration: 0.5 }, 0.7)
      .fromTo(core.querySelector(".online"), { letterSpacing: "0.9em", opacity: 0 }, { letterSpacing: "0.34em", opacity: 1, duration: 0.5 }, 0.85);
  }, []);

  useEffect(() => {
    if (entered && !reducedMotion()) gsap.from("#top, #dock, #glance", { opacity: 0, y: 10, duration: 0.3, stagger: 0.05, clearProps: "all" });
  }, [entered]);

  useEffect(() => {
    const key = (e) => {
      if (e.code === "Space" && e.target === document.body) { e.preventDefault(); document.getElementById("play")?.click(); }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);

  function applyTheme(name) {
    const s = scene.current;
    document.documentElement.dataset.theme = name; // set before charts and the 3D scene read it
    store("realitysim.theme", name);
    s.chamber?.setTheme(name);
    if (s.current) { s.world?.load(s.current, false); s.snap = true; s.link.send({ cmd: "refresh" }); }
    setTheme(name);
  }

  function applyQuality(name) {
    const s = scene.current;
    setQuality(name);
    store("realitysim.quality", name);
    s.chamber?.setQuality(name);
    if (s.current) { s.world?.load(s.current, false); s.snap = true; s.link.send({ cmd: "refresh" }); }
  }

  const onDone = useCallback((experiment) => { setWatching(null); setFinished(experiment); setComputing("Idle"); }, []);
  const progress = useProgress(watching, onDone);
  useEffect(() => { if (progress?.interim?.length) setLastInterim({ scenario: config.scenario_id, interim: progress.interim }); }, [progress]);
  const ready = catalog && config;
  // on narrow screens only one drawer fits
  const openSheet = (name, open) => setSheets((old) => {
    const next = open ?? !old[name];
    return innerWidth <= 900 ? { settings: false, results: false, [name]: next } : { ...old, [name]: next };
  });
  const link = scene.current.link;

  /** Build the live world from a configuration. A new base world discards branches. */
  function materialise(next = config, extra = {}) {
    const body = { ...toRequest(next), ...extra };
    setBranches([{ name: "Original", events: body.events ?? [] }]);
    setActive(0);
    scene.current.branch = 0;
    scene.current.fresh = true;
    store("realitysim.scenario", body.scenario_id);
    link.load({ scenario_id: body.scenario_id, params: body.params, preset: body.preset, strategy: body.strategy,
      knobs: body.knobs, seed: body.seed, run: body.run, events: body.events ?? [] });
  }

  async function createExperiment(next, extra) {
    const { run, strategy, ...request } = toRequest(next); // viewer-only fields are not part of an experiment
    try {
      const { id } = await api("/api/experiments", { method: "POST", body: { ...request, ...extra } });
      setInvalid([]);
      return id;
    } catch (error) {
      const bad = error.fields?.map((f) => f.field?.split(".")[0]) ?? [];
      setInvalid(bad);
      if (bad.length) { setTab("setup"); openSheet("settings", true); } // show the field that needs fixing
      setToast(errorText(error));
      return null;
    }
  }

  async function watch(next, extra) {
    const id = await createExperiment(next, extra);
    if (id) { setComputing("Experiment running"); setWatching(id); }
  }

  const openBranch = (index, list = branches, at = scene.current.link.t) => {
    setActive(index);
    scene.current.branch = index;
    link.load({ ...link.request, events: list[index].events });
    link.send({ cmd: "seek", t: at });
  };

  function branch(type, value, from) {
    if (!world || !type) return;
    const spec = catalog.byId[world.scenario_id].interventions.find((i) => i.id === type);
    if (!(value >= spec.low && value <= spec.high)) return setToast(`${spec.label}: choose ${spec.low} to ${spec.high}`);
    if (branches.length >= 6) return setToast("Up to 5 branches can be compared.");
    const t = from === "now" ? Math.min(link.t, world.change_limit) : 0;
    const base = branches[active];
    const letter = String.fromCharCode(65 + branches.filter((_, i) => i > 0).length);
    let name = `${letter}: ${spec.label.replace(/ \(.*/, "")} ${value}`;
    while (branches.some((b) => b.name === name)) name += "'";
    const list = [...branches, { name, events: [...base.events, { t, type, value }].sort((a, b) => a.t - b.t) }];
    setBranches(list);
    return openBranch(list.length - 1, list, t);
  }

  function removeBranch(index) {
    const list = branches.filter((_, i) => i !== index);
    setBranches(list);
    if (active >= index) openBranch(Math.max(0, active - 1), list);
  }

  async function compare(runs) {
    if (comparing || branches.length < 2) return;
    const scenario = catalog.byId[world.scenario_id];
    const entries = [];
    let parent = null;
    setComparing(true);
    setWatching(null);
    try {
      for (const b of branches) {
        const id = await createExperiment(config, { scenario_id: scenario.id, events: b.events, max_runs: runs, branch: b.name,
          parent_id: parent, params: world.params, preset: null, seed: world.seed, name: `${scenario.name}: ${b.name}`.slice(0, 120) });
        if (!id) return;
        parent ??= id;
        let experiment = await api(`/api/experiments/${id}`);
        while (["queued", "running"].includes(experiment.status)) {
          setComputing(`Comparing ${b.name}: ${(experiment.live?.progress?.completed ?? 0).toLocaleString()} runs`);
          await new Promise((r) => setTimeout(r, 600));
          experiment = await api(`/api/experiments/${id}`);
        }
        entries.push({ name: b.name, experiment });
        setFinished(experiment);
        if (experiment.status === "cancelled") break;
      }
      setView({ type: "compare", scenario, entries });
    } catch (error) {
      setToast(errorText(error));
    } finally {
      setComparing(false);
      setComputing("Idle");
    }
  }

  /** Reopen a saved experiment in the chamber with its settings, tuned strategy and timed changes. */
  function replay(experiment) {
    const saved = experiment.config;
    const top = experiment.results?.ranking?.[0]?.id ?? saved.strategies[0];
    const next = defaultConfig(catalog.byId[saved.scenario_id], { ...saved, strategy: top });
    setConfig(next);
    setView(null);
    setPage("workbench");
    setFinished(experiment);
    materialise(next, { events: saved.events ?? [], knobs: experiment.results?.strategies?.[top] });
    link.send({ cmd: "play" });
  }

  function enter(focusCommand) {
    introTimeline.current?.progress(1);
    setEntered(true);
    materialise();
    if (focusCommand) setTimeout(() => commandInput.current?.focus(), 800);
  }

  useEffect(() => { scene.current.world?.select(selected); }, [selected]);
  useEffect(() => setSelected(null), [world?.scenario_id, world?.run]);

  const scenario = ready && world ? catalog.byId[world.scenario_id] ?? null : null;

  function runExperiments() {
    const same = world?.scenario_id === config.scenario_id;
    if (!same) materialise();
    watch(config, { events: same ? world.changes : [], branch: active ? branches[active].name : "" });
  }

  function pick(id) {
    setPage("workbench");
    setView(null);
    const next = defaultConfig(catalog.byId[id]);
    setConfig(next);
    materialise(next);
  }

  function accept(r) {
    setProposal(null);
    setHeardStatus("");
    const next = defaultConfig(catalog.byId[r.scenario_id], { params: r.params });
    setConfig(next);
    materialise(next, { events: r.events });
    link.send({ cmd: "play" });
    watch(next, { events: r.events });
  }

  function openStudio(text = "") {
    setProposal(null);
    setView(null);
    setHelp(false);
    setStudio({ text });
  }

  async function openDesigned(id) {
    try {
      const data = await loadCatalog();
      const next = defaultConfig(data.byId[id]);
      setStudio(null);
      setDesignJob(null);
      setConfig(next);
      materialise(next);
      scene.current.link.send({ cmd: "play" });
      setHeardStatus("Model approved. Press Run experiments to compare its strategies.");
    } catch (error) { setToast(errorText(error)); }
  }

  // replies arrive seconds later: they must act on the app as it is THEN, not as it was when the user spoke
  ai.current.latest = { sim, world, config, finished, branches, active };

  function runImmediate(a) {
    const now = ai.current.latest;
    const s = scene.current;
    switch (a.type) {
      case "play": case "pause": case "step": s.link.send({ cmd: a.type }); break;
      case "replay": s.link.send({ cmd: "seek", t: 0 }); s.link.send({ cmd: "play" }); break;
      case "speed": s.link.send({ cmd: "speed", value: a.value }); break;
      case "seek": s.link.send({ cmd: "seek", t: a.value }); break;
      case "reset_view": s.chamber?.resetView(); break;
      case "open_settings": openSheet("settings", true); break;
      case "open_results": openSheet("results", true); break;
      case "open_analysis": if (now.finished) setView({ type: "detail", id: now.finished.id }); break;
      case "theme": applyTheme(a.id); break;
      default: break;
    }
  }

  function liveSummary() {
    const { sim: x, world: w } = ai.current.latest;
    if (!x || !w) return {};
    return { time: x.t, duration: x.duration, playing: x.playing, watching_strategy: w.strategy,
      moving: x.agents.filter((a) => a.moving).length, agents: x.agents.length,
      measures: x.gauges.map((g) => ({ label: g.label, value: g.value, max: g.max })),
      alerts: x.risks.slice(0, 5).map((r) => r.text), recent_events: x.events.slice(-5).map((e) => e.text),
      applied_changes: w.changes, result_of_this_run: x.outcome };
  }

  async function askComputer(text) {
    const turn = ++ai.current.turn;
    const history = messages.slice(-12).map(({ role, text: t }) => ({ role, text: t.slice(0, 2400) }));
    setMessages((m) => [...m, { role: "user", text }]);
    setChatOpen(true);
    setThinking(true);
    setPending(null); // a new request replaces any unconfirmed proposal
    const { world: w, finished: f } = ai.current.latest;
    try {
      const reply = await api("/api/ai/chat", { method: "POST", body: {
        message: text.slice(0, 1500), history, scenario_id: w?.scenario_id ?? null,
        inputs: Object.fromEntries(Object.entries(w?.params ?? {}).filter(([, v]) => typeof v === "number")),
        live: liveSummary(), experiment_id: f && f.scenario_id === w?.scenario_id ? f.id : null } });
      if (turn !== ai.current.turn) return; // stopped or cleared while waiting
      setMessages((m) => [...m, { role: "computer", text: reply.say },
        ...(reply.rejected.length ? [{ role: "computer", text: `I could not use part of that: ${reply.rejected.join("; ")}` }] : [])]);
      voice.say(reply.say);
      const { now, ask } = splitActions(reply.actions);
      if (ai.current.latest.world?.scenario_id !== reply.scenario_id) return; // the topic changed while waiting
      now.forEach(runImmediate);
      if (ask.length) setPending({ actions: ask, scenario_id: reply.scenario_id });
    } catch (error) {
      if (turn === ai.current.turn) setMessages((m) => [...m, { role: "computer", text: `I could not answer: ${errorText(error)}` }]);
    } finally {
      if (turn === ai.current.turn) setThinking(false);
    }
  }

  function stopComputer() {
    ai.current.turn += 1;
    setThinking(false);
    api("/api/ai/chat/stop", { method: "POST" }).catch(() => {});
  }

  function confirmPending() {
    const now = ai.current.latest;
    if (!pending || !now.world || pending.scenario_id !== now.world.scenario_id) return setPending(null);
    const plan = planActions(pending.actions, { config: now.config, changes: now.world.changes, time: scene.current.link.t,
      makeConfig: (id) => defaultConfig(catalog.byId[id]) });
    setPending(null);
    if (plan.rebuild) { setConfig(plan.config); materialise(plan.config, { events: plan.baseEvents }); }
    if (plan.reset) scene.current.link.send({ cmd: "reset" });
    plan.apply.forEach((c) => scene.current.link.send({ cmd: "intervene", ...c }));
    if (plan.run) {
      watch({ ...plan.config, max_runs: plan.run.max_runs }, { events: plan.events,
        branch: !plan.rebuild && now.active ? now.branches[now.active].name : "" });
      openSheet("results", true);
    }
    if (plan.design) openStudio(plan.design);
    setMessages((m) => [...m, { role: "computer", text: "Confirmed. Doing it now." }]);
    voice.say("Confirmed");
    return undefined;
  }

  function discardPending() {
    setPending(null);
    setMessages((m) => [...m, { role: "computer", text: "Discarded. Nothing was changed." }]);
  }

  /** One handler for spoken and typed commands. */
  async function command(sentence, typed) {
    if (!ready) return;
    if (!entered) {
      if (/\b(create|start|begin|skip|enter)\b/i.test(sentence)) enter(false);
      return;
    }
    let action = matchCommand(sentence, catalog.scenarios, scenario);
    if (action.type === "none") return;
    if ((action.type === "confirm" || action.type === "discard") && pending) {
      if (action.type === "confirm") confirmPending(); else discardPending();
      return;
    }
    // Short direct commands stay local and instant. Everything else is a conversation with the Computer,
    // including a "yes" or "no" that answers its question.
    const answering = ["confirm", "discard"].includes(action.type) && !proposal;
    if (ai.current.available && (["describe", "unknown"].includes(action.type) || (answering && messages.length))) {
      if (!thinking) askComputer(sentence.trim()); else voice.say("One moment, I am still answering.");
      return;
    }
    if (typed && action.type === "unknown") action = { type: "describe", text: sentence };
    const reply = (text) => { setHeardStatus(text); voice.say(text); };
    if (action.say) reply(action.say);
    const s = scene.current;
    switch (action.type) {
      case "send": s.link.send(action.command); break;
      case "replay": s.link.send({ cmd: "seek", t: 0 }); s.link.send({ cmd: "play" }); break;
      case "faster": s.link.send({ cmd: "speed", value: Math.min(8, Math.max(0.25, (sim?.speed ?? 1) * action.factor)) }); break;
      case "run": runExperiments(); break;
      case "cancel": if (watching) api(`/api/experiments/${watching}/cancel`, { method: "POST" }).catch(() => {}); else reply("Nothing is running"); break;
      case "build": materialise(); break;
      case "results": if (finished) setView({ type: "detail", id: finished.id }); else reply("There are no results yet. Say run experiments."); break;
      case "history": setView({ type: "history" }); break;
      case "close": setStudio(null); setView(null); setHelp(false); setProposal(null); setSheets({ settings: false, results: false }); break;
      case "view": s.chamber?.resetView(); break;
      case "design": openStudio(action.text); break;
      case "settings": setView(null); openSheet("settings", true); break;
      case "theme": applyTheme(action.theme); break;
      case "help": setHelp(true); break;
      case "confirm": if (proposal?.understood) accept(proposal); else reply("There is nothing to confirm"); break;
      case "discard": setProposal(null); break;
      case "scenario": setView(null); pick(action.id); break;
      case "condition": s.link.send({ cmd: "intervene", type: action.id, value: action.value }); break;
      case "describe": {
        try {
          const r = await api("/api/interpret", { method: "POST", body: { text: action.text } });
          setView(null);
          setHelp(false);
          setProposal({ ...r, request: action.text });
          reply(r.understood ? `I understood ${r.scenario_name}. Check the settings, then say confirm.` : r.message);
        } catch (error) { setToast(errorText(error)); }
        break;
      }
      default: break;
    }
  }
  const voice = useVoice((sentence) => command(sentence, false), setToast);
  return (
    <>
      <div id="chamber" ref={chamberElement} aria-label="3D simulation chamber" role="img" />
      {chamberError && <p className="no-webgl">The 3D chamber could not start ({chamberError}). It needs WebGL.</p>}

      {entered && ready && <NavRail page={studio ? "studio" : view ? "saved" : page} online={online} onPage={(id) => {
        setHelp(false);
        if (id === "saved") { setStudio(null); setView({ type: "history" }); setPage("workbench"); }
        else if (id === "studio") openStudio();
        else { setStudio(null); setView(null); setPage(id); }
      }} />}
      {entered && ready && page === "home" && !view && !studio && <Home catalog={catalog} onError={setToast} onPick={pick}
        onLibrary={() => setPage("library")} onOpen={(id) => { setPage("workbench"); setView({ type: "detail", id }); }}
        onDescribe={(text) => openStudio(text)} />}
      {entered && ready && page === "library" && !view && !studio && <Library catalog={catalog} onPick={pick} />}
      {entered && ready && page === "accounts" && !view && !studio && <Accounts onError={setToast} />}
      {entered && ready && page === "account" && !view && !studio && <MyAccount onError={setToast} />}
      {entered && ready && page === "diagnostics" && !view && !studio && <Diagnostics onError={setToast} />}
      {entered && ready && page === "audit" && !view && !studio && <Audit onError={setToast} />}
      {entered && ready && page === "decisions" && !view && !studio && <Decisions catalog={catalog} preferred={finished?.id} onReplay={replay} onError={setToast} />}
      {entered && ready && page === "lab" && !view && !studio && catalog.byId[config.scenario_id] && <Lab scenario={catalog.byId[config.scenario_id]}
        config={config} watching={watching} progress={progress} finished={finished}
        interim={progress?.interim?.length ? progress.interim : lastInterim?.scenario === config.scenario_id ? lastInterim.interim : null} running={Boolean(watching) || comparing}
        onRun={runExperiments} onOpen={(id) => setView({ type: "detail", id })} />}

      {entered && ready && page === "workbench" && <>
        <TopBar catalog={catalog} scenarioId={config.scenario_id} online={online} theme={theme} help={help}
          strategy={scenario?.strategies.find((x) => x.id === world.strategy)?.name}
          onPick={pick} onTheme={() => applyTheme(theme === "dark" ? "light" : "dark")} onHelp={() => setHelp(!help)}
          onResetView={() => scene.current.chamber?.resetView()} onDesign={() => openStudio()} />
        <Activity computing={computing} watching={watching} progress={progress} finished={finished}
          onOpen={() => openSheet("results", true)} />
        {!sheets.settings && <Glance sim={sim} world={world} scenario={scenario} />}
        <SettingsSheet open={sheets.settings || docked} onClose={() => openSheet("settings", false)} tab={tab} setTab={setTab}
          scenario={catalog.byId[config.scenario_id]} config={config} setConfig={setConfig} invalid={invalid}
          changes={world?.scenario_id === config.scenario_id ? world.changes : []} quality={quality} onQuality={applyQuality}
          onBuild={(patch) => { const next = { ...config, ...patch }; setConfig(next); materialise(next); }}
          onIntervene={(type, value) => link.send({ cmd: "intervene", type, value })}
          explorer={{ nodes: world?.nodes ?? [], agents: sim?.agents ?? [], selected, onSelect: setSelected }}
          whatIf={{ branches, active, comparing, onBranch: branch, onCompare: compare, onOpenBranch: (i) => openBranch(i),
            onRemoveBranch: removeBranch }} />
        <ResultsSheet open={sheets.results || docked} onClose={() => openSheet("results", false)} sim={sim} world={world} selected={selected} onClearSelection={() => setSelected(null)} watching={watching}
          progress={progress} finished={finished} onOpen={(id) => setView({ type: "detail", id })}
          onHistory={() => setView({ type: "history" })} />
        <Dock chat={<ChatPanel messages={messages} thinking={thinking} pending={pending} catalog={catalog} scenario={scenario}
            open={chatOpen} onToggle={() => setChatOpen(!chatOpen)} onConfirm={confirmPending} onDiscard={discardPending}
            onStop={stopComputer} onClear={() => { stopComputer(); setMessages([]); setPending(null); }} />}
          proposal={proposal} onAccept={accept} onDiscard={() => setProposal(null)} onDesign={openStudio}
          command={{ catalog, voice, status: heardStatus, inputRef: commandInput, onSubmit: (text) => command(text, true),
            onHelp: () => setHelp(true) }}
          transport={{ sim, world, link }} sheets={sheets} onSheet={(name) => openSheet(name)}
          running={Boolean(watching) || comparing} onRun={() => { runExperiments(); openSheet("results", true); }} />
        {help && <Help scenario={scenario} onClose={() => setHelp(false)} />}
      </>}

      {studio && <DesignStudio initialText={studio.text} jobId={designJob} setJobId={setDesignJob} onClose={() => setStudio(null)}
        onApproved={openDesigned} onError={setToast} />}
      {view && <Observatory key={theme} catalog={catalog} view={view} setView={setView} onReplay={replay} onError={setToast} />}
      {toast && <div id="toast" role="alert"><IoAlertCircleOutline aria-hidden="true" /><span>{toast}</span>
        <Button icon={IoClose} aria-label="Dismiss" onClick={() => setToast(null)} /></div>}

      {!entered && <div id="intro" ref={intro}>
        <div className="intro-core">
          <h1 className="logo">RealitySim</h1>
          <p className="online">SIMULATION ENVIRONMENT ONLINE</p>
          <button id="begin" type="button" disabled={!ready} onClick={() => enter(true)}>Create new simulation</button>
        </div>
        <button id="skip" type="button" className="ghost" disabled={!ready} onClick={() => enter(false)}>Skip intro</button>
      </div>}
    </>
  );
}
