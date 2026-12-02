// Describe any topic, watch the AI research it, review every input, then approve. Drafts never run by themselves.
import { useEffect, useRef, useState } from "react";
import { IoArrowBackOutline, IoCheckmarkCircle, IoSparkles, IoStop, IoWarning } from "react-icons/io5";
import { api, errorText } from "../lib/api.js";
import { Basis, SourceNote } from "./Sources.jsx";
import { Button } from "./ui.jsx";

const STAGES = ["Describe the system", "Research and construct", "Validate the model", "Review and approve"];

function Stepper({ stage }) {
  return <ol className="stepper" aria-label="Model creation stages">{STAGES.map((name, i) =>
    <li key={name} aria-current={i === stage ? "step" : undefined} className={i < stage ? "done" : ""}><b>{i + 1}</b> {name}</li>)}</ol>;
}

function Review({ job, onApprove, onDiscard, busy }) {
  const { recipe, warnings, searches, provider, model } = job.draft;
  const [values, setValues] = useState(() => Object.fromEntries(recipe.parameters.map((p) => [p.key, p.value])));
  const cited = recipe.parameters.filter((p) => p.basis === "cited").length;
  const approve = () => onApprove(Object.fromEntries(Object.entries(values)
    .filter(([key, v]) => v !== "" && Number(v) !== recipe.parameters.find((p) => p.key === key).value)
    .map(([key, v]) => [key, Number(v)])));
  return <>
    <h2 className="first">{recipe.name}</h2>
    <p>{recipe.description} <span className="muted">{recipe.objective}</span></p>
    <div className="verdict">
      <p><b>{cited} of {recipe.parameters.length}</b> inputs cite a web page. The rest are AI estimates. Nobody has checked that the pages say what is claimed, and the model has not been tested against real outcomes.</p>
      <p className="muted small">Designed by {model || provider} with {searches} web searches. Simulates {recipe.steps} {recipe.time_unit}.</p>
      {warnings.map((w) => <p className="warn" key={w}><IoWarning aria-label="Warning" /> {w}</p>)}
    </div>
    <h3>Inputs: check and edit these before approving</h3>
    {[["cited", "Source-backed (cited, not verified)"], ["estimate", "AI-estimated"], ["user", "Specified by you"]].map(([basis, title]) => {
      const rows = recipe.parameters.filter((p) => (p.basis ?? "estimate") === basis);
      return rows.length > 0 && <section key={basis}><h4>{title} <span className="muted">({rows.length})</span></h4>
        <div className="scroll"><table>
          <thead><tr><th scope="col">Input</th><th scope="col">Value</th><th scope="col">Where it came from</th></tr></thead>
          <tbody>{rows.map((p) => <tr key={p.key}>
            <td>{p.label}<small>{p.unit}</small></td>
            <td><input type="number" step="any" className="short" aria-label={p.label} value={values[p.key]}
              onChange={(e) => setValues({ ...values, [p.key]: e.target.value })} /></td>
            <td><Basis value={p.basis} /><SourceNote input={p} /></td></tr>)}</tbody>
        </table></div></section>;
    })}
    <h3>Strategies that will be compared</h3>
    <ul className="list">{recipe.strategies.map((s) => <li key={s.id}><b>{s.name}</b>: {s.description}
      <small className="source-note">{Object.entries(s.levers).map(([k, v]) => `${recipe.levers.find((x) => x.key === k)?.label ?? k} = ${v}`).join(", ")}</small></li>)}</ul>
    <details><summary>How the model calculates</summary>
      <ul className="list formulas">
        {recipe.randoms.map((x) => <li key={x.key}><code>{x.key} ~ {x.distribution}({x.args.join(", ")}) per {x.per}</code></li>)}
        {recipe.variables.map((x) => <li key={x.key}><code>{x.key} = {x.formula}</code></li>)}
        {recipe.stocks.map((x) => <li key={x.key}><code>{x.key} starts {x.initial}; each step += {x.change}</code></li>)}
        <li><code>success: {recipe.success}</code></li><li><code>critical failure: {recipe.failure}</code></li>
      </ul></details>
    <h3>Assumptions and what is left out</h3>
    <ul>{[...recipe.assumptions, ...recipe.limitations].map((a) => <li key={a}>{a}</li>)}</ul>
    <h3>Review and approve</h3>
    <p className="muted">Nothing runs until you approve. Approving opens this model in the Workbench.</p>
    <div className="row spaced">
      <Button icon={IoCheckmarkCircle} className="primary" disabled={busy} onClick={approve}>Approve and open</Button>
      <Button onClick={onDiscard}>Discard draft</Button>
    </div>
  </>;
}

