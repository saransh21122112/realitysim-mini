import { useEffect, useMemo, useState } from "react";
import { IoAlbumsOutline, IoArchiveOutline, IoCubeOutline, IoFlaskOutline, IoHomeOutline, IoSparkles, IoStatsChartOutline } from "react-icons/io5";
import { api, count, errorText, format } from "../lib/api.js";
import { color, linesSpec } from "../lib/charts.js";
import { Button, Chart, Readout, Status, Table } from "./ui.jsx";
import { Detail } from "./Observatory.jsx";
import { Running } from "./ResultsSheet.jsx";

const NAV = [["home", "Home", IoHomeOutline], ["library", "Simulation Library", IoAlbumsOutline],
  ["workbench", "Workbench", IoCubeOutline], ["lab", "Experiment Lab", IoFlaskOutline], ["decisions", "Decision Intelligence", IoStatsChartOutline], ["saved", "Saved runs", IoArchiveOutline], ["studio", "Model Studio", IoSparkles]];

export function NavRail({ page, onPage, online }) {
  return (
    <nav id="rail" aria-label="Main">
      <b className="wordmark">REALITYSIM</b>
      <small className="eyebrow">Simulation intelligence</small>
      <ul>{NAV.map(([id, label, Icon]) => <li key={id}>
        <button type="button" aria-current={page === id ? "page" : undefined} onClick={() => onPage(id)}><Icon aria-hidden="true" />{label}</button></li>)}</ul>
      <div className="rail-foot">
        <p role="status"><i className={`dot${online ? "" : " off"}`} aria-hidden="true" />Local instance<br /><b>{online ? "Ready" : "Reconnecting"}</b></p>
      </div>
    </nav>
  );
}

// Only the toy outbreak model is flagged: it is the one topic with no map and no real-world calibration.
const toy = (s) => s.domain === "public_health";

export function Home({ catalog, onDescribe, onLibrary, onOpen, onPick, onError }) {
  const [text, setText] = useState("");
  const [recent, setRecent] = useState(null);
  useEffect(() => { api("/api/experiments?limit=6").then(setRecent, (e) => onError(errorText(e))); }, []);
  const submit = (e) => { e.preventDefault(); if (text.trim()) onDescribe(text.trim()); };
  const topics = catalog.scenarios.filter((s) => !s.ai);
  return (
    <main className="page home">
      <h1>What would you like to simulate today?</h1>
      <form onSubmit={submit} className="prompt">
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} aria-label="Describe a system or decision"
          placeholder="Describe a real-world system or decision you want to explore…"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) submit(e); }} />
        <div className="row">
          <Button icon={IoSparkles} className="ai" type="submit">Create with AI</Button>
          <Button icon={IoAlbumsOutline} onClick={onLibrary}>Explore simulation library</Button>
        </div>
      </form>
      <h2>Continue working</h2>
      {!recent ? <p className="muted">Loading</p> : recent.length === 0 ? <p className="muted">No saved experiments yet. Open a simulation and press Run experiments.</p> :
        <ul className="cards">{recent.map((e) => <li key={e.id}><button type="button" className="card" onClick={() => onOpen(e.id)}>
          <small>{catalog.byId[e.scenario_id]?.name ?? e.scenario_id}</small><b>{e.name}</b>
          <span><Status value={e.status} /> {count(e.runs_per_strategy)} runs per strategy</span></button></li>)}</ul>}
      <h2>Explore possibilities</h2>
      <ul className="cards">{topics.map((s) => <li key={s.id}><button type="button" className="card" onClick={() => onPick(s.id)}>
        <small>{catalog.domains[s.domain]}</small><b>{s.name}</b>{toy(s) && <em className="tag">Toy model, not a medical simulator</em>}</button></li>)}</ul>
    </main>
  );
}

export function Library({ catalog, onPick }) {
  const [q, setQ] = useState("");
  const match = (s) => `${s.name} ${catalog.domains[s.domain]}`.toLowerCase().includes(q.toLowerCase());
  return (
    <main className="page">
      <h1>Simulation library</h1>
      <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search simulations" aria-label="Search simulations" />
      {Object.entries(catalog.domains).sort(([a], [b]) => a.localeCompare(b)).map(([domain, title]) => {
        const list = catalog.scenarios.filter((s) => s.domain === domain && match(s));
        return list.length > 0 && <section key={domain}><h2>{title}</h2>
          <ul className="cards">{list.map((s) => <li key={s.id}><button type="button" className="card" onClick={() => onPick(s.id)}>
            <b>{s.name}</b>
            <span className="muted">{s.strategies.length} strategies</span>
            <span className="tags"><em className="tag">{toy(s) ? "Toy model" : s.ai ? "AI-designed" : "Implemented"}</em></span>
            {s.example && <small>“{s.example}”</small>}</button></li>)}</ul></section>;
      })}
    </main>
  );
}

