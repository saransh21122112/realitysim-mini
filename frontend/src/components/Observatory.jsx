import { useEffect, useMemo, useRef, useState } from "react";
import { IoArchiveOutline, IoArrowBackOutline, IoStatsChartOutline } from "react-icons/io5";
import { api, count, errorText, format, seconds } from "../lib/api.js";
import { color, intervalSpec } from "../lib/charts.js";
import { Button, Chart, Stat, Status, Table } from "./ui.jsx";
import Results from "./Results.jsx";
import { useAuth } from "./Auth.jsx";

/** Rename in place; delete in two clicks. Deleting is permanent and admin-only once sign-in is on. */
function RowActions({ e, onChanged, onError }) {
  const { user, enabled } = useAuth();
  const [mode, setMode] = useState(null); // null | "rename" | "confirm"
  const [name, setName] = useState(e.name);
  const canRename = !enabled || user?.role !== "viewer", canDelete = !enabled || user?.role === "admin";
  const active = e.status === "queued" || e.status === "running";
  const run = (fn) => async () => { try { await fn(); setMode(null); onChanged(); } catch (err) { onError(errorText(err)); } };
  if (mode === "rename") return <form className="row" onSubmit={(ev) => { ev.preventDefault(); run(() => api(`/api/experiments/${e.id}`, { method: "PATCH", body: { name } }))(); }}>
    <input aria-label="New name" className="auto" value={name} maxLength={120} autoFocus onChange={(ev) => setName(ev.target.value)} />
    <Button type="submit" className="primary" disabled={!name.trim()}>Save</Button><Button onClick={() => setMode(null)}>Cancel</Button></form>;
  if (mode === "confirm") return <span className="row">Delete “{e.name}” for good?
    <Button className="danger" onClick={run(() => api(`/api/experiments/${e.id}`, { method: "DELETE" }))}>Delete</Button><Button onClick={() => setMode(null)}>Keep</Button></span>;
  return <span className="row">
    {canRename && <Button onClick={() => { setName(e.name); setMode("rename"); }}>Rename</Button>}
    {canDelete && <Button disabled={active} title={active ? "Cancel it first" : undefined} onClick={() => setMode("confirm")}>Delete</Button>}</span>;
}

function History({ catalog, onShow, onError }) {
  const [data, setData] = useState(null);
  const load = () => Promise.all([api("/api/dashboard"), api("/api/experiments")]).then(setData, (e) => onError(errorText(e)));
  useEffect(() => { load(); }, []);
  if (!data) return <p className="muted">Loading</p>;
  const [dash, rows] = data;
  const latest = dash.latest.find((e) => e.best && e.best.acceptable !== false && e.status !== "cancelled");
  return <>
    <div className="stats">
      <Stat label="Total simulation runs" value={count(dash.total_strategy_runs)} note="strategy-runs" />
      <Stat label="Active experiments" value={count(dash.active)} /><Stat label="Saved experiments" value={count(dash.experiments)} />
      <Stat label="Average execution time" value={seconds(dash.average_execution_s)} />
      <Stat label="Latest winner" value={latest?.best.name ?? "–"} note={latest ? `in “${latest.name}” only` : ""} />
    </div>
    <h2>Saved experiments</h2>
    {rows.length === 0 ? <p className="muted">Nothing saved yet.</p> :
      <Table head={["Experiment", "Scenario", "Branch", "Status", "Runs per strategy", "Winner", "Success", ""]}
        rows={rows.map((e) => [<Button onClick={() => onShow(e.id)}>{e.name}</Button>, catalog.byId[e.scenario_id]?.name ?? e.scenario_id,
          e.branch || "–", <Status value={e.status} />, count(e.runs_per_strategy), e.best?.name ?? "–",
          e.best?.success != null ? format(e.best.success, { unit: "%" }) : "–", <RowActions key={e.id} e={e} onChanged={load} onError={onError} />])} />}
  </>;
}

export function Detail({ catalog, id, onReplay, onError }) {
  const [experiment, setExperiment] = useState(null);
  useEffect(() => { api(`/api/experiments/${encodeURIComponent(id)}`).then(setExperiment, (e) => onError(errorText(e))); }, [id]);
  if (!experiment) return <p className="muted">Loading</p>;
  const scenario = catalog.byId[experiment.scenario_id];
  if (!scenario) return <p className="error">This experiment's scenario is no longer installed.</p>;
  return <Results scenario={scenario} experiment={experiment} onReplay={onReplay} />;
}