export default function DesignStudio({ initialText, jobId, setJobId, onClose, onApproved, onError }) {
  const [text, setText] = useState(initialText);
  const [status, setStatus] = useState(null);
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const back = useRef(null);
  useEffect(() => { api("/api/ai/status").then(setStatus, (e) => onError(errorText(e))); back.current.focus(); }, []);
  useEffect(() => { if (initialText) setText(initialText); }, [initialText]);
  // poll while the AI works; the job keeps running if this window is closed
  useEffect(() => {
    if (!jobId) { setJob(null); return undefined; }
    let timer, live = true;
    const poll = async () => {
      try {
        const next = await api(`/api/ai/design/${jobId}`);
        if (!live) return;
        setJob(next);
        if (next.status === "working") timer = setTimeout(poll, 1200);
      } catch (error) { if (live) { onError(errorText(error)); setJobId(null); } }
    };
    poll();
    return () => { live = false; clearTimeout(timer); };
  }, [jobId]);

  const call = async (path, body) => {
    setBusy(true);
    try { return await api(path, { method: "POST", body }); }
    catch (error) { onError(errorText(error)); return null; }
    finally { setBusy(false); }
  };
  const start = async (event) => {
    event.preventDefault();
    const reply = await call("/api/ai/design", { description: text });
    if (reply) setJobId(reply.id);
  };
  const working = job?.status === "working";

  return (
    <div id="studio" className="modal" role="dialog" aria-modal="true" aria-label="Design a simulation with AI"
      onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="bar"><h2><IoSparkles aria-hidden="true" /> Design a simulation with AI</h2>
        <button type="button" ref={back} onClick={onClose}><IoArrowBackOutline aria-hidden="true" /><span>Return to chamber</span></button></div>
      <div className="content">
        <Stepper stage={job?.status === "ready" ? 2 : job?.status === "working" ? 1 : 0} />
        {job?.status === "ready" ? <Review job={job} busy={busy} onDiscard={() => setJobId(null)}
          onApprove={async (values) => {
            const reply = await call(`/api/ai/design/${job.id}/approve`, { values });
            if (reply) onApproved(reply.scenario_id);
          }} /> : <>
          <form onSubmit={start}>
            <label>What do you want to simulate, and what decision are you trying to make?
              <textarea rows="4" maxLength={2000} value={text} disabled={working} onChange={(e) => setText(e.target.value)}
                placeholder="e.g. How many checkout counters should a busy grocery store open on weekends?" /></label>
            <Button type="submit" icon={IoSparkles} className="primary" onClick={start}
              disabled={busy || working || text.trim().length < 10 || !status?.available}>{working ? "Working" : "Research and design"}</Button>
          </form>
          {status && (status.available
            ? <p className="muted small">Uses {status.provider} ({status.model}){status.web_research ? " with web search" : " without web search"}. Your description is sent to that AI service and uses your plan or key. It usually takes a minute or two.</p>
            : <p className="error">AI is not set up: {status.reason}</p>)}
          {job && <>
            <h3>{working ? "In progress" : job.status === "failed" ? "It did not work" : "Cancelled"}</h3>
            <ul className="list" aria-live="polite">{job.steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
            {working && <><progress /><Button icon={IoStop} className="danger" onClick={() => call(`/api/ai/design/${job.id}/cancel`, {})}>Cancel</Button></>}
            {job.error && <p className="error">{job.error}</p>}
          </>}
        </>}
      </div>
    </div>
  );
}
