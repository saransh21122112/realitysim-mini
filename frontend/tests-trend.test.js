import assert from "node:assert/strict";
import test from "node:test";
import { appendPoint } from "./src/lib/trend.js";

const gauge = (value) => [{ label: "Beds", value, max: 80 }];

test("values are stored as a share of the maximum and thinned by the step", () => {
  const h = {};
  appendPoint(h, 0, gauge(40), 1); appendPoint(h, 0.5, gauge(60), 1); appendPoint(h, 1, gauge(80), 1);
  assert.deepEqual(h.Beds, { x: [0, 1], y: [50, 100] });
});
test("rewinding drops the points after the new time", () => {
  const h = {};
  for (const t of [0, 1, 2, 3]) appendPoint(h, t, gauge(t * 10), 1);
  appendPoint(h, 2.5, gauge(25), 1); // jumps back from 3 to 2.5: the point at 2 stays, 3 goes, 2.5 is under one step from 2
  assert.deepEqual(h.Beds.x, [0, 1, 2]);
  appendPoint(h, 0.2, gauge(2), 1); // far rewind keeps only what is earlier
  assert.deepEqual(h.Beds.x, [0]);
});
test("a gauge with no maximum plots as zero instead of NaN", () => {
  const h = appendPoint({}, 0, [{ label: "X", value: 3, max: 0 }], 1);
  assert.deepEqual(h.X.y, [0]);
});
