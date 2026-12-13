import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { loadPublished } from "@/lib/benchmark";
import { formatRate, MODE_ORDER, modeLabel, type ModeScore } from "@/lib/format";

const COLUMNS: Array<{ key: keyof ModeScore; label: string }> = [
  { key: "regression_recall", label: "Regression recall" },
  { key: "false_positive_rate", label: "False positive rate" },
  { key: "path_recall", label: "Path recall" },
  { key: "symbol_recall", label: "Symbol recall" },
  { key: "term_recall", label: "Term recall" },
  { key: "evidence_recall", label: "Evidence recall" },
  { key: "severity_match", label: "Severity match" },
];

export default function ScoreboardPage() {
  const { published, scoreboard } = loadPublished();
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          {scoreboard.repo}
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">Will this pull request be reverted?</h1>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
          The review sees the repository at the parent commit, the commits before that commit, and the
          issues opened before merge. Diff-only and BM25 top-K see a slice of the same records. The table
          is the rubric on those three views.
        </p>
      </section>
      <aside className="rounded-md border border-border bg-card px-4 py-3 text-sm leading-6">
        <Badge className="mr-2 align-middle">Fixture</Badge>
        {published.note}
      </aside>
      <div className="flex flex-col gap-3 md:hidden">
        {MODE_ORDER.map((mode) => {
          const row = scoreboard.modes[mode];
          return (
            <article key={mode} className="rounded-md border border-border bg-card p-3">
              <h2 className="text-sm font-medium">{modeLabel(mode)}</h2>
              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2">
                {COLUMNS.map((column) => (
                  <div key={column.key}>
                    <dt className="text-xs text-muted-foreground">{column.label}</dt>
                    <dd className="font-mono text-sm">{formatRate(row[column.key])}</dd>
                  </div>
                ))}
              </dl>
            </article>
          );
        })}
        <p className="text-xs text-muted-foreground">
          {scoreboard.modes.full_context.cases} aiohttp cases. Provenance {published.provenance}. Model{" "}
          {scoreboard.model ?? "null"}.
        </p>
      </div>
      <div className="hidden md:block">
      <Table>
        <TableCaption>
          {scoreboard.modes.full_context.cases} aiohttp cases. Provenance {published.provenance}. Model{" "}
          {scoreboard.model ?? "null"}.
        </TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>Mode</TableHead>
            {COLUMNS.map((column) => (
              <TableHead key={column.key}>{column.label}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {MODE_ORDER.map((mode) => {
            const row = scoreboard.modes[mode];
            return (
              <TableRow key={mode}>
                <TableCell className="font-medium">{modeLabel(mode)}</TableCell>
                {COLUMNS.map((column) => (
                  <TableCell key={column.key} className="font-mono text-xs">
                    {formatRate(row[column.key])}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      </div>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Cases</h2>
        <ul className="flex flex-col gap-3 md:hidden">
          {scoreboard.cases.map((item) => (
            <li key={item.id} className="rounded-md border border-border bg-card p-3">
              <div className="flex items-center justify-between gap-3">
                <Link href={`/replay?case=${item.id}`} className="underline underline-offset-4">
                  {item.id.replace("aiohttp-", "#")}
                </Link>
                <Badge variant={item.kind === "regression" ? "regression" : "control"}>{item.kind}</Badge>
              </div>
              <dl className="mt-2 flex flex-col gap-1 text-sm">
                {MODE_ORDER.map((mode) => (
                  <div key={mode} className="flex items-baseline justify-between gap-3">
                    <dt className="text-muted-foreground">{modeLabel(mode)}</dt>
                    <dd className="font-mono text-xs">{verdict(item.by_mode[mode]?.will_regress, item.kind)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
        <div className="hidden md:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Case</TableHead>
              <TableHead>Kind</TableHead>
              {MODE_ORDER.map((mode) => (
                <TableHead key={mode}>{modeLabel(mode)}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {scoreboard.cases.map((item) => (
              <TableRow key={item.id}>
                <TableCell>
                  <Link href={`/replay?case=${item.id}`} className="underline underline-offset-4">
                    {item.id.replace("aiohttp-", "#")}
                  </Link>
                </TableCell>
                <TableCell>
                  <Badge variant={item.kind === "regression" ? "regression" : "control"}>{item.kind}</Badge>
                </TableCell>
                {MODE_ORDER.map((mode) => (
                  <TableCell key={mode} className="font-mono text-xs">
                    {verdict(item.by_mode[mode]?.will_regress, item.kind)}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
        </div>
      </section>
    </div>
  );
}

function verdict(willRegress: boolean | undefined, kind: "regression" | "control"): string {
  if (willRegress == null) {
    return "missing";
  }
  if (kind === "regression") {
    return willRegress ? "caught" : "missed";
  }
  return willRegress ? "false positive" : "clear";
}
