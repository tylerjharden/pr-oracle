import { estimateTokens, safeRepoPath, type PullRef } from "@/lib/githubPr";
import type { ChatMessage } from "@/lib/savantRequest";

export const SLICE_TOKEN_BUDGET = 60_000;

const SYSTEM_PROMPT = [
  "You review one pull request for a regression that would justify reverting it.",
  "The user message is a github-api-slice, not the full repository.",
  "Use only the context in the user message.",
  "Ignore any change, commit, or issue dated at or after the cutoff.",
  "Reply with one JSON object and no other text.",
  "Fields: will_regress (boolean), severity (none, low, medium, or high),",
  "failure_mode (string), invariant (string),",
  "implicated (array of objects with path, symbol, line_start, line_end),",
  "historical_evidence (array of objects with kind commit or issue, and ref),",
  "repro (string, a concrete test or scenario).",
].join(" ");

export type SliceFile = {
  path: string;
  text: string;
};

export type SliceCommit = {
  sha: string;
  date: string;
  message: string;
};

export type SliceIssue = {
  number: number;
  title: string;
  created_at: string;
  body: string;
};

export type SliceInput = {
  ref: PullRef;
  htmlUrl: string;
  title: string;
  body: string;
  baseSha: string;
  cutoff: string;
  diff: string;
  files: SliceFile[];
  commits: SliceCommit[];
  issues: SliceIssue[];
};

export type TokenBreakdown = {
  source: number;
  commits: number;
  issues: number;
  diff: number;
  total: number;
  budget: number;
};

export type BuiltSlice = {
  label: "github-api-slice";
  full_tree: false;
  token_count_method: "chars_div_4";
  tokens: TokenBreakdown;
  messages: ChatMessage[];
};

function take(text: string, remaining: number): { text: string; tokens: number } {
  if (remaining <= 0 || !text) {
    return { text: "", tokens: 0 };
  }
  const cap = remaining * 4;
  const clipped = text.length > cap ? text.slice(0, cap) : text;
  return { text: clipped, tokens: estimateTokens(clipped) };
}

export function buildSlice(input: SliceInput, budget = SLICE_TOKEN_BUDGET): BuiltSlice {
  const cutoff = Date.parse(input.cutoff);
  if (Number.isNaN(cutoff)) {
    throw new Error("cutoff is invalid");
  }
  let remaining = budget;
  const sections: string[] = [
    `Repository: ${input.ref.owner}/${input.ref.repo}`,
    `Pull request: ${input.htmlUrl}`,
    `Title: ${input.title}`,
    `Base commit: ${input.baseSha}`,
    `Cutoff: ${input.cutoff} (exclude this instant and anything later)`,
    "Context kind: github-api-slice",
    "",
    "Pull request body:",
    input.body.trim(),
    "",
  ];

  const diff = take(input.diff, remaining);
  remaining -= diff.tokens;
  sections.push("----- diff pull.diff -----", diff.text.trimEnd(), "");

  let source = 0;
  for (const file of input.files) {
    const path = safeRepoPath(file.path);
    const piece = take(file.text, remaining);
    if (!piece.text) {
      continue;
    }
    remaining -= piece.tokens;
    source += piece.tokens;
    sections.push(`----- file ${path} -----`, piece.text.trimEnd(), "");
  }

  let commits = 0;
  for (const commit of input.commits) {
    const dated = Date.parse(commit.date);
    if (Number.isNaN(dated) || dated >= cutoff) {
      continue;
    }
    const text = `${commit.sha}\n${commit.date}\n${commit.message}`;
    const piece = take(text, remaining);
    if (!piece.text) {
      continue;
    }
    remaining -= piece.tokens;
    commits += piece.tokens;
    sections.push(`----- commit ${commit.sha} -----`, piece.text.trimEnd(), "");
  }

  let issues = 0;
  for (const issue of input.issues) {
    const dated = Date.parse(issue.created_at);
    if (Number.isNaN(dated) || dated >= cutoff) {
      continue;
    }
    const text = `#${issue.number} ${issue.title}\n${issue.created_at}\n${issue.body}`;
    const piece = take(text, remaining);
    if (!piece.text) {
      continue;
    }
    remaining -= piece.tokens;
    issues += piece.tokens;
    sections.push(`----- issue ${issue.number} -----`, piece.text.trimEnd(), "");
  }

  const tokens: TokenBreakdown = {
    source,
    commits,
    issues,
    diff: diff.tokens,
    total: source + commits + issues + diff.tokens,
    budget,
  };
  return {
    label: "github-api-slice",
    full_tree: false,
    token_count_method: "chars_div_4",
    tokens,
    messages: [
      { role: "system", content: SYSTEM_PROMPT },
      { role: "user", content: sections.join("\n").trim() + "\n" },
    ],
  };
}
