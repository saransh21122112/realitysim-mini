// Bottom panel: time controls, timeline with event markers, and scenario branches.
import { h } from "./util.js";

export function buildTimeline(body, link, actions) {
  const button = (label, onclick, props = {}) => h("button", { type: "button", onclick, ...props }, label);
  const play = button("Play", () => link.send({ cmd: playing ? "pause" : "play" }), { className: "primary" });
  const speed = h("select", { id: "speed", "aria-label": "Playback speed",
    onchange: () => link.send({ cmd: "speed", value: Number(speed.value) }) },
    [0.25, 0.5, 1, 2, 4, 8].map((v) => h("option", { value: v, selected: v === 1 }, `${v}x`)));
  const clock = h("span", { className: "display", "aria-live": "off" }, "–");
  const slider = h("input", { type: "range", min: 0, max: 1000, value: 0, "aria-label": "Simulation timeline" });
  const marks = h("div", { className: "marks" });
  let playing = false, duration = 1, dragging = false;
  slider.addEventListener("input", () => {
    dragging = true;
    link.send({ cmd: "pause" });
    link.send({ cmd: "seek", t: (slider.value / 1000) * duration });
  });
  slider.addEventListener("change", () => { dragging = false; });
  const branches = h("div", { className: "row" });
  const kind = h("select", { "aria-label": "Branch condition", style: "width:auto;max-width:230px" });
  const amount = h("input", { type: "number", step: "any", "aria-label": "Branch value", style: "width:72px" });
  const when = h("select", { "aria-label": "Branch start", style: "width:auto" },
    h("option", { value: "now" }, "from now"), h("option", { value: "start" }, "from the start"));
  const runs = h("input", { type: "number", min: 100, max: 100000, value: 1000, step: 100, "aria-label": "Runs per branch",
    style: "width:84px" });
  let options = [];
  kind.onchange = () => { amount.value = options[kind.selectedIndex]?.default ?? ""; };
  const compare = button("Compare outcomes", () => actions.compare(Number(runs.value)));

  body.append(
    h("div", { className: "row" }, play, button("Step", () => link.send({ cmd: "step" })),
      button("Reset", () => link.send({ cmd: "reset" }), { title: "Return to time 0 and drop live changes" }),
      button("Replay", () => { link.send({ cmd: "seek", t: 0 }); link.send({ cmd: "play" }); },
        { title: "Watch this timeline again, including its changes" }),
      speed, clock),
    h("div", { className: "timeline" }, slider, marks),
    h("details", {}, h("summary", {}, "Branch this scenario"),
      h("div", { className: "row" }, kind, amount, when, button("Create branch", () => actions.branch(
        options[kind.selectedIndex]?.id, Number(amount.value), when.value))),
      h("div", { className: "row", style: "margin-top:.4rem" }, compare, h("span", { className: "muted" }, "runs per branch"), runs)),
    branches);

  return {
    world(world, scenario) {
      duration = world.duration || 1;
      options = scenario.interventions;
      kind.replaceChildren(...options.map((i) => h("option", { value: i.id }, i.label)));
      amount.value = options[0]?.default ?? "";
      const mark = (t, className, title) => h("i", { className, title, style: `left:${(100 * t) / duration}%` });
      marks.replaceChildren(...world.timeline.slice(0, 250).map((e) => mark(e.t, e.level, e.text)),
        ...world.changes.map((c) => mark(c.t, "change", `Change: ${c.type} = ${c.value}`)));
    },
    state(s, unit) {
      playing = s.playing;
      play.textContent = playing ? "Pause" : "Play";
      if (!dragging) slider.value = Math.round((1000 * s.t) / duration);
      clock.textContent = `${s.t.toFixed(1)} / ${duration.toFixed(1)} ${unit}`;
    },
    branches(list, active) {
      branches.replaceChildren(...(list.length > 1 ? list.map((b, i) => h("span", { className: "chip" },
        button(b.name, () => actions.openBranch(i), { "aria-pressed": String(i === active) }),
        i ? button("×", () => actions.removeBranch(i), { "aria-label": `Delete branch ${b.name}` }) : null)) : []));
      compare.disabled = list.length < 2;
    },
  };
}
