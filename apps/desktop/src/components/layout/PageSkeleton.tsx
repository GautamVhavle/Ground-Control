/**
 * Placeholder shown while a lazily loaded page chunk is being fetched.
 */

import { cn } from "@/lib/utils";
import { PageShell } from "@/components/layout/PageShell";

function Bar({ className }: { className: string }): React.JSX.Element {
  return <div className={cn("rounded bg-muted/60 motion-safe:animate-pulse", className)} />;
}

/** Page-shaped skeleton (title, subtitle and content cards) for Suspense fallbacks. */
export function PageSkeleton(): React.JSX.Element {
  return (
    <PageShell spacing="relaxed">
      <div role="status" aria-busy="true" aria-label="Loading page" className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Bar className="h-7 w-48" />
        <Bar className="h-4 w-72" />
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Bar className="h-32 rounded-lg" />
        <Bar className="h-32 rounded-lg" />
      </div>
      <Bar className="h-48 rounded-lg" />
      </div>
    </PageShell>
  );
}
