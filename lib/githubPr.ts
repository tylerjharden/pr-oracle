const OWNER = /^[A-Za-z0-9_.-]+$/;

export type PullRef = {
  owner: string;
  repo: string;
  number: number;
};

export function parseGithubPullUrl(value: string): PullRef {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new Error("not a GitHub pull request URL");
  }
  if (url.protocol !== "https:" || url.hostname !== "github.com" || url.username || url.password) {
    throw new Error("not a GitHub pull request URL");
  }
  const parts = url.pathname.split("/").filter(Boolean);
  if (parts.length !== 4 || parts[2] !== "pull" || !/^\d+$/.test(parts[3] ?? "")) {
    throw new Error("not a GitHub pull request URL");
  }
  const owner = parts[0] ?? "";
  const repo = parts[1] ?? "";
  if (!OWNER.test(owner) || !OWNER.test(repo) || owner === "." || owner === ".." || repo === "." || repo === "..") {
    throw new Error("not a GitHub pull request URL");
  }
  return { owner, repo, number: Number(parts[3]) };
}

export function safeRepoPath(value: string): string {
  if (!value || value.startsWith("/") || value.includes("\\") || value.includes("\0")) {
    throw new Error("unsafe repository path");
  }
  const parts = value.split("/");
  if (parts.some((part) => part === "" || part === "." || part === "..")) {
    throw new Error("unsafe repository path");
  }
  return value;
}

export function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}
