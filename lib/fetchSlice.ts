import { parseGithubPullUrl, safeRepoPath } from "@/lib/githubPr";
import { buildSlice, type BuiltSlice, type SliceCommit, type SliceFile, type SliceIssue } from "@/lib/slice";

const MAX_FILES = 8;
const MAX_FILE_CHARS = 80_000;
const MAX_COMMITS = 12;
const MAX_ISSUES = 5;

export class GithubRateLimitError extends Error {
  constructor(status: number) {
    super(
      `GitHub API rate limit reached (HTTP ${status}). Add an optional public-repo GitHub token or try again shortly.`,
    );
    this.name = "GithubRateLimitError";
  }
}

export async function githubGet(
  fetchImpl: typeof fetch,
  url: string,
  accept?: string,
  missingOk = false,
  githubToken?: string,
): Promise<Response> {
  const parsed = new URL(url);
  const isApi = parsed.hostname === "api.github.com";
  if (parsed.protocol !== "https:" || (!isApi && parsed.hostname !== "raw.githubusercontent.com")) {
    throw new Error("refusing a non-GitHub host");
  }
  const headers: Record<string, string> = {
    Accept: accept ?? "application/vnd.github+json",
    "User-Agent": "pr-oracle",
  };
  if (isApi) {
    headers["X-GitHub-Api-Version"] = "2022-11-28";
    if (githubToken) {
      headers.Authorization = `Bearer ${githubToken}`;
    }
  }
  const response = await fetchImpl(url, { redirect: "manual", headers });
  if (response.status >= 300 && response.status < 400) {
    throw new Error("refusing a GitHub redirect");
  }
  if (missingOk && response.status === 404) {
    return response;
  }
  if (response.status === 403 || response.status === 429) {
    throw new GithubRateLimitError(response.status);
  }
  if (!response.ok) {
    throw new Error(`GitHub returned HTTP ${response.status}`);
  }
  return response;
}

function api(path: string): string {
  return `https://api.github.com${path}`;
}

type PullPayload = {
  html_url?: string;
  title?: string;
  body?: string | null;
  merged_at?: string | null;
  created_at?: string;
  base?: { sha?: string };
};

type FilePayload = {
  filename?: string;
  status?: string;
};

type CommitPayload = {
  sha?: string;
  commit?: { message?: string; committer?: { date?: string } };
};

type SearchPayload = {
  items?: Array<{
    number?: number;
    title?: string;
    body?: string | null;
    created_at?: string;
    pull_request?: unknown;
  }>;
};

export async function fetchGithubSlice(
  pageUrl: string,
  fetchImpl: typeof fetch = fetch,
  githubToken?: string,
): Promise<BuiltSlice> {
  const ref = parseGithubPullUrl(pageUrl);
  const pull = (await (
    await githubGet(fetchImpl, api(`/repos/${ref.owner}/${ref.repo}/pulls/${ref.number}`), undefined, false, githubToken)
  ).json()) as PullPayload;
  const baseSha = pull.base?.sha;
  const cutoff = pull.merged_at ?? pull.created_at;
  if (!baseSha || !cutoff || !pull.title || !pull.html_url) {
    throw new Error("pull request is missing a base commit or a cutoff");
  }
  const diffResponse = await githubGet(
    fetchImpl,
    api(`/repos/${ref.owner}/${ref.repo}/pulls/${ref.number}`),
    "application/vnd.github.diff",
    false,
    githubToken,
  );
  const diff = await diffResponse.text();
  const filesPayload = (await (
    await githubGet(
      fetchImpl,
      api(`/repos/${ref.owner}/${ref.repo}/pulls/${ref.number}/files?per_page=20`),
      undefined,
      false,
      githubToken,
    )
  ).json()) as FilePayload[];
  const files: SliceFile[] = [];
  for (const item of filesPayload) {
    if (files.length >= MAX_FILES || !item.filename || item.status === "removed") {
      continue;
    }
    const path = safeRepoPath(item.filename);
    const rawUrl = `https://raw.githubusercontent.com/${ref.owner}/${ref.repo}/${baseSha}/${path
      .split("/")
      .map(encodeURIComponent)
      .join("/")}`;
    const contentResponse = await githubGet(fetchImpl, rawUrl, "text/plain", true);
    if (contentResponse.status === 404) {
      continue;
    }
    const text = await contentResponse.text();
    if (text.length > MAX_FILE_CHARS) {
      continue;
    }
    files.push({ path, text });
  }
  const commitPayload = (await (
    await githubGet(
      fetchImpl,
      api(`/repos/${ref.owner}/${ref.repo}/commits?sha=${baseSha}&per_page=${MAX_COMMITS}`),
      undefined,
      false,
      githubToken,
    )
  ).json()) as CommitPayload[];
  const commits: SliceCommit[] = [];
  for (const item of commitPayload) {
    const date = item.commit?.committer?.date;
    if (!item.sha || !date) {
      continue;
    }
    commits.push({ sha: item.sha, date, message: item.commit?.message ?? "" });
  }
  const query = encodeURIComponent(`repo:${ref.owner}/${ref.repo} is:issue created:<${cutoff}`);
  const search = (await (await githubGet(fetchImpl, api(`/search/issues?q=${query}&per_page=${MAX_ISSUES}`), undefined, false, githubToken)).json()) as SearchPayload;
  const issues: SliceIssue[] = [];
  for (const item of search.items ?? []) {
    if (item.pull_request || !item.number || !item.created_at || !item.title) {
      continue;
    }
    issues.push({
      number: item.number,
      title: item.title,
      created_at: item.created_at,
      body: item.body ?? "",
    });
  }
  return buildSlice({
    ref,
    htmlUrl: pull.html_url,
    title: pull.title,
    body: pull.body ?? "",
    baseSha,
    cutoff,
    diff,
    files,
    commits,
    issues,
  });
}
