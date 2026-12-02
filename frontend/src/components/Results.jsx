import { useMemo, useState } from "react";
import { IoCubeOutline, IoDownloadOutline, IoTrophyOutline } from "react-icons/io5";
import { count, format, seconds } from "../lib/api.js";
import { color, diagnosticSpec, histogramSpec, intervalSpec, tradeoffSpec } from "../lib/charts.js";
import { reportMarkdown } from "../lib/report.js";
import SourceList from "./Sources.jsx";
import { Button, Chart, Decision, Stat, Status, Table } from "./ui.jsx";

export default function Results({ scenario, experiment, onReplay }) {
  const r = experiment.results;
  const metric = (key) => scenario.metrics.find((m) => m.key === key);
  const byRole = (role) => scenario.metrics.find((m) => m.role === role);
  const objective = byRole("objective");
  const [distribution, setDistribution] = useState(objective.key);
  const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;

  const charts = useMemo(() => {
    if (!r?.summaries) return null;
    const order = Object.keys(r.strategies);
    const series = (key) => r.ranking.map(({ id }) => ({ name: nameOf(id), color: color(order.indexOf(id)),
      summary: r.summaries[id][key] }));
    const focus = byRole("service") ?? byRole("completion");
    return [
      intervalSpec("Success probability with 95% CI", metric("success"), series("success")),
      intervalSpec("Critical failure probability with 95% CI", metric("failure"), series("failure")),
      ...(focus ? [intervalSpec(`${focus.label} with 95% CI`, focus, series(focus.key))] : []),
      ...(r.diagnostics ?? []).map(diagnosticSpec),
    ];
  }, [experiment]);
  const histogram = useMemo(() => {
    if (!r?.summaries) return null;
    const order = Object.keys(r.strategies);
    return histogramSpec(metric(distribution), r.ranking.map(({ id }) => ({ name: nameOf(id),
      color: color(order.indexOf(id)), summary: r.summaries[id][distribution] })));
  }, [experiment, distribution]);

  const tradeoff = useMemo(() => {
    const cost = byRole("objective"), success = metric("success");
    if (!r?.summaries || !cost || !success) return null;
    const order = Object.keys(r.strategies);
    return tradeoffSpec(cost, success, r.ranking.map(({ id }) => ({ name: nameOf(id), color: color(order.indexOf(id)),
      x: r.summaries[id][cost.key], y: r.summaries[id][success.key] })), r.limits?.min_success);
  }, [experiment]);

  const header = <>
    <h2 className="first">{experiment.name}</h2>
    <p><Status value={experiment.status} /> {scenario.name}, seed {experiment.config.seed}</p>
    <div className="row">
      <Button icon={IoCubeOutline} className="primary" onClick={() => onReplay(experiment)}>Open in chamber</Button>
      <a className="button" href={`/api/experiments/${experiment.id}`} download="experiment.json"><IoDownloadOutline aria-hidden="true" />Download JSON</a>
      <a className="button" href={`data:text/markdown;charset=utf-8,${encodeURIComponent(reportMarkdown(scenario, experiment))}`}
        download={`decision-brief-${experiment.id}.md`}><IoDownloadOutline aria-hidden="true" />Export decision brief</a>
    </div>
    <p className="muted small">Simulated estimates from the model's assumptions, not verified real-world outcomes.</p>
    {experiment.config.events?.length > 0 && <p>Timed changes: {experiment.config.events.map((e) =>
      `${scenario.interventions.find((i) => i.id === e.type)?.label ?? e.type} = ${e.value} at ${e.t}`).join("; ")}</p>}
  </>;
  if (!r?.summaries) return <>{header}<div className="error">{experiment.error ?? "This experiment ended before any results were produced."}</div></>;

  const ids = r.ranking.map((x) => x.id);
  const winner = ids[0];
  const summary = r.summaries[winner];
  const gap = r.top_two && metric(r.top_two.metric);
  const lead = r.ranking[0];
  const acceptable = lead.qualifies !== false;
  const legacy = lead.qualifies === undefined;
  const tile = (label, m) => m && <Stat label={label} value={format(summary[m.key].mean, m)}
    note={`95% CI ${format(summary[m.key].ci[0], m)} to ${format(summary[m.key].ci[1], m)}`} />;
  const completion = byRole("completion"), cost = byRole("cost"), utilization = byRole("utilization");

  const rows = scenario.metrics.map((m) => {
    const means = ids.map((id) => r.summaries[id][m.key].mean);
    const best = m.direction === "min" ? Math.min(...means) : Math.max(...means);
    const marks = (m.role !== null && m.role !== "utilization") || m.kind === "proportion";
    return [m.label, ...ids.map((id) => {
      const s = r.summaries[id][m.key];
      return { best: marks && s.mean === best && new Set(means).size > 1, content: <>{format(s.mean, m)}
        <small>CI {format(s.ci[0], m)} to {format(s.ci[1], m)}</small>
        {s.worst !== undefined && <small>5th–95th {format(s.p5, m)} to {format(s.p95, m)}; worst {format(s.worst, m)}</small>}</> };
    })];
  });

  return <>
    {header}
    <div className="verdict">
      <h2><IoTrophyOutline aria-hidden="true" /> {acceptable ? `${legacy ? "Top-ranked strategy" : "Winner"}: ${nameOf(winner)}` : "No acceptable strategy"}</h2>
      {legacy ? <p className="warn">Saved before winner limits existed: ranked by success rate first. {lead.reason}.</p> : <>
        <p>Rule: the cheapest strategy with success at least {+(r.limits.min_success * 100).toFixed(2)}% and serious failures at most {+(r.limits.max_failure * 100).toFixed(2)}%.</p>
        {acceptable ? <p>{nameOf(winner)} {lead.reason}.</p>
          : <><p className="warn">None qualifies, so there is no winner. The figures below are for {nameOf(winner)}, the closest to your limits. It is not a recommendation.</p></>}
        <ul>{r.ranking.map((x) => <li key={x.id}><b>{nameOf(x.id)}</b>: {x.qualifies ? "qualifies" : "ruled out"}; {x.reason}.{x.borderline && " Borderline: more runs could change this."}</li>)}</ul>
      </>}
      {gap && <p>Paired difference in {gap.label.toLowerCase()} against {nameOf(r.top_two.second)}: {format(r.top_two.mean, gap)} (95% CI{" "}
        {format(r.top_two.ci[0], gap)} to {format(r.top_two.ci[1], gap)}). {r.top_two.separated
          ? "This cost difference is statistically separated."
          : "The interval includes zero, so these two are not clearly separated on cost."}</p>}
      {experiment.status !== "converged" && <p className="warn">{experiment.status === "cancelled" ? "Cancelled: these results are partial."
        : "Convergence was not established within the run budget. Treat close differences with caution."}</p>}
    </div>
    <div className="stats">
      {tile("Success probability", metric("success"))}{tile("Failure probability", metric("failure"))}
      {tile(`Average: ${cost?.label}`, cost)}{tile(completion?.label, completion)}{tile(utilization?.label, utilization)}
      <Stat label={`Worst case: ${objective.label}`} value={format(summary[objective.key].worst, objective)}
        note={`worst 5% average ${format(summary[objective.key].tail_mean, objective)}`} />
      <Stat label="Runs per strategy" value={count(r.runs_per_strategy)} note={`took ${seconds(r.elapsed_s)}`} />
    </div>
    <h2>Strategy comparison</h2>
    <p className="muted">Every strategy faced the same simulated conditions in each run. Qualifying strategies come first, cheapest first; the highlight marks the best mean on key metrics.</p>
    <Table head={["Metric", ...ids.map((id, i) => `${i + 1}. ${nameOf(id)}`)]} rows={rows} />
    {tradeoff && <><h2>Cost and success trade-off</h2>
      <p className="muted">Each point is one strategy with its 95% intervals. Strategies above the dashed line meet the success limit; further left is cheaper.</p>
      <Chart spec={tradeoff} /></>}
    <h2>Probability distributions</h2>
    <label className="inline">Metric
      <select className="auto" aria-label="Distribution metric" value={distribution} onChange={(e) => setDistribution(e.target.value)}>
        {scenario.metrics.filter((m) => m.kind !== "proportion").map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
      </select></label>
    <div className="two"><Chart spec={histogram} />{charts.map((spec) => <Chart key={spec.layout.title.text} spec={spec} />)}</div>
    <h2>Adaptive controller log</h2>
    <ul className="feed">{r.decisions.map((d, i) => <Decision key={i} entry={d} />)}</ul>
    <h2>Strategy settings used</h2>
    <Table head={["Strategy", "Settings", "Tuning"]} rows={ids.map((id) => {
      const spec = scenario.strategies.find((s) => s.id === id), t = r.tuning[id];
      return [nameOf(id), Object.entries(r.strategies[id]).map(([k, v]) => `${spec.knobs[k]?.label || k}: ${Number(v.toFixed(3))}`).join(", ") || "none",
        t?.tuned ? `tuned over ${t.trials} trials; tuning-sample cost ${format(t.default_loss, objective)} → ${format(t.tuning_loss, objective)}` : "defaults"];
    })} />
    <h2>Conditions simulated</h2>
    <Table head={["Setting", "Value"]} rows={Object.entries(r.params).map(([k, v]) => [scenario.params_schema.properties[k]?.title ?? k,
      Array.isArray(v) ? `${v.length} uploaded values` : v === null ? "not provided" : String(v)])} />
    {scenario.ai && <><h2>Original AI inputs and sources</h2><SourceList inputs={scenario.inputs} /></>}
    <h2>Assumptions and limitations</h2>
    <ul>{scenario.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
  </>;
}
