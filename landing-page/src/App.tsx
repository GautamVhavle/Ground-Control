/**
 * Root application and lightweight path router.
 *
 * GitHub Pages serves the same Vite shell for every path; the route name is
 * resolved here so product and open-source pages stay in one small bundle.
 */
import { MotionConfig } from "framer-motion";
import { lazy, Suspense, useEffect } from "react";
import type { ReactNode } from "react";

import { Landing } from "./components/landing";
import { ScrollProgress, SiteBackdrop } from "./components/ui";
import { currentRoute } from "./lib/constants";

const DocsPage = lazy(() =>
  import("./components/pages/DocsPage").then((module) => ({ default: module.DocsPage })),
);
const ChangelogPage = lazy(() =>
  import("./components/pages/ChangelogPage").then((module) => ({ default: module.ChangelogPage })),
);
const RoadmapPage = lazy(() =>
  import("./components/pages/RoadmapPage").then((module) => ({ default: module.RoadmapPage })),
);
const CommunityPage = lazy(() =>
  import("./components/pages/CommunityPage").then((module) => ({ default: module.CommunityPage })),
);
const PrivacyPage = lazy(() =>
  import("./components/pages/PrivacyPage").then((module) => ({ default: module.PrivacyPage })),
);
const BrowserDemoPage = lazy(() =>
  import("./components/pages/BrowserDemoPage").then((module) => ({
    default: module.BrowserDemoPage,
  })),
);
const PitchDeck = lazy(() =>
  import("./components/pitchdeck/PitchDeck").then((module) => ({ default: module.PitchDeck })),
);

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-paper text-ink" role="status">
      <span className="signal-bars text-accent" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
        <span />
      </span>
      <span className="sr-only">Loading page</span>
    </div>
  );
}

const PAGE_META: Record<string, { title: string; description: string }> = {
  "/docs": {
    title: "Docs | Ground Control",
    description: "Set up Ground Control, understand its local-first modes, and build the open-source Mac app from source.",
  },
  "/changelog": {
    title: "Changelog | Ground Control",
    description: "Follow Ground Control releases, new capabilities, local engine improvements, and verified fixes.",
  },
  "/roadmap": {
    title: "Roadmap | Ground Control",
    description: "See what Ground Control has shipped and the work planned next for macOS, extensibility, and distribution.",
  },
  "/community": {
    title: "Community | Ground Control",
    description: "Report bugs, improve docs, add engines, and contribute focused changes to Ground Control.",
  },
  "/privacy": {
    title: "Privacy | Ground Control",
    description: "Trace what stays on your Mac, what can use the network, and where Ground Control stores your data.",
  },
  "/demo": {
    title: "Browser Demo | Ground Control",
    description:
      "Try local speech recognition in your browser with Phonon-2 Web and Ground Control's private dashboard experience.",
  },
};

function App() {
  const route = currentRoute();

  useEffect(() => {
    const meta = PAGE_META[route];
    if (!meta) return;
    document.title = meta.title;
    document.querySelector('meta[name="description"]')?.setAttribute("content", meta.description);
  }, [route]);

  if (route === "/pitchdeck") {
    return (
      <MotionConfig reducedMotion="user">
        <Suspense fallback={<RouteFallback />}>
          <PitchDeck />
        </Suspense>
      </MotionConfig>
    );
  }

  let resourcePage: ReactNode = null;
  if (route === "/docs") resourcePage = <DocsPage />;
  if (route === "/changelog") resourcePage = <ChangelogPage />;
  if (route === "/roadmap") resourcePage = <RoadmapPage />;
  if (route === "/community") resourcePage = <CommunityPage />;
  if (route === "/privacy") resourcePage = <PrivacyPage />;
  if (route === "/demo") resourcePage = <BrowserDemoPage />;

  if (resourcePage) {
    return (
      <MotionConfig reducedMotion="user">
        <Suspense fallback={<RouteFallback />}>{resourcePage}</Suspense>
      </MotionConfig>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative min-h-screen overflow-x-hidden bg-paper">
        <SiteBackdrop />
        <ScrollProgress />
        <Landing />
      </div>
    </MotionConfig>
  );
}

export default App;
