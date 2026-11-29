// Full-screen analysis layer: experiment results, saved experiments and branch comparison.
import { api, count, format, h, seconds, stat, statusBadge, table } from "./util.js";
import { COLORS, intervalBars } from "./charts.js";
import { results } from "./results.js";

export function buildObservatory(root, catalog, actions) {
  const content = h("div", { className: "content" });
  const close = () => { root.hidden = true; content.replaceChildren(); opener?.focus(); };
  let opener = null;
  root.append(h("div", { className: "bar" }, h("h2", { style: "margin:0" }, "Observatory"),
    h("div", { className: "row" }, h("button", { type: "button", onclick: () => history() }, "Saved experiments"),
      h("button", { type: "button", onclick: close }, "Return to chamber"))), content);
  addEventListener("keydown", (e) => { if (e.key === "Escape" && !root.hidden) close(); });
  const open = () => {
    if (root.hidden) opener = document.activeElement;
    root.hidden = false;
    content.replaceChildren();
    content.scrollTop = 0;
    root.querySelector("button").focus();
    return content;
  };
  const scenarioOf = (id) => catalog.byId[id];
  const replay = (experiment) => { close(); actions.replay(experiment); };

  async function show(id) {
    const experiment = await api(`/api/experiments/${encodeURIComponent(id)}`);
    const view = open();
    const scenario = scenarioOf(experiment.scenario_id);
    if (!scenario) view.append(h("p", { className: "error" }, "This experiment's scenario is no longer installed."));
    else results(view, scenario, experiment, { replay });
  }

  async function history() {
    const [dash, rows] = await Promise.all([api("/api/dashboard"), api("/api/experiments")]);
    const latest = dash.latest.find((e) => e.best && e.status !== "cancelled");
    open().append(
      h("div", { className: "stats" },
        stat("Total simulation runs", count(dash.total_strategy_runs), "strategy-runs"),
        stat("Active experiments", count(dash.active)), stat("Saved experiments", count(dash.experiments)),
        stat("Average execution time", seconds(dash.average_execution_s)),
        stat("Latest best strategy", latest?.best.name ?? "–", latest ? `in “${latest.name}” only` : "")),
      h("h2", {}, "Saved experiments"),
      rows.length ? table(["Experiment", "Scenario", "Branch", "Status", "Runs per strategy", "Top strategy", "Success"],
        rows.map((e) => [
          h("button", { type: "button", onclick: () => show(e.id) }, e.name),
          scenarioOf(e.scenario_id)?.name ?? e.scenario_id, e.branch || "–", statusBadge(e.status),
          count(e.runs_per_strategy), e.best?.name ?? "–", e.best ? format(e.best.success, { unit: "%" }) : "–"]))
        : h("p", { className: "muted" }, "Nothing saved yet."));
  }

  function compare(scenario, entries) {
    const view = open();
    const usable = entries.filter((e) => e.experiment.results?.summaries);
    view.append(h("h2", { style: "margin-top:0" }, `Branch comparison: ${scenario.name}`),
      h("p", { className: "muted" }, "All branches use the same seed, so run number N faces the same random world in each; differences come from the branch conditions."));
    if (usable.length < entries.length) view.append(h("p", { className: "error" }, "Some branches did not produce results."));
    if (!usable.length) return;
    const ids = Object.keys(usable[0].experiment.results.strategies);
    const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;
    const choose = h("select", { style: "width:auto" }, ids.map((id) => h("option", { value: id }, nameOf(id))));
    choose.value = usable[0].experiment.results.ranking[0].id;
    const body = h("div", {});
    const draw = () => {
      const sid = choose.value, base = usable[0].experiment.results.summaries[sid];
      const metrics = scenario.metrics.filter((m) => m.role || m.kind === "proportion");
      const charts = h("div", { className: "two" });
      body.replaceChildren(table(["Metric", ...usable.map((e) => e.name)], [
        ["Top-ranked strategy", ...usable.map((e) => h("td", {}, nameOf(e.experiment.results.ranking[0].id)))],
        ["Runs per strategy", ...usable.map((e) => `${count(e.experiment.results.runs_per_strategy)} (${e.experiment.status.replace("_", " ")})`)],
        ...metrics.map((m) => [`${m.label}, ${nameOf(sid)}`, ...usable.map((e, i) => {
          const s = e.experiment.results.summaries[sid][m.key], delta = s.mean - base[m.key].mean;
          return h("td", {}, format(s.mean, m), h("small", {}, `CI ${format(s.ci[0], m)} to ${format(s.ci[1], m)}`),
            i ? h("small", {}, `${delta >= 0 ? "+" : ""}${format(delta, m)} vs ${usable[0].name}`) : null);
        })]),
      ]), h("div", { className: "row" }, usable.map((e) => h("button", { type: "button", onclick: () => show(e.experiment.id) },
        `Full analysis: ${e.name}`))), charts);
      for (const key of ["success", "failure", scenario.metrics.find((m) => m.role === "objective").key]) {
        const metric = scenario.metrics.find((m) => m.key === key), el = h("div", { className: "chart" });
        charts.append(el);
        intervalBars(el, `${metric.label}: ${nameOf(sid)}`, metric, usable.map((e, i) =>
          ({ name: e.name, color: COLORS[i % COLORS.length], summary: e.experiment.results.summaries[sid][key] })));
      }
    };
    choose.onchange = draw;
    view.append(h("label", {}, "Compare outcomes for strategy ", choose), body);
    draw();
  }

  return { show, history, compare, close };
}
