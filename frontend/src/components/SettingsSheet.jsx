import { useState } from "react";
import { IoCubeOutline, IoClose, IoFlashOutline, IoGitBranchOutline, IoGitCompareOutline } from "react-icons/io5";
import { groupByKind } from "../lib/explorer.js";
import { branchTree } from "../lib/branches.js";
import SourceList from "./Sources.jsx";
import { Button, Segmented, Sheet } from "./ui.jsx";

const isArray = (spec) => spec.anyOf?.some((a) => a.type === "array");

function CsvField({ title, value, onChange }) {
  const read = async (event) => {
    const file = event.target.files[0];
    if (!file) return onChange(null);
    // last column of each line; headers are skipped
    const values = (await file.text()).split(/\r?\n/).map((l) => l.split(/[,;\t]/).pop().trim())
      .filter(Boolean).map(Number).filter(Number.isFinite);
    return onChange(values);
  };
  return (
    <label className="wide">{title} (CSV, one per day)<input type="file" accept=".csv,.txt" onChange={read} />
      <small>{value ? `${value.length} values loaded` : "No file: synthetic data."}</small></label>
  );
}

function Condition({ spec, onApply }) {
  const [value, setValue] = useState(spec.default);
  return (
    <div className="condition">
      <label title={spec.hint}>{spec.label}<small>{spec.low} to {spec.high}</small>
        <input type="number" min={spec.low} max={spec.high} step={spec.integer ? 1 : 0.1} value={value}
          aria-label={spec.label} onChange={(e) => setValue(e.target.value)} /></label>
      <Button icon={IoFlashOutline} onClick={() => onApply(spec.id, Number(value))}>Apply</Button>
    </div>
  );
}

/** Every object in the world, grouped by kind. Selecting one shows it in the inspector and keeps its label up in 3D. */
function Explorer({ nodes, agents, selected, onSelect }) {
  const section = (title, items) => items.length > 0 && <section key={title}><h3>{title}</h3>
    {groupByKind(items).map((g) => <details key={g.kind} open={g.members.length <= 12}><summary>{g.kind} <span className="muted">({g.members.length})</span></summary>
      <ul className="list tree">{g.members.map((m) => <li key={m.id}><button type="button" aria-pressed={selected === m.id}
        onClick={() => onSelect(selected === m.id ? null : m.id)}>{m.label ?? m.id}{m.status && <small>{m.status}</small>}</button></li>)}</ul></details>)}</section>;
  if (!nodes.length && !agents.length) return <p className="muted">This simulation has no objects in the 3D world. Its measures are in the Results panel.</p>;
  return <div className="explorer">{section("Places", nodes)}{section("Moving units", agents)}</div>;
}

function WhatIf({ options, branches, active, comparing, onBranch, onOpenBranch, onRemoveBranch, onCompare }) {
  const [index, setIndex] = useState(0);
  const [amount, setAmount] = useState(options[0]?.default ?? "");
  const [from, setFrom] = useState("now");
  const [runs, setRuns] = useState(1000);
  if (!options.length) return <p>This simulation has no what-if conditions.</p>;
  return <>
    <p className="muted">Make an alternative version of this timeline, then compare the outcomes.</p>
    <label>Change<select aria-label="Branch condition" value={index}
      onChange={(e) => { setIndex(Number(e.target.value)); setAmount(options[e.target.value].default); }}>
      {options.map((o, i) => <option key={o.id} value={i}>{o.label}</option>)}</select></label>
    <div className="grid">
      <label>Value<input type="number" step="any" aria-label="Branch value" value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
      <label>Starting<select aria-label="Branch start" value={from} onChange={(e) => setFrom(e.target.value)}>
        <option value="now">from now</option><option value="start">from the start</option></select></label>
    </div>
    <Button icon={IoGitBranchOutline} onClick={() => onBranch(options[index]?.id, Number(amount), from)}>Create branch</Button>
    <h3>Branches</h3>
    <ul id="branches" className="list tree">{branchTree(branches).map((r) => <li key={r.name} className="branch" style={{ "--depth": r.depth }}>
      <button type="button" aria-pressed={r.index === active} onClick={() => onOpenBranch(r.index)}>
        <b>{r.name}</b>{r.parent !== null && <small>from {branches[r.parent].name}</small>}</button>
      {r.index > 0 && <Button icon={IoClose} aria-label={`Delete branch ${r.name}`} onClick={() => onRemoveBranch(r.index)} />}</li>)}</ul>
    <label>Runs per branch<input type="number" min="100" max="100000" step="100" aria-label="Runs per branch" value={runs}
      onChange={(e) => setRuns(e.target.value)} /></label>
    <Button icon={IoGitCompareOutline} className="primary block" disabled={branches.length < 2 || comparing}
      onClick={() => onCompare(Number(runs))}>Compare outcomes</Button>
  </>;
}

