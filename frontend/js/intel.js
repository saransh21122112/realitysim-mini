// Right panel: live state from the server and progress of background experiments.
import { api, count, decisionItem, format, h, seconds, statusBadge } from "./util.js";

export function buildIntel(body, openResults) {
  const state = h("div", { className: "readout" });
  const gauges = h("div", {});
  const risks = h("ul", { className: "feed" });
  const events = h("ul", { className: "feed" });
  const experiment = h("div", {}, h("p", { className: "muted" }, "No experiment yet. “Run experiments” samples thousands of runs."));
  const decisions = h("ul", { className: "feed" });
  const outcome = h("div", {});
  body.append(h("h3", { style: "margin-top:0" }, "Current state"), state, gauges, outcome,
    h("h3", {}, "Detected risks"), risks, h("h3", {}, "Important events"), events,
    h("h3", {}, "Experiments"), experiment, h("h3", {}, "Adaptive decisions"), decisions);
  const rows = (pairs) => pairs.flatMap(([k, v]) => [h("span", {}, k), h("span", {}, v)]);
  let socket = null, retry, watching = null, signature = "";

  return {
    update(s, world, scenario) {
      const moving = s.agents.filter((a) => a.moving).length, down = s.agents.filter((a) => a.down).length;
      const speeds = s.agents.filter((a) => a.moving && a.speed !== null).map((a) => a.speed);
      state.replaceChildren(...rows([
        ["Simulation", s.playing ? "Running" : s.t >= s.duration ? "Complete" : s.t > 0 ? "Paused" : "Ready"],
        ["Active agents", `${moving} moving of ${s.agents.length}`],
        ...(down ? [["Out of service", String(down)]] : []),
        ...(speeds.length ? [["Mean speed", `${(speeds.reduce((a, b) => a + b) / speeds.length).toFixed(0)} km/h`]] : []),
        ["Problems so far", count(s.problem_count)],
      ]));
      gauges.replaceChildren(...s.gauges.map((g) => h("label", {}, `${g.label}: ${count(Math.round(g.value))}`,
        h("progress", { max: g.max, value: g.value }))));
      // lists are rebuilt only when their content changes, so they stay readable at 10 updates per second
      const next = JSON.stringify([s.risks, s.events.at(-1), s.outcome]);
      if (next === signature) return;
      signature = next;
      risks.replaceChildren(...(s.risks.length ? s.risks.map((r) => h("li", { className: r.level }, r.text))
        : [h("li", { className: "muted" }, "None detected right now.")]));
      events.replaceChildren(...[...s.events].reverse().map((e) =>
        h("li", { className: e.level }, h("time", {}, e.t.toFixed(1)), e.text)));
      outcome.replaceChildren();
      if (s.outcome) {
        const shown = scenario.metrics.filter((m) => ["objective", "service", "completion"].includes(m.role));
        outcome.append(h("h3", {}, `Outcome of this one run (#${world.run + 1})`), h("div", { className: "readout" },
          rows(shown.map((m) => [m.label, format(s.outcome[m.key], m)]))));
      }
    },

    watch(id, onDone) {
      this.unwatch();
      watching = id;
      let shown = 0;
      decisions.replaceChildren();
      const connect = () => {
        socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/experiments/${id}`);
        socket.onmessage = async (message) => {
          const s = JSON.parse(message.data);
          if (s.status === "unknown" || s.phase === "finished") { finish(); return; }
          const p = s.progress;
          experiment.replaceChildren(h("p", {}, statusBadge(s.status), ` ${s.phase}`),
            h("progress", { max: p?.max_runs ?? 1, value: p?.completed ?? 0, "aria-label": "Runs completed of budget" }),
            h("div", { className: "readout" }, rows(p ? [
              ["Scenario runs", count(p.completed * (p.simulations_per_second / p.runs_per_second))],
              ["Per strategy", `${count(p.completed)} of ${count(p.max_runs)}`],
              ["Batch size", `${p.batch_size} on ${s.workers} workers`],
              ["Speed", `${count(p.simulations_per_second)}/s`],
              ["To next check", seconds(p.eta_checkpoint_s)], ["If full budget", seconds(p.eta_budget_s)]] : [])),
            h("button", { type: "button", className: "danger",
              onclick: () => api(`/api/experiments/${id}/cancel`, { method: "POST" }).catch(() => {}) }, "Cancel"));
          for (; shown < s.decisions.length; shown++) decisions.prepend(decisionItem(s.decisions[shown]));
        };
        socket.onclose = () => { if (watching === id) retry = setTimeout(connect, 1200); };
      };
      const finish = async () => {
        this.unwatch();
        const e = await api(`/api/experiments/${id}`);
        this.finished(e);
        onDone(e);
      };
      connect();
    },

    finished(e) {
      decisions.replaceChildren(...[...(e.results?.decisions ?? [])].reverse().map(decisionItem));
      experiment.replaceChildren(h("p", {}, statusBadge(e.status), ` ${e.name}`),
        h("div", { className: "readout" }, rows([
          ["Runs per strategy", count(e.runs_per_strategy)], ["Scenario runs", count(e.total_runs)],
          ["Top strategy", e.best?.name ?? "–"],
          ["Success", e.best ? format(e.best.success, { unit: "%" }) : "–"]])),
        e.error ? h("p", { className: "bad" }, e.error) : null,
        h("button", { type: "button", className: "primary", onclick: () => openResults(e.id) }, "Open analysis"));
    },

    unwatch() { watching = null; clearTimeout(retry); socket?.close(); socket = null; },
  };
}
