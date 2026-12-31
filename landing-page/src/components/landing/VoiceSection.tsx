import { motion, useReducedMotion } from "framer-motion";
import { AudioLines, FileText, Image, Mail, TextCursorInput } from "lucide-react";
import { useState } from "react";

import { EASE_OUT } from "../../lib/animations";
import { Keycap } from "../demo/Keycap";
import { ASK_EXAMPLES, VOICE_EXAMPLE } from "./landingContent";

const SOURCES = ["Email", "Screenshot", "PDF"] as const;
const sourceIcons = { Email: Mail, Screenshot: Image, PDF: FileText };

/** Ground Control Voice: one useful exchange, with honest model and download requirements. */
export function VoiceSection() {
  const [followUp, setFollowUp] = useState(false);
  const [spoken, setSpoken] = useState(true);
  const [source, setSource] = useState<keyof typeof ASK_EXAMPLES>("Email");
  const example = ASK_EXAMPLES[source];
  const reduced = useReducedMotion() ?? false;

  return (
    <section id="voice" className="gc-section gc-voice" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>Ask aloud. Read or listen.</h2>
        </div>

        <div className="gc-voice-grid">
          <div className="gc-voice-copy">
            <p className="gc-voice-copy-text">
              Ask about copied text, a screenshot or a document. Choose a written or spoken answer.
              Both need an AI model.
            </p>
            <fieldset className="gc-choice-fieldset">
              <legend className="gc-sr-only">Answer format</legend>
              <div className="gc-segmented">
                {["Voice Agent", "Ask AI"].map((label) => {
                  const isVoice = label === "Voice Agent";
                  const Icon = isVoice ? AudioLines : TextCursorInput;
                  return (
                    <label key={label} className="gc-choice">
                      <input
                        type="radio"
                        name="answer-format"
                        checked={isVoice === spoken}
                        onChange={() => setSpoken(isVoice)}
                      />
                      <span className="gc-choice-surface">
                        <Icon size={17} aria-hidden="true" />
                        {label}
                      </span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
            <p className="gc-voice-shortcut">
              <span aria-hidden="true">
                <Keycap keys={spoken ? ["Option", "Space"] : ["Option"]} size="sm" tone="light" />
              </span>
              <span>
                {spoken
                  ? "Hold Option + Space for Voice Agent."
                  : "In Ask AI mode, hold Option to ask."}
              </span>
            </p>
            <p className="gc-voice-voices">
              {spoken
                ? "Download Kokoro to hear answers on your Mac. Pick from 41 voices, set the answer length or interrupt with the shortcut."
                : "Release the key to have the answer pasted into your active app. Screenshots need an AI model that can read images."}
            </p>
          </div>

          <div className="gc-voice-example">
            <div className="gc-voice-window">
              <div className="gc-voice-window-bar">
                <span>{spoken ? "Voice Agent" : "Ask AI"}</span>
                <span>Example</span>
              </div>
              {!spoken && (
                <fieldset className="gc-choice-fieldset gc-ask-sources">
                  <legend className="gc-sr-only">Example context</legend>
                  {SOURCES.map((item) => {
                    const Icon = sourceIcons[item];
                    return (
                      <label key={item} className="gc-choice">
                        <input
                          type="radio"
                          name="ask-source"
                          checked={item === source}
                          onChange={() => setSource(item)}
                        />
                        <span className="gc-choice-surface">
                          <Icon size={15} aria-hidden="true" />
                          {item}
                        </span>
                      </label>
                    );
                  })}
                </fieldset>
              )}
              <div
                className="gc-voice-transcript"
                role="status"
                aria-live="polite"
                aria-atomic="true"
              >
                <div className="gc-voice-source">
                  <p className="gc-voice-source-label">{spoken ? "Copied note" : example.title}</p>
                  <p>{spoken ? VOICE_EXAMPLE.source : example.source}</p>
                </div>

                <motion.div
                  key={spoken ? "voice" : source}
                  initial={reduced ? false : { opacity: 0.5 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.16, ease: EASE_OUT }}
                  className="gc-voice-turn"
                >
                  <p className="gc-voice-question">
                    {spoken ? VOICE_EXAMPLE.firstQuestion : example.question}
                  </p>
                  <p className="gc-voice-answer">
                    {spoken ? VOICE_EXAMPLE.firstAnswer : example.answer}
                  </p>
                </motion.div>

                {spoken && followUp && (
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
              {spoken && (
                <button
                  type="button"
                  className="gc-link-button"
                  onClick={() => setFollowUp((value) => !value)}
                >
                  {followUp ? "Reset example" : "Ask a follow-up"}
                </button>
              )}
              <p>
                {spoken
                  ? "Illustrated conversation · Silent preview"
                  : "Sample content · No files accessed"}
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
