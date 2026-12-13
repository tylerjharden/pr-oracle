import { BudgetBar } from "@/components/budget-bar";
import { loadMeasurement, loadPublished } from "@/lib/benchmark";
import { formatTokens } from "@/lib/format";

export default function BudgetPage() {
  const { scoreboard } = loadPublished();
  const measurement = loadMeasurement();
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h1 className="text-3xl font-semibold tracking-tight">Context budget</h1>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
          Savant 1.4 accepts 4,000,000 tokens. The packer keeps the content under{" "}
          {formatTokens(scoreboard.content_budget)} and counts with tiktoken o200k_base. The bar is a local
          pack of one aiohttp parent commit. It is not the authored fixture scoreboard.
        </p>
      </section>
      {measurement ? (
        <section className="flex flex-col gap-4 rounded-md border border-border bg-card p-4">
          <header className="flex flex-col gap-1">
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {measurement.provenance} · {measurement.encoding}
            </p>
            <h2 className="text-lg font-semibold">
              {measurement.repo} {measurement.case_id.replace("aiohttp-", "#")}
            </h2>
            <p className="font-mono text-xs text-muted-foreground">
              base {measurement.base_sha.slice(0, 12)} · cutoff {measurement.cutoff}
            </p>
          </header>
          <BudgetBar
            windowTokens={measurement.report.window}
            segments={[
              { key: "source", label: "Source", tokens: measurement.report.source, className: "bg-foreground/80" },
              { key: "commits", label: "Commits", tokens: measurement.report.commits, className: "bg-rag-bar" },
              { key: "issues", label: "Issues", tokens: measurement.report.issues, className: "bg-oracle-bar" },
              { key: "diff", label: "Diff", tokens: measurement.report.diff, className: "bg-diff" },
            ]}
          />
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <Stat label="Files kept" value={measurement.report.files_included} />
            <Stat label="Files omitted" value={measurement.report.files_omitted} />
            <Stat label="Commits kept" value={measurement.report.commits_included} />
            <Stat label="Issues kept" value={measurement.report.issues_included} />
          </dl>
          <p className="text-sm leading-6 text-muted-foreground">{measurement.note}</p>
        </section>
      ) : (
        <p className="rounded-md border border-border bg-card p-4 text-sm leading-6">
          No local pack measurement is in cached/measurements yet. Run pr-oracle pack against a full aiohttp
          clone and write the summary there.
        </p>
      )}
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
