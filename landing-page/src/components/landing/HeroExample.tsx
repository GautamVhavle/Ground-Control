import { Pause, Play, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Keycap } from "../demo/Keycap";
import { VoiceBars } from "../demo/VoiceBars";
import { HERO_EXAMPLE } from "./landingContent";
import type { HeroTimelineControls } from "./heroTimeline";

type PlaybackState = "idle" | "loading" | "playing" | "paused" | "complete" | "failed";

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function splitWord(text: string, word: string) {
  const index = text.indexOf(word);
  if (index < 0) return { before: text, match: "", after: "" };
  return {
    before: text.slice(0, index),
    match: word,
    after: text.slice(index + word.length),
  };
}

/** A complete, readable dictation example. Motion is layered on only after this renders. */
export function HeroExample() {
  const { spoken, result, changedWord } = HERO_EXAMPLE;
  const phraseStart = spoken.indexOf("Thursday");
  const phraseEnd = spoken.indexOf(changedWord) + changedWord.length;
  const spokenBefore = phraseStart >= 0 ? spoken.slice(0, phraseStart) : "";
  const spokenPhrase =
    phraseStart >= 0 && phraseEnd > phraseStart
      ? spoken.slice(phraseStart, phraseEnd)
      : spoken;
  const spokenAfter =
    phraseStart >= 0 && phraseEnd > phraseStart ? spoken.slice(phraseEnd) : "";
  const phraseParts = splitWord(spokenPhrase, changedWord);
  const resultParts = splitWord(result, changedWord);

  const figureElementRef = useRef<HTMLElement>(null);
  const timelineRef = useRef<HeroTimelineControls | null>(null);
  const mountedRef = useRef(true);
  const loadTokenRef = useRef(0);
  const loadingRef = useRef(false);
  const startedRef = useRef(false);
  const stateRef = useRef<PlaybackState>("idle");
  const intentRef = useRef<"idle" | "play" | "paused" | "done">("idle");
  const eligibleRef = useRef(false);
  const reducedRef = useRef(prefersReducedMotion());

  const [reduced, setReduced] = useState(prefersReducedMotion);
  const [inView, setInView] = useState(false);
  const [docVisible, setDocVisible] = useState(
    typeof document === "undefined" ? true : document.visibilityState !== "hidden",
  );
  const [playback, setPlayback] = useState<PlaybackState>("idle");

  const eligible = inView && docVisible && !reduced;

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!media) return;
    const onChange = () => setReduced(media.matches);
    media.addEventListener?.("change", onChange);
    return () => media.removeEventListener?.("change", onChange);
  }, []);

  useEffect(() => {
    reducedRef.current = reduced;
    if (!reduced) return;

    loadTokenRef.current += 1;
    loadingRef.current = false;
    if (timelineRef.current) {
      timelineRef.current.dispose();
      timelineRef.current = null;
    }
    if (
      stateRef.current === "idle" ||
      stateRef.current === "playing" ||
      stateRef.current === "paused" ||
      stateRef.current === "loading"
    ) {
      stateRef.current = "complete";
      setPlayback("complete");
    }
    intentRef.current = "idle";
  }, [reduced]);

  useEffect(() => {
    const node = figureElementRef.current;
    if (!node || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.target === node) setInView(entry.isIntersecting);
        }
      },
      { threshold: 0.6 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const onChange = () => setDocVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", onChange);
    return () => document.removeEventListener("visibilitychange", onChange);
  }, []);

  const loadAndPlay = useCallback(async (force = false) => {
    if (!mountedRef.current || loadingRef.current || reducedRef.current) return;
    if (force) {
      if (stateRef.current !== "complete") return;
    } else if (
      !eligibleRef.current ||
      startedRef.current ||
      stateRef.current !== "idle"
    ) {
      return;
    }

    const token = ++loadTokenRef.current;
    loadingRef.current = true;
    stateRef.current = "loading";
    setPlayback("loading");

    try {
      const { createHeroTimeline } = await import("./heroTimeline");
      if (!mountedRef.current || reducedRef.current || token !== loadTokenRef.current) {
        if (token === loadTokenRef.current) loadingRef.current = false;
        return;
      }
      if (!force && !eligibleRef.current) {
        loadingRef.current = false;
        stateRef.current = "idle";
        setPlayback("idle");
        return;
      }

      const figure = figureElementRef.current;
      if (!figure) {
        loadingRef.current = false;
        stateRef.current = "failed";
        setPlayback("failed");
        return;
      }

      const timeline = createHeroTimeline(figure, () => {
        if (!mountedRef.current || reducedRef.current) return;
        stateRef.current = "complete";
        intentRef.current = "done";
        setPlayback("complete");
      });

      if (!mountedRef.current || reducedRef.current || token !== loadTokenRef.current) {
        timeline.dispose();
        loadingRef.current = false;
        return;
      }

      timelineRef.current = timeline;
      startedRef.current = true;
      loadingRef.current = false;
      stateRef.current = "playing";
      intentRef.current = "play";
      setPlayback("playing");
      timeline.play();
    } catch {
      if (!mountedRef.current || token !== loadTokenRef.current) return;
      loadingRef.current = false;
      stateRef.current = "failed";
      setPlayback("failed");
    }
  }, []);

  useEffect(() => {
    eligibleRef.current = eligible;
    if (!eligible) {
      if (stateRef.current === "playing") timelineRef.current?.pause();
      return;
    }
    if (stateRef.current === "playing" && intentRef.current === "play") {
      timelineRef.current?.play();
    }
  }, [eligible]);

  useEffect(() => {
    if (eligible && !reduced && stateRef.current === "idle" && !startedRef.current) {
      void loadAndPlay(false);
    }
  }, [eligible, reduced, loadAndPlay]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      loadTokenRef.current += 1;
      timelineRef.current?.dispose();
      timelineRef.current = null;
      loadingRef.current = false;
      startedRef.current = false;
      stateRef.current = "idle";
      intentRef.current = "idle";
    };
  }, []);

  const togglePlayback = () => {
    if (reducedRef.current) return;

    if (stateRef.current === "complete") {
      if (timelineRef.current) {
        intentRef.current = "play";
        stateRef.current = "playing";
        setPlayback("playing");
        timelineRef.current.restart();
      } else {
        void loadAndPlay(true);
      }
      return;
    }

    if (stateRef.current === "playing") {
      intentRef.current = "paused";
      stateRef.current = "paused";
      setPlayback("paused");
      timelineRef.current?.pause();
      return;
    }

    if (stateRef.current === "paused") {
      intentRef.current = "play";
      stateRef.current = "playing";
      setPlayback("playing");
      if (eligibleRef.current) timelineRef.current?.play();
    }
  };

  const showControl =
    !reduced && (playback === "playing" || playback === "paused" || playback === "complete");
  const controlLabel =
    playback === "playing"
      ? "Pause example"
      : playback === "paused"
        ? "Resume example"
        : "Replay example";

  return (
    <div className="gc-hero-example">
      <div className="gc-hero-caption-row">
        <figure ref={figureElementRef} className="gc-hero-figure" data-hero-example>
          <div className="gc-hero-stage">
            <div className="gc-hero-audio">
              <div className="gc-hero-audio-head">
                <span>You say</span>
                <span className="gc-hero-hold">
                  <span>Hold</span>
                  <span className="gc-hero-key" data-hero-key>
                    <Keycap keys={["Option"]} size="sm" tone="dark" />
                  </span>
                </span>
                <span className="gc-hero-bars" data-hero-bars>
                  <VoiceBars mode="idle" size={44} />
                </span>
              </div>
              <p className="gc-hero-spoken">
                {spokenBefore}
                <span className="gc-hero-heard" data-hero-heard>
                  {phraseParts.before}
                  {phraseParts.match && (
                    <span className="gc-hero-spoken-word" data-hero-spoken-friday>
                      {phraseParts.match}
                    </span>
                  )}
                  {phraseParts.after}
                  <span
                    className="gc-hero-heard-line"
                    data-hero-heard-line
                    aria-hidden="true"
                  />
                </span>
                {spokenAfter}
              </p>
            </div>

            <div className="gc-hero-trace" aria-hidden="true">
              <span data-hero-trace />
            </div>

            <div className="gc-hero-reply">
              <p className="gc-hero-reply-label">Reply · Project review</p>
              <p className="gc-hero-result">
                {resultParts.before}
                {resultParts.match && (
                  <span className="gc-hero-changed" data-hero-result-friday>
                    <span
                      className="gc-hero-changed-bg"
                      data-hero-highlight
                      aria-hidden="true"
                    />
                    <span className="gc-hero-changed-text">{resultParts.match}</span>
                  </span>
                )}
                {resultParts.after}
                <span className="gc-hero-caret" data-hero-caret aria-hidden="true" />
              </p>
            </div>
          </div>
          <figcaption>Mac app example · Local polish</figcaption>
        </figure>

        <div className="gc-hero-control-slot">
          {showControl && (
            <button type="button" className="gc-hero-playback" onClick={togglePlayback}>
              {playback === "playing" ? (
                <Pause aria-hidden="true" />
              ) : playback === "paused" ? (
                <Play aria-hidden="true" />
              ) : (
                <RotateCcw aria-hidden="true" />
              )}
              <span>{controlLabel}</span>
            </button>
          )}
        </div>
      </div>
      <p className="gc-hero-explanation">
        With local polish on, an AI model on your Mac keeps the day you meant.
      </p>
    </div>
  );
}
