"use client";

import { useState, type FormEvent } from "react";

import { BudgetBar } from "@/components/budget-bar";
import { Button } from "@/components/ui/button";

type SliceTokens = {
  source: number;
  commits: number;
  issues: number;
  diff: number;
  total: number;
  budget: number;
};

type AnalyzeResponse = {
  slice: {
    label: "github-api-slice";
    full_tree: false;
    token_count_method: "chars_div_4";
    tokens: SliceTokens;
  };
  prediction: {
    will_regress?: boolean;
    severity?: string;
    failure_mode?: string;
    invariant?: string;
    repro?: string;
    implicated?: Array<{ path?: string; symbol?: string | null }>;
  };
};

export function AnalyzeForm() {
  const [url, setUrl] = useState("https://github.com/aio-libs/aiohttp/pull/10464");
  const [key, setKey] = useState("");
  const [githubToken, setGithubToken] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError("");
    setResult(null);
    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${key}`,
      };
      if (githubToken.trim()) {
        headers["X-GitHub-Token"] = githubToken.trim();
      }
      const response = await fetch("/api/analyze", {
        method: "POST",
        headers,
        body: JSON.stringify({ url }),
      });
      const payload = (await response.json()) as AnalyzeResponse & { error?: string };
      if (!response.ok) {
        setError(payload.error ?? "The request failed.");
        return;
      }
      setResult(payload);
    } catch {
      setError("The request failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <form className="flex flex-col gap-3" onSubmit={onSubmit}>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          Public pull request URL
          <input
            className="h-9 rounded-md border border-border bg-card px-3 text-sm text-foreground"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            inputMode="url"
            autoComplete="off"
            required
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          SubQ API key, sent with this request and not stored
          <input
            className="h-9 rounded-md border border-border bg-card px-3 font-mono text-sm text-foreground"
            value={key}
            onChange={(event) => setKey(event.target.value)}
            type="password"
            autoComplete="off"
            required
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          GitHub token (optional, avoids shared rate limits). Public repo read access is enough. Sent with this request and not stored
          <input
            className="h-9 rounded-md border border-border bg-card px-3 font-mono text-sm text-foreground"
            value={githubToken}
            onChange={(event) => setGithubToken(event.target.value)}
            type="password"
            autoComplete="off"
          />
        </label>
        <div>
          <Button type="submit" disabled={pending}>
            {pending ? "Asking Savant" : "Run live check"}
          </Button>
        </div>
      </form>
      {error ? <p className="text-sm text-foreground">{error}</p> : null}
      {result ? (
        <section className="flex flex-col gap-4 rounded-md border border-border bg-card p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            {result.slice.label} · token counts are {result.slice.token_count_method}
          </p>
          <BudgetBar
            windowTokens={result.slice.tokens.budget}
            segments={[
              { key: "source", label: "Files", tokens: result.slice.tokens.source, className: "bg-foreground/80" },
              { key: "commits", label: "Commits", tokens: result.slice.tokens.commits, className: "bg-rag-bar" },
              { key: "issues", label: "Issues", tokens: result.slice.tokens.issues, className: "bg-oracle-bar" },
              { key: "diff", label: "Diff", tokens: result.slice.tokens.diff, className: "bg-diff" },
            ]}
          />
          <div className="text-sm leading-6">
            <p className="font-medium">
              {result.prediction.will_regress ? `Regression, ${result.prediction.severity ?? "unspecified"}` : "No regression called"}
            </p>
            <p>{result.prediction.failure_mode}</p>
            <p className="text-xs text-muted-foreground">{result.prediction.invariant}</p>
            <p className="mt-2 text-xs">{result.prediction.repro}</p>
          </div>
        </section>
      ) : null}
    </div>
  );
}
