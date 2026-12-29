/**
 * Root application component.
 *
 * Serves the marketing landing page at `/` and the presentation deck at
 * `/pitchdeck`, where the hash carries the slide number (`/pitchdeck#3`).
 */
import { MotionConfig } from "framer-motion";
import { ScrollProgress, SiteBackdrop } from "./components/ui";
import { Landing } from "./components/landing";
import { PitchDeck } from "./components/pitchdeck";

function isPitchDeckRoute(): boolean {
  return window.location.pathname.replace(/\/+$/, "").endsWith("/pitchdeck");
}

function App() {
  if (isPitchDeckRoute()) {
    return (
      <MotionConfig reducedMotion="user">
        <PitchDeck />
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
