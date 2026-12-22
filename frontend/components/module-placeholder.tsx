import { AppShell } from "@/components/app-shell";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function ModulePlaceholder({
  title,
  phase,
  summary,
  invariants,
}: {
  title: string;
  phase: string;
  summary: string;
  invariants: string[];
}) {
  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <Badge tone="neutral">Scheduled: {phase}</Badge>
        </div>
        <Card>
          <CardHeader>
            <CardTitle>Module Architecture &amp; Scope</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-[var(--text-secondary)]">
            <p>{summary}</p>
            <ul className="list-disc space-y-1 pl-5">
              {invariants.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
