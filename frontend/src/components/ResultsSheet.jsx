import { IoAlertCircle, IoArchiveOutline, IoStatsChart, IoStop, IoWarning } from "react-icons/io5";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, count, format, seconds } from "../lib/api.js";
import { color, linesSpec } from "../lib/charts.js";
import { appendPoint } from "../lib/trend.js";
import { Button, Chart, Decision, Readout, Sheet, Status } from "./ui.jsx";

/** Each measure over simulated time as a share of its maximum. History restarts whenever the world is rebuilt. */
function Trend({ sim, world }) {
  const history = useRef({});
  const [shown, setShown] = useState(0);
  const key = world ? `${world.scenario_id}|${world.strategy}|${world.run}|${world.changes?.length ?? 0}` : "";
  useEffect(() => { history.current = {}; setShown((n) => n + 1); }, [key]);
  if (sim && world) appendPoint(history.current, sim.t, sim.gauges, world.duration / 150);
  useEffect(() => { const timer = setInterval(() => setShown((n) => n + 1), 700); return () => clearInterval(timer); }, []);
  const spec = useMemo(() => {
    const lines = Object.entries(history.current).filter(([, l]) => l.x.length > 1);
    if (!lines.length) return null;
    const out = linesSpec("", world.time_unit, "% of maximum", lines.map(([name, l], i) =>
      ({ x: [...l.x], y: [...l.y], mode: "lines", name, line: { color: color(i), width: 2 } })));
    out.layout.height = 220; out.layout.margin = { l: 44, r: 8, t: 8, b: 70 }; out.layout.title = undefined;
    return out;
  }, [shown, world]);
  return spec ? <><h3>Measures over time</h3><Chart spec={spec} /></> : null;
}

/** Details of the selected object, read from the live frame so they update as the simulation plays. */
function Inspector({ selected, sim, world, onClear }) {
  if (!selected) return null;
  const agent = sim?.agents.find((a) => a.id === selected);
  const node = world?.nodes?.find((n) => n.id === selected);
  const o = agent ?? node;
  if (!o) return null;
  const rows = agent ? [["Kind", agent.kind], ["Status", agent.status], ...(agent.speed !== null ? [["Speed", `${agent.speed.toFixed(0)} km/h`]] : []),
    ["Position", `x ${agent.x.toFixed(1)}, y ${agent.y.toFixed(1)}`], ...(agent.moving ? [["Delay factor", `${agent.congestion.toFixed(2)}×`]] : []),
    ...(agent.down ? [["Condition", "Out of service"]] : [])]
    : [["Kind", node.kind], ["Position", `x ${node.x.toFixed(1)}, y ${node.y.toFixed(1)}`]];
  return <section id="inspector"><h3>Inspector: {o.label ?? o.id}</h3><Readout rows={rows} />
    <Button onClick={onClear}>Clear selection</Button></section>;
}

const cancel = (id) => api(`/api/experiments/${id}/cancel`, { method: "POST" }).catch(() => {});

export function Running({ id, progress }) {
  const p = progress?.progress;
  const latest = progress?.decisions?.at(-1);
  return <>
    <p>{progress ? <><Status value={progress.status} /> {progress.phase}</> : "Starting"}</p>
    <progress max={p?.max_runs ?? 1} value={p?.completed ?? 0} aria-label="Runs completed of budget" />
    {p && <Readout rows={[["Scenario runs", count(p.completed * (p.simulations_per_second / p.runs_per_second))],
      ["Per strategy", `${count(p.completed)} of ${count(p.max_runs)}`], ["Batch size", `${p.batch_size} on ${progress.workers} workers`],
      ["Speed", `${count(p.simulations_per_second)}/s`], ["To next check", seconds(p.eta_checkpoint_s)], ["If full budget", seconds(p.eta_budget_s)]]} />}
    {p?.stage && <p className="muted small">Checkpoint {p.stage}: {count(p.completed)} of {count(p.checkpoint)} runs per strategy before the next convergence check.</p>}
    {latest && <p className="why"><b>Why this much?</b> {latest.reason}</p>}
    <Button icon={IoStop} className="danger block" onClick={() => cancel(id)}>Cancel run</Button>
  </>;
}

