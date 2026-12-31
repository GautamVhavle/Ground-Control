import { useId } from "react";
import { Download, Mic } from "lucide-react";

import { sitePath } from "../../lib/constants";
import { HeroExample } from "./HeroExample";
import { MAC_RELEASE_URL } from "./landingContent";

/** Top of the page: a clear product promise beside the complete correction example. */
export function HeroSection() {
  const titleId = useId();
  const primaryNoteId = useId();
  const secondaryNoteId = useId();

  return (
    <section className="gc-hero" aria-labelledby={titleId}>
      <div className="gc-container gc-hero-grid">
        <div className="gc-hero-copy">
          <p className="gc-eyebrow">
            <span className="gc-eyebrow-bars" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
              <span />
            </span>
            On-device dictation for Mac
          </p>

          <h1 id={titleId} className="gc-hero-title">
            Write with <span>your voice.</span>
          </h1>

          <p className="gc-hero-body">
            Hold Option and speak. Let go, and your words appear at the cursor. Ground Control
            transcribes on your Mac.
          </p>

          <div className="gc-hero-actions">
            <div className="gc-hero-action">
              <a
                href={MAC_RELEASE_URL}
                className="gc-button gc-button--ink gc-hero-button"
                aria-describedby={primaryNoteId}
              >
                <Download aria-hidden="true" />
                Get for Mac
              </a>
              <p id={primaryNoteId} className="gc-hero-note">
                Free on GitHub · Apple silicon · macOS 12+
              </p>
            </div>

            <div className="gc-hero-action">
              <a
                href={sitePath("demo")}
                className="gc-button gc-button--light gc-hero-button"
                aria-describedby={secondaryNoteId}
              >
                <Mic aria-hidden="true" />
                Try in browser
              </a>
              <p id={secondaryNoteId} className="gc-hero-note">
                Transcription only · 163 MB model on first use
              </p>
            </div>
          </div>
        </div>

        <div className="gc-hero-proof">
          <HeroExample />
        </div>
      </div>
    </section>
  );
}
