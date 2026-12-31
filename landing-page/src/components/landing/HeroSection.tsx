import { useId } from "react";
import { Download, Mic } from "lucide-react";

import { sitePath } from "../../lib/constants";
import { HeroExample } from "./HeroExample";
import { MAC_RELEASE_URL } from "./landingContent";

/** A pair of overlapping waveforms, drawn once at each end of the page. */
export function SignalRibbon() {
  const gradient = useId();
  return (
    <svg
      className="gc-ribbon"
      viewBox="0 0 1100 500"
      preserveAspectRatio="none"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id={gradient}>
          <stop stopColor="#337bff" stopOpacity="0" />
          <stop offset=".23" stopColor="#4098ff" />
          <stop offset=".62" stopColor="#6a82ff" />
          <stop offset="1" stopColor="#177afa" />
        </linearGradient>
      </defs>
      <g fill="none" stroke={`url(#${gradient})`} strokeWidth="1.2">
        {Array.from({ length: 38 }, (_, i) => (
          <path
            key={i}
            d={`M0 ${270 + i * 2} C170 ${260 + i * 5} 192 ${82 + 6 * i} 340 ${205 + 3 * i} S560 ${470 - 6 * i} 750 ${236 + 2 * i} S930 ${-40 + 7 * i} 1100 ${215 - i * 4}`}
          />
        ))}
      </g>
    </svg>
  );
}

/** Top of the page: a clear product promise beside the complete correction example. */
export function HeroSection() {
  const titleId = useId();
  const primaryNoteId = useId();
  const secondaryNoteId = useId();

  return (
    <section className="gc-hero" aria-labelledby={titleId}>
      <SignalRibbon />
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
            Write with{" "}
            <span>
              your <em>voice.</em>
            </span>
          </h1>

          <p className="gc-hero-body">
            Hold <kbd>Option</kbd> and speak. Your Mac transcribes at the cursor. Add AI to rewrite,
            translate or answer questions out loud.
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
                {"Free & open source\nApple silicon · macOS 12+"}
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
                {"Transcription only\n163 MB model on first use"}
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
