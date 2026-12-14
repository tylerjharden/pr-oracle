import assert from "node:assert/strict";
import test from "node:test";

import { loadHeldOut } from "@/lib/heldOut";

test("held-out scoreboard reads the locked test summary", () => {
  const view = loadHeldOut();
  assert.equal(view.thresholdLabel, "0.75");
  assert.equal(view.recallLabel, "12/20");
  assert.equal(view.fprLabel, "5/20");
  assert.equal(view.aucLabel, "0.70");
  assert.equal(view.primaryMatchLabel, "12/20");
});
