import { test } from "node:test";
import assert from "node:assert/strict";
import { totals } from "../src/api.js";
test("dashboard excludes inactive, healthy and unknown rules from due counts", () => {
  assert.deepEqual(
    totals([
      { state: "overdue" },
      { state: "due soon" },
      { state: "inactive" },
      { state: "unknown" },
      { state: "healthy" },
    ]),
    { overdue: 1, soon: 1 },
  );
});
