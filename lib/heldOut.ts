import { readFileSync } from "node:fs";
import path from "node:path";

export type HeldOutView = {
  thresholdLabel: string;
  recallLabel: string;
  fprLabel: string;
  aucLabel: string;
  primaryMatchLabel: string;
};

type Count = { k: number; n: number };

function readCount(value: unknown, label: string): Count {
  if (value === null || typeof value !== "object") {
    throw new Error(`held-out ${label} is missing`);
  }
  const row = value as { k?: unknown; n?: unknown };
  if (
    typeof row.k !== "number" ||
    !Number.isInteger(row.k) ||
    typeof row.n !== "number" ||
    !Number.isInteger(row.n) ||
    row.n <= 0 ||
    row.k < 0 ||
    row.k > row.n
  ) {
    throw new Error(`held-out ${label} is not a count`);
  }
  return { k: row.k, n: row.n };
}

function twoDecimals(value: number): string {
  return value.toFixed(2);
}

function countLabel(count: Count): string {
  return `${count.k}/${count.n}`;
}

export function loadHeldOut(): HeldOutView {
  const file = JSON.parse(
    readFileSync(path.join(process.cwd(), "benchmark/option_b/results.json"), "utf8"),
  ) as {
    threshold?: unknown;
    auc?: unknown;
    at_threshold?: { recall?: unknown; fpr?: unknown };
    mechanism_match_primary?: unknown;
  };
  if (typeof file.threshold !== "number" || !Number.isFinite(file.threshold)) {
    throw new Error("held-out threshold is missing");
  }
  if (typeof file.auc !== "number" || !Number.isFinite(file.auc) || file.auc < 0 || file.auc > 1) {
    throw new Error("held-out auc is missing");
  }
  const recall = readCount(file.at_threshold?.recall, "recall");
  const fpr = readCount(file.at_threshold?.fpr, "false positive rate");
  const primary = readCount(file.mechanism_match_primary, "primary hypothesis match");
  return {
    thresholdLabel: twoDecimals(file.threshold),
    recallLabel: countLabel(recall),
    fprLabel: countLabel(fpr),
    aucLabel: twoDecimals(file.auc),
    primaryMatchLabel: countLabel(primary),
  };
}
