import { Download } from "lucide-react";

import { sitePath } from "../../lib/constants";
import { MAC_RELEASE_URL } from "./landingContent";

const STEPS = [
  {
    title: "Install",
    body: (
      <>
        On GitHub, open Assets and download the file ending in <code>_aarch64.dmg</code>. Open it
        and drag Ground Control to Applications.
      </>
    ),
  },
  {
    title: "Set up",
    body: "Open Ground Control, choose your microphone, allow the requested permissions and download the speech model.",
  },
  {
    title: "Dictate",
    body: "Click in a text field, hold Option, say a sentence and release.",
  },
] as const;

/** Quiet closing panel with the verified release action and an honest setup path. */
export function CtaSection() {
  return (
    <section id="get-started" className="gc-section gc-cta" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-cta-panel">
          <div className="gc-section-heading">
            <h2>Try your first sentence.</h2>
          </div>

          <ol className="gc-install-steps">
            {STEPS.map((step, index) => (
              <li key={step.title}>
                <span className="gc-install-number" aria-hidden="true">
                  {index + 1}
                </span>
                <div>
                  <h3>{step.title}</h3>
                  <p>{step.body}</p>
                </div>
              </li>
            ))}
          </ol>

          <div className="gc-cta-actions">
            <a href={MAC_RELEASE_URL} className="gc-button gc-button--ink">
              <Download aria-hidden="true" />
              Get for Mac
            </a>
            <a href={sitePath("docs")} className="gc-cta-guide">
              Read the setup guide
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
