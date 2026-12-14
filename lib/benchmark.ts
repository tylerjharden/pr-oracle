import resultsFile from "../cached/live/benchmark_results.json";
import datasetFile from "../cached/live/dataset.json";
import manifestFile from "../cached/live/context_packs_manifest.json";
import summaryFile from "../cached/live/summary.json";
import publishedFile from "../cached/published.json";

import { projectLive, type LiveView } from "@/lib/liveView";

export type { LiveCase, LiveFinding, LiveMode, LivePack, LiveView } from "@/lib/liveView";
export { LIVE_MODES, WINDOW_TOKENS, liveModeLabel } from "@/lib/liveView";
export { formatRate, formatTokens } from "@/lib/format";

export function loadPublished(): LiveView {
  const published = publishedFile as {
    provenance?: string;
    summary?: string;
    dataset?: string;
    results?: string;
    manifest?: string;
    note?: string;
  };
  if (published.provenance !== "savant-1.4") {
    throw new Error("published cache is not the live Savant run");
  }
  if (published.summary !== "cached/live/summary.json" || published.dataset !== "cached/live/dataset.json") {
    throw new Error("published.json does not point at the live files");
  }
  if (
    published.results !== "cached/live/benchmark_results.json" ||
    published.manifest !== "cached/live/context_packs_manifest.json"
  ) {
    throw new Error("published.json does not point at the live files");
  }
  if (typeof published.note !== "string") {
    throw new Error("published.json is missing a note");
  }
  return projectLive({
    summary: summaryFile,
    dataset: datasetFile,
    results: resultsFile,
    manifest: manifestFile,
    note: published.note,
  });
}
