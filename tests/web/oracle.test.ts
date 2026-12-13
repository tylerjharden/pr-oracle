import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { fetchGithubSlice, GithubRateLimitError, githubGet } from "@/lib/fetchSlice";
import { parseGithubPullUrl, safeRepoPath } from "@/lib/githubPr";
import { buildSavantBody, parsePredictionJson, readApiKey, SAVANT_MODEL, SAVANT_TEMPERATURE } from "@/lib/savantRequest";
import { buildSlice } from "@/lib/slice";

test("pull URLs stay on github.com owner/repo/pull/N", () => {
  assert.deepEqual(parseGithubPullUrl("https://github.com/aio-libs/aiohttp/pull/10464"), {
    owner: "aio-libs",
    repo: "aiohttp",
    number: 10464,
  });
  for (const value of [
    "http://github.com/aio-libs/aiohttp/pull/1",
    "https://github.com.evil/aio-libs/aiohttp/pull/1",
    "https://gist.github.com/aio-libs/aiohttp/pull/1",
    "https://user:token@github.com/aio-libs/aiohttp/pull/1",
    "https://github.com/aio-libs/aiohttp/issues/1",
    "https://github.com/../aiohttp/pull/1",
  ]) {
    assert.throws(() => parseGithubPullUrl(value), /GitHub pull request/);
  }
});

test("repository paths reject traversal", () => {
  assert.equal(safeRepoPath("aiohttp/connector.py"), "aiohttp/connector.py");
  for (const value of ["../secrets", "/etc/passwd", "aiohttp/../../x", "a\\b", "a//b"]) {
    assert.throws(() => safeRepoPath(value), /unsafe/);
  }
});

