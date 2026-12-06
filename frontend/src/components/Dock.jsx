// The only controls always on screen: speak or type, play, and run experiments.
import { useEffect, useState } from "react";
import { IoArrowUp, IoClose, IoFlask, IoMic, IoMicOutline, IoOptionsOutline, IoPause, IoPlay, IoPlaySkipForward,
  IoRefresh, IoReload, IoSparkles, IoStatsChartOutline, IoVolumeHighOutline, IoVolumeMuteOutline } from "react-icons/io5";
import { useAuth } from "./Auth.jsx";
import { Button } from "./ui.jsx";

export function Proposal({ proposal: r, onAccept, onDiscard, onDesign }) {
  const Section = ({ title, items }) => items.length > 0 && (
    <><h3>{title}</h3><ul className="list">{items.map((t) => <li key={t}>{t}</li>)}</ul></>
  );
  return (
    <div id="proposal" className="glass" role="dialog" aria-label="Interpreted request">
      {!r.understood ? <>
        <p className="warn">{r.message}</p>
        <ul className="list">{(r.choices ?? []).map((c) => <li key={c.id}>{c.name}: try “{c.keywords.join("”, “")}”</li>)}</ul>
        <div className="row">
          <Button icon={IoSparkles} className="primary" onClick={() => onDesign(r.request)}>Design it with AI</Button>
          <Button icon={IoClose} onClick={onDiscard}>Close</Button>
        </div>
      </> : <>
        <h2>{r.scenario_name}</h2><p className="muted">{r.plan}</p>
        <Section title="From your words" items={[...r.given.map((g) => `${g.label}: ${g.value}`),
          ...r.conditions.map((c) => `“${c.phrase}” sets ${c.label}: ${c.value}`)]} />
        <Section title="Assumed" items={r.assumed.map((a) => `${a.label}: ${a.value}, ${a.reason}`)} />
        <Section title="Notes" items={r.notes} />
        <details><summary>Not specified, using defaults</summary>
          <ul className="list">{r.defaults.map((d) => <li key={d.label}>{d.label}: {d.value}</li>)}</ul></details>
        <p className="muted small">{r.interpreter}</p>
        <div className="row">
          <Button icon={IoPlay} className="primary" onClick={() => onAccept(r)}>Initialise and run</Button>
          <Button icon={IoClose} onClick={onDiscard}>Discard</Button>
        </div>
      </>}
    </div>
  );
}

function CommandBar({ catalog, voice, status, inputRef, onSubmit, onHelp }) {
  const examples = ["pause", "why did that strategy win?", "what happens in a storm with two more vans?", ...catalog.scenarios.map((s) => s.example).filter(Boolean)];
  const [text, setText] = useState("");
  const [shown, setShown] = useState(0);
  useEffect(() => { const timer = setInterval(() => setShown((n) => n + 1), 6000); return () => clearInterval(timer); }, []);
  return (
    <form id="command" aria-label="Voice and text commands"
      onSubmit={(e) => { e.preventDefault(); if (text.trim()) { onSubmit(text.trim()); setText(""); } }}>
      <button type="button" id="mic" className={voice.listening ? "on" : ""} aria-pressed={voice.listening}
        aria-label={voice.listening ? "Stop listening" : "Start voice control"}
        title={voice.supported ? "Voice control. Your browser may send audio to its maker to transcribe it." : "Not available in this browser"}
        onClick={voice.listening ? voice.stop : voice.start}>
        {voice.listening ? <IoMic aria-hidden="true" /> : <IoMicOutline aria-hidden="true" />}
      </button>
      <div className="command-text">
        <input ref={inputRef} type="text" maxLength={1000} aria-label="Type a command or talk to the Computer" value={text}
          placeholder={`Ask the Computer, e.g. “${examples[shown % examples.length]}”`} onChange={(e) => setText(e.target.value)} />
        <p className="command-status" aria-live="polite">
          {voice.listening ? (voice.heard ? `Heard: “${voice.heard}”` : "Listening… your browser may send audio to its maker to transcribe it.")
            : status || <>Tap the microphone to speak. <button type="button" className="link" onClick={onHelp}>What can I say?</button></>}
        </p>
      </div>
      {voice.listening && <Button icon={voice.spoken ? IoVolumeHighOutline : IoVolumeMuteOutline} aria-pressed={voice.spoken}
        aria-label="Spoken replies" onClick={() => voice.setSpoken(!voice.spoken)} />}
      <button type="submit" className="primary round" aria-label="Send command"><IoArrowUp aria-hidden="true" /></button>
    </form>
  );
}

