// The three numbers and one alert worth seeing without opening anything. All values come from the server.
import { IoAlertCircle, IoWarning } from "react-icons/io5";
import { count, format } from "../lib/api.js";

export default function Glance({ sim, world, scenario }) {
  if (!sim || !world) return null;
  const moving = sim.agents.filter((a) => a.moving);
  const speeds = moving.filter((a) => a.speed !== null).map((a) => a.speed);
  const numbers = [
    ...(sim.agents.length ? [["Moving", `${moving.length}`, `of ${sim.agents.length}`]] : []),
    ...(speeds.length ? [["Average speed", (speeds.reduce((a, b) => a + b) / speeds.length).toFixed(0), "km/h"]] : []),
    ...sim.gauges.map((g) => [g.label, count(Math.round(g.value)), ""]),
    ["Problems so far", count(sim.problem_count), ""],
  ].slice(0, 3);
  // when the run ends, show what it actually achieved instead
  const outcome = sim.outcome && scenario.metrics.filter((m) => ["objective", "service", "completion"].includes(m.role))
    .map((m) => [m.label, format(sim.outcome[m.key], m), ""]);
  const alert = sim.risks.find((r) => r.level === "bad") ?? sim.risks[0];
  return (
    <section id="glance" aria-label="Live numbers">
      {alert && <p className={`alert ${alert.level}`}>
        {alert.level === "bad" ? <IoAlertCircle aria-label="Critical" /> : <IoWarning aria-label="Warning" />}<span>{alert.text}</span></p>}
      {outcome && <p className="caption">Result of this one run (#{world.run + 1})</p>}
      <div className="numbers">
        {(outcome || numbers).map(([label, value, unit]) => <div key={label}>
          <span>{label}</span><b>{value}{unit && <small> {unit}</small>}</b></div>)}
      </div>
    </section>
  );
}
