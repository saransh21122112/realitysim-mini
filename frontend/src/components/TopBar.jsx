import { IoHelp, IoMoonOutline, IoScanOutline, IoSparkles, IoSunnyOutline } from "react-icons/io5";
import { Button } from "./ui.jsx";

export function ScenarioPicker({ catalog, value, onPick }) {
  return (
    <select id="picker" aria-label="Simulation type" value={value} onChange={(e) => onPick(e.target.value)}>
      {Object.entries(catalog.domains).sort(([a], [b]) => a.localeCompare(b)).map(([domain, title]) => (
        <optgroup key={domain} label={title}>
          {catalog.scenarios.filter((s) => s.domain === domain).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </optgroup>))}
    </select>
  );
}

export default function TopBar({ catalog, scenarioId, strategy, online, theme, help, onPick, onTheme, onHelp, onResetView, onDesign }) {
  return (
    <header id="top">
      <div className="brand"><i className={`dot${online ? "" : " off"}`} aria-hidden="true" />
        <b>RealitySim</b>{!online && <span role="status">Reconnecting</span>}</div>
      <div className="glass pill picker"><ScenarioPicker catalog={catalog} value={scenarioId} onPick={onPick} />
        {strategy && <span className="watching">Watching: {strategy}</span>}</div>
      <div className="tools">
        <Button icon={IoSparkles} id="design" className="glass" aria-label="Design a new simulation with AI"
          title="Design a new simulation with AI" onClick={onDesign} />
        <Button icon={IoScanOutline} id="reset-view" className="glass" aria-label="Reset 3D view"
          title="Reset 3D view (or double-click the world)" onClick={onResetView} />
        <Button icon={theme === "dark" ? IoSunnyOutline : IoMoonOutline} id="theme" className="glass"
          aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} onClick={onTheme} />
        <Button icon={IoHelp} className="glass" aria-label="Help and voice commands" aria-expanded={help} onClick={onHelp} />
      </div>
    </header>
  );
}
