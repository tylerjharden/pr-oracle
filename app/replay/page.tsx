import { ReplayInspector } from "@/components/replay-inspector";
import { loadPublished } from "@/lib/benchmark";

export default async function ReplayPage({
  searchParams,
}: {
  searchParams: Promise<{ case?: string }>;
}) {
  const params = await searchParams;
  const view = loadPublished();
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm leading-6 text-muted-foreground">{view.note}</p>
      <ReplayInspector cases={view.cases} initialId={params.case} />
    </div>
  );
}
