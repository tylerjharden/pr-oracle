import { fetchGithubSlice, GithubRateLimitError } from "@/lib/fetchSlice";
import { buildSavantBody, parsePredictionJson, readApiKey, redactKey, SAVANT_URL } from "@/lib/savantRequest";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function fail(status: number, error: string) {
  return Response.json({ error }, { status });
}

export async function POST(request: Request) {
  let key: string;
  try {
    key = readApiKey(request.headers.get("authorization"));
  } catch (error) {
    const message = error instanceof Error ? error.message : "missing API key";
    return fail(401, message);
  }
  const githubToken = (request.headers.get("x-github-token") ?? "").trim();
  if (githubToken && !/^[\x21-\x7e]+$/.test(githubToken)) {
    return fail(400, "invalid GitHub token");
  }
  let url = "";
  try {
    const body = (await request.json()) as { url?: unknown };
    if (typeof body.url !== "string") {
      return fail(400, "url is required");
    }
    url = body.url;
  } catch {
    return fail(400, "url is required");
  }
  try {
    const slice = await fetchGithubSlice(url, fetch, githubToken || undefined);
    const payload = buildSavantBody(slice.messages);
    const response = await fetch(SAVANT_URL, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${key}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      redirect: "manual",
    });
    const raw = await response.text();
    const safe = redactKey(raw, key).slice(0, 500);
    if (response.status >= 300 && response.status < 400) {
      return fail(502, "Savant redirected the request");
    }
    if (!response.ok) {
      return fail(502, `Savant returned HTTP ${response.status}: ${safe}`);
    }
    const parsed = JSON.parse(raw) as { choices?: Array<{ message?: { content?: unknown } }> };
    const content = parsed.choices?.[0]?.message?.content;
    if (typeof content !== "string" || !content.trim()) {
      return fail(502, "Savant returned an empty completion");
    }
    const prediction = parsePredictionJson(content);
    return Response.json({
      slice: {
        label: slice.label,
        full_tree: slice.full_tree,
        token_count_method: slice.token_count_method,
        tokens: slice.tokens,
      },
      prediction,
    });
  } catch (error) {
    const message =
      error instanceof Error ? redactKey(redactKey(error.message, key), githubToken) : "analysis failed";
    if (error instanceof GithubRateLimitError) {
      return fail(429, message);
    }
    const status = message.startsWith("not a GitHub") ? 400 : 502;
    return fail(status, message);
  }
}
