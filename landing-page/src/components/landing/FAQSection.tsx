import { ChevronDown } from "lucide-react";

import { sitePath } from "../../lib/constants";
import { FAQ_ITEMS } from "./landingContent";

/** Installation objections answered in plain language with native disclosures. */
export function FAQSection() {
  return (
    <section id="faq" className="gc-section gc-faq" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>Before you install</h2>
        </div>

        <div className="gc-faq-list">
          {FAQ_ITEMS.map((item) => (
            <details key={item.question} className="gc-faq-item">
              <summary>
                <span>{item.question}</span>
                <ChevronDown aria-hidden="true" />
              </summary>
              <p>{item.answer}</p>
            </details>
          ))}
        </div>

        <p className="gc-faq-more">
          Setup details and troubleshooting live in the{" "}
          <a href={sitePath("docs")}>setup guide</a>.
        </p>
      </div>
    </section>
  );
}
