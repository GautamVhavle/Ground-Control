/**
 * Landing: the main page. Transcription first, then Voice, then privacy.
 */
import { Header } from "./Header";
import { HeroSection } from "./HeroSection";
import { HowItWorksSection } from "./HowItWorksSection";
import { DictateSection } from "./DictateSection";
import { ModesPipelineSection } from "./ModesPipelineSection";
import { DayAtWorkSection } from "./DayAtWorkSection";
import { VoiceSection } from "./VoiceSection";
import { WithWithoutSection } from "./WithWithoutSection";
import { LocalSection } from "./LocalSection";
import { SavingsCalculator } from "./SavingsCalculator";
import { FAQSection } from "./FAQSection";
import { CtaSection } from "./CtaSection";
import { Footer } from "./Footer";

/** Full landing page in reading order. */
export function Landing() {
  return (
    <>
      <Header />
      <main>
        <HeroSection />
        <HowItWorksSection />
        <DictateSection />
        <ModesPipelineSection />
        <DayAtWorkSection />
        <VoiceSection />
        <WithWithoutSection />
        <LocalSection />
        <SavingsCalculator />
        <FAQSection />
        <CtaSection />
      </main>
      <Footer />
    </>
  );
}
