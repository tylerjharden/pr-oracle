import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { projectLive } from "@/lib/liveView";

test("published live cache projects the recorded Savant calls", () => {
  const published = JSON.parse(readFileSync("cached/published.json", "utf8")) as {
    provenance: string;
    note: string;
    model: string;
  };
  assert.equal(published.provenance, "savant-1.4");
  assert.equal(published.model, "subq-savant-1.4");
  const view = projectLive({
    summary: JSON.parse(readFileSync("cached/live/summary.json", "utf8")),
    dataset: JSON.parse(readFileSync("cached/live/dataset.json", "utf8")),
    results: JSON.parse(readFileSync("cached/live/benchmark_results.json", "utf8")),
    manifest: JSON.parse(readFileSync("cached/live/context_packs_manifest.json", "utf8")),
    note: published.note,
  });
  assert.equal(view.model, "subq-savant-1.4");
  assert.equal(view.temperature, 1);
  assert.equal(view.casesN, 12);
  assert.equal(view.revertedN, 8);
  assert.equal(view.controlN, 4);
  assert.equal(view.modes.diff_only.revertedFlagged, 4);
  assert.equal(view.modes.rag_top_k.revertedFlagged, 3);
  assert.equal(view.modes.full_context.revertedFlagged, 2);
  assert.equal(view.modes.diff_only.controlFlagged, 0);
  assert.equal(view.modes.rag_top_k.controlFlagged, 0);
  assert.equal(view.modes.full_context.controlFlagged, 0);
  assert.equal(view.modes.diff_only.failureModeMatches, 1);
  assert.equal(view.modes.rag_top_k.failureModeMatches, 1);
  assert.equal(view.modes.full_context.failureModeMatches, 2);
  assert.equal(view.modes.full_context.caughtWithCorrectRootCause, 1);
  assert.equal(view.fullPromptTokensTotal, 22_207_699);
  assert.equal(view.fullPromptTokensMean, 1_850_642);
  assert.equal(view.fullPromptTokensMax, 3_004_209);
  assert.equal(view.packTokensMax, 2_879_807);
  assert.deepEqual(
    view.findings.map((item) => [item.kind, item.pr, item.fullFlag, item.fullConfidence]),
    [
      ["full-context-only", 5793, true, 0.82],
      ["text-without-flag", 9911, false, 0.2],
    ],
  );
  const standout = view.findings[0];
  assert.match(standout.fullText, /ClientWSTimeout/);
  assert.match(standout.fullText, /TimeoutHandle/);
  assert.equal(standout.diffConfidence, 0.12);
  assert.equal(standout.ragConfidence, 0.08);
  assert.match(standout.groundTruth, /35 min/);
  const partial = view.findings[1];
  assert.match(partial.fullText, /allowed_methods/);
  assert.ok(partial.fullMatch >= 0.5);
  assert.equal(view.notes.some((note) => note.includes("confidence in its verdict")), true);
  assert.equal(view.notes.some((note) => note.includes("5M concurrent-input-token cap")), true);
  assert.equal(view.packs.every((pack) => pack.total <= 4_000_000), true);
});
