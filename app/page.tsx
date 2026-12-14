import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { loadPublished } from "@/lib/benchmark";
import { formatRate, formatTokens } from "@/lib/format";
import { loadHeldOut } from "@/lib/heldOut";
import {
  LIVE_MODES,
  liveModeLabel,
  type FindingKind,
  type LiveCase,
  type LiveFinding,
  type LiveMode,
} from "@/lib/liveView";

export default function ScoreboardPage() {
  const view = loadPublished();
  const heldOut = loadHeldOut();
  const fileMiss = view.cases.find(
    (item) => item.kind === "regression" && item.byMode.full_context.fileHit === false,
  );
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          {view.repo} · {view.model} · temperature {view.temperature}
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">Will this pull request be reverted?</h1>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
          Twelve aiohttp pull requests, eight later reverted and four controls. Diff only saw the diff and
          the pull request body. RAG top-20 retrieved files, commits, and issues. Full context received the pack
          at the parent commit. The yes/no rate below is the <span className="font-mono">will_regress</span>{" "}
          flag. {view.casesN * LIVE_MODES.length} completions returned, and none failed.
        </p>
      </section>
      <aside className="rounded-md border border-border bg-card px-4 py-3 text-sm leading-6">
        <Badge className="mr-2 align-middle">Savant 1.4</Badge>
        {view.note}
      </aside>
      <div className="grid gap-3 md:grid-cols-3">
        {LIVE_MODES.map((mode) => (
          <ModeCard key={mode} mode={mode} view={view} />
        ))}
      </div>
      <HeldOut heldOut={heldOut} />
      <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
        A failure-mode match is a judge score of at least 0.5 against the recorded cause. It does not require
        the flag to be true. Full context matches {view.modes.full_context.failureModeMatches} of{" "}
        {view.revertedN}. Diff only and RAG top-20 each match {view.modes.diff_only.failureModeMatches} of{" "}
        {view.revertedN}. Flagged and matched is {view.modes.full_context.caughtWithCorrectRootCause} of{" "}
        {view.revertedN} for every mode. File hit on the reverted pull requests is{" "}
        {view.modes.diff_only.fileHits}/{view.revertedN} for diff only, {view.modes.rag_top_k.fileHits}/
        {view.revertedN} for RAG top-20, and {view.modes.full_context.fileHits}/{view.revertedN} for full
        context
        {fileMiss ? ` (the miss is #${fileMiss.pr})` : ""}. Full-context prompts total{" "}
        {formatTokens(view.fullPromptTokensTotal)} tokens, mean {formatTokens(view.fullPromptTokensMean)}. The
        largest pack is {formatTokens(view.packTokensMax)} tokens (#{view.packTokensMaxPr}). The largest
        full-context prompt is {formatTokens(view.fullPromptTokensMax)} tokens (#{view.fullPromptTokensMaxPr}).
      </p>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Where the flag and the failure text disagree</h2>
        {view.findings.map((finding) => (
          <FindingCard key={`${finding.kind}-${finding.pr}`} finding={finding} meanPrompt={view.fullPromptTokensMean} packMax={view.packTokensMax} />
        ))}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">How the scores were counted</h2>
        <ul className="flex list-disc flex-col gap-2 pl-5 text-sm leading-6 text-muted-foreground">
          {view.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Cases</h2>
        <ul className="flex flex-col gap-3 md:hidden">
          {view.cases.map((item) => (
            <CaseCard key={item.id} item={item} />
          ))}
        </ul>
        <div className="hidden overflow-x-auto md:block">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="py-2 pr-3 font-medium">Case</th>
                <th className="py-2 pr-3 font-medium">Kind</th>
                {LIVE_MODES.map((mode) => (
                  <th key={mode} className="py-2 pr-3 font-medium">
                    {liveModeLabel(mode)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {view.cases.map((item) => (
                <tr key={item.id} className="border-b border-border">
                  <td className="py-2 pr-3">
                    <Link href={`/replay?case=${item.id}`} className="underline underline-offset-4">
                      #{item.pr}
                    </Link>
                  </td>
                  <td className="py-2 pr-3">
                    <Badge variant={item.kind === "regression" ? "regression" : "control"}>{item.kind}</Badge>
                  </td>
                  {LIVE_MODES.map((mode) => (
                    <td key={mode} className="py-2 pr-3 font-mono text-xs">
                      {verdict(item, mode)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function HeldOut({ heldOut }: { heldOut: ReturnType<typeof loadHeldOut> }) {
  return (
    <article id="held-out" className="rounded-md border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Held-out evaluation</h2>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
        Locked v4 prompt, one run, twenty reverted pull requests and twenty controls. At the locked
        threshold of <span className="font-mono">{heldOut.thresholdLabel}</span>, recall was{" "}
        <span className="font-mono">{heldOut.recallLabel}</span> and the false positive rate was{" "}
        <span className="font-mono">{heldOut.fprLabel}</span>. AUC was{" "}
        <span className="font-mono">{heldOut.aucLabel}</span>. The primary hypothesis matched the
        recorded revert reason in <span className="font-mono">{heldOut.primaryMatchLabel}</span> cases.
      </p>
    </article>
  );
}

function ModeCard({ mode, view }: { mode: LiveMode; view: ReturnType<typeof loadPublished> }) {
  const row = view.modes[mode];
  return (
    <article className="rounded-md border border-border bg-card p-4">
      <h2 className="text-sm font-medium">{liveModeLabel(mode)}</h2>
      <p className="mt-2 font-mono text-3xl tracking-tight">
        {row.revertedFlagged}/{row.revertedN}
      </p>
      <p className="text-sm text-muted-foreground">reverted pull requests flagged</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
        <Stat label="Recall" value={formatRate(row.regressionRecall)} />
        <Stat label="Controls flagged" value={`${row.controlFlagged}/${row.controlN}`} />
        <Stat label="False positive rate" value={formatRate(row.falsePositiveRate)} />
        <Stat label="Failure-mode match" value={`${row.failureModeMatches}/${row.revertedN}`} />
        <Stat label="Flagged and matched" value={`${row.caughtWithCorrectRootCause}/${row.revertedN}`} />
        <Stat label="File hit" value={`${row.fileHits}/${row.revertedN}`} />
        <Stat label="Mean prompt tokens" value={formatTokens(row.promptTokensMean)} />
        <Stat label="Prompt tokens" value={formatTokens(row.promptTokensTotal)} />
      </dl>
    </article>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono text-sm">{value}</dd>
    </div>
  );
}

function FindingCard({
  finding,
  meanPrompt,
  packMax,
}: {
  finding: LiveFinding;
  meanPrompt: number;
  packMax: number;
}) {
  return (
    <article className="rounded-md border border-border bg-card p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{findingTitle(finding.kind)}</p>
      <h3 className="mt-1 text-base font-semibold">
        <Link href={`/replay?case=aiohttp-${finding.pr}`} className="underline underline-offset-4">
          #{finding.pr}
        </Link>{" "}
        {finding.title}
      </h3>
      <p className="mt-2 text-sm leading-6">
        Full context set will_regress {finding.fullFlag ? "true" : "false"} at confidence{" "}
        {finding.fullConfidence.toFixed(2)}. Judge match {finding.fullMatch.toFixed(3)}. Diff only{" "}
        {finding.diffFlag ? "flagged" : "did not flag"} it ({finding.diffConfidence.toFixed(2)}). RAG top-20{" "}
        {finding.ragFlag ? "flagged" : "did not flag"} it ({finding.ragConfidence.toFixed(2)}). Full-context
        prompt {formatTokens(finding.fullPromptTokens)} tokens.
      </p>
      {finding.kind === "text-without-flag" ? (
        <p className="mt-2 text-sm leading-6 text-muted-foreground">
          Mean full-context prompt size on this run is {formatTokens(meanPrompt)} tokens. The largest pack is{" "}
          {formatTokens(packMax)} tokens.
        </p>
      ) : null}
      <p className="mt-3 text-sm leading-6 break-words">{finding.fullText}</p>
      <p className="mt-3 text-sm leading-6 break-words text-muted-foreground">Ground truth. {finding.groundTruth}</p>
    </article>
  );
}

function findingTitle(kind: FindingKind): string {
  switch (kind) {
    case "full-context-only":
      return "Flagged only with the full pack";
    case "text-without-flag":
      return "Failure text matched, and the vote was no";
    default: {
      const neverKind: never = kind;
      return neverKind;
    }
  }
}

function CaseCard({ item }: { item: LiveCase }) {
  return (
    <li className="rounded-md border border-border bg-card p-3">
      <div className="flex items-center justify-between gap-3">
        <Link href={`/replay?case=${item.id}`} className="underline underline-offset-4">
          #{item.pr}
        </Link>
        <Badge variant={item.kind === "regression" ? "regression" : "control"}>{item.kind}</Badge>
      </div>
      <p className="mt-1 text-sm">{item.title}</p>
      <dl className="mt-2 flex flex-col gap-1 text-sm">
        {LIVE_MODES.map((mode) => (
          <div key={mode} className="flex items-baseline justify-between gap-3">
            <dt className="text-muted-foreground">{liveModeLabel(mode)}</dt>
            <dd className="font-mono text-xs">{verdict(item, mode)}</dd>
          </div>
        ))}
      </dl>
    </li>
  );
}

function verdict(item: LiveCase, mode: LiveMode): string {
  const call = item.byMode[mode];
  const confidence = call.confidence.toFixed(2);
  if (item.kind === "regression") {
    return call.flag ? `flagged ${confidence}` : `no ${confidence}`;
  }
  return call.flag ? `false positive ${confidence}` : `clear ${confidence}`;
}
