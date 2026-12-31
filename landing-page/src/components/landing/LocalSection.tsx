import { LayoutGroup, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import { LINKS, sitePath } from "../../lib/constants";

type AiPlacement = "local" | "cloud";

const ON_MAC = ["Microphone audio", "Transcription", "History storage", "Voice synthesis"] as const;

/** Explains where speech, history and optional AI processing happen. */
export function LocalSection() {
  const [placement, setPlacement] = useState<AiPlacement>("local");
  const reduced = useReducedMotion() ?? false;
  const localRef = useRef<HTMLInputElement>(null);
  const cloudRef = useRef<HTMLInputElement>(null);
  const [wide, setWide] = useState(
    () => window.matchMedia?.("(min-width: 640px)")?.matches === true,
  );

  useEffect(() => {
    const media = window.matchMedia?.("(min-width: 640px)");
    if (!media) return;
    const onChange = () => setWide(media.matches);
    media.addEventListener?.("change", onChange);
    return () => media.removeEventListener?.("change", onChange);
  }, []);

  const onArrowKeys = (event: KeyboardEvent<HTMLFieldSetElement>) => {
    if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    const next = placement === "local" ? "cloud" : "local";
    setPlacement(next);
    (next === "local" ? localRef.current : cloudRef.current)?.focus();
  };

  const aiNode = (
    <motion.li
      layoutId={wide ? "ai-processing" : undefined}
      layout={wide}
      initial={wide || reduced ? false : { opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: reduced ? 0 : 0.26, ease: "easeInOut" }}
      className="gc-ai-node"
    >
      AI processing
    </motion.li>
  );

  return (
    <section id="privacy" className="gc-section gc-privacy" tabIndex={-1}>
      <div className="gc-container">
        <div className="gc-section-heading">
          <h2>What stays on your Mac?</h2>
          <p>
            Speech recognition and history stay on your Mac. If you use cloud AI, the provider
            receives the text and context included in the request.
          </p>
        </div>

        <div className="gc-privacy-grid">
          <div className="gc-privacy-map">
            <fieldset className="gc-choice-fieldset gc-privacy-fieldset" onKeyDown={onArrowKeys}>
              <legend className="gc-privacy-legend">Compare AI processing</legend>
              <div className="gc-segmented gc-privacy-toggle">
                <label className="gc-choice">
                  <input
                    ref={localRef}
                    type="radio"
                    name="ai-processing"
                    value="local"
                    checked={placement === "local"}
                    onChange={() => setPlacement("local")}
                  />
                  <span className="gc-choice-surface">On this Mac</span>
                </label>
                <label className="gc-choice">
                  <input
                    ref={cloudRef}
                    type="radio"
                    name="ai-processing"
                    value="cloud"
                    checked={placement === "cloud"}
                    onChange={() => setPlacement("cloud")}
                  />
                  <span className="gc-choice-surface">Cloud AI</span>
                </label>
              </div>
            </fieldset>

            <LayoutGroup id="privacy-boundary">
              <div className="gc-privacy-columns">
                <div className="gc-boundary gc-boundary--mac">
                  <p className="gc-boundary-title">On your Mac</p>
                  <ul className="gc-boundary-list">
                    {ON_MAC.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                    {placement === "local" && aiNode}
                  </ul>
                </div>

                <div
                  className={`gc-boundary gc-boundary--provider ${
                    placement === "cloud" ? "is-active" : ""
                  }`}
                >
                  <p className="gc-boundary-title">Your AI provider</p>
                  {placement === "cloud" ? (
                    <ul className="gc-boundary-list">{aiNode}</ul>
                  ) : (
                    <p className="gc-boundary-empty">
                      No AI text leaves your Mac in this comparison.
                    </p>
                  )}
                </div>
              </div>
            </LayoutGroup>

            <p
              className="gc-privacy-explanation"
              role="status"
              aria-live="polite"
              aria-atomic="true"
            >
              {placement === "local"
                ? "With local models installed, you can dictate and polish offline."
                : "When you use cloud AI, the provider receives the text and any supporting context you share, such as a screenshot. Your microphone audio stays on your Mac."}
            </p>
          </div>

          <div className="gc-privacy-notes">
            <p>
              <strong>Local polish.</strong> Choose Qwen or Apple Foundation Models on eligible
              macOS 26 Macs.
            </p>
            <p>
              <strong>AI providers.</strong> Run a model locally with Ollama or LM Studio, import a
              compatible GGUF model, or connect a cloud service such as OpenAI or Anthropic.
            </p>
            <p>
              <strong>Voice Agent.</strong> Clipboard context is on by default. Turn it off in
              Memory &amp; context before asking about sensitive work.
            </p>
            <p className="gc-privacy-commitment">
              Ground Control has no account requirement or telemetry. Model downloads and update
              checks use the network.
            </p>
            <p className="gc-privacy-links">
              <a href={sitePath("privacy")}>Read the privacy details</a>
              <span aria-hidden="true">·</span>
              <a href={LINKS.repo} rel="noreferrer">
                Inspect the source
              </a>
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
