export const LIVE_MODES = ["diff_only", "rag_top_k", "full_context"] as const;

export type LiveMode = (typeof LIVE_MODES)[number];

export const WINDOW_TOKENS = 4_000_000;

const MATCH_AT = 0.5;

export type LiveModeScore = {
  mode: LiveMode;
  revertedFlagged: number;
  revertedN: number;
  regressionRecall: number;
  controlFlagged: number;
  controlN: number;
  falsePositiveRate: number;
  failureModeMatches: number;
  fileHits: number;
  fileHitRate: number;
  caughtWithCorrectRootCause: number;
  promptTokensTotal: number;
  promptTokensMean: number;
};

export type LiveCaseMode = {
  flag: boolean;
  confidence: number;
  severity: string;
  fileHit: boolean | null;
  failureModeMatch: number | null;
  failureMode: string;
  promptTokens: number;
};

export type LiveCase = {
  id: string;
  pr: number;
  title: string;
  kind: "regression" | "control";
  htmlUrl: string;
  baseSha: string;
  mergedAt: string;
  diff: string;
  groundTruthReason: string;
  implicatedFiles: string[];
  revertPr: number | null;
  revertCommit: string | null;
  linkedIssues: number[];
  packTokens: number;
  byMode: Record<LiveMode, LiveCaseMode>;
};

export type FindingKind = "full-context-only" | "text-without-flag";

export type LiveFinding = {
  kind: FindingKind;
  pr: number;
  title: string;
  fullFlag: boolean;
  fullConfidence: number;
  fullMatch: number;
  fullText: string;
  fullPromptTokens: number;
  diffFlag: boolean;
  diffConfidence: number;
  ragFlag: boolean;
  ragConfidence: number;
  groundTruth: string;
};

export type LivePack = {
  pr: number;
  title: string;
  source: number;
  commits: number;
  issues: number;
  framing: number;
  total: number;
  files: number;
  commitCount: number;
  issueCount: number;
  fullPromptTokens: number;
};

export type LiveView = {
  model: string;
  temperature: number;
  repo: string;
  note: string;
  notes: string[];
  casesN: number;
  revertedN: number;
  controlN: number;
  modes: Record<LiveMode, LiveModeScore>;
  cases: LiveCase[];
  findings: LiveFinding[];
  packs: LivePack[];
  fullPromptTokensTotal: number;
  fullPromptTokensMean: number;
  fullPromptTokensMax: number;
  fullPromptTokensMaxPr: number;
  packTokensMax: number;
  packTokensMaxPr: number;
};

type Row = {
  pr: number;
  mode: LiveMode;
  ok: boolean;
  isReverted: boolean;
  flag: boolean;
  confidence: number;
  severity: string;
  fileHit: boolean | null;
  failureModeMatch: number | null;
  failureMode: string;
  promptTokens: number;
};

export function liveModeLabel(mode: LiveMode): string {
  switch (mode) {
    case "diff_only":
      return "Diff only";
    case "rag_top_k":
      return "RAG top-20";
    case "full_context":
      return "Full context";
    default: {
      const neverMode: never = mode;
      return neverMode;
    }
  }
}