export default function SettingsSheet({ open, tab, setTab, onClose, scenario, config, setConfig, changes, invalid, quality,
  onQuality, onBuild, onIntervene, whatIf, explorer }) {
  const set = (patch) => setConfig((old) => ({ ...old, ...patch }));
  const setParam = (key, value) => setConfig((old) => ({ ...old, params: { ...old.params, [key]: value } }));
  const groups = { resources: [], environment: [], constraints: [] };
  const keys = { resources: [], environment: [], constraints: [] };
  for (const [key, spec] of Object.entries(scenario.params_schema.properties)) {
    const group = scenario.constraints.includes(key) ? "constraints" : scenario.aliases.includes(key) ? "resources" : "environment";
    keys[group].push(key);
    groups[group].push(isArray(spec)
      ? <CsvField key={`${scenario.id}.${key}`} title={spec.title} value={config.params[key]} onChange={(v) => setParam(key, v)} />
      : <label key={key}>{spec.title ?? key}
          <input type="number" name={key} className={invalid.includes(key) ? "invalid" : ""} value={config.params[key] ?? ""}
            min={spec.minimum} max={spec.maximum} step={spec.type === "integer" ? 1 : "any"}
            onChange={(e) => setParam(key, e.target.value)} /></label>);
  }
  const holdsError = (group) => keys[group].some((k) => invalid.includes(k)) || undefined; // open the section to show it
  const number = (key, label, props) => (
    <label>{label}<input type="number" value={config[key]} onChange={(e) => set({ [key]: e.target.value })} {...props} /></label>
  );
  return (
    <Sheet id="settings" side="left" title="Settings" open={open} onClose={onClose}>
      <Segmented label="Settings section" value={tab} onChange={setTab}
        options={[["setup", "Setup"], ["objects", "Objects"], ["live", "Live changes"], ["whatif", "What-if"]]} />
      <div hidden={tab !== "setup"}>
        <p className="muted">{scenario.objective}</p>
        <div className="grid">{groups.resources}</div>
        <label>Strategy to watch<select aria-label="Strategy to watch" value={config.strategy}
          onChange={(e) => onBuild({ strategy: e.target.value })}>
          {scenario.strategies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <Button icon={IoCubeOutline} className="primary block" onClick={() => onBuild()}>Update 3D world</Button>
        <details open={holdsError("environment")}><summary>Advanced conditions</summary><div className="grid">{groups.environment}</div></details>
        {groups.constraints.length > 0 && <details open={holdsError("constraints")}><summary>Goals and limits</summary>
          <p className="muted small">The exact success rule is under Model assumptions.</p><div className="grid">{groups.constraints}</div></details>}
        <fieldset className="winner-rule"><legend>To win, a strategy needs</legend>
          <div className="grid">{[["min_success", "Success at least (%)"], ["max_failure", "Serious failures at most (%)"]]
            .map(([key, label]) => <label key={key}>{label}<input type="number" min="0" max="100" step="1" value={config.limits[key]}
              onChange={(e) => set({ limits: { ...config.limits, [key]: e.target.value } })} /></label>)}</div>
          <p className="muted small">The cheapest strategy that meets both wins. Applies to your next experiment.</p></fieldset>
        <details><summary>Experiments</summary>
          {Object.keys(scenario.presets).length > 0 && <label>Stress preset<select value={config.preset} onChange={(e) => set({ preset: e.target.value })}>
            <option value="">None</option>{Object.keys(scenario.presets).map((p) => <option key={p} value={p}>{p.replaceAll("_", " ")}</option>)}</select></label>}
          {scenario.strategies.map((s) => <label className="check" key={s.id} title={s.description}>
            <input type="checkbox" checked={config.strategies.includes(s.id)} onChange={(e) => set({
              strategies: e.target.checked ? [...config.strategies, s.id] : config.strategies.filter((x) => x !== s.id) })} />{s.name}</label>)}
          <div className="grid">
            {number("seed", "Random seed", { min: 0 })}{number("run", "Run shown", { min: 1, max: 100000 })}
            {number("max_runs", "Max runs", { min: 100, max: 100000, step: 100 })}{number("tune_trials", "Tuning trials", { min: 5, max: 60 })}
          </div>
          <label className="check"><input type="checkbox" checked={config.tune} onChange={(e) => set({ tune: e.target.checked })} />Tune strategies first</label>
          {[["proportion_half_width", "Max ± on probabilities"], ["relative_half_width", "Max relative ± on means"], ["stability", "Max drift between checks"]]
            .map(([key, label]) => <label key={key}>{label}<input type="number" step="any" min="0.0001" max="0.2" value={config.criteria[key]}
              onChange={(e) => set({ criteria: { ...config.criteria, [key]: e.target.value } })} /></label>)}
        </details>
        {scenario.ai && <details><summary>Inputs and sources</summary><SourceList inputs={scenario.inputs} /></details>}
        <details><summary>Model assumptions and limits</summary><ul>{scenario.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
        <label>3D quality<select aria-label="3D quality" value={quality} onChange={(e) => onQuality(e.target.value)}>
          {["low", "medium", "high"].map((q) => <option key={q} value={q}>{q}</option>)}</select></label>
      </div>
      <div hidden={tab !== "objects"}><Explorer {...explorer} /></div>
      <div hidden={tab !== "live"}>
        <p className="muted">Applies at the current simulation time. Earlier events stay as they were.</p>
        {scenario.interventions.length === 0 && <p>This simulation has no live conditions.</p>}
        {scenario.interventions.map((spec) => <Condition key={`${scenario.id}.${spec.id}`} spec={spec} onApply={onIntervene} />)}
        <h3>Changes in this timeline</h3>
        <ul className="list" id="changes">
          {changes.length === 0 && <li className="muted">None: baseline conditions.</li>}
          {changes.map((c, i) => <li key={i}><time>{c.t.toFixed(1)}</time>{scenario.interventions.find((s) => s.id === c.type)?.label ?? c.type}: {c.value}</li>)}
        </ul>
      </div>
      <div hidden={tab !== "whatif"}><WhatIf key={scenario.id} options={scenario.interventions} {...whatIf} /></div>
    </Sheet>
  );
}
