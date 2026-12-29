import { Suspense, useState } from "react";

import { PageErrorBoundary } from "@/components/layout/PageErrorBoundary";
import { PageSkeleton } from "@/components/layout/PageSkeleton";
import { getPageComponent, resetPage } from "@/components/layout/pageRegistry";
import { Sidebar } from "@/components/layout/Sidebar";
import { useNavigationStore } from "@/stores/navigation";
import type { PageId } from "@/stores/navigation";

/** Renders a page inside an error boundary and a skeleton Suspense fallback. */
function PageOutlet({ page }: { page: PageId }) {
  const [, setAttempt] = useState(0);
  const Page = getPageComponent(page);

  return (
    <PageErrorBoundary
      resetKey={page}
      onRetry={() => {
        resetPage(page);
        setAttempt((n) => n + 1);
      }}
    >
      <Suspense fallback={<PageSkeleton />}>
        <Page />
      </Suspense>
    </PageErrorBoundary>
  );
}

/** Full-screen layout used during onboarding - no sidebar. */
function OnboardingLayout() {
  return (
    <div className="glass-shell flex h-screen w-screen">
      <PageOutlet page="onboarding" />
    </div>
  );
}

export function Layout() {
  const currentPage = useNavigationStore((s) => s.currentPage);

  if (currentPage === "onboarding") {
    return (
      <OnboardingLayout />
    );
  }

  return (
    <div className="flex h-screen w-screen overflow-hidden glass-shell">
      <Sidebar />
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div data-tauri-drag-region className="h-6 shrink-0" />
        <div key={currentPage} className="min-h-0 w-full flex-1 overflow-y-auto px-8 pb-8 pt-2">
          <PageOutlet page={currentPage} />
        </div>
      </main>
    </div>
  );
}
