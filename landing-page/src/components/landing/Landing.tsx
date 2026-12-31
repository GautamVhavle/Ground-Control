import { useEffect } from "react";

/** Focused product narrative: live demo, core surfaces, privacy, and proof. */
import { Header } from "./Header";
import { HeroSection } from "./HeroSection";
import { DictateSection } from "./DictateSection";
import { ModesPipelineSection } from "./ModesPipelineSection";
import { VoiceSection } from "./VoiceSection";
import { LocalSection } from "./LocalSection";
import { FAQSection } from "./FAQSection";
import { CtaSection } from "./CtaSection";
import { LandingFooter } from "./LandingFooter";
import "./landing.css";

const FRAGMENT_IDS = new Set([
  "main-content",
  "dictate",
  "modes",
  "voice",
  "privacy",
  "faq",
  "get-started",
]);

/** Resolve a known fragment once the landing sections exist in the DOM. */
function useFragmentLanding() {
  useEffect(() => {
    let frame = 0;

    const focusTarget = (target: HTMLElement) => {
      target.setAttribute("tabindex", "-1");
      target.focus({ preventScroll: true });
    };

    const hash = window.location.hash.replace(/^#/, "");
    if (FRAGMENT_IDS.has(hash)) {
      frame = window.requestAnimationFrame(() => {
        if (window.location.hash !== `#${hash}` || window.scrollY > 0) return;
        const target = document.getElementById(hash);
        if (!target) return;
        target.scrollIntoView({ block: "start" });
        focusTarget(target);
      });
    }

    const onHashChange = () => {
      const id = window.location.hash.replace(/^#/, "");
      if (!FRAGMENT_IDS.has(id)) return;
      const target = document.getElementById(id);
      if (target) focusTarget(target);
    };

    window.addEventListener("hashchange", onHashChange);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("hashchange", onHashChange);
    };
  }, []);
}

/** Curated landing page in reading order. */
export function Landing() {
  useFragmentLanding();

  return (
    <div className="gc-home">
      <a
        href="#main-content"
        className="gc-skip-link"
      >
        Skip to content
      </a>
      <Header />
      <main id="main-content" tabIndex={-1}>
        <HeroSection />
        <DictateSection />
        <ModesPipelineSection />
        <VoiceSection />
        <LocalSection />
        <FAQSection />
        <CtaSection />
      </main>
      <LandingFooter />
    </div>
  );
}
