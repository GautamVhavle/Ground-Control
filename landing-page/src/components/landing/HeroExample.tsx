import { Mail, Pause, Play, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Keycap } from "../demo/Keycap";
import { VoiceBars } from "../demo/VoiceBars";
import type { HeroTimelineControls } from "./heroTimeline";
import { HERO_EXAMPLE } from "./landingContent";

const VISIBILITY_THRESHOLD = 0.6;
const controls = {
  playing: { label: "Pause example", icon: Pause },
  paused: { label: "Resume example", icon: Play },
  complete: { label: "Replay example", icon: RotateCcw },
};
type Playback = keyof typeof controls;

/** Visibility can suspend playback, but only the visitor can undo a manual pause. */
function useExamplePlayback() {
  const figure = useRef<HTMLElement>(null);
  const toggle = useRef<() => void>(undefined);
  const [playback, setPlayback] = useState<Playback | null>(null);

  useEffect(() => {
    const root = figure.current;
    if (!root || !window.matchMedia || !window.IntersectionObserver) return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timeline: HeroTimelineControls | undefined;
    let visible = false;
    let loading = false;
    let failed = false;
    let disposed = false;
    let state: Playback | null = null;
    const eligible = () => visible && !document.hidden && !media.matches;

    function update(next: Playback | null) {
      state = next;
      setPlayback(next);
    }

    async function load() {
      if (loading || failed || !root) return;
      loading = true;
      try {
        const { createHeroTimeline } = await import("./heroTimeline");
        if (disposed || !eligible() || state !== null) return;
        timeline = createHeroTimeline(root, () => update("complete"));
        update("playing");
        timeline.play();
      } catch {
        // The example is complete without JavaScript animation.
        if (!disposed) {
          failed = true;
          timeline?.dispose();
          update(null);
          observer.disconnect();
        }
      } finally {
        loading = false;
      }
    }

    function sync() {
      if (disposed) return;
      if (state === "playing") {
        if (eligible()) timeline?.play();
        else timeline?.pause();
      } else if (!state && eligible()) {
        void load();
      }
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting && entry.intersectionRatio >= VISIBILITY_THRESHOLD;
        sync();
      },
      { threshold: VISIBILITY_THRESHOLD },
    );

    const onPreference = () => {
      timeline?.dispose();
      timeline = undefined;
      update(media.matches || failed ? null : "complete");
    };

    toggle.current = () => {
      if (media.matches || loading) return;
      if (state === "playing") {
        timeline?.pause();
        update("paused");
      } else if (timeline) {
        if (state === "complete") timeline.restart();
        else timeline.play();
        update("playing");
      } else {
        // Re-enabling motion requires an explicit replay before the first import.
        state = null;
        void load();
      }
    };

    observer.observe(root);
    media.addEventListener("change", onPreference);
    document.addEventListener("visibilitychange", sync);
    return () => {
      disposed = true;
      toggle.current = undefined;
      observer.disconnect();
      media.removeEventListener("change", onPreference);
      document.removeEventListener("visibilitychange", sync);
      timeline?.dispose();
    };
  }, []);

  return { figure, control: playback && controls[playback], toggle: () => toggle.current?.() };
}

// A fixed envelope for the illustrated utterance. Never sample the visitor's microphone.
const waveform = [
  2, 3, 5, 3, 7, 11, 8, 16, 23, 15, 10, 14, 8, 6, 4, 5, 10, 17, 25, 31, 21, 14, 23, 36, 44, 35, 23,
  16, 20, 10, 6, 4, 6, 9, 6, 4, 3, 4, 7, 16, 24, 15, 9, 20, 29, 15, 8, 4, 2, 3, 4, 8, 11, 7, 5, 11,
  19, 26, 18, 31, 42, 32, 21, 28, 39, 26, 16, 10, 8, 4, 3, 4, 9, 14, 20, 26, 15, 21, 11, 6, 4, 3, 6,
  8, 5, 3, 3, 2,
];

export function HeroExample() {
  const { figure, control, toggle } = useExamplePlayback();
  const { spoken, result, changedWord } = HERO_EXAMPLE;
  const [before, after] = result.split(changedWord);
  const [opening, correction] = spoken.split("…");
  const [revised, ending] = correction.split(changedWord);

  return (
    <figure className="gc-hero-figure" data-hero-example ref={figure}>
      <div className="gc-hero-audio">
        <div className="gc-audio-head">
          <span className="gc-hero-bars">
            <VoiceBars mode="idle" size={30} />
            You say
          </span>
          <span>
            Hold{" "}
            <span data-hero-key>
              <Keycap keys={["Option"]} size="sm" />
            </span>
          </span>
        </div>
        <p className="gc-hero-spoken">
          <span>{opening}…</span>
          <span className="gc-heard" data-hero-heard-line>
            {revised}
            {changedWord}
          </span>
          {ending}
        </p>
        <div className="gc-waveform" aria-hidden="true">
          {waveform.map((height, i) => (
            <i key={i} style={{ height: `${height * 2}%` }} />
          ))}
        </div>
      </div>
      <div className="gc-hero-trace" aria-hidden="true">
        <span data-hero-trace>
          <Sparkles size={18} />
        </span>
      </div>
      <div className="gc-hero-reply">
        <div className="gc-reply-bar">
          <span className="gc-window-dots" aria-hidden="true" />
          <Mail size={16} aria-hidden="true" /> Reply · Project review
        </div>
        <p className="gc-hero-result">
          {before}
          <mark>
            {changedWord}
            <span data-hero-highlight aria-hidden="true" />
          </mark>
          {after}
          <span data-hero-caret aria-hidden="true" />
        </p>
      </div>
      <figcaption>
        <div className="gc-example-caption">
          <span>Mac app example · Local polish</span>
          {control && (
            <button type="button" className="gc-hero-playback" onClick={toggle}>
              <control.icon size={15} aria-hidden="true" />
              {control.label}
            </button>
          )}
        </div>
        <p>With local polish on, an AI model on your Mac keeps the day you meant.</p>
      </figcaption>
    </figure>
  );
}