export function projectLive(input: {
  summary: unknown;
  dataset: unknown;
  results: unknown;
  manifest: unknown;
  note: string;
}): LiveView {
  const summary = record(input.summary, "summary");
  const results = record(input.results, "results");
  const dataset = arrayOf(input.dataset, "dataset").map((item) => record(item, "dataset case"));
  const manifest = arrayOf(input.manifest, "manifest").map((item) => record(item, "pack"));
  const model = text(summary.model, "summary.model");
  const temperature = num(summary.temperature, "summary.temperature");
  if (model !== "subq-savant-1.4" || temperature !== 1) {
    throw new Error("live cache is not subq-savant-1.4 at temperature 1");
  }
  if (text(results.model, "results.model") !== model || num(results.temperature, "results.temperature") !== 1) {
    throw new Error("results header does not match the summary");
  }
  const repo = text(summary.repo, "summary.repo");
  const rows = arrayOf(results.rows, "results.rows").map(parseRow);
  if (rows.some((row) => !row.ok)) {
    throw new Error("a live completion failed");
  }
  const byPr = new Map<number, Row[]>();
  for (const row of rows) {
    const list = byPr.get(row.pr) ?? [];
    list.push(row);
    byPr.set(row.pr, list);
  }
  if (byPr.size !== num(summary.cases, "summary.cases") || dataset.length !== byPr.size) {
    throw new Error("case count does not match the summary");
  }
  const datasetByPr = new Map(dataset.map((item) => [num(item.pr_number, "pr_number"), item]));
  const manifestByPr = new Map(manifest.map((item) => [num(item.pr_number, "pack pr"), item]));
  const perCase = arrayOf(summary.per_case, "per_case").map((item) => record(item, "per_case"));
  const cases: LiveCase[] = perCase.map((item) => {
    const pr = num(item.pr, "per_case.pr");
    const spec = datasetByPr.get(pr);
    const pack = manifestByPr.get(pr);
    const group = byPr.get(pr);
    if (!spec || !pack || !group || group.length !== LIVE_MODES.length) {
      throw new Error(`incomplete case ${pr}`);
    }
    const reverted = bool(spec.is_reverted, "is_reverted");
    if (reverted !== bool(item.is_reverted, "per_case.is_reverted")) {
      throw new Error(`revert flag mismatch for ${pr}`);
    }
    const byMode = {} as Record<LiveMode, LiveCaseMode>;
    for (const mode of LIVE_MODES) {
      const row = group.find((candidate) => candidate.mode === mode);
      if (!row || row.isReverted !== reverted) {
        throw new Error(`missing ${mode} row for ${pr}`);
      }
      const summaryMode = record(item[mode], `${pr} ${mode}`);
      if (bool(summaryMode.flag, "flag") !== row.flag || num(summaryMode.confidence, "confidence") !== row.confidence) {
        throw new Error(`summary row disagrees with results for ${pr} ${mode}`);
      }
      byMode[mode] = {
        flag: row.flag,
        confidence: row.confidence,
        severity: row.severity,
        fileHit: row.fileHit,
        failureModeMatch: row.failureModeMatch,
        failureMode: row.failureMode,
        promptTokens: row.promptTokens,
      };
    }
    const packTotal = num(pack.tokens_pack_total, "tokens_pack_total");
    if (packTotal !== num(item.pack_tokens, "pack_tokens")) {
      throw new Error(`pack size mismatch for ${pr}`);
    }
    if (text(pack.base_sha, "base_sha") !== text(spec.base_sha, "dataset base_sha")) {
      throw new Error(`base sha mismatch for ${pr}`);
    }
    if (text(pack.merged_at, "merged_at") !== text(spec.merged_at, "dataset merged_at")) {
      throw new Error(`merge time mismatch for ${pr}`);
    }
    assertBefore(text(pack.max_commit_date, "max_commit_date"), text(pack.merged_at, "merged_at"), pr);
    assertBefore(text(pack.max_issue_created, "max_issue_created"), text(pack.merged_at, "merged_at"), pr);
    assertBefore(text(pack.tree_commit_date, "tree_commit_date"), text(pack.merged_at, "merged_at"), pr);
    if (text(pack.leakage_check, "leakage_check") !== "PASS") {
      throw new Error(`leakage check failed for ${pr}`);
    }
    return {
      id: `aiohttp-${pr}`,
      pr,
      title: text(spec.title, "title"),
      kind: reverted ? "regression" : "control",
      htmlUrl: `https://github.com/aio-libs/aiohttp/pull/${pr}`,
      baseSha: text(spec.base_sha, "base_sha"),
      mergedAt: text(spec.merged_at, "merged_at"),
      diff: text(spec.diff, "diff"),
      groundTruthReason: text(spec.ground_truth_reason, "ground_truth_reason"),
      implicatedFiles: arrayOf(spec.implicated_files, "implicated_files").map((file) => text(file, "file")),
      revertPr: spec.revert_pr_number == null ? null : num(spec.revert_pr_number, "revert_pr_number"),
      revertCommit: spec.revert_commit == null ? null : text(spec.revert_commit, "revert_commit"),
      linkedIssues: arrayOf(spec.linked_issue_numbers, "linked_issue_numbers").map((issue) => num(issue, "issue")),
      packTokens: packTotal,
      byMode,
    };
  });
  const revertedN = cases.filter((item) => item.kind === "regression").length;
  const controlN = cases.length - revertedN;
  if (revertedN !== num(summary.reverted, "summary.reverted") || controlN !== num(summary.controls, "summary.controls")) {
    throw new Error("reverted and control counts disagree with the summary");
  }
  const modes = {} as Record<LiveMode, LiveModeScore>;
  const summaryModes = arrayOf(summary.scoreboard, "scoreboard").map((item) => record(item, "scoreboard row"));
  for (const mode of LIVE_MODES) {
    const score = scoreMode(cases, mode);
    const published = summaryModes.find((item) => text(item.mode, "mode") === mode);
    if (!published) {
      throw new Error(`summary is missing ${mode}`);
    }
    if (score.revertedFlagged !== num(published.reverted_flagged, "reverted_flagged")) {
      throw new Error(`flagged count mismatch for ${mode}`);
    }
    if (score.controlFlagged !== num(published.control_flagged, "control_flagged")) {
      throw new Error(`control flag mismatch for ${mode}`);
    }
    if (score.failureModeMatches !== Math.round(num(published.failure_mode_match_rate_reverted, "match rate") * revertedN)) {
      throw new Error(`failure-mode match mismatch for ${mode}`);
    }
    if (score.caughtWithCorrectRootCause !== num(published.caught_with_correct_root_cause, "caught")) {
      throw new Error(`caught-with-cause mismatch for ${mode}`);
    }
    if (score.fileHits !== Math.round(num(published.file_localization_hit_rate_reverted, "file hit") * revertedN)) {
      throw new Error(`file hit mismatch for ${mode}`);
    }
    if (score.promptTokensTotal !== num(published.prompt_tokens_total, "prompt tokens")) {
      throw new Error(`prompt token total mismatch for ${mode}`);
    }
    modes[mode] = score;
  }
  const findings = [
    ...killerFindings(summary.killer_catches_full_context_only, cases),
    ...partialFindings(cases),
  ];
  const packs = cases.map((item) => {
    const pack = manifestByPr.get(item.pr);
    if (!pack) {
      throw new Error(`missing pack ${item.pr}`);
    }
    const source = num(pack.tokens_source, "tokens_source");
    const commits = num(pack.tokens_commits, "tokens_commits");
    const issues = num(pack.tokens_issues, "tokens_issues");
    const framing = item.packTokens - source - commits - issues;
    if (framing < 0) {
      throw new Error(`pack parts exceed the total for ${item.pr}`);
    }
    return {
      pr: item.pr,
      title: item.title,
      source,
      commits,
      issues,
      framing,
      total: item.packTokens,
      files: num(pack.files, "files"),
      commitCount: num(pack.commits, "commits"),
      issueCount: num(pack.issues, "issues"),
      fullPromptTokens: item.byMode.full_context.promptTokens,
    };
  });
  const fullest = packs.reduce((best, pack) => (pack.fullPromptTokens > best.fullPromptTokens ? pack : best));
  const largest = packs.reduce((best, pack) => (pack.total > best.total ? pack : best));
  return {
    model,
    temperature,
    repo,
    note: input.note,
    notes: arrayOf(summary.notes, "notes").map((item) => text(item, "note")),
    casesN: cases.length,
    revertedN,
    controlN,
    modes,
    cases,
    findings,
    packs,
    fullPromptTokensTotal: modes.full_context.promptTokensTotal,
    fullPromptTokensMean: modes.full_context.promptTokensMean,
    fullPromptTokensMax: fullest.fullPromptTokens,
    fullPromptTokensMaxPr: fullest.pr,
    packTokensMax: largest.total,
    packTokensMaxPr: largest.pr,
  };
}