export default function ResultsSheet({ open, onClose, sim, world, selected, onClearSelection, watching, progress, finished, onOpen, onHistory }) {
  const e = finished;
  const decisions = watching ? progress?.decisions ?? [] : e?.results?.decisions ?? [];
  return (
    <Sheet id="results" side="right" title="Results" open={open} onClose={onClose}>
      <Inspector selected={selected} sim={sim} world={world} onClear={onClearSelection} />
      {watching ? <Running id={watching} progress={progress} /> : e ? <>
        <p><Status value={e.status} /> {e.name}</p>
        <p className={`winner${e.best?.acceptable === false ? " none" : ""}`}>
          <span>{e.best?.acceptable === false ? "No qualifying strategy" : "Cheapest strategy within your limits"}</span><b>{e.best?.name ?? "–"}</b></p>
        <Readout rows={[["Success probability", e.best?.success != null ? format(e.best.success, { unit: "%" }) : "–"],
          ["Runs per strategy", count(e.runs_per_strategy)], ["Scenario runs", count(e.total_runs)]]} />
        {e.error && <p className="bad">{e.error}</p>}
        {e.best?.acceptable === false && <p className="warn">No strategy met your limits. Open the analysis to see what each one missed, then change the conditions or the limits.</p>}
        {e.best?.borderline && <p className="warn">Borderline: this result is too close to a limit to be sure. More runs could change it.</p>}
        <Button icon={IoStatsChart} className="primary block" onClick={() => onOpen(e.id)}>Open full analysis</Button>
      </> : <p className="muted">No experiment yet. Press <b>Run experiments</b> to compare strategies over thousands of runs.</p>}
      <Button icon={IoArchiveOutline} className="block" onClick={onHistory}>Saved experiments</Button>
      <h3>Alerts now</h3>
      <ul className="list">
        {!sim?.risks.length && <li className="muted">Nothing needs attention.</li>}
        {sim?.risks.map((r, i) => <li key={`${r.text}${i}`} className={r.level}>
          {r.level === "bad" ? <IoAlertCircle aria-label="Critical" /> : <IoWarning aria-label="Warning" />} {r.text}</li>)}
      </ul>
      {sim?.gauges.length > 0 && <><h3>Measures</h3>{sim.gauges.map((g) => <label className="gauge" key={g.label}>
        <span>{g.label}</span><b>{count(Math.round(g.value))}</b><progress max={g.max} value={g.value} /></label>)}</>}
      <Trend sim={sim} world={world} />
      <details><summary>Event log</summary><ul className="list">{[...(sim?.events ?? [])].reverse().map((x, i) =>
        <li key={`${x.t}${x.text}${i}`} className={x.level}><time>{x.t.toFixed(1)}</time>{x.text}</li>)}</ul></details>
      <details open={Boolean(watching) || undefined}><summary>How the number of runs was decided</summary>
        <ul className="list">{[...decisions].reverse().map((d, i) => <Decision key={i} entry={d} />)}</ul></details>
    </Sheet>
  );
}

/** Experiment progress visible even with the drawer closed. */
export function Activity({ computing, watching, progress, finished, onOpen }) {
  const p = progress?.progress;
  if (watching || computing !== "Idle") {
    const share = p ? p.completed / p.max_runs : 0;
    return <button type="button" id="activity" className="glass pill" onClick={onOpen}>
      <i className="ring" style={{ "--share": share }} aria-hidden="true" />
      {watching ? (p ? `${count(p.completed)} runs per strategy` : "Starting experiments") : computing}</button>;
  }
  if (!finished) return null;
  return <button type="button" id="activity" className="glass pill" onClick={onOpen}>
    <Status value={finished.status} />{finished.best ? (finished.best.acceptable === false ? finished.best.name : `Winner: ${finished.best.name}`) : finished.name}<u>View</u></button>;
}
