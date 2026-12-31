import { motion, useReducedMotion } from "framer-motion";
import { useState } from "react";

import { EASE_OUT } from "../../lib/animations";
import { DESTINATIONS } from "./landingContent";
import type { DestinationId } from "./landingContent";

/** Plain dictation in the place where people actually write. */
export function DictateSection() {
  const [destination, setDestination] = useState<DestinationId>("email");
  const reduced = useReducedMotion() ?? false;
  const example = DESTINATIONS.find((item) => item.id === destination) ?? DESTINATIONS[0];

  return (
    <section id="dictate" className="gc-section gc-dictate" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>Dictate where you work.</h2>
          <p>Put the cursor in a reply, a chat or a note. Hold Option, speak and release.</p>
        </div>

        <div className="gc-dictate-layout">
          <div className="gc-dictate-controls">
            <fieldset className="gc-choice-fieldset">
              <legend className="gc-sr-only">Destination</legend>
              <div className="gc-segmented">
                {DESTINATIONS.map((item) => (
                  <label key={item.id} className="gc-choice">
                    {destination === item.id && (
                      <motion.span
                        layoutId="destination-selection"
                        className="gc-choice-indicator"
                        aria-hidden="true"
                        transition={{ duration: reduced ? 0 : 0.18, ease: EASE_OUT }}
                      />
                    )}
                    <input
                      type="radio"
                      name="destination"
                      value={item.id}
                      checked={destination === item.id}
                      onChange={() => setDestination(item.id)}
                    />
                    <span className="gc-choice-surface">{item.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <p className="gc-dictate-caption">
              By default, Ground Control puts your previous clipboard contents back after pasting.
            </p>
          </div>

          <div className="gc-editor">
            <div className="gc-editor-bar">
              <span>{example.chrome}</span>
              <span>Compose</span>
            </div>
            <div
              className={`gc-editor-body gc-editor-body--${example.id}`}
              aria-live="polite"
              aria-atomic="true"
            >
              <motion.div
                key={example.id}
                className="gc-editor-content"
                initial={{ opacity: 0, y: reduced ? 0 : 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: reduced ? 0 : 0.16, ease: EASE_OUT }}
              >
                {example.id === "email" && (
                  <p className="gc-editor-subject">
                    <span>Subject</span> Re: Project review
                  </p>
                )}
                {example.id === "chat" ? (
                  <p className="gc-editor-bubble">{example.text}</p>
                ) : (
                  <p className="gc-editor-text">{example.text}</p>
                )}
              </motion.div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