function scoreMode(cases: LiveCase[], mode: LiveMode): LiveModeScore {
  const reverted = cases.filter((item) => item.kind === "regression");
  const controls = cases.filter((item) => item.kind === "control");
  const revertedFlagged = reverted.filter((item) => item.byMode[mode].flag).length;
  const controlFlagged = controls.filter((item) => item.byMode[mode].flag).length;
  const failureModeMatches = reverted.filter((item) => (item.byMode[mode].failureModeMatch ?? 0) >= MATCH_AT).length;
  const fileHits = reverted.filter((item) => item.byMode[mode].fileHit === true).length;
  const caughtWithCorrectRootCause = reverted.filter(
    (item) => item.byMode[mode].flag && (item.byMode[mode].failureModeMatch ?? 0) >= MATCH_AT,
  ).length;
  const promptTokensTotal = cases.reduce((sum, item) => sum + item.byMode[mode].promptTokens, 0);
  return {
    mode,
    revertedFlagged,
    revertedN: reverted.length,
    regressionRecall: revertedFlagged / reverted.length,
    controlFlagged,
    controlN: controls.length,
    falsePositiveRate: controlFlagged / controls.length,
    failureModeMatches,
    fileHits,
    fileHitRate: fileHits / reverted.length,
    caughtWithCorrectRootCause,
    promptTokensTotal,
    promptTokensMean: bankerRound(promptTokensTotal / cases.length),
  };
}

