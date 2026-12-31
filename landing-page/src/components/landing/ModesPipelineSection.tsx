import { motion, useReducedMotion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { useState } from "react";

import { EASE_OUT } from "../../lib/animations";
import { buildPipeline } from "../../lib/pipelines";
import { HERO_EXAMPLE, WRITING_EXAMPLES } from "./landingContent";
import type { WritingMode } from "./landingContent";

const MODES = Object.entries(WRITING_EXAMPLES) as [WritingMode, (typeof WRITING_EXAMPLES)[WritingMode]][];

/** Compare how the same spoken sentence changes under each writing mode. */
export function ModesPipelineSection() {
  const [mode, setMode] = useState<WritingMode>("plain");
  const reduced = useReducedMotion() ?? false;
  const example = WRITING_EXAMPLES[mode];
  const steps = buildPipeline(example.config);

  return (
    <section id="modes" className="gc-section gc-modes" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>Choose how your words come out.</h2>
        </div>

        <div className="gc-mode-workbench">
          <div className="gc-mode-source-block">
            <p className="gc-mode-label">You say</p>
            <p className="gc-mode-source">{HERO_EXAMPLE.spoken}</p>
          </div>

          <fieldset className="gc-choice-fieldset gc-mode-choices">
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

          <div className="gc-mode-result-block" aria-live="polite" aria-atomic="true">
            <p className="gc-mode-label">Result</p>
            <motion.p
              key={mode}
              className="gc-mode-result"
              data-mode-result
              lang={example.lang}
              initial={{ opacity: 0, y: reduced ? 0 : 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: reduced ? 0 : 0.16, ease: EASE_OUT }}
            >
              {example.result}
            </motion.p>
            <p className="gc-mode-requirement">{example.requirement}</p>
          </div>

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
          </details>
        </div>
      </div>
    </section>
  );
}
