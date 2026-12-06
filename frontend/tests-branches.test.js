import assert from "node:assert/strict";
import test from "node:test";
import { branchTree } from "./src/lib/branches.js";

const e = (t, type, value) => ({ t, type, value });
const base = { name: "Base", events: [] };

test("a branch made from another branch is nested under it, even when its change is earlier in time", () => {
  const a = { name: "A", events: [e(5, "storm", 1)] };
  const b = { name: "B", events: [e(2, "vans", 2), e(5, "storm", 1)] }; // sorted by time, so the new event is first
  const c = { name: "C", events: [e(1, "demand", 3)] };
  const rows = branchTree([base, a, b, c]);
  assert.deepEqual(rows.map((r) => [r.name, r.depth]), [["Base", 0], ["A", 1], ["B", 2], ["C", 1]]);
  assert.deepEqual(rows[2].added, e(2, "vans", 2));
});
test("only a base gives one row, and no branches gives none", () => {
  assert.equal(branchTree([base]).length, 1);
  assert.deepEqual(branchTree([]), []);
});
