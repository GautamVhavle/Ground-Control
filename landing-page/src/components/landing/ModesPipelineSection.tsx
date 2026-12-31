import { motion, useReducedMotion } from "framer-motion";
import { ChevronDown, Languages } from "lucide-react";
import { useState } from "react";

import { EASE_OUT } from "../../lib/animations";
import { buildPipeline } from "../../lib/pipelines";
import { HERO_EXAMPLE, OUTPUT_LANGUAGES, WRITING_EXAMPLES } from "./landingContent";
import type { OutputLanguage, WritingMode } from "./landingContent";

const MODES = Object.entries(WRITING_EXAMPLES) as [
  WritingMode,
  (typeof WRITING_EXAMPLES)[WritingMode],
][];

/** Compare how the same spoken sentence changes under each writing mode. */
export function ModesPipelineSection() {
  const [mode, setMode] = useState<WritingMode>("friendly");
  const [language, setLanguage] = useState<OutputLanguage>("en");
  const reduced = useReducedMotion() ?? false;
  const example = WRITING_EXAMPLES[mode];
  const steps = buildPipeline({ ...example.config, translate: language !== "en" });

  return (
    <section id="modes" className="gc-section gc-modes" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>One sentence, in your style.</h2>
          <p>
            Compare tones and languages, or see how a custom instruction turns speech into a
            calendar title.
          </p>
        </div>

        <div className="gc-mode-workbench">
          <div className="gc-mode-source-block">
            <p className="gc-mode-label">You say</p>
            <p className="gc-mode-source">{HERO_EXAMPLE.spoken}</p>
          </div>

          <div className="gc-mode-choices">
            <fieldset className="gc-choice-fieldset">
              <legend className="gc-sr-only">Writing mode</legend>
              <div className="gc-mode-options">
                {MODES.map(([id, item]) => (
                  <label key={id} className="gc-choice">
                    {mode === id && (
                      <motion.span
                        layoutId="writing-mode-selection"
                        className="gc-choice-indicator"
                        aria-hidden="true"
                        transition={{ duration: reduced ? 0 : 0.18, ease: EASE_OUT }}
                      />
                    )}
                    <input
                      type="radio"
                      name="writing-mode"
                      value={id}
                      checked={mode === id}
                      onChange={() => setMode(id)}
                    />
                    <span className="gc-choice-surface">{item.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="gc-language">
              <Languages size={18} aria-hidden="true" />
              <span className="gc-sr-only">Output language</span>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as OutputLanguage)}
              >
                {Object.entries(OUTPUT_LANGUAGES).map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}
                  </option>
                ))}
              </select>
              <ChevronDown size={16} aria-hidden="true" />
            </label>
          </div>

          <div className="gc-mode-result-block" aria-live="polite" aria-atomic="true">
            <p className="gc-mode-label">Example · {OUTPUT_LANGUAGES[language]}</p>
            <motion.p
              key={`${mode}-${language}`}
              className="gc-mode-result"
              data-mode-result
              lang={language}
              initial={{ opacity: 0, y: reduced ? 0 : 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: reduced ? 0 : 0.16, ease: EASE_OUT }}
            >
              {example.result[language]}
            </motion.p>
            <p className="gc-mode-requirement">
              {steps.some((step) => step.kind === "ai") ? "Speech + AI model" : "Speech model only"}
            </p>
          </div>

          {mode === "custom" && (
            <p className="gc-custom-prompt">
              <strong>Custom instruction:</strong> “Write a one-line calendar title. Keep the
              corrected day and time.”
            </p>
          )}

          <details className="gc-mode-steps">
            <summary>
              <span>Show processing steps</span>
              <ChevronDown aria-hidden="true" />
            </summary>
            <ol className="gc-step-list">
              {steps.map((step, index) => (
                <li key={step.id} className="gc-step-item">
                  <span className="gc-step-number">{String(index + 1).padStart(2, "0")}</span>
                  <span data-step-label>{step.label}</span>
                </li>
              ))}
            </ol>
            <p>
              Use Whisper for multilingual speech. An AI model can translate your transcript into
              30+ languages. In Transformations, you can also choose Casual or Technical, or save
              your own instructions under New mode.
            </p>
          </details>
        </div>
      </div>
    </section>
  );
}
