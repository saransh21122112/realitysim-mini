// The confirmation rules. ONLY the types listed here run without asking. Anything else, including a type
// added later and forgotten here, waits for the user.
export const IMMEDIATE = new Set(["play", "pause", "step", "replay", "speed", "seek", "reset_view", "open_settings",
  "open_results", "open_analysis", "theme"]);

export function splitActions(actions) {
  return { now: actions.filter((a) => IMMEDIATE.has(a.type)), ask: actions.filter((a) => !IMMEDIATE.has(a.type)) };
}

/** Plain words for the confirmation card, so the user sees exactly what will happen. */
export function describeAction(a, catalog, scenario) {
  const input = (key) => scenario?.params_schema.properties[key]?.title ?? key;
  switch (a.type) {
    case "reset_simulation": return "Reset the simulation to time 0 and drop live changes";
    case "set_inputs": return `Change ${a.values.map((v) => `${input(v.key)} to ${v.value}`).join(", ")} (rebuilds the world; branches are cleared)`;
    case "set_strategy": return `Watch the strategy “${scenario?.strategies.find((s) => s.id === a.id)?.name ?? a.id}” (rebuilds the world)`;
    case "apply_change": return `Apply “${scenario?.interventions.find((i) => i.id === a.id)?.label ?? a.id}” at ${a.value}`;
    case "run_experiments": return `Run experiments${a.value ? ` with up to ${a.value.toLocaleString()} runs per strategy` : ""}`;
    case "switch_scenario": return `Open “${catalog.byId[a.id]?.name ?? a.id}” (the current world is replaced)`;
    case "design_model": return `Open the design studio for: ${a.text}`;
    default: return `Do “${a.type}”`;
  }
}

/**
 * Turns confirmed actions into one ordered plan, so several changes rebuild the world only once and an
 * experiment uses everything confirmed alongside it.
 */
export function planActions(actions, { config, changes, time, makeConfig }) {
  const plan = { config, rebuild: false, reset: false, apply: [], run: null, design: null };
  const order = ["switch_scenario", "set_inputs", "set_strategy", "reset_simulation", "apply_change", "run_experiments", "design_model"];
  let events = changes;
  let at = time;
  for (const a of [...actions].sort((x, y) => order.indexOf(x.type) - order.indexOf(y.type))) {
    if (a.type === "switch_scenario") { plan.config = makeConfig(a.id); plan.rebuild = true; events = []; at = 0; }
    else if (a.type === "set_inputs") {
      plan.config = { ...plan.config, preset: "", params: { ...plan.config.params, ...Object.fromEntries(a.values.map((v) => [v.key, v.value])) } };
      plan.rebuild = true; at = 0;
    } else if (a.type === "set_strategy") { plan.config = { ...plan.config, strategy: a.id }; plan.rebuild = true; at = 0; }
    else if (a.type === "reset_simulation") { plan.reset = true; events = []; at = 0; }
    else if (a.type === "apply_change") {
      plan.apply.push({ type: a.id, value: a.value });
      events = [...events, { t: at, type: a.id, value: a.value }];
    } else if (a.type === "run_experiments") plan.run = { max_runs: a.value ? Math.round(a.value) : Number(plan.config.max_runs) };
    else if (a.type === "design_model") plan.design = a.text;
  }
  plan.events = events;
  plan.baseEvents = plan.rebuild ? events.slice(0, events.length - plan.apply.length) : changes;
  return plan;
}
