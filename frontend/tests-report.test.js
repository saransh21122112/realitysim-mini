import assert from "node:assert/strict";
import test from "node:test";
import { reportMarkdown } from "./src/lib/report.js";

const scenario = { name: "Demo", strategies: [{ id: "a", name: "Alpha" }, { id: "b", name: "Beta" }], assumptions: ["Toy"],
  metrics: [{ key: "success", label: "Success", kind: "proportion" }] };
const summary = { success: { mean: 0.5, ci: [0.4, 0.6] } };
const experiment = (qualifies) => ({ name: "Run", status: "converged", config: { seed: 1 },
  results: { limits: { min_success: 0.8, max_failure: 0.05 }, runs_per_strategy: 1000, elapsed_s: 2, summaries: { a: summary, b: summary },
    ranking: [{ id: "a", qualifies, reason: "cheapest" }, { id: "b", qualifies: false, reason: "too risky" }] } });

test("a qualifying run recommends the leader", () => {
  assert.match(reportMarkdown(scenario, experiment(true)), /Recommended strategy: Alpha/);
});
test("a non-qualifying run never names a winner", () => {
  const text = reportMarkdown(scenario, experiment(false));
  assert.match(text, /No qualifying strategy/);
  assert.doesNotMatch(text, /Recommended strategy/);
});
test("an experiment with no results still produces a brief", () => {
  assert.match(reportMarkdown(scenario, { name: "X", status: "failed", config: { seed: 1 }, error: "boom" }), /boom/);
});
