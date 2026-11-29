import { IoCloseOutline, IoMicOutline } from "react-icons/io5";
import { Button } from "./ui.jsx";

export default function Help({ scenario, onClose }) {
  const groups = [
    ["Play the simulation", ["play", "pause", "step", "reset", "replay", "faster", "slower", "speed 4"]],
    ["Experiments", ["run experiments", "cancel run", "show results", "show history", "close"]],
    ["Change the live world", scenario?.interventions.map((i) => `${i.label.startsWith("Add") ? "" : "apply "}${i.label.replace(/ \(.*/, "").toLowerCase()} ${i.default}`) ?? []],
    ["Create something new", ["switch to " + (scenario?.name.toLowerCase() ?? "fleet management"), scenario?.example ?? "", "confirm", "discard"]],
    ["Talk to the Computer", ["why did that strategy win?", "what if there are two more vehicles?", "confirm", "discard"]],
    ["Design with AI", ["design a simulation for checkout staffing"]],
    ["Screen", ["reset view", "open settings", "light mode", "dark mode", "help"]],
  ];
  return (
    <div id="help" className="holo" role="dialog" aria-modal="false" aria-label="Voice commands">
      <div className="row between"><h2><IoMicOutline aria-hidden="true" /> What you can say or type</h2>
        <Button icon={IoCloseOutline} aria-label="Close help" onClick={onClose} /></div>
      <div className="help-grid">{groups.filter(([, list]) => list.length).map(([title, list]) =>
        <section key={title}><h3>{title}</h3><ul>{list.filter(Boolean).map((c) => <li key={c}>“{c}”</li>)}</ul></section>)}</div>
      <p className="muted">Voice uses your browser's speech recognition (Chrome, Edge, Safari). Some browsers, including Chrome,
        send audio to their maker's servers to transcribe it. The microphone is off until you turn it on. Short commands such as “pause” are handled on this computer. Other messages go to your configured AI service, with the current settings and results, and use your plan or key. The Computer asks before changing anything or running experiments.</p>
    </div>
  );
}
