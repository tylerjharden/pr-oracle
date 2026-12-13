"use client";

import { useState } from "react";

import { BudgetBar } from "@/components/budget-bar";
import { formatTokens } from "@/lib/format";
import { WINDOW_TOKENS, type LivePack } from "@/lib/liveView";

export function PackExplorer({ packs }: { packs: LivePack[] }) {
  const largest = packs.reduce((best, pack) => (pack.total > best.total ? pack : best), packs[0]);
  const [pr, setPr] = useState(largest?.pr ?? 0);
  const selected = packs.find((pack) => pack.pr === pr) ?? largest;
  if (!selected) {
    return <p className="text-sm text-muted-foreground">No packs in the cache.</p>;
  }
  return (
    <div className="flex flex-col gap-4">
      <label className="flex max-w-xl flex-col gap-1 text-xs text-muted-foreground">
        Pack
        <select
          className="h-9 rounded-md border border-border bg-card px-2 text-sm text-foreground"
          value={selected.pr}
          onChange={(event) => setPr(Number(event.target.value))}
        >
          {packs.map((pack) => (
            <option key={pack.pr} value={pack.pr}>
              #{pack.pr} {pack.title}
            </option>
          ))}
        </select>
      </label>
      <section className="rounded-md border border-border bg-card p-4">
        <header className="mb-3 flex flex-col gap-1">
          <h2 className="text-lg font-semibold">#{selected.pr}</h2>
          <p className="text-sm text-muted-foreground">{selected.title}</p>
        </header>
        <BudgetBar
          windowTokens={WINDOW_TOKENS}
          segments={[
            { key: "source", label: "Source", tokens: selected.source, className: "bg-foreground/80" },
            { key: "commits", label: "Commits", tokens: selected.commits, className: "bg-rag-bar" },
            { key: "issues", label: "Issues", tokens: selected.issues, className: "bg-oracle-bar" },
            { key: "framing", label: "Framing", tokens: selected.framing, className: "bg-diff" },
          ]}
        />
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <Stat label="Files" value={selected.files} />
          <Stat label="Commits" value={selected.commitCount} />
          <Stat label="Issues" value={selected.issueCount} />
          <Stat label="Full-context prompt" value={selected.fullPromptTokens} />
        </dl>
      </section>
      <ul className="flex flex-col gap-2 md:hidden">
        {packs.map((pack) => (
          <li key={pack.pr}>
            <button
              type="button"
              className="flex w-full flex-col gap-1 rounded-md border border-border bg-card p-3 text-left"
              onClick={() => setPr(pack.pr)}
            >
              <span className="text-sm font-medium">#{pack.pr}</span>
              <span className="text-xs text-muted-foreground">{pack.title}</span>
              <span className="font-mono text-xs">
                pack {formatTokens(pack.total)} · prompt {formatTokens(pack.fullPromptTokens)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="hidden max-w-full overflow-x-auto md:block">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-xs text-muted-foreground">
              <th className="py-2 pr-3 font-medium">PR</th>
              <th className="py-2 pr-3 font-medium">Source</th>
              <th className="py-2 pr-3 font-medium">Commits</th>
              <th className="py-2 pr-3 font-medium">Issues</th>
              <th className="py-2 pr-3 font-medium">Pack</th>
              <th className="py-2 pr-3 font-medium">Prompt</th>
            </tr>
          </thead>
          <tbody>
            {packs.map((pack) => (
              <tr key={pack.pr} className="border-b border-border">
                <td className="py-2 pr-3">
                  <button type="button" className="underline underline-offset-4" onClick={() => setPr(pack.pr)}>
                    #{pack.pr}
                  </button>
                </td>
                <td className="py-2 pr-3 font-mono text-xs">{formatTokens(pack.source)}</td>
                <td className="py-2 pr-3 font-mono text-xs">{formatTokens(pack.commits)}</td>
                <td className="py-2 pr-3 font-mono text-xs">{formatTokens(pack.issues)}</td>
                <td className="py-2 pr-3 font-mono text-xs">{formatTokens(pack.total)}</td>
                <td className="py-2 pr-3 font-mono text-xs">{formatTokens(pack.fullPromptTokens)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono text-sm">{formatTokens(value)}</dd>
    </div>
  );
}
