import { count, decisionItem, format, h, seconds, stat, statusBadge, table } from "./util.js";
import { COLORS, generic, histogram, intervalBars } from "./charts.js";

export function results(view, scenario, experiment, actions) {
  const r = experiment.results;
  view.append(h("h1", {}, experiment.name), h("p", {}, statusBadge(experiment.status), ` ${scenario.name}, seed ${experiment.config.seed}`),
    h("div", { className: "row" },
      h("button", { type: "button", className: "primary", onclick: () => actions.replay(experiment) }, "Open in chamber"),
      h("a", { className: "button", href: `/api/experiments/${experiment.id}`, download: "experiment.json" }, "Download JSON")),
    experiment.config.events?.length ? h("p", {}, "Timed changes: " + experiment.config.events.map((e) =>
      `${scenario.interventions.find((i) => i.id === e.type)?.label ?? e.type} = ${e.value} at ${e.t}`).join("; ")) : null);
  if (!r?.summaries) {
    view.append(h("div", { className: "error" }, experiment.error ?? "This experiment ended before any results were produced."));
    return;
  }
  const ids = r.ranking.map((x) => x.id);
  const order = Object.keys(r.strategies);
  const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;
  const colorOf = (id) => COLORS[order.indexOf(id) % COLORS.length];
  const byRole = (role) => scenario.metrics.find((m) => m.role === role);
  const metric = (key) => scenario.metrics.find((m) => m.key === key);
  const winner = ids[0], summary = r.summaries[winner];

  const tie = r.top_two && !r.top_two.separated;
  const gap = r.top_two && `Paired difference in ${metric(r.top_two.metric).label.toLowerCase()} against ${nameOf(r.top_two.second)}: ${
    format(r.top_two.mean, metric(r.top_two.metric))} (95% CI ${format(r.top_two.ci[0], metric(r.top_two.metric))} to ${
    format(r.top_two.ci[1], metric(r.top_two.metric))}). ${tie ? "The interval includes zero, so these two are not clearly separated on cost." : "This cost difference is statistically separated."}`;
  view.append(h("div", { className: "verdict" },
    h("h2", {}, `Top-ranked strategy: ${nameOf(winner)}`),
    h("p", {}, `Ranked first on ${r.ranking[0].reason}.`), gap ? h("p", {}, gap) : null,
    experiment.status !== "converged" ? h("p", { className: "warn" }, experiment.status === "cancelled"
      ? "Cancelled: these results are partial."
      : "Convergence was not established within the run budget. Treat close differences with caution.") : null));

  const tile = (label, m, note) => {
    const s = summary[m.key];
    return stat(label, format(s.mean, m), note ?? `95% CI ${format(s.ci[0], m)} to ${format(s.ci[1], m)}`);
  };
  const completion = byRole("completion"), cost = byRole("cost"), utilization = byRole("utilization"), objective = byRole("objective");
  view.append(h("div", { className: "stats" },
    tile("Success probability", metric("success")), tile("Failure probability", metric("failure")),
    cost && tile(`Average: ${cost.label}`, cost), completion && tile(completion.label, completion),
    utilization && tile(utilization.label, utilization),
    stat(`Worst case: ${objective.label}`, format(summary[objective.key].worst, objective),
         `worst 5% average ${format(summary[objective.key].tail_mean, objective)}`),
    stat("Runs per strategy", count(r.runs_per_strategy), `took ${seconds(r.elapsed_s)}`)));

  const rows = scenario.metrics.map((m) => {
    const means = ids.map((id) => r.summaries[id][m.key].mean);
    const best = m.direction === "min" ? Math.min(...means) : Math.max(...means);
    const marks = m.role !== null && m.role !== "utilization" || m.kind === "proportion";
    return [m.label, ...ids.map((id) => {
      const s = r.summaries[id][m.key];
      return h("td", { className: marks && s.mean === best && new Set(means).size > 1 ? "best" : "" }, format(s.mean, m),
        h("small", {}, `CI ${format(s.ci[0], m)} to ${format(s.ci[1], m)}`),
        s.worst !== undefined ? h("small", {}, `5th–95th ${format(s.p5, m)} to ${format(s.p95, m)}; worst ${format(s.worst, m)}`) : null);
    })];
  });
  view.append(h("h2", {}, "Strategy comparison"),
    h("p", { className: "muted" }, "Every strategy faced the same simulated conditions in each run. Columns are in rank order; the highlight marks the best mean on key metrics."),
    table(["Metric", ...ids.map((id, i) => `${i + 1}. ${nameOf(id)}`)], rows));

  const series = (key) => ids.map((id) => ({ name: nameOf(id), color: colorOf(id), summary: r.summaries[id][key] }));
  const charts = h("div", { className: "two" });
  const box = () => { const el = h("div", { className: "chart" }); charts.append(el); return el; };
  const histogramMetrics = scenario.metrics.filter((m) => m.kind !== "proportion");
  const choose = h("select", { "aria-label": "Distribution metric" }, histogramMetrics.map((m) =>
    h("option", { value: m.key, selected: m.key === objective.key }, m.label)));
  view.append(h("h2", {}, "Probability distributions"), h("div", { className: "controls" }, h("label", {}, "Metric", choose)), charts);
  const dist = box(), success = box(), failure = box(), service = box();
  choose.onchange = () => histogram(dist, metric(choose.value), series(choose.value));
  choose.onchange();
  intervalBars(success, "Success probability with 95% CI", metric("success"), series("success"));
  intervalBars(failure, "Critical failure probability with 95% CI", metric("failure"), series("failure"));
  const focus = byRole("service") ?? completion;
  intervalBars(service, `${focus.label} with 95% CI`, focus, series(focus.key));
  for (const chart of r.diagnostics ?? []) generic(box(), chart);


  view.append(h("h2", {}, "Adaptive controller log"), h("ul", { className: "log panel" }, r.decisions.map(decisionItem)),
    h("h2", {}, "Strategy settings used"),
    table(["Strategy", "Settings", "Tuning"], ids.map((id) => {
      const spec = scenario.strategies.find((s) => s.id === id), t = r.tuning[id];
      return [nameOf(id), Object.entries(r.strategies[id]).map(([k, v]) =>
        `${spec.knobs[k]?.label || k}: ${Number(v.toFixed(3))}`).join(", ") || "none",
        t?.tuned ? `tuned over ${t.trials} trials; tuning-sample cost ${format(t.default_loss, objective)} → ${format(t.tuning_loss, objective)}` : "defaults"];
    })),
    h("h2", {}, "Conditions simulated"),
    table(["Setting", "Value"], Object.entries(r.params).map(([k, v]) => [scenario.params_schema.properties[k]?.title ?? k,
      Array.isArray(v) ? `${v.length} uploaded values` : v === null ? "not provided" : String(v)])),
    h("h2", {}, "Assumptions and limitations"), h("ul", {}, scenario.assumptions.map((a) => h("li", {}, a))));
}
