import { PackExplorer } from "@/components/pack-explorer";
import { loadPublished } from "@/lib/benchmark";
import { formatTokens } from "@/lib/format";
import { WINDOW_TOKENS } from "@/lib/liveView";

export default function BudgetPage() {
  const view = loadPublished();
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h1 className="text-3xl font-semibold tracking-tight">Context budget</h1>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
          The window is {formatTokens(WINDOW_TOKENS)} tokens. Pack sizes are the counts in{" "}
          <span className="font-mono">context_packs_manifest.json</span>. Prompt tokens are the API usage on
          the full-context call. Mean full-context prompt {formatTokens(view.fullPromptTokensMean)}. Largest
          pack {formatTokens(view.packTokensMax)} (#{view.packTokensMaxPr}). Largest full-context prompt{" "}
          {formatTokens(view.fullPromptTokensMax)} (#{view.fullPromptTokensMaxPr}). Every manifest row records
          leakage_check PASS, and its newest commit and issue are before that pull request&apos;s merge time.
        </p>
      </section>
      <PackExplorer packs={view.packs} />
    </div>
  );
}
