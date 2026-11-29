import assert from "node:assert/strict";
import test from "node:test";
import { matchCommand } from "./src/lib/voice.js";

const scenarios = [{ id: "a.fleet", name: "Fleet Management" }, { id: "b.outbreak", name: "Outbreak Response" }];
const current = { interventions: [
  { id: "traffic", label: "Traffic level (x normal)", low: 0.5, high: 4, default: 2 },
  { id: "weather", label: "Bad weather severity", low: 0, high: 1, default: 0.6 },
  { id: "demand_surge", label: "Add rush orders", low: 1, high: 30, default: 10 },
  { id: "vehicle_breakdown", label: "Disable vehicle number", low: 1, high: 30, default: 1 }] };
const run = (s) => matchCommand(s, scenarios, current);

test("controls need the whole sentence", () => {
  assert.equal(run("Computer, pause.").command.cmd, "pause");
  assert.equal(run("run experiments").type, "run");
  assert.equal(run("speed two").command.value, 2);
  assert.equal(run("light mode").theme, "light");
  assert.equal(run("open settings").type, "settings");
  assert.equal(run("reset view").type, "view");
  assert.equal(run("reset").command.cmd, "reset");
  assert.equal(run("simulate a fleet with 15 trucks and run it daily").type, "describe");
});

test("scenarios and live conditions come from declarations", () => {
  assert.equal(run("switch to outbreak response").id, "b.outbreak");
  assert.deepEqual([run("add rush orders 20").id, run("add rush orders 20").value], ["demand_surge", 20]);
  assert.deepEqual([run("disable vehicle number three").id, run("disable vehicle number three").value], ["vehicle_breakdown", 3]);
  assert.equal(run("apply bad weather").value, 0.6);
  assert.match(run("increase traffic to 99").say, /between/);
});

test("design requests open the AI studio with the topic", () => {
  assert.deepEqual([run("design a new simulation for checkout staffing").type, run("design a new simulation for checkout staffing").text], ["design", "checkout staffing"]);
  assert.equal(run("design").text, "");
});

test("nonsense is reported, not guessed", () => {
  assert.equal(run("banana").type, "unknown");
  assert.equal(run("").type, "none");
});
