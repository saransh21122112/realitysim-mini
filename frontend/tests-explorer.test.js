import assert from "node:assert/strict";
import test from "node:test";
import { groupByKind } from "./src/lib/explorer.js";

test("objects group by kind in first-seen order and keep their own order", () => {
  const groups = groupByKind([{ id: "W1", kind: "warehouse" }, { id: "V1", kind: "vehicle" }, { id: "W2", kind: "warehouse" }]);
  assert.deepEqual(groups.map((g) => [g.kind, g.members.map((m) => m.id)]), [["warehouse", ["W1", "W2"]], ["vehicle", ["V1"]]]);
});
test("nothing in, nothing out", () => assert.deepEqual(groupByKind([]), []));
