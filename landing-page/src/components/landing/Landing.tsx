/** Focused product narrative: live demo, core surfaces, privacy, and proof. */
import { Header } from "./Header";
import { HeroSection } from "./HeroSection";
import { DictateSection } from "./DictateSection";
import { ModesPipelineSection } from "./ModesPipelineSection";
import { VoiceSection } from "./VoiceSection";
import { LocalSection } from "./LocalSection";
import { FAQSection } from "./FAQSection";
import { CtaSection } from "./CtaSection";
import { Footer } from "./Footer";

/** Curated landing page in reading order. */
export function Landing() {
  return (
    <>
      <a
        href="#main-content"
        className="fixed left-4 top-4 z-[100] -translate-y-24 rounded-full bg-ink px-4 py-2 text-sm font-medium text-white transition-transform focus:translate-y-0"
      >
        Skip to content
      </a>
      <Header />
      <main id="main-content">
        <HeroSection />
        <DictateSection />
        <ModesPipelineSection />
        <VoiceSection />
        <LocalSection />
        <FAQSection />
        <CtaSection />
      </main>
      <Footer />
    </>
  );
}
