import { AnalyzeForm } from "@/components/analyze-form";

export default function AnalyzePage() {
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <section className="flex flex-col gap-3">
        <h1 className="text-3xl font-semibold tracking-tight">Live check</h1>
        <p className="text-sm leading-6 text-muted-foreground">
          This page asks Savant 1.4 about a public GitHub pull request. The request carries a GitHub API
          slice of the diff, a few touched files, recent parent commits, and a few issues. It does not pack
          the full tree. The key stays in this page&apos;s memory and leaves only as the Authorization header
          of the request you send.
        </p>
      </section>
      <AnalyzeForm />
    </div>
  );
}
