"use client";

import { useMemo, useState } from "react";

import { DiffView } from "@/components/diff-view";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MODE_ORDER, modeLabel, type ModeKey, type PredictionView, type ReplayCase } from "@/lib/format";

export function ReplayInspector({ cases, initialId }: { cases: ReplayCase[]; initialId?: string }) {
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
                #{item.pr_number} {item.title}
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
                #{item.pr_number}
              </button>
            </li>
          ))}
        </ul>
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <header className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={selected.kind === "regression" ? "regression" : "control"}>{selected.kind}</Badge>
              <a className="text-sm underline underline-offset-4" href={selected.html_url}>
                aiohttp #{selected.pr_number}
              </a>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight">{selected.title}</h1>
            <p className="font-mono text-xs text-muted-foreground">
              base {selected.base_sha.slice(0, 12)} · merged {selected.merged_at}
            </p>
          </header>
          <section className="min-w-0">
            <h2 className="mb-2 text-sm font-medium">Candidate diff</h2>
            <DiffView diff={selected.diff} />
          </section>
          <section className="min-w-0">
            <h2 className="mb-2 text-sm font-medium">Predictions</h2>
            <div className="hidden gap-3 md:grid md:grid-cols-3">
              {MODE_ORDER.map((mode) => (
                <PredictionCard key={mode} mode={mode} prediction={selected.predictions[mode]} />
              ))}
            </div>
            <div className="md:hidden">
              <Tabs defaultValue="full_context">
                <TabsList>
                  {MODE_ORDER.map((mode) => (
                    <TabsTrigger key={mode} value={mode}>
                      {modeLabel(mode)}
                    </TabsTrigger>
                  ))}
                </TabsList>
                {MODE_ORDER.map((mode) => (
                  <TabsContent key={mode} value={mode}>
                    <PredictionCard mode={mode} prediction={selected.predictions[mode]} />
                  </TabsContent>
                ))}
              </Tabs>
            </div>
          </section>
          <section className="rounded-md border border-border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-medium">Ground truth</h2>
              <Button type="button" variant="outline" size="sm" onClick={() => setRevealed((value) => !value)}>
                {revealed ? "Hide revert" : "Show revert and issue"}
              </Button>
            </div>
            {revealed ? <GroundTruth item={selected} /> : null}
          </section>
        </div>
      </div>
    </div>
  );
}

function PredictionCard({ mode, prediction }: { mode: ModeKey; prediction: PredictionView | undefined }) {
  const tone = mode === "diff_only" ? "bg-diff" : mode === "rag" ? "bg-rag" : "bg-oracle";
  return (
    <article className={`rounded-md border border-border p-3 ${tone}`}>
      <header className="mb-2 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-foreground">{modeLabel(mode)}</h3>
        <span className="font-mono text-xs text-foreground">
          {prediction ? (prediction.will_regress ? prediction.severity : "clear") : "missing"}
        </span>
      </header>
      {prediction ? (
        <div className="flex flex-col gap-2 text-sm leading-6 text-foreground">
          <p>{prediction.failure_mode}</p>
          <p className="text-xs">{prediction.invariant}</p>
          <ul className="font-mono text-xs">
            {prediction.implicated.map((item) => (
              <li key={`${item.path}:${item.symbol ?? ""}`}>
                {item.path}
                {item.symbol ? ` · ${item.symbol}` : ""}
              </li>
            ))}
          </ul>
          {prediction.repro ? <p className="text-xs">{prediction.repro}</p> : null}
        </div>
      ) : (
        <p className="text-sm text-foreground">No prediction in the cache.</p>
      )}
    </article>
  );
}

function GroundTruth({ item }: { item: ReplayCase }) {
  if (!item.ground_truth) {
    return (
      <p className="mt-3 text-sm leading-6 text-muted-foreground">
        Control case. No later pull request title contains Revert and this number, checked with the catalog
        retrieval date. That is a right-censored observation, not a promise the change can never regress.
      </p>
    );
  }
  const truth = item.ground_truth;
  return (
    <div className="mt-3 flex flex-col gap-2 text-sm leading-6">
      <p>{truth.failure_mode}</p>
      <p className="text-xs text-muted-foreground">{truth.invariant}</p>
      <p>
        <a className="underline underline-offset-4" href={truth.revert_url}>
          Revert #{truth.revert_pr}
        </a>
        <span className="font-mono text-xs text-muted-foreground"> {truth.revert_sha.slice(0, 12)}</span>
      </p>
      {truth.bug_issue_url ? (
        <p>
          <a className="underline underline-offset-4" href={truth.bug_issue_url}>
            Issue #{truth.bug_issue}: {truth.bug_issue_title}
          </a>
        </p>
      ) : (
        <p className="text-xs text-muted-foreground">No separate post-merge bug issue.</p>
      )}
    </div>
  );
}
