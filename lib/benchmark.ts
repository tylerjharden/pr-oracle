import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import type { Measurement, Published, Replays, Scoreboard } from "@/lib/format";

export type { Measurement, ModeKey, ModeScore, PredictionView, Published, ReplayCase, Replays, Scoreboard } from "@/lib/format";
export { MODE_ORDER, formatRate, formatTokens, modeLabel } from "@/lib/format";

export function loadPublished(): { published: Published; scoreboard: Scoreboard; replays: Replays } {
  const published = JSON.parse(
    readFileSync(path.join(process.cwd(), "cached/published.json"), "utf8"),
  ) as Published;
  let scoreboard: Scoreboard;
  if (published.scoreboard === "cached/fixture/scoreboard.json") {
    scoreboard = JSON.parse(
      readFileSync(path.join(process.cwd(), "cached/fixture/scoreboard.json"), "utf8"),
    ) as Scoreboard;
  } else if (published.scoreboard === "cached/live/scoreboard.json") {
    scoreboard = JSON.parse(
      readFileSync(path.join(process.cwd(), "cached/live/scoreboard.json"), "utf8"),
    ) as Scoreboard;
  } else {
    throw new Error("unknown scoreboard path");
  }
  let replays: Replays;
  if (published.replays === "cached/fixture/replays.json") {
    replays = JSON.parse(
      readFileSync(path.join(process.cwd(), "cached/fixture/replays.json"), "utf8"),
    ) as Replays;
  } else if (published.replays === "cached/live/replays.json") {
    replays = JSON.parse(
      readFileSync(path.join(process.cwd(), "cached/live/replays.json"), "utf8"),
    ) as Replays;
  } else {
    throw new Error("unknown replays path");
  }
  if (scoreboard.provenance !== published.provenance || replays.provenance !== published.provenance) {
    throw new Error("cached provenance does not match published.json");
  }
  return { published, scoreboard, replays };
}

export function loadMeasurement(): Measurement | null {
  const file = path.join(process.cwd(), "cached/measurements/aiohttp-10464.json");
  if (!existsSync(file)) {
    return null;
  }
  return JSON.parse(
    readFileSync(path.join(process.cwd(), "cached/measurements/aiohttp-10464.json"), "utf8"),
  ) as Measurement;
}
