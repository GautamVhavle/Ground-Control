/**
 * Presenter laser pointer and doodle layer.
 *
 * Replaces the system cursor with a glowing red dot and lets the presenter draw
 * freehand annotations by dragging. Strokes hold briefly, then fade out on their
 * own. Toggle with `L`, clear everything with `C`.
 */
import { useEffect, useRef, useState } from "react";

const HOLD_MS = 1400;
const FADE_MS = 1100;
const LASER_RGB = "255, 48, 48";
/** Drags that begin on a control navigate instead of drawing. */
const INTERACTIVE = "button, a, input, select, textarea, [role='button']";

interface Point {
  x: number;
  y: number;
}

interface Stroke {
  points: Point[];
  /** Timestamp of the last added point; the fade clock starts from here. */
  touchedAt: number;
  drawing: boolean;
}

interface LaserPointerProps {
  /** Changing this value erases every stroke - used to reset on slide change. */
  clearToken: number;
}

/** Glowing pointer plus fading freehand annotations, drawn above the stage. */
export function LaserPointer({ clearToken }: LaserPointerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dotRef = useRef<HTMLDivElement>(null);
  const strokesRef = useRef<Stroke[]>([]);
  const frameRef = useRef<number | null>(null);
  const [enabled, setEnabled] = useState(true);

  useEffect(() => {
    strokesRef.current = [];
  }, [clearToken]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "l" || event.key === "L") {
        setEnabled((current) => !current);
      } else if (event.key === "c" || event.key === "C" || event.key === "Escape") {
        strokesRef.current = [];
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!enabled) {
      strokesRef.current = [];
      return;
    }

    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;

    const resize = () => {
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.floor(window.innerWidth * ratio);
      canvas.height = Math.floor(window.innerHeight * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    };

    const render = () => {
      const now = performance.now();
      context.clearRect(0, 0, window.innerWidth, window.innerHeight);

      strokesRef.current = strokesRef.current.filter((stroke) => {
        const alpha = strokeAlpha(stroke, now);
        if (alpha <= 0) return false;
        paintStroke(context, stroke, alpha);
        return true;
      });

      frameRef.current = strokesRef.current.length > 0 ? requestAnimationFrame(render) : null;
    };

    const wake = () => {
      if (frameRef.current === null) frameRef.current = requestAnimationFrame(render);
    };

    const onPointerMove = (event: PointerEvent) => {
      const dot = dotRef.current;
      if (dot) {
        dot.style.opacity = "1";
        dot.style.transform = `translate3d(${event.clientX}px, ${event.clientY}px, 0) translate(-50%, -50%)`;
      }

      const active = strokesRef.current.at(-1);
      if (!active?.drawing) return;
      active.points.push({ x: event.clientX, y: event.clientY });
      active.touchedAt = performance.now();
      wake();
    };

    const onPointerDown = (event: PointerEvent) => {
      if (event.button !== 0) return;
      if (event.target instanceof Element && event.target.closest(INTERACTIVE)) return;
      event.preventDefault();
      strokesRef.current.push({
        points: [{ x: event.clientX, y: event.clientY }],
        touchedAt: performance.now(),
        drawing: true,
      });
      wake();
    };

    const endStroke = () => {
      const active = strokesRef.current.at(-1);
      if (!active?.drawing) return;
      active.drawing = false;
      active.touchedAt = performance.now();
      wake();
    };

    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointerup", endStroke);
    window.addEventListener("pointercancel", endStroke);
    document.body.style.cursor = "none";

    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointerup", endStroke);
      window.removeEventListener("pointercancel", endStroke);
      document.body.style.cursor = "";
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    };
  }, [enabled]);

  if (!enabled) return null;

  return (
    <div className="pointer-events-none fixed inset-0 z-[60]">
      <canvas ref={canvasRef} className="h-full w-full" />
      <div
        ref={dotRef}
        aria-hidden
        className="absolute top-0 left-0 h-[18px] w-[18px] rounded-full will-change-transform"
        style={{
          opacity: 0,
          background: `radial-gradient(circle, rgba(255,255,255,0.95) 0%, rgba(${LASER_RGB},0.95) 38%, rgba(${LASER_RGB},0) 72%)`,
          boxShadow: `0 0 14px 4px rgba(${LASER_RGB},0.55), 0 0 34px 12px rgba(${LASER_RGB},0.28)`,
        }}
      />
    </div>
  );
}

/** Opacity of a stroke: solid while held, then a linear fade to nothing. */
function strokeAlpha(stroke: Stroke, now: number): number {
  if (stroke.drawing) return 1;
  const age = now - stroke.touchedAt;
  if (age <= HOLD_MS) return 1;
  return Math.max(0, 1 - (age - HOLD_MS) / FADE_MS);
}

/** Paints one stroke as a soft red glow with a bright core. */
function paintStroke(context: CanvasRenderingContext2D, stroke: Stroke, alpha: number): void {
  const { points } = stroke;
  if (points.length === 0) return;

  context.save();
  context.lineCap = "round";
  context.lineJoin = "round";
  context.globalCompositeOperation = "lighter";

  if (points.length === 1) {
    const [point] = points;
    context.fillStyle = `rgba(${LASER_RGB}, ${alpha})`;
    context.shadowColor = `rgba(${LASER_RGB}, ${alpha})`;
    context.shadowBlur = 16;
    context.beginPath();
    context.arc(point.x, point.y, 3.5, 0, Math.PI * 2);
    context.fill();
    context.restore();
    return;
  }

  tracePath(context, points);
  context.shadowColor = `rgba(${LASER_RGB}, ${alpha})`;
  context.shadowBlur = 18;
  context.lineWidth = 7;
  context.strokeStyle = `rgba(${LASER_RGB}, ${alpha * 0.5})`;
  context.stroke();

  context.shadowBlur = 0;
  context.lineWidth = 2.6;
  context.strokeStyle = `rgba(255, 205, 205, ${alpha})`;
  context.stroke();
  context.restore();
}

/** Builds a smoothed path through the sampled points using midpoint curves. */
function tracePath(context: CanvasRenderingContext2D, points: Point[]): void {
  context.beginPath();
  context.moveTo(points[0].x, points[0].y);

  for (let i = 1; i < points.length - 1; i += 1) {
    const current = points[i];
    const nextPoint = points[i + 1];
    context.quadraticCurveTo(
      current.x,
      current.y,
      (current.x + nextPoint.x) / 2,
      (current.y + nextPoint.y) / 2,
    );
  }

  const last = points[points.length - 1];
  context.lineTo(last.x, last.y);
}
