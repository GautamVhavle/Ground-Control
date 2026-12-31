import gsap from "gsap";

export interface HeroTimelineControls {
  play: () => void;
  pause: () => void;
  restart: () => void;
  dispose: () => void;
}

function readIdleScale(bar: HTMLElement, index: number): number {
  const inline = Number.parseFloat(bar.style.getPropertyValue("--bar-scale"));
  if (Number.isFinite(inline) && inline > 0) return inline;

  const matrix = window.getComputedStyle(bar).transform;
  const match = matrix.match(/^matrix\(([^)]+)\)$/);
  if (match) {
    const values = match[1].split(",").map((value) => Number.parseFloat(value.trim()));
    const scaleY = values[3];
    if (Number.isFinite(scaleY) && scaleY > 0) return scaleY;
  }

  return [0.34, 0.5, 0.66, 0.5, 0.34][index] ?? 0.4;
}

/** One finite, paused GSAP timeline for the hero's corrected dictation example. */
export function createHeroTimeline(root: HTMLElement, onFinish: () => void): HeroTimelineControls {
  let disposed = false;
  let timeline: gsap.core.Timeline | null = null;

  const context = gsap.context(() => {
    const key = root.querySelector<HTMLElement>("[data-hero-key]");
    const bars = Array.from(
      root.querySelectorAll<HTMLElement>(".gc-hero-bars .gc-voice-bars__bar"),
    );
    const underline = root.querySelector<HTMLElement>("[data-hero-heard-line]");
    const wave = root.querySelectorAll(".gc-waveform i");
    const trace = root.querySelector<HTMLElement>("[data-hero-trace]");
    const highlight = root.querySelector<HTMLElement>("[data-hero-highlight]");
    const caret = root.querySelector<HTMLElement>("[data-hero-caret]");
    const idleScales = bars.map(readIdleScale);

    const tl = gsap.timeline({
      paused: true,
      defaults: { ease: "power2.out" },
      onComplete: () => {
        if (!disposed) onFinish();
      },
    });

    tl.addLabel("hold", 0)
      .addLabel("listen", 0.16)
      .addLabel("release", 1.45)
      .addLabel("correct", 1.75)
      .addLabel("paste", 2.35)
      .set(key, { y: 0 }, 0)
      .set(underline, { backgroundSize: "0% 2px" }, 0)
      .set(trace, { scale: 0.9, opacity: 0.75 }, 0)
      .set(highlight, { scaleX: 0 }, 0)
      .set(caret, { opacity: 0, scaleY: 0.7 }, 0);

    if (bars.length > 0) {
      tl.set(bars, { scaleY: (index: number) => idleScales[index] ?? 0.4 }, 0)
        .to(
          bars,
          {
            scaleY: (index: number) => Math.min(1, (idleScales[index] ?? 0.4) + 0.42),
            duration: 0.25,
            ease: "sine.inOut",
            stagger: 0.04,
          },
          "listen+=0.02",
        )
        .to(
          bars,
          {
            scaleY: (index: number) => idleScales[index] ?? 0.4,
            duration: 0.18,
            ease: "sine.inOut",
            stagger: 0.035,
          },
          "listen+=0.32",
        )
        .to(
          bars,
          {
            scaleY: (index: number) => Math.min(1, (idleScales[index] ?? 0.4) + 0.33),
            duration: 0.22,
            ease: "sine.inOut",
            stagger: 0.04,
          },
          "listen+=0.58",
        )
        .to(
          bars,
          {
            scaleY: (index: number) => idleScales[index] ?? 0.4,
            duration: 0.2,
            ease: "sine.inOut",
            stagger: 0.025,
          },
          "release-=0.3",
        );
    }

    if (key) {
      tl.to(key, { y: 2, duration: 0.16, ease: "power2.out" }, "hold").to(
        key,
        { y: 0, duration: 0.16, ease: "power2.out" },
        "release",
      );
    }

    tl.fromTo(
      wave,
      { scaleY: 0.3, opacity: 0.5 },
      {
        scaleY: 1,
        opacity: 1,
        stagger: { amount: 1 },
        duration: 0.26,
        ease: "sine.out",
      },
      "listen",
    );
    if (underline) tl.to(underline, { backgroundSize: "100% 2px", duration: 0.95 }, "listen");

    if (trace) {
      tl.to(trace, { scale: 1, opacity: 1, duration: 0.28 }, "release");
    }

    if (highlight) {
      tl.to(highlight, { scaleX: 1, duration: 0.52, ease: "power2.out" }, "correct");
    }

    if (caret) {
      tl.to(caret, { opacity: 1, scaleY: 1, duration: 0.2, ease: "power2.out" }, "correct+=0.1")
        .to(caret, { opacity: 0.25, duration: 0.12, ease: "sine.inOut" }, "paste")
        .to(caret, { opacity: 1, duration: 0.16, ease: "sine.inOut" }, "paste+=0.12");
    }

    tl.to({}, { duration: 1.25 }, "paste");
    timeline = tl;
  }, root);

  return {
    play() {
      if (!disposed) timeline?.play();
    },
    pause() {
      timeline?.pause();
    },
    restart() {
      if (!disposed) timeline?.restart();
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      context.revert();
      timeline = null;
    },
  };
}