/** How the estimates settle as runs accumulate, from the server's checkpoint estimates. Flat lines mean converged. */
function Convergence({ scenario, interim }) {
  const success = scenario.metrics.find((m) => m.key === "success");
  const strategies = Object.keys(interim.at(-1).estimates);
  const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;
  const spec = useMemo(() => {
    if (!success || interim.length < 2) return null;
    const out = linesSpec("", "runs per strategy", `${success.label} (%)`, strategies.map((id, i) => ({ x: interim.map((p) => p.completed),
      y: interim.map((p) => 100 * p.estimates[id]?.[success.key]), mode: "lines+markers", name: nameOf(id), line: { color: color(i), width: 2 } })));
    out.layout.height = 260; out.layout.margin = { l: 50, r: 10, t: 8, b: 80 }; out.layout.title = undefined;
    return out;
  }, [interim.length]);
  const keys = scenario.metrics.filter((m) => interim.at(-1).estimates[strategies[0]]?.[m.key] !== undefined);
  return <>
    <h2>Estimates so far</h2>
    <p className="muted">Mean of each monitored measure at the latest checkpoint ({count(interim.at(-1).completed)} runs per strategy).</p>
    <Table head={["Strategy", ...keys.map((m) => m.label)]} rows={strategies.map((id) => [nameOf(id),
      ...keys.map((m) => format(interim.at(-1).estimates[id][m.key], m))])} />
    {spec && <><h2>Convergence</h2>
      <p className="muted">Each point is a checkpoint. The run stops once the estimates stop moving and their intervals are narrow enough.</p><Chart spec={spec} /></>}
  </>;
}

/** The experiment control room: what will be tested, how the run is going, and why more runs were requested. */
export function Lab({ scenario, config, watching, progress, interim, finished, running, onRun, onOpen }) {
  const names = config.strategies.map((id) => scenario.strategies.find((s) => s.id === id)?.name ?? id);
  const p = progress?.progress;
  const rows = [["Strategies", `${names.length}: ${names.join(", ")}`], ["Maximum runs per strategy", count(config.max_runs)],
    ["Success threshold", `${config.limits.min_success}%`], ["Serious failure threshold", `${config.limits.max_failure}%`],
    ["Random seed", config.seed], ["Tune strategies first", config.tune ? `yes (${config.tune_trials} trials)` : "no"]];
  return (
    <main className="page lab">
      <h1>Experiment Lab</h1>
      <p className="muted">{scenario.name}. Every strategy faces the same simulated conditions; runs continue until the results are stable or the budget is used.</p>
      <h2>Configuration</h2>
      <Readout rows={rows} />
      <div className="row"><Button icon={IoFlaskOutline} className="primary" disabled={running} onClick={onRun}>{running ? "Running…" : "Run experiments"}</Button></div>
      <h2>Live run</h2>
      {watching ? <>
        <Running id={watching} progress={progress} />
        {p && <Readout rows={names.map((n) => [n, `${count(p.completed)} of ${count(p.max_runs)} runs`])} />}
      </> : <p className="muted">Nothing is running.</p>}
      {interim && <Convergence scenario={scenario} interim={interim} />}
      {!watching && finished && <><h2>Last result</h2>
        <p><Status value={finished.status} /> {finished.name}</p>
        <p className={`winner${finished.best?.acceptable === false ? " none" : ""}`}>
          <span>{finished.best?.acceptable === false ? "No qualifying strategy" : "Cheapest strategy within your limits"}</span><b>{finished.best?.name ?? "–"}</b></p>
        <Button className="primary" onClick={() => onOpen(finished.id)}>Open full analysis</Button></>}
    </main>
  );
}

/** The full analysis of one saved experiment as a page: outcome, ranking, trade-offs, intervals, assumptions. */
export function Decisions({ catalog, preferred, onReplay, onError }) {
  const [list, setList] = useState(null);
  const [id, setId] = useState(preferred ?? null);
  useEffect(() => { api("/api/experiments?limit=50").then((rows) => { setList(rows); setId((cur) => cur ?? rows[0]?.id ?? null); }, (e) => onError(errorText(e))); }, []);
  return (
    <main className="page decisions">
      <h1>Decision Intelligence</h1>
      <p className="muted">Pick a saved experiment to see which strategy meets your limits, how confident the estimate is, and what the model leaves out.</p>
      {!list ? <p className="muted">Loading</p> : list.length === 0 ? <p className="muted">No saved experiments yet. Run one from the Experiment Lab.</p> : <>
        <label className="inline">Experiment
          <select className="auto" aria-label="Saved experiment" value={id ?? ""} onChange={(e) => setId(e.target.value)}>
            {list.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</select></label>
        {id && <Detail key={id} catalog={catalog} id={id} onReplay={onReplay} onError={onError} />}</>}
    </main>
  );
}
