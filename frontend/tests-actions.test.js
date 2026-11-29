import assert from "node:assert/strict";
import test from "node:test";
import { IMMEDIATE, planActions, splitActions } from "./src/lib/actions.js";

test("only viewing and playback run immediately; everything else, even unknown types, asks first", () => {
  const types = ["play", "pause", "theme", "open_analysis", "reset_simulation", "set_inputs", "set_strategy", "apply_change",
    "run_experiments", "switch_scenario", "design_model", "something_added_later"];
  const { now, ask } = splitActions(types.map((type) => ({ type })));
  assert.deepEqual(now.map((a) => a.type), ["play", "pause", "theme", "open_analysis"]);
  assert.equal(ask.length, 8);
  for (const risky of ["set_inputs", "run_experiments", "design_model", "switch_scenario", "apply_change", "reset_simulation"]) {
    assert.ok(!IMMEDIATE.has(risky), risky);
  }
});

const context = () => ({ config: { scenario_id: "a", params: { vans: "5" }, max_runs: 10000, strategy: "x" },
  changes: [{ t: 1, type: "old", value: 1 }], time: 3, makeConfig: (id) => ({ scenario_id: id, params: {}, max_runs: 10000 }) });

test("a combined plan rebuilds once and the experiment includes the confirmed changes", () => {
  const plan = planActions([{ type: "run_experiments", value: 500 }, { type: "apply_change", id: "storm", value: 0.5 },
    { type: "set_inputs", values: [{ key: "vans", value: 7 }] }], context());
  assert.equal(plan.rebuild, true);
  assert.equal(plan.config.params.vans, 7);
  assert.deepEqual(plan.events, [{ t: 1, type: "old", value: 1 }, { t: 0, type: "storm", value: 0.5 }]);
  assert.deepEqual(plan.baseEvents, [{ t: 1, type: "old", value: 1 }]);
  assert.equal(plan.run.max_runs, 500);
});

test("a live change alone applies at the current time without rebuilding", () => {
  const plan = planActions([{ type: "apply_change", id: "storm", value: 1 }], context());
  assert.equal(plan.rebuild, false);
  assert.equal(plan.events.at(-1).t, 3);
  assert.equal(plan.run, null);
});

test("switching topics drops the old topic's changes", () => {
  const plan = planActions([{ type: "switch_scenario", id: "b" }, { type: "run_experiments" }], context());
  assert.deepEqual(plan.events, []);
  assert.equal(plan.config.scenario_id, "b");
});
