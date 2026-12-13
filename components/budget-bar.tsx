import { formatTokens } from "@/lib/format";

export type BudgetSegment = {
  key: string;
  label: string;
  tokens: number;
  className: string;
};

export function BudgetBar({
  windowTokens,
  segments,
}: {
  windowTokens: number;
  segments: BudgetSegment[];
}) {
  const used = segments.reduce((sum, segment) => sum + segment.tokens, 0);
  const headroom = Math.max(windowTokens - used, 0);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex h-8 w-full overflow-hidden rounded-md border border-border" role="img" aria-label="Token budget">
        {segments.map((segment) =>
          segment.tokens > 0 ? (
            <div
              key={segment.key}
              className={segment.className}
              style={{ width: `${(segment.tokens / windowTokens) * 100}%` }}
              title={`${segment.label}: ${formatTokens(segment.tokens)}`}
            />
          ) : null,
        )}
        <div className="min-w-0 flex-1 bg-muted" title={`Headroom: ${formatTokens(headroom)}`} />
      </div>
      <ul className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
        {segments.map((segment) => (
          <li key={segment.key} className="flex items-center gap-2">
            <span className={`inline-block h-3 w-3 rounded-sm ${segment.className}`} />
            <span>
              {segment.label}{" "}
              <span className="font-mono text-muted-foreground">{formatTokens(segment.tokens)}</span>
            </span>
          </li>
        ))}
        <li className="flex items-center gap-2">
          <span className="inline-block h-3 w-3 rounded-sm bg-muted" />
          <span>
            Headroom <span className="font-mono text-muted-foreground">{formatTokens(headroom)}</span>
          </span>
        </li>
      </ul>
    </div>
  );
}
