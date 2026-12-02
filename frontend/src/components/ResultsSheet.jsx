import { IoAlertCircle, IoArchiveOutline, IoStatsChart, IoStop, IoWarning } from "react-icons/io5";
import { api, count, format, seconds } from "../lib/api.js";
import { Button, Decision, Readout, Sheet, Status } from "./ui.jsx";

const cancel = (id) => api(`/api/experiments/${id}/cancel`, { method: "POST" }).catch(() => {});

function Running({ id, progress }) {
  const p = progress?.progress;
  return <>
    <p>{progress ? <><Status value={progress.status} /> {progress.phase}</> : "Starting"}</p>
    <progress max={p?.max_runs ?? 1} value={p?.completed ?? 0} aria-label="Runs completed of budget" />
    {p && <Readout rows={[["Scenario runs", count(p.completed * (p.simulations_per_second / p.runs_per_second))],
      ["Per strategy", `${count(p.completed)} of ${count(p.max_runs)}`], ["Batch size", `${p.batch_size} on ${progress.workers} workers`],
      ["Speed", `${count(p.simulations_per_second)}/s`], ["To next check", seconds(p.eta_checkpoint_s)], ["If full budget", seconds(p.eta_budget_s)]]} />}
    <Button icon={IoStop} className="danger block" onClick={() => cancel(id)}>Cancel run</Button>
  </>;
}

export default function ResultsSheet({ open, onClose, sim, watching, progress, finished, onOpen, onHistory }) {
  const e = finished;
  const decisions = watching ? progress?.decisions ?? [] : e?.results?.decisions ?? [];
  return (
    <Sheet id="results" side="right" title="Results" open={open} onClose={onClose}>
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
