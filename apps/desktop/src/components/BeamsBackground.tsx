/**
 * BeamsBackground - animated light-beam canvas overlay.
 *
 * Renders blurred diagonal beams in the app's blue accent palette.
 * Each beam is blurred once into an offscreen sprite; frames only `drawImage` the sprites.
 * The canvas renders at half device resolution (CSS upscales it), is capped at 30 fps,
 * and pauses while the document is hidden. With reduced motion a single static frame is drawn.
 * Designed to sit as an `absolute inset-0` layer behind page content.
 */

import { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";

interface Beam {
  x: number;
  y: number;
  width: number;
  length: number;
  angle: number;
  speed: number;
  opacity: number;
  hue: number;
  pulse: number;
  pulseSpeed: number;
  sprite: HTMLCanvasElement | null;
}

const BEAM_COUNT = 18;
/** Canvas resolution relative to device pixels; the beams are blurred so nothing is lost. */
const RENDER_SCALE = 0.5;
/** Frames closer together than this (ms) are skipped, capping the loop near 30 fps. */
const MIN_FRAME_INTERVAL_MS = 33;
const REFERENCE_FRAME_MS = 1000 / 60;
const MAX_FRAME_STEPS = 3;
/** Sprite blur radius in CSS px (former canvas blur 35px plus the removed CSS blur 15px). */
const BLUR_RADIUS_PX = 38;
const SPRITE_PADDING_PX = BLUR_RADIUS_PX * 3;
/** Resize events are coalesced so sprites are rebuilt once per resize gesture. */
const RESIZE_DEBOUNCE_MS = 150;

function createBeam(width: number, height: number): Beam {
  const angle = -35 + Math.random() * 10;
  return {
    x: Math.random() * width * 1.5 - width * 0.25,
    y: Math.random() * height * 1.5 - height * 0.25,
    width: 30 + Math.random() * 60,
    length: height * 2.5,
    angle,
    speed: 0.4 + Math.random() * 0.8,
    // Keep beams very dim so they don't overwhelm the dark UI
    opacity: 0.06 + Math.random() * 0.08,
    // Blue accent range: 210–230 (matches #3B82F6 at hsl ~217)
    hue: 210 + Math.random() * 20,
    pulse: Math.random() * Math.PI * 2,
    pulseSpeed: 0.015 + Math.random() * 0.02,
    sprite: null,
  };
}

function resetBeam(beam: Beam, index: number, totalBeams: number, canvasWidth: number, canvasHeight: number): void {
  const column = index % 3;
  const spacing = canvasWidth / 3;
  beam.y = canvasHeight + 100;
  beam.x = column * spacing + spacing / 2 + (Math.random() - 0.5) * spacing * 0.5;
  beam.width = 80 + Math.random() * 80;
  beam.speed = 0.4 + Math.random() * 0.6;
  beam.hue = 210 + (index * 20) / totalBeams;
  beam.opacity = 0.05 + Math.random() * 0.08;
}

/** Renders a fully-opaque, pre-blurred beam; per-frame opacity is applied via `globalAlpha`. */
function createSprite(beam: Beam, scale: number): HTMLCanvasElement | null {
  const sprite = document.createElement("canvas");
  sprite.width = Math.max(1, Math.ceil((beam.width + SPRITE_PADDING_PX * 2) * scale));
  sprite.height = Math.max(1, Math.ceil((beam.length + SPRITE_PADDING_PX * 2) * scale));
  const sctx = sprite.getContext("2d");
  if (!sctx) return null;

  sctx.scale(scale, scale);
  // Canvas filter lengths ignore the transform, so the radius is given in sprite pixels.
  sctx.filter = `blur(${BLUR_RADIUS_PX * scale}px)`;
  const grad = sctx.createLinearGradient(0, SPRITE_PADDING_PX, 0, SPRITE_PADDING_PX + beam.length);
  const color = (alpha: number): string => `hsla(${beam.hue}, 80%, 60%, ${alpha})`;
  grad.addColorStop(0, color(0));
  grad.addColorStop(0.1, color(0.5));
  grad.addColorStop(0.4, color(1));
  grad.addColorStop(0.6, color(1));
  grad.addColorStop(0.9, color(0.5));
  grad.addColorStop(1, color(0));
  sctx.fillStyle = grad;
  sctx.fillRect(SPRITE_PADDING_PX, SPRITE_PADDING_PX, beam.width, beam.length);
  return sprite;
}

/** Decorative animated beams; fills its positioned parent and ignores pointer events. */
export function BeamsBackground(): React.JSX.Element {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let beams: Beam[] = [];
    let rafId = 0;
    let lastFrameTime = 0;
    let w = 0;
    let h = 0;
    let scale = RENDER_SCALE;
    let resizeTimer: number | undefined;

    function build(): void {
      if (!canvas) return;
      const dpr = window.devicePixelRatio || 1;
      scale = RENDER_SCALE * dpr;
      const rect = canvas.parentElement?.getBoundingClientRect();
      w = rect?.width || window.innerWidth;
      h = rect?.height || window.innerHeight;
      canvas.width = Math.max(1, Math.round(w * scale));
      canvas.height = Math.max(1, Math.round(h * scale));
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      beams = Array.from({ length: BEAM_COUNT }, () => createBeam(w, h));
      for (const beam of beams) beam.sprite = createSprite(beam, scale);
    }

    function draw(): void {
      if (!ctx) return;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
      for (const beam of beams) {
        if (!beam.sprite) continue;
        ctx.setTransform(scale, 0, 0, scale, 0, 0);
        ctx.translate(beam.x, beam.y);
        ctx.rotate((beam.angle * Math.PI) / 180);
        ctx.globalAlpha = beam.opacity * (0.8 + Math.sin(beam.pulse) * 0.2);
        ctx.drawImage(
          beam.sprite,
          -beam.width / 2 - SPRITE_PADDING_PX,
          -SPRITE_PADDING_PX,
          beam.sprite.width / scale,
          beam.sprite.height / scale,
        );
      }
      ctx.globalAlpha = 1;
    }

    function advance(steps: number): void {
      beams.forEach((beam, i) => {
        beam.y -= beam.speed * steps;
        beam.pulse += beam.pulseSpeed * steps;
        if (beam.y + beam.length < -100) {
          resetBeam(beam, i, beams.length, w, h);
          beam.sprite = createSprite(beam, scale);
        }
      });
    }

    function frame(now: number): void {
      if (lastFrameTime !== 0 && now - lastFrameTime < MIN_FRAME_INTERVAL_MS) {
        rafId = requestAnimationFrame(frame);
        return;
      }
      // Scale motion by elapsed time so the 30 fps cap keeps the original 60 fps pace.
      const steps =
        lastFrameTime === 0 ? 1 : Math.min((now - lastFrameTime) / REFERENCE_FRAME_MS, MAX_FRAME_STEPS);
      lastFrameTime = now;
      advance(steps);
      draw();
      rafId = requestAnimationFrame(frame);
    }

    function start(): void {
      if (rafId !== 0 || document.hidden) return;
      lastFrameTime = 0;
      rafId = requestAnimationFrame(frame);
    }

    function stop(): void {
      if (rafId === 0) return;
      cancelAnimationFrame(rafId);
      rafId = 0;
    }

    function handleResize(): void {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(() => {
        resizeTimer = undefined;
        build();
        draw();
      }, RESIZE_DEBOUNCE_MS);
    }

    function handleVisibility(): void {
      if (document.hidden) stop();
      else start();
    }

    build();
    draw();
    window.addEventListener("resize", handleResize);

    if (!reducedMotion) {
      document.addEventListener("visibilitychange", handleVisibility);
      start();
    }

    return () => {
      window.removeEventListener("resize", handleResize);
      window.clearTimeout(resizeTimer);
      document.removeEventListener("visibilitychange", handleVisibility);
      stop();
    };
  }, [reducedMotion]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      className="pointer-events-none absolute inset-0 h-full w-full"
    />
  );
}
