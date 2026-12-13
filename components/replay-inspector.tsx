"use client";

import { useMemo, useState } from "react";

import { DiffView } from "@/components/diff-view";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTokens } from "@/lib/format";
import { LIVE_MODES, liveModeLabel, type LiveCase, type LiveCaseMode, type LiveMode } from "@/lib/liveView";

export function ReplayInspector({ cases, initialId }: { cases: LiveCase[]; initialId?: string }) {
  const first = cases.find((item) => item.id === initialId) ?? cases[0];
  const [caseId, setCaseId] = useState(first?.id ?? "");
  const [revealed, setRevealed] = useState(false);
  const selected = useMemo(() => cases.find((item) => item.id === caseId) ?? cases[0], [cases, caseId]);

  if (!selected) {
    return <p className="text-sm text-muted-foreground">No cases in the cache.</p>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 lg:flex-row">
        <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-muted-foreground lg:hidden">
          Case
          <select
            className="h-9 rounded-md border border-border bg-card px-2 text-sm text-foreground"
            value={selected.id}
            onChange={(event) => {
              setCaseId(event.target.value);
              setRevealed(false);
            }}
          >
            {cases.map((item) => (
              <option key={item.id} value={item.id}>
                #{item.pr} {item.title}
              </option>
            ))}
          </select>
        </label>
        <ul className="hidden w-56 shrink-0 flex-col gap-1 lg:flex">
          {cases.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={`w-full rounded-md px-2 py-1.5 text-left text-sm ${
                  item.id === selected.id ? "bg-muted text-foreground" : "text-muted-foreground"
                }`}
                onClick={() => {
                  setCaseId(item.id);
                  setRevealed(false);
                }}
              >
                #{item.pr} {item.kind === "control" ? "control" : "reverted"}
              </button>
            </li>
          ))}
        </ul>
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <header className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={selected.kind === "regression" ? "regression" : "control"}>{selected.kind}</Badge>
              <a className="text-sm underline underline-offset-4" href={selected.htmlUrl}>
                aiohttp #{selected.pr}
              </a>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight">{selected.title}</h1>
            <p className="break-all font-mono text-xs text-muted-foreground">
              base {selected.baseSha.slice(0, 12)} · merged {selected.mergedAt}
            </p>
          </header>
          <section className="min-w-0">
            <h2 className="mb-2 text-sm font-medium">Candidate diff</h2>
            <DiffView diff={selected.diff} />
          </section>
          <section className="min-w-0">
            <h2 className="mb-2 text-sm font-medium">Predictions</h2>
            <div className="hidden gap-3 md:grid md:grid-cols-3">
              {LIVE_MODES.map((mode) => (
                <PredictionCard key={mode} mode={mode} call={selected.byMode[mode]} />
              ))}
            </div>
            <div className="md:hidden">
              <Tabs defaultValue="full_context">
                <TabsList className="flex h-auto w-full flex-wrap">
                  {LIVE_MODES.map((mode) => (
                    <TabsTrigger key={mode} value={mode}>
                      {liveModeLabel(mode)}
                    </TabsTrigger>
                  ))}
                </TabsList>
                {LIVE_MODES.map((mode) => (
                  <TabsContent key={mode} value={mode}>
                    <PredictionCard mode={mode} call={selected.byMode[mode]} />
                  </TabsContent>
                ))}
              </Tabs>
            </div>
          </section>
          <section className="rounded-md border border-border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-medium">Ground truth</h2>
              <Button type="button" variant="outline" size="sm" onClick={() => setRevealed((value) => !value)}>
                {revealed ? "Hide ground truth" : "Show ground truth"}
              </Button>
            </div>
            {revealed ? <GroundTruth item={selected} /> : null}
          </section>
        </div>
      </div>
    </div>
  );
}

function PredictionCard({ mode, call }: { mode: LiveMode; call: LiveCaseMode }) {
  const tone = cardTone(mode);
  return (
    <article className={`min-w-0 rounded-md border border-border p-3 ${tone}`}>
      <header className="mb-2 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-foreground">{liveModeLabel(mode)}</h3>
        <span className="font-mono text-xs text-foreground">
          {call.flag ? "flagged" : "no"} {call.confidence.toFixed(2)}
        </span>
      </header>
      <p className="text-sm leading-6 break-words text-foreground">{call.failureMode}</p>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
        <div>
          <dt className="text-muted-foreground">Severity</dt>
          <dd className="font-mono">{call.severity}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Prompt tokens</dt>
          <dd className="font-mono">{formatTokens(call.promptTokens)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">File hit</dt>
          <dd className="font-mono">{call.fileHit == null ? "n/a" : call.fileHit ? "yes" : "no"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Failure-mode match</dt>
          <dd className="font-mono">{call.failureModeMatch == null ? "n/a" : call.failureModeMatch.toFixed(3)}</dd>
        </div>
      </dl>
    </article>
  );
}

function cardTone(mode: LiveMode): string {
  switch (mode) {
    case "diff_only":
      return "bg-diff";
    case "rag_top_k":
      return "bg-rag";
    case "full_context":
      return "bg-oracle";
    default: {
      const neverMode: never = mode;
      return neverMode;
    }
  }
}

function GroundTruth({ item }: { item: LiveCase }) {
  return (
    <div className="mt-3 flex flex-col gap-2 text-sm leading-6">
      <p>{item.groundTruthReason}</p>
      {item.implicatedFiles.length > 0 ? (
        <ul className="font-mono text-xs">
          {item.implicatedFiles.map((file) => (
            <li key={file}>{file}</li>
          ))}
        </ul>
      ) : null}
      {item.revertPr != null ? (
        <p>
          <a className="underline underline-offset-4" href={`https://github.com/aio-libs/aiohttp/pull/${item.revertPr}`}>
            Revert #{item.revertPr}
          </a>
          {item.revertCommit ? <span className="font-mono text-xs text-muted-foreground"> {item.revertCommit}</span> : null}
        </p>
      ) : (
        <p className="text-xs text-muted-foreground">No revert is recorded for this pull request.</p>
      )}
      {item.linkedIssues.length > 0 ? (
        <ul>
          {item.linkedIssues.map((issue) => (
            <li key={issue}>
              <a className="underline underline-offset-4" href={`https://github.com/aio-libs/aiohttp/issues/${issue}`}>
                Issue #{issue}
              </a>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">No linked issue is recorded.</p>
      )}
    </div>
  );
}
