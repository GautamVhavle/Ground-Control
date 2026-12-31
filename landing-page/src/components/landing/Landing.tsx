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
    let lastTop = 0;
    let cancelled = false;

    const focusTarget = (target: HTMLElement) => {
      target.setAttribute("tabindex", "-1");
      target.focus({ preventScroll: true });
    };

    const alignInitialHash = (hash: string) => {
      if (cancelled || window.location.hash !== `#${hash}`) return;
      const target = document.getElementById(hash);
      if (!target) return;
      const scrollPadding =
        Number.parseFloat(window.getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
      const top = target.getBoundingClientRect().top + window.scrollY - scrollPadding;
      lastTop = top;
      window.scrollTo({ top, behavior: "instant" });
      focusTarget(target);
    };

    const hash = window.location.hash.replace(/^#/, "");
    if (FRAGMENT_IDS.has(hash)) {
      frame = window.requestAnimationFrame(() => alignInitialHash(hash));
      document.fonts?.ready.then(() => {
        if (cancelled || window.location.hash !== `#${hash}`) return;
        if (Math.abs(window.scrollY - lastTop) > 2) return;
        frame = window.requestAnimationFrame(() => alignInitialHash(hash));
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
      cancelled = true;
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
