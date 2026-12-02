import { count, format, seconds } from "./api.js";

/** Markdown decision brief from one saved experiment. Pure: same input, same text. A non-qualifying run never gets a winner. */
export function reportMarkdown(scenario, experiment) {
  const r = experiment.results;
  const nameOf = (id) => scenario.strategies.find((s) => s.id === id)?.name ?? id;
  const out = [`# Decision brief: ${experiment.name}`, "",
    `Scenario: ${scenario.name} · status: ${experiment.status.replace("_", " ")} · seed ${experiment.config.seed}`, "",
    "> These figures are simulated estimates from the model's assumptions, not verified real-world outcomes.", ""];
  if (!r?.summaries) return [...out, experiment.error ?? "This experiment ended before any results were produced.", ""].join("\n");

  const ids = r.ranking.map((x) => x.id), lead = r.ranking[0];
  const qualifies = lead.qualifies !== false;
  out.push("## Executive outcome", "",
    qualifies ? `**Recommended strategy: ${nameOf(lead.id)}.** ${lead.reason}.`
      : `**No qualifying strategy.** The closest to your limits was ${nameOf(lead.id)}; it is not a recommendation.`, "",
    `Rule: success at least ${+(r.limits.min_success * 100).toFixed(2)}% and serious failures at most ${+(r.limits.max_failure * 100).toFixed(2)}%.`, "");
  if (experiment.status !== "converged") out.push(`Caution: convergence was not established (${experiment.status.replace("_", " ")}); treat close differences carefully.`, "");

  out.push("## Strategy ranking", "", ...r.ranking.map((x, i) =>
    `${i + 1}. ${nameOf(x.id)}: ${x.qualifies === false ? "ruled out" : "qualifies"}; ${x.reason}.${x.borderline ? " Borderline." : ""}`), "");
  out.push("## Comparison (mean, 95% CI)", "", `| Metric | ${ids.map(nameOf).join(" | ")} |`, `|---|${ids.map(() => "---").join("|")}|`,
    ...scenario.metrics.map((m) => `| ${m.label} | ${ids.map((id) => {
      const s = r.summaries[id][m.key];
      return `${format(s.mean, m)} (${format(s.ci[0], m)} to ${format(s.ci[1], m)})`;
    }).join(" | ")} |`), "");
  out.push(`Runs per strategy: ${count(r.runs_per_strategy)} · took ${seconds(r.elapsed_s)}`, "",
    "## Assumptions and limitations", "", ...scenario.assumptions.map((a) => `- ${a}`), "");
  return out.join("\n");
}
