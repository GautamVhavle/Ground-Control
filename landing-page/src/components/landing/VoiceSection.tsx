import { motion, useReducedMotion } from "framer-motion";
import { useState } from "react";

import { EASE_OUT } from "../../lib/animations";
import { Keycap } from "../demo/Keycap";
import { VOICE_EXAMPLE } from "./landingContent";

/** Ground Control Voice: one useful exchange, with honest model and download requirements. */
export function VoiceSection() {
  const [followUp, setFollowUp] = useState(false);
  const reduced = useReducedMotion() ?? false;

  return (
    <section id="voice" className="gc-section gc-voice" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>Ask a question. Hear the answer.</h2>
        </div>

        <div className="gc-voice-grid">
          <div className="gc-voice-copy">
            <p className="gc-voice-shortcut">
              <Keycap keys={["Option", "Space"]} size="sm" tone="light" />
              <span>Hold Option + Space for Voice Agent.</span>
            </p>
            <p className="gc-voice-copy-text">
              Use Ask AI for a written answer or Voice Agent to hear it. Both need an AI model.
              Voice Agent uses a separate Kokoro download to speak on your Mac.
            </p>
            <p className="gc-voice-voices">The optional voice pack includes 41 voices.</p>
          </div>

          <div className="gc-voice-example">
            <div className="gc-voice-window">
              <div className="gc-voice-window-bar">
                <span>Voice Agent</span>
                <span>Demo</span>
              </div>
              <div
                className="gc-voice-transcript"
                role="status"
                aria-live="polite"
                aria-atomic="true"
              >
                <div className="gc-voice-source">
                  <p className="gc-voice-source-label">Open note</p>
                  <p>{VOICE_EXAMPLE.source}</p>
                </div>

                <div className="gc-voice-turn">
                  <p className="gc-voice-question">{VOICE_EXAMPLE.firstQuestion}</p>
                  <p className="gc-voice-answer">{VOICE_EXAMPLE.firstAnswer}</p>
                </div>

                {followUp && (
                  <motion.div
                    className="gc-voice-turn"
                    data-voice-follow-up
                    initial={{ opacity: 0, y: reduced ? 0 : 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: reduced ? 0 : 0.22, ease: EASE_OUT }}
                  >
                    <p className="gc-voice-question">{VOICE_EXAMPLE.followUpQuestion}</p>
                    <p className="gc-voice-answer">{VOICE_EXAMPLE.followUpAnswer}</p>
                  </motion.div>
                )}
              </div>
            </div>

            <div className="gc-voice-meta">
              <button
                type="button"
                className="gc-link-button"
                onClick={() => setFollowUp((value) => !value)}
              >
                {followUp ? "Reset example" : "Ask a follow-up"}
              </button>
              <p>Illustrated conversation · Silent preview</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
