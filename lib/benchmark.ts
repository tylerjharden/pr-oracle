import { readFileSync } from "node:fs";
import path from "node:path";

import { projectLive, type LiveView } from "@/lib/liveView";

export type { LiveCase, LiveFinding, LiveMode, LivePack, LiveView } from "@/lib/liveView";
export { LIVE_MODES, WINDOW_TOKENS, liveModeLabel } from "@/lib/liveView";
export { formatRate, formatTokens } from "@/lib/format";

export function loadPublished(): LiveView {
  const published = JSON.parse(
    readFileSync(path.join(process.cwd(), "cached/published.json"), "utf8"),
  ) as { provenance?: string; summary?: string; dataset?: string; results?: string; manifest?: string; note?: string };
  if (published.provenance !== "savant-1.4") {
    throw new Error("published cache is not the live Savant run");
  }
  if (published.summary !== "cached/live/summary.json" || published.dataset !== "cached/live/dataset.json") {
    throw new Error("published.json does not point at the live files");
  }
  if (published.results !== "cached/live/benchmark_results.json" || published.manifest !== "cached/live/context_packs_manifest.json") {
    throw new Error("published.json does not point at the live files");
  }
  if (typeof published.note !== "string") {
    throw new Error("published.json is missing a note");
  }
  const summary = JSON.parse(readFileSync(path.join(process.cwd(), "cached/live/summary.json"), "utf8"));
  const dataset = JSON.parse(readFileSync(path.join(process.cwd(), "cached/live/dataset.json"), "utf8"));
  const results = JSON.parse(readFileSync(path.join(process.cwd(), "cached/live/benchmark_results.json"), "utf8"));
  const manifest = JSON.parse(readFileSync(path.join(process.cwd(), "cached/live/context_packs_manifest.json"), "utf8"));
  return projectLive({ summary, dataset, results, manifest, note: published.note });
}
