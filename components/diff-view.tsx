export function DiffView({ diff }: { diff: string }) {
  const lines = diff.split("\n");
  return (
    <pre className="max-h-[32rem] overflow-auto rounded-md border border-border bg-card p-3 font-mono text-xs leading-5">
      {lines.map((line, index) => {
        let tone = "";
        if (line.startsWith("+") && !line.startsWith("+++")) {
          tone = "bg-added";
        } else if (line.startsWith("-") && !line.startsWith("---")) {
          tone = "bg-diff";
        } else if (line.startsWith("@@") || line.startsWith("diff ") || line.startsWith("index ")) {
          tone = "text-muted-foreground";
        }
        return (
          <span key={`${index}-${line.slice(0, 12)}`} className={`block px-1 ${tone}`}>
            {line.length > 0 ? line : " "}
          </span>
        );
      })}
    </pre>
  );
}
