// Wires the chamber, panels and the server together.
import { api, h } from "./util.js";
import { errorText, makePanel, toast } from "./panels.js";
import { LiveLink } from "./live.js";
import { buildSetup } from "./setup.js";
import { buildIntel } from "./intel.js";
import { buildTimeline } from "./timeline.js";
import { buildCommand } from "./command.js";
import { buildObservatory } from "./observatory.js";

const $ = (id) => document.getElementById(id);
const stored = (key) => { try { return localStorage.getItem(key); } catch { return null; } };

async function start() {
  let chamber = null, world = null, introTimeline = null;
  try { // the controls and analysis still work if WebGL or the 3D library is unavailable
    const [{ Chamber }, { World }] = await Promise.all([import("../visualization/chamber.js"), import("../visualization/world.js")]);
    chamber = new Chamber($("chamber"), stored("realitysim.quality") ?? "medium");
    world = new World(chamber);
  } catch (error) {
    console.error(error);
    $("chamber").replaceChildren(h("p", { className: "no-webgl" },
      `The 3D chamber could not start (${error.message}). It needs WebGL and internet access for its libraries.`));
  }
  const catalog = await api("/api/scenarios");
  catalog.byId = Object.fromEntries(catalog.scenarios.map((s) => [s.id, s]));
  // show scenarios in the order a user expects: routing first
  const order = ["routing", "warehouse", "supply_chain", "fleet", "demand"];
  const rank = (s) => { const i = order.indexOf(s.id.split(".")[1]); return i < 0 ? order.length : i; };
  catalog.scenarios.sort((a, b) => rank(a) - rank(b));

  let current = null;          // last "world" message
  let branches = [], active = 0, parentId = null, freshWorld = true, snap = true;

  const top = { env: h("dd", {}, "–"), sim: h("dd", {}, "–"), compute: h("dd", {}, "Idle"), time: h("dd", {}, "–") };
  const online = h("span", { className: "brand" }, "REALITYSIM ONLINE");
  const quality = h("select", { "aria-label": "Visual quality", style: "width:auto", onchange: () => {
    try { localStorage.setItem("realitysim.quality", quality.value); } catch { /* not persisted */ }
    chamber?.setQuality(quality.value);
    if (current) { world?.load(current, false); snap = true; }
  } }, ["low", "medium", "high"].map((q) => h("option", { value: q, selected: q === (chamber?.quality ?? "medium") }, `${q} quality`)));
  $("top").append(online, ...[["Current simulation", top.sim], ["Active environment", top.env],
    ["Computation", top.compute], ["Simulation time", top.time]].map(([label, value]) => h("dl", {}, h("dt", {}, label), value)),
    quality, h("button", { type: "button", onclick: () => observatory.history() }, "Observatory"));

  const link = new LiveLink({
    onLink: (up) => { online.textContent = up ? "REALITYSIM ONLINE" : "RECONNECTING"; online.classList.toggle("warn", !up); },
    onWorld: (data) => {
      current = data;
      const scenario = catalog.byId[data.scenario_id];
      if (branches[active]) branches[active].events = data.changes;
      world?.load(data, freshWorld);
      freshWorld = false;
      snap = true;
      setup.applied(data.params);
      setup.updateChanges(data.changes);
      timeline.world(data, scenario);
      timeline.branches(branches, active);
      top.sim.textContent = scenario.name;
      top.env.textContent = `${catalog.domains[scenario.domain]}, ${scenario.strategies.find((s) => s.id === data.strategy).name}`;
    },
    onState: (state) => {
      if (!current) return;
      world?.frame(state, snap);
      snap = false;
      timeline.state(state, current.time_unit);
      intel.update(state, current, catalog.byId[current.scenario_id]);
      top.time.textContent = `${state.t.toFixed(1)} ${current.time_unit}`;
    },
    onError: (e) => toast(e.message),
  });

  /** Build (or rebuild) the live world from the setup panel. A new base world discards branches. */
  function materialise(extra = {}) {
    const config = { ...setup.read(), ...extra };
    branches = [{ name: "Original", events: config.events ?? [] }];
    active = 0;
    parentId = null;
    freshWorld = true;
    link.load({ scenario_id: config.scenario_id, params: config.params, preset: config.preset, strategy: config.strategy,
      knobs: config.knobs, seed: config.seed, run: config.run, events: config.events ?? [] });
  }

  function request(extra) {
    const { run, strategy, knobs, ...config } = setup.read(); // viewer-only fields are not part of an experiment
    return { ...config, ...extra };
  }

  async function createExperiment(extra, watch = true) {
    try {
      const { id } = await api("/api/experiments", { method: "POST", body: request(extra) });
      setup.markInvalid([]);
      if (watch) {
        top.compute.textContent = "Experiment running";
        intel.watch(id, () => { top.compute.textContent = "Idle"; });
      }
      return id;
    } catch (error) {
      setup.markInvalid(error.fields);
      toast(errorText(error));
      return null;
    }
  }

  const waitFor = async (id) => {
    for (;;) {
      const e = await api(`/api/experiments/${id}`);
      if (!["queued", "running"].includes(e.status)) return e;
      top.compute.textContent = `Comparing: ${e.live?.progress?.completed?.toLocaleString() ?? 0} runs`;
      await new Promise((r) => setTimeout(r, 600));
    }
  };

  let comparing = false;
  const actions = {
    materialise: () => materialise(),
    experiment: async () => {
      const events = current?.scenario_id === setup.scenario.id ? current.changes : [];
      if (!current || current.scenario_id !== setup.scenario.id) materialise();
      await createExperiment({ events, branch: branches[active]?.name ?? "", parent_id: active ? parentId : null });
    },
    intervene: (type, value) => link.send({ cmd: "intervene", type, value }),
    branch: (type, value, from) => {
      if (!current || !type) return;
      const spec = catalog.byId[current.scenario_id].interventions.find((i) => i.id === type);
      if (!(value >= spec.low && value <= spec.high)) { toast(`${spec.label}: choose ${spec.low} to ${spec.high}`); return; }
      if (branches.length >= 6) { toast("Up to 5 branches can be compared."); return; }
      const t = from === "now" ? Math.min(link.t, current.change_limit) : 0;
      const base = branches[active];
      const name = `${String.fromCharCode(64 + branches.length)}: ${spec.label.replace(/ \(.*/, "")} ${value}`;
      branches.push({ name, events: [...base.events, { t, type, value }].sort((a, b) => a.t - b.t) });
      actions.openBranch(branches.length - 1, t);
    },
    openBranch: (index, at = link.t) => {
      active = index;
      link.load({ ...link.request, events: branches[index].events });
      link.send({ cmd: "seek", t: at });
    },
    removeBranch: (index) => {
      branches.splice(index, 1);
      if (active >= index) actions.openBranch(Math.max(0, active - 1));
      else timeline.branches(branches, active);
    },
    compare: async (runs) => {
      if (comparing || branches.length < 2) return;
      comparing = true;
      toast("Running every branch on the same random worlds.");
      const entries = [], scenario = catalog.byId[current.scenario_id];
      intel.unwatch();
      try {
        parentId = null;
        for (const [i, b] of branches.entries()) {
          const id = await createExperiment({ events: b.events, max_runs: runs, branch: b.name, parent_id: parentId,
            params: current.params, preset: null, seed: current.seed, name: `${scenario.name}: ${b.name}`.slice(0, 120) }, false);
          if (!id) return;
          if (i === 0) parentId = id;
          const experiment = await waitFor(id);
          entries.push({ name: b.name, experiment });
          intel.finished(experiment);
          if (experiment.status === "cancelled") break;
        }
        observatory.compare(scenario, entries);
      } catch (error) { toast(errorText(error)); }
      finally { comparing = false; top.compute.textContent = "Idle"; }
    },
    /** Reopen a saved experiment in the chamber with its settings, strategy knobs and timed changes. */
    replay: (experiment) => {
      const c = experiment.config;
      const ranked = experiment.results?.ranking?.[0]?.id ?? c.strategies[0];
      setup.render(c.scenario_id, { ...c, strategy: ranked, run: 0 });
      materialise({ events: c.events ?? [], knobs: experiment.results?.strategies?.[ranked] });
      intel.finished(experiment);
      link.send({ cmd: "play" });
    },
  };

  const setup = buildSetup(makePanel($("left")), catalog, actions);
  const observatory = buildObservatory($("observatory"), catalog, actions);
  const intel = buildIntel(makePanel($("right")), (id) => observatory.show(id));
  const timeline = buildTimeline(makePanel($("bottom")), link, actions);
  const command = buildCommand($("command"), $("proposal"), async (proposal) => {
    setup.render(proposal.scenario_id, { params: proposal.params });
    materialise({ events: proposal.events });
    link.send({ cmd: "play" });
    await createExperiment({ events: proposal.events });
  });
  setup.render(catalog.scenarios[0].id, {});

  addEventListener("keydown", (e) => {
    if (e.code === "Space" && e.target === document.body) { e.preventDefault(); $("bottom").querySelector("button").click(); }
  });

  // -- opening sequence
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const { gsap } = window;
  const core = document.querySelector("#intro .intro-core");
  let revealed = false;
  introTimeline = chamber?.activate(reduced || !gsap) ?? null;
  if (introTimeline) {
    introTimeline.fromTo(core, { opacity: 0, y: 24, scale: 0.96 }, { opacity: 1, y: 0, scale: 1, duration: 1.1 }, 2.6)
      .fromTo(core.querySelector(".online"), { letterSpacing: "0.9em", opacity: 0 }, { letterSpacing: "0.34em", opacity: 1, duration: 1.2 }, 3);
  } else core.style.opacity = 1;

  function enter(skipped) {
    if (revealed) return;
    revealed = true;
    if (skipped && introTimeline) introTimeline.progress(1);
    $("intro").remove();
    document.body.classList.remove("booting");
    if (gsap && !reduced) gsap.from(".holo:not([hidden])", { opacity: 0, scale: 0.97, duration: 0.7, stagger: 0.12, clearProps: "opacity,scale" });
    materialise();
  }
  $("begin").onclick = () => { enter(false); command.focus(); };
  $("skip").onclick = () => enter(true);
}

start().catch((error) => {
  console.error(error);
  document.body.classList.remove("booting");
  document.getElementById("intro")?.remove();
  toast(`RealitySim could not start: ${error.message}`);
});
