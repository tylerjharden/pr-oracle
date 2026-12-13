export type ModeKey = "diff_only" | "rag" | "full_context";

export const MODE_ORDER: ModeKey[] = ["diff_only", "rag", "full_context"];

export type ModeScore = {
  cases: number;
  regression_recall: number;
  false_positive_rate: number;
  path_recall: number;
  symbol_recall: number;
  term_recall: number;
  evidence_recall: number | null;
  severity_match: number | null;
};

export type Scoreboard = {
  provenance: string;
  model: string | null;
  note: string;
  repo: string;
  window_tokens: number;
  content_budget: number;
  modes: Record<ModeKey, ModeScore>;
  cases: Array<{
    id: string;
    kind: "regression" | "control";
    by_mode: Record<ModeKey, { will_regress: boolean; path_recall: number; present: boolean }>;
  }>;
};

export type Citation = {
  path: string;
  symbol: string | null;
  line_start?: number | null;
  line_end?: number | null;
};

export type PredictionView = {
  will_regress: boolean;
  severity: string;
  failure_mode: string;
  invariant: string;
  implicated: Citation[];
  historical_evidence: Array<{ kind: string; ref: string }>;
  repro: string;
  provenance: string;
  model: string | null;
};

export type ReplayCase = {
  id: string;
  kind: "regression" | "control";
  pr_number: number;
  title: string;
  html_url: string;
  base_sha: string;
  merged_at: string;
  body: string;
  diff: string;
  paired_with: string | null;
  ground_truth: {
    severity: string;
    invariant: string;
    failure_mode: string;
    implicated: Array<{ path: string; symbol: string | null }>;
    historical_evidence: Array<{ kind: string; ref: string }>;
    revert_pr: number;
    revert_sha: string;
    revert_url: string;
    revert_title: string;
    bug_issue: number | null;
    bug_issue_url: string | null;
    bug_issue_title: string | null;
  } | null;
  predictions: Partial<Record<ModeKey, PredictionView>>;
};

export type Replays = {
  provenance: string;
  repo: string;
  cases: ReplayCase[];
};

export type Measurement = {
  provenance: string;
  encoding: string;
  repo: string;
  case_id: string;
  base_sha: string;
  cutoff: string;
  issues_fetched: number;
  note: string;
  report: {
    source: number;
    commits: number;
    issues: number;
    diff: number;
    total: number;
    budget: number;
    window: number;
    files_included: number;
    files_omitted: number;
    commits_included: number;
    commits_omitted: number;
    issues_included: number;
    issues_omitted: number;
  };
};

export type Published = {
  scoreboard: string;
  replays: string;
  provenance: string;
  note: string;
};

export function modeLabel(mode: ModeKey): string {
  switch (mode) {
    case "diff_only":
      return "Diff only";
    case "rag":
      return "RAG";
    case "full_context":
      return "Full context";
    default: {
      const neverMode: never = mode;
      return neverMode;
    }
  }
}

export function formatRate(value: number | null): string {
  if (value == null) {
    return "n/a";
  }
  return `${(value * 100).toFixed(1)}%`;
}

export function formatTokens(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}