function Compare({ scenario, entries, onShow }) {
  const usable = entries.filter((e) => e.experiment.results?.summaries);
  const [sid, setSid] = useState(usable[0]?.experiment.results.ranking[0].id);
  const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;
  const specs = useMemo(() => !usable.length ? [] :
    ["success", "failure", scenario.metrics.find((m) => m.role === "objective").key].map((key) => {
      const metric = scenario.metrics.find((m) => m.key === key);
      return intervalSpec(`${metric.label}: ${nameOf(sid)}`, metric, usable.map((e, i) =>
        ({ name: e.name, color: color(i), summary: e.experiment.results.summaries[sid][key] })));
    }), [entries, sid]);
  if (!usable.length) return <div className="error">No branch produced results.</div>;
  const base = usable[0].experiment.results.summaries[sid];
  return <>
    <h2 className="first">Branch comparison: {scenario.name}</h2>
    <p className="muted">All branches use the same seed, so run number N faces the same random world in each; differences come from the branch conditions.</p>
    {usable.length < entries.length && <p className="error">Some branches did not produce results.</p>}
    <label className="inline">Compare outcomes for strategy
      <select className="auto" value={sid} onChange={(e) => setSid(e.target.value)}>
        {Object.keys(usable[0].experiment.results.strategies).map((id) => <option key={id} value={id}>{nameOf(id)}</option>)}
      </select></label>
    <Table head={["Metric", ...usable.map((e) => e.name)]} rows={[
      ["Winner", ...usable.map((e) => e.experiment.results.ranking[0].qualifies === false ? "No acceptable strategy" : nameOf(e.experiment.results.ranking[0].id))],
      ["Runs per strategy", ...usable.map((e) => `${count(e.experiment.results.runs_per_strategy)} (${e.experiment.status.replace("_", " ")})`)],
      ...scenario.metrics.filter((m) => m.role || m.kind === "proportion").map((m) => [`${m.label}, ${nameOf(sid)}`,
        ...usable.map((e, i) => {
          const s = e.experiment.results.summaries[sid][m.key], delta = s.mean - base[m.key].mean;
          return <>{format(s.mean, m)}<small>CI {format(s.ci[0], m)} to {format(s.ci[1], m)}</small>
            {i > 0 && <small>{delta >= 0 ? "+" : ""}{format(delta, m)} vs {usable[0].name}</small>}</>;
        })])]} />
    <div className="row spaced">{usable.map((e) => <Button key={e.experiment.id} icon={IoStatsChartOutline}
      onClick={() => onShow(e.experiment.id)}>Full analysis: {e.name}</Button>)}</div>
    <div className="two">{specs.map((spec) => <Chart key={spec.layout.title.text} spec={spec} />)}</div>
  </>;
}

/** Full-screen analysis layer. view = {type: "history"} | {type: "detail", id} | {type: "compare", scenario, entries} */
export default function Observatory({ catalog, view, setView, onReplay, onError }) {
  const back = useRef(null);
  useEffect(() => {
    const opener = document.activeElement;
    back.current.focus();
    const escape = (e) => { if (e.key === "Escape") setView(null); };
    addEventListener("keydown", escape);
    return () => { removeEventListener("keydown", escape); opener?.focus?.(); };
  }, []);
  const show = (id) => setView({ type: "detail", id });
  return (
    <div id="observatory" role="dialog" aria-modal="true" aria-label="Observatory">
      <div className="bar"><h2><IoStatsChartOutline aria-hidden="true" /> Observatory</h2>
        <div className="row">
          <Button icon={IoArchiveOutline} onClick={() => setView({ type: "history" })}>Saved experiments</Button>
          <button type="button" ref={back} onClick={() => setView(null)}><IoArrowBackOutline aria-hidden="true" />Return to chamber</button>
        </div></div>
      <div className="content" key={view.type + (view.id ?? "")}>
        {view.type === "history" && <History catalog={catalog} onShow={show} onError={onError} />}
        {view.type === "detail" && <Detail catalog={catalog} id={view.id} onReplay={onReplay} onError={onError} />}
        {view.type === "compare" && <Compare scenario={view.scenario} entries={view.entries} onShow={show} />}
      </div>
    </div>
  );
}