test("slice drops records at the cutoff and stays inside the budget", () => {
  const cutoff = "2025-02-20T19:07:07Z";
  const built = buildSlice(
    {
      ref: { owner: "aio-libs", repo: "aiohttp", number: 10464 },
      htmlUrl: "https://github.com/aio-libs/aiohttp/pull/10464",
      title: "example",
      body: "body",
      baseSha: "e29d98945304051d884e60be2b251aab3b9a33e8",
      cutoff,
      diff: "diff --git a/aiohttp/connector.py b/aiohttp/connector.py\n+sock.close()\n",
      files: [{ path: "aiohttp/connector.py", text: "def _wrap_create_connection():\n    pass\n" }],
      commits: [
        { sha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", date: "2025-02-20T19:07:07Z", message: "AT_CUTOFF" },
        { sha: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", date: "2024-01-01T00:00:00Z", message: "BEFORE" },
      ],
      issues: [
        { number: 9, title: "late", created_at: "2025-03-01T00:00:00Z", body: "AFTER_ISSUE" },
        { number: 8, title: "early", created_at: "2024-01-01T00:00:00Z", body: "BEFORE_ISSUE" },
      ],
    },
    60_000,
  );
  const user = built.messages[1]?.content ?? "";
  assert.equal(built.label, "github-api-slice");
  assert.equal(built.full_tree, false);
  assert.equal(built.token_count_method, "chars_div_4");
  assert.ok(built.tokens.total > 0);
  assert.ok(built.tokens.total <= built.tokens.budget);
  assert.match(user, /github-api-slice/);
  assert.match(user, /BEFORE/);
  assert.match(user, /BEFORE_ISSUE/);
  assert.doesNotMatch(user, /AT_CUTOFF/);
  assert.doesNotMatch(user, /AFTER_ISSUE/);
});

test("a tight slice budget keeps the diff and drops later sections", () => {
  const built = buildSlice(
    {
      ref: { owner: "aio-libs", repo: "aiohttp", number: 1 },
      htmlUrl: "https://github.com/aio-libs/aiohttp/pull/1",
      title: "t",
      body: "",
      baseSha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      cutoff: "2020-01-01T00:00:00Z",
      diff: "D".repeat(80),
      files: [{ path: "a.py", text: "F".repeat(400) }],
      commits: [{ sha: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", date: "2019-01-01T00:00:00Z", message: "C" }],
      issues: [],
    },
    20,
  );
  assert.ok(built.tokens.diff > 0);
  assert.equal(built.tokens.source, 0);
  assert.ok(built.tokens.total <= 20);
});

test("Savant request keeps temperature at 1 and reasoning enabled", () => {
  const body = buildSavantBody([{ role: "user", content: "hello" }]);
  assert.equal(body.model, SAVANT_MODEL);
  assert.equal(body.model, "subq-savant-1.4");
  assert.equal(body.temperature, SAVANT_TEMPERATURE);
  assert.equal(body.temperature, 1);
  assert.equal(body.reasoning_effort, "high");
  assert.equal("response_format" in body, false);
  assert.throws(() => readApiKey(null), /missing/);
  assert.throws(() => readApiKey("Bearer "), /invalid/);
  assert.throws(() => readApiKey("Bearer bad\nkey"), /invalid/);
  assert.equal(readApiKey("Bearer secret-key"), "secret-key");
  const parsed = parsePredictionJson('note {"will_regress": false, "severity": "none"} trailing');
  assert.equal(parsed.will_regress, false);
});

test("GitHub fetches refuse other hosts and redirects", async () => {
  let calls = 0;
  await assert.rejects(
    githubGet(async () => {
      calls += 1;
      return new Response(null, { status: 200 });
    }, "https://example.com/repos/a/b"),
    /non-GitHub/,
  );
  assert.equal(calls, 0);
  await assert.rejects(
    githubGet(async () => new Response(null, { status: 302, headers: { location: "https://example.com" } }), "https://api.github.com/repos/a/b"),
    /redirect/,
  );
});

test("authored fixture scoreboard stays labeled and is not the published run", () => {
  const scoreboard = JSON.parse(readFileSync("cached/fixture/scoreboard.json", "utf8")) as {
    provenance: string;
    model: string | null;
    note: string;
  };
  assert.equal(scoreboard.provenance, "authored-fixture");
  assert.equal(scoreboard.model, null);
  assert.match(scoreboard.note, /not outputs from subq-savant-1.4/);
});

test("slice fetch reads file bodies from raw.githubusercontent.com and scopes the token to the API", async () => {
  const seen: Array<{ url: string; auth: string | null }> = [];
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200 });
  const mock = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const headers = new Headers(init?.headers);
    seen.push({ url, auth: headers.get("authorization") });
    if (url.startsWith("https://raw.githubusercontent.com/o/r/abc123/src/a%20b.py")) {
      return new Response("print('hi')\n", { status: 200 });
    }
    if (url.endsWith("/pulls/7") && headers.get("accept") === "application/vnd.github.diff") {
      return new Response("diff --git a/src/a b.py b/src/a b.py\n", { status: 200 });
    }
    if (url.endsWith("/pulls/7")) {
      return json({
        html_url: "https://github.com/o/r/pull/7",
        title: "t",
        body: "b",
        merged_at: "2025-01-02T00:00:00Z",
        created_at: "2025-01-01T00:00:00Z",
        base: { sha: "abc123" },
      });
    }
    if (url.includes("/pulls/7/files")) {
      return json([{ filename: "src/a b.py", status: "modified" }]);
    }
    if (url.includes("/commits?")) {
      return json([{ sha: "abc123", commit: { message: "m", committer: { date: "2024-12-31T00:00:00Z" } } }]);
    }
    if (url.includes("/search/issues")) {
      return json({ items: [] });
    }
    return new Response("unexpected", { status: 500 });
  }) as typeof fetch;
  const slice = await fetchGithubSlice("https://github.com/o/r/pull/7", mock, "ghp_dummy");
  assert.ok(slice.tokens.total > 0);
  const raw = seen.filter((c) => c.url.startsWith("https://raw.githubusercontent.com/"));
  const api = seen.filter((c) => c.url.startsWith("https://api.github.com/"));
  assert.equal(raw.length, 1);
  assert.equal(api.length, 5);
  assert.ok(raw.every((c) => c.auth === null));
  assert.ok(api.every((c) => c.auth === "Bearer ghp_dummy"));
  assert.ok(!seen.some((c) => c.url.includes("/contents/")));
});

test("GitHub 403 and 429 become a rate limit error with guidance", async () => {
  for (const status of [403, 429]) {
    await assert.rejects(
      githubGet(async () => new Response(null, { status }), "https://api.github.com/repos/a/b"),
      (error: unknown) =>
        error instanceof GithubRateLimitError && /rate limit reached .*GitHub token/.test(error.message),
    );
  }
  await assert.rejects(
    githubGet(async () => new Response(null, { status: 500 }), "https://api.github.com/repos/a/b"),
    /HTTP 500/,
  );
});
