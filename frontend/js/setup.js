// Left panel: configuration generated from the scenario schema, plus live environmental changes.
import { h } from "./util.js";

const CONSTRAINT = /budget|target|deadline|capacity|penalt|max_/;

export function buildSetup(body, catalog, actions) {
  let scenario, inputs, uploads, strategyBoxes, viewStrategy, preset, fields = {};
  const tabs = {};
  const pages = { configure: h("div", {}), conditions: h("div", { hidden: true }) };
  const showTab = (name) => {
    for (const key of Object.keys(pages)) {
      pages[key].hidden = key !== name;
      tabs[key].setAttribute("aria-pressed", String(key === name));
    }
  };
  body.append(h("div", { className: "row" },
    ["configure", "conditions"].map((name) => (tabs[name] = h("button", { type: "button", onclick: () => showTab(name) },
      name === "configure" ? "Setup" : "Live conditions")))), pages.configure, pages.conditions);
  showTab("configure");

  const select = (options, current, props = {}) => h("select", props, options.map(([v, t]) =>
    h("option", { value: v, selected: String(v) === String(current) }, t)));
  const picker = select(catalog.scenarios.map((s) => [s.id, `${s.name}`]), "", { "aria-label": "Simulation type" });
  picker.onchange = () => { render(picker.value, {}); actions.materialise(); };

  function field(key, spec, value) {
    if (spec.anyOf?.some((a) => a.type === "array")) {
      uploads[key] = value ?? null;
      const note = h("small", {}, value ? `${value.length} values loaded` : "No file: synthetic history.");
      const input = h("input", { type: "file", accept: ".csv,.txt", onchange: async () => {
        const file = input.files[0];
        const values = file && (await file.text()).split(/\r?\n/).map((l) => l.split(/[,;\t]/).pop().trim())
          .filter(Boolean).map(Number).filter(Number.isFinite); // last column; headers are skipped
        uploads[key] = values || null;
        note.textContent = values ? `${values.length} values loaded` : "No file: synthetic history.";
      } });
      return h("label", {}, `${spec.title} (CSV, one per day)`, input, note);
    }
    inputs[key] = h("input", { type: "number", name: key, value, min: spec.minimum, max: spec.maximum,
      step: spec.type === "integer" ? 1 : "any" });
    return h("label", {}, spec.title ?? key, inputs[key]);
  }

  function render(id, config) {
    scenario = catalog.byId[id];
    picker.value = id;
    inputs = {};
    uploads = {};
    const groups = { resources: [], environment: [], constraints: [] };
    for (const [key, spec] of Object.entries(scenario.params_schema.properties)) {
      const group = CONSTRAINT.test(key) && !(scenario.aliases.includes(key) && !/budget/.test(key)) ? "constraints"
        : scenario.aliases.includes(key) ? "resources" : "environment";
      groups[group].push(field(key, spec, config.params?.[key] ?? spec.default));
    }
    strategyBoxes = scenario.strategies.map((s) => h("input", { type: "checkbox", value: s.id,
      checked: config.strategies ? config.strategies.includes(s.id) : true }));
    viewStrategy = select(scenario.strategies.map((s) => [s.id, s.name]), config.strategy ?? scenario.strategies[0].id);
    viewStrategy.onchange = () => actions.materialise();
    preset = select([["", "None"], ...Object.keys(scenario.presets).map((p) => [p, p.replaceAll("_", " ")])], "");
    fields = {
      seed: h("input", { type: "number", min: 0, max: 2147483647, value: config.seed ?? 42 }),
      run: h("input", { type: "number", min: 1, max: 100000, value: (config.run ?? 0) + 1 }),
      max_runs: h("input", { type: "number", min: 100, max: 100000, step: 100, value: config.max_runs ?? 10000 }),
      tune: h("input", { type: "checkbox", checked: config.tune ?? false }),
      trials: h("input", { type: "number", min: 5, max: 60, value: config.tune_trials ?? 20 }),
      criteria: Object.fromEntries(["proportion_half_width", "relative_half_width", "stability"].map((k) =>
        [k, h("input", { type: "number", min: 0.0001, max: 0.2, step: "any", value: config.criteria?.[k] ?? 0.01 })])),
    };
    pages.configure.replaceChildren(
      h("label", {}, "Simulation type", picker),
      h("p", { className: "muted" }, scenario.objective),
      h("h3", {}, "Resources"), h("div", { className: "pair" }, groups.resources),
      h("details", {}, h("summary", {}, "Environment"), h("div", { className: "pair" }, groups.environment)),
      h("details", {}, h("summary", {}, "Objectives and constraints"),
        h("p", { className: "muted" }, "A run succeeds only if it meets these limits."),
        h("div", { className: "pair" }, groups.constraints)),
      h("label", {}, "Stress preset", preset),
      h("label", {}, "Strategy shown in the chamber", viewStrategy),
      h("details", {}, h("summary", {}, "Strategies to compare"), scenario.strategies.map((s, i) =>
        h("label", { className: "check", title: s.description }, strategyBoxes[i], s.name))),
      h("details", {}, h("summary", {}, "Experiment settings"),
        h("div", { className: "pair" }, h("label", {}, "Random seed", fields.seed), h("label", {}, "Run shown", fields.run),
          h("label", {}, "Max runs", fields.max_runs), h("label", {}, "Tuning trials", fields.trials)),
        h("label", { className: "check" }, fields.tune, "Tune strategies first"),
        h("label", {}, "Max ± on probabilities", fields.criteria.proportion_half_width),
        h("label", {}, "Max relative ± on means", fields.criteria.relative_half_width),
        h("label", {}, "Max drift between checks", fields.criteria.stability)),
      h("div", { className: "row" },
        h("button", { type: "button", onclick: () => actions.materialise() }, "Build world"),
        h("button", { type: "button", className: "primary", onclick: () => actions.experiment() }, "Run experiments")),
      h("details", {}, h("summary", {}, "Model assumptions and limits"),
        h("ul", {}, scenario.assumptions.map((a) => h("li", {}, a)))));
    renderConditions([]);
  }

  function renderConditions(changes, t = 0) {
    const list = scenario.interventions.map((i) => {
      const input = h("input", { type: "number", min: i.low, max: i.high, step: i.integer ? 1 : 0.1, value: i.default });
      return h("div", {}, h("label", { title: i.hint }, `${i.label} (${i.low} to ${i.high})`),
        h("div", { className: "row", style: "flex-wrap:nowrap" }, input,
          h("button", { type: "button", onclick: () => actions.intervene(i.id, Number(input.value)) }, "Apply")));
    });
    pages.conditions.replaceChildren(
      h("p", { className: "muted" }, "Takes effect at the current simulation time. Earlier events stay as they were."),
      ...(list.length ? list : [h("p", {}, "This scenario has no live conditions.")]),
      h("h3", {}, "Changes in this timeline"), changesList);
    updateChanges(changes);
  }

  const changesList = h("ul", { className: "feed" });
  function updateChanges(changes) {
    changesList.replaceChildren(...(changes.length ? changes.map((c) => h("li", {},
      h("time", {}, `${c.t.toFixed(1)}`),
      `${scenario.interventions.find((i) => i.id === c.type)?.label ?? c.type}: ${c.value}`))
      : [h("li", { className: "muted" }, "None: baseline conditions.")]));
  }

  return {
    render, updateChanges,
    get scenario() { return scenario; },
    markInvalid(errors) {
      Object.values(inputs).forEach((i) => i.classList.remove("invalid"));
      for (const e of errors ?? []) {
        const input = inputs[e.field?.split(".")[0]];
        if (input) { input.classList.add("invalid"); input.closest("details")?.setAttribute("open", ""); }
      }
    },
    read() {
      const params = {};
      for (const [key, input] of Object.entries(inputs)) if (input.value !== "") params[key] = Number(input.value);
      for (const [key, values] of Object.entries(uploads)) if (values) params[key] = values;
      return {
        scenario_id: scenario.id, params, preset: preset.value || null,
        strategies: strategyBoxes.filter((b) => b.checked).map((b) => b.value), strategy: viewStrategy.value,
        seed: Number(fields.seed.value), run: Number(fields.run.value) - 1, max_runs: Number(fields.max_runs.value),
        tune: fields.tune.checked, tune_trials: Number(fields.trials.value),
        criteria: Object.fromEntries(Object.entries(fields.criteria).map(([k, i]) => [k, Number(i.value)])),
      };
    },
    // After a preset is applied by the server, show the settings actually simulated.
    applied(params) {
      for (const [key, input] of Object.entries(inputs)) if (params[key] !== undefined) input.value = params[key];
      preset.value = "";
    },
  };
}