function Transport({ sim, world, link }) {
  const duration = world?.duration || 1;
  const at = (t) => ({ left: `${(100 * t) / duration}%` });
  return (
    <div className="transport">
      <Button id="play" icon={sim?.playing ? IoPause : IoPlay} className="primary" aria-label={sim?.playing ? "Pause" : "Play"}
        onClick={() => link.send({ cmd: sim?.playing ? "pause" : "play" })} />
      <div className="timeline">
        <input type="range" min="0" max="1000" aria-label="Simulation timeline" value={sim ? Math.round((1000 * sim.t) / duration) : 0}
          onChange={(e) => { link.send({ cmd: "pause" }); link.send({ cmd: "seek", t: (e.target.value / 1000) * duration }); }} />
        <div className="marks">
          {world?.timeline.slice(0, 200).map((e, i) => <i key={i} className={e.level} title={e.text} style={at(e.t)} />)}
          {world?.changes.map((c, i) => <i key={`c${i}`} className="change" title={`Change: ${c.type} = ${c.value}`} style={at(c.t)} />)}
        </div>
        <span id="clock">{sim && world ? `${sim.t.toFixed(1)} / ${duration.toFixed(1)} ${world.time_unit}` : "–"}</span>
      </div>
      <Button icon={IoPlaySkipForward} aria-label="Step forward" title="Step forward" onClick={() => link.send({ cmd: "step" })} />
      <Button icon={IoRefresh} aria-label="Reset" title="Reset: time 0, without live changes" onClick={() => link.send({ cmd: "reset" })} />
      <Button icon={IoReload} aria-label="Replay" title="Replay this timeline"
        onClick={() => { link.send({ cmd: "seek", t: 0 }); link.send({ cmd: "play" }); }} />
      <select id="speed" aria-label="Playback speed" value={sim?.speed ?? 1}
        onChange={(e) => link.send({ cmd: "speed", value: Number(e.target.value) })}>
        {[0.25, 0.5, 1, 2, 4, 8].map((v) => <option key={v} value={v}>{v}×</option>)}
      </select>
    </div>
  );
}

export default function Dock({ chat, proposal, onAccept, onDiscard, onDesign, command, transport, sheets, onSheet, onRun, running }) {
  const viewer = useAuth().user?.role === "viewer";
  return (
    <div id="dock">
      {proposal && <Proposal proposal={proposal} onAccept={onAccept} onDiscard={onDiscard} onDesign={onDesign} />}
      {chat}
      <div className={`console glass${command.voice.listening ? " listening" : ""}`}>
        <CommandBar {...command} />
        <Transport {...transport} />
      </div>
      <nav className="actions" aria-label="Main actions">
        <Button icon={IoOptionsOutline} id="open-settings" className="glass" aria-expanded={sheets.settings} onClick={() => onSheet("settings")}>Settings</Button>
        <Button icon={IoFlask} id="run" className="primary" disabled={running || viewer} title={viewer ? "Your role is read only" : undefined} onClick={onRun}>{running ? "Running…" : "Run experiments"}</Button>
        <Button icon={IoStatsChartOutline} id="open-results" className="glass" aria-expanded={sheets.results} onClick={() => onSheet("results")}>Results</Button>
      </nav>
    </div>
  );
}
