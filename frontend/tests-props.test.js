import assert from "node:assert/strict";
import test from "node:test";
import { perItem, shares } from "./src/three/props.js";

test("scales are round numbers that always fit", () => {
  assert.equal(perItem(48, 48), 1);
  assert.equal(perItem(1800, 64), 50);
  assert.equal(perItem(3, 64), 1);
  for (const max of [1, 7, 65, 999, 1001, 250000]) assert.ok(Math.ceil(max / perItem(max, 64)) <= 64, String(max));
});

test("a crowd is split exactly and in proportion", () => {
  assert.deepEqual(shares([50, 25, 25], 100, 400), [200, 100, 100]);
  const thirds = shares([1, 1, 1], 3, 400);
  assert.equal(thirds.reduce((a, b) => a + b), 400);
  assert.deepEqual(shares([0, 0, 100], 100, 400), [0, 0, 400]);
});