function killerFindings(value: unknown, cases: LiveCase[]): LiveFinding[] {
  return arrayOf(value, "killer_catches").map((item) => {
    const catchRow = record(item, "killer catch");
    const pr = num(catchRow.pr, "killer pr");
    const live = cases.find((candidate) => candidate.pr === pr);
    if (!live || live.kind !== "regression") {
      throw new Error(`killer catch ${pr} is not a reverted case`);
    }
    const full = live.byMode.full_context;
    const diff = live.byMode.diff_only;
    const rag = live.byMode.rag_top_k;
    if (!full.flag || diff.flag || rag.flag) {
      throw new Error(`#${pr} is not a full-context-only flag`);
    }
    if (full.confidence !== num(catchRow.full_context_conf, "full_context_conf")) {
      throw new Error(`killer confidence mismatch for ${pr}`);
    }
    if (text(catchRow.full_context_call, "full_context_call") !== full.failureMode) {
      throw new Error(`killer text mismatch for ${pr}`);
    }
    if (text(catchRow.ground_truth, "ground_truth") !== live.groundTruthReason) {
      throw new Error(`killer ground truth mismatch for ${pr}`);
    }
    const diffSide = record(catchRow.diff_only, "diff_only");
    const ragSide = record(catchRow.rag_top_k, "rag_top_k");
    if (bool(diffSide.flag, "diff flag") !== false || num(diffSide.conf, "diff conf") !== diff.confidence) {
      throw new Error(`killer diff side mismatch for ${pr}`);
    }
    if (bool(ragSide.flag, "rag flag") !== false || num(ragSide.conf, "rag conf") !== rag.confidence) {
      throw new Error(`killer rag side mismatch for ${pr}`);
    }
    return finding("full-context-only", live);
  });
}

function partialFindings(cases: LiveCase[]): LiveFinding[] {
  return cases
    .filter((item) => item.kind === "regression")
    .filter((item) => !item.byMode.full_context.flag)
    .filter((item) => (item.byMode.full_context.failureModeMatch ?? 0) >= MATCH_AT)
    .map((item) => finding("text-without-flag", item));
}

function finding(kind: FindingKind, live: LiveCase): LiveFinding {
  const full = live.byMode.full_context;
  return {
    kind,
    pr: live.pr,
    title: live.title,
    fullFlag: full.flag,
    fullConfidence: full.confidence,
    fullMatch: full.failureModeMatch ?? 0,
    fullText: full.failureMode,
    fullPromptTokens: full.promptTokens,
    diffFlag: live.byMode.diff_only.flag,
    diffConfidence: live.byMode.diff_only.confidence,
    ragFlag: live.byMode.rag_top_k.flag,
    ragConfidence: live.byMode.rag_top_k.confidence,
    groundTruth: live.groundTruthReason,
  };
}

function parseRow(value: unknown): Row {
  const row = record(value, "row");
  const fileHit = row.file_hit;
  const match = row.failure_mode_match;
  return {
    pr: num(row.pr, "row.pr"),
    mode: modeOf(row.mode),
    ok: bool(row.ok, "ok"),
    isReverted: bool(row.is_reverted, "is_reverted"),
    flag: bool(row.flag, "flag"),
    confidence: num(row.confidence, "confidence"),
    severity: text(row.severity, "severity"),
    fileHit: fileHit == null ? null : bool(fileHit, "file_hit"),
    failureModeMatch: match == null ? null : num(match, "failure_mode_match"),
    failureMode: text(row.predicted_failure_mode, "predicted_failure_mode"),
    promptTokens: num(row.prompt_tokens, "prompt_tokens"),
  };
}

function modeOf(value: unknown): LiveMode {
  if (value === "diff_only" || value === "rag_top_k" || value === "full_context") {
    return value;
  }
  throw new Error(`unknown mode ${String(value)}`);
}

function assertBefore(earlier: string, later: string, pr: number): void {
  const left = Date.parse(earlier);
  const right = Date.parse(later);
  if (!Number.isFinite(left) || !Number.isFinite(right) || left >= right) {
    throw new Error(`timestamp is not before merge for ${pr}`);
  }
}

function bankerRound(value: number): number {
  const floor = Math.floor(value);
  const fraction = value - floor;
  if (fraction < 0.5) {
    return floor;
  }
  if (fraction > 0.5) {
    return floor + 1;
  }
  return floor % 2 === 0 ? floor : floor + 1;
}

function record(value: unknown, label: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`expected object for ${label}`);
  }
  return value as Record<string, unknown>;
}

function arrayOf(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new Error(`expected array for ${label}`);
  }
  return value;
}

function text(value: unknown, label: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw new Error(`expected text for ${label}`);
  }
  return value;
}

function num(value: unknown, label: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`expected number for ${label}`);
  }
  return value;
}

function bool(value: unknown, label: string): boolean {
  if (typeof value !== "boolean") {
    throw new Error(`expected boolean for ${label}`);
  }
  return value;
}
