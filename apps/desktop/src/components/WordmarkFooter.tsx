/**
 * WordmarkFooter - giant animated brand wordmark.
 *
 * A metallic radial-gradient shine follows the cursor via lerped 60fps
 * rAF loops with direct DOM writes - zero React re-renders while tracking.
 * A vertical mask fades the bottom of the text for a half-clip effect.
 */

import { useState, useRef, useEffect, useCallback } from "react";
import { m } from "framer-motion";

/* ── Helpers ── */

function makeShine(x: number, y: number): string {
  return `radial-gradient(ellipse 100% 100% at ${x.toFixed(1)}% ${y.toFixed(1)}%, rgba(255,255,255,.50) 0%, rgba(255,255,255,.32) 24%, rgba(255,255,255,.16) 50%, rgba(255,255,255,.05) 100%)`;
}

const VMASK =
  "linear-gradient(to bottom, black 0%, black 45%, rgba(0,0,0,.65) 72%, rgba(0,0,0,.40) 100%)";

/* ── Component ── */

export function WordmarkFooter() {
  const [inView, setInView] = useState(false);
  const sectionRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);

  /* Cursor-tracking refs - no state, no re-renders */
  const hovering = useRef(false);
  const curX = useRef(50);
  const curY = useRef(30);
  const tgtX = useRef(50);
  const tgtY = useRef(30);
  const raf = useRef(0);

  const paint = useCallback(() => {
    curX.current += (tgtX.current - curX.current) * 0.1;
    curY.current += (tgtY.current - curY.current) * 0.1;

    if (textRef.current) {
      textRef.current.style.backgroundImage = makeShine(curX.current, curY.current);
    }

    const dx = Math.abs(tgtX.current - curX.current);
    const dy = Math.abs(tgtY.current - curY.current);
    if (hovering.current || dx > 0.05 || dy > 0.05) {
      raf.current = requestAnimationFrame(paint);
    }
  }, []);

  const onMove = useCallback(
    (e: React.MouseEvent) => {
      const r = sectionRef.current?.getBoundingClientRect();
      if (!r) return;
      tgtX.current = ((e.clientX - r.left) / r.width) * 100;
      tgtY.current = ((e.clientY - r.top) / r.height) * 100;
      if (!hovering.current) {
        hovering.current = true;
        raf.current = requestAnimationFrame(paint);
      }
    },
    [paint],
  );

  const onLeave = useCallback(() => {
    hovering.current = false;
    tgtX.current = 50;
    tgtY.current = 30;
    raf.current = requestAnimationFrame(paint);
  }, [paint]);

  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }
    const obs = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setInView(true);
          obs.disconnect();
        }
      },
      { threshold: 0.1 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  return (
    <div
      ref={sectionRef}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
      style={{
        position: "relative",
        width: "100%",
        overflowY: "hidden",
        overflowX: "visible",
        background: "transparent",
        height: "clamp(110px, 14vw, 200px)",
        borderRadius: 0,
        cursor: "default",
      }}
    >
      {/* Wordmark */}
      <m.div
        initial={{ opacity: 0, y: 14 }}
        animate={inView ? { opacity: 1, y: 0 } : {}}
        transition={{ type: "spring", stiffness: 260, damping: 28 }}
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transform: "translateY(30%)",
          pointerEvents: "none",
        }}
      >
        <span
          ref={textRef}
          style={{
            width: "100%",
            fontSize: "clamp(50px, 14vw, 150px)",
            fontWeight: 700,
            letterSpacing: "-0.05em",
            lineHeight: 1,
            backgroundImage: makeShine(50, 30),
            WebkitBackgroundClip: "text",
            backgroundClip: "text",
            WebkitTextFillColor: "transparent",
            maskImage: VMASK,
            WebkitMaskImage: VMASK,
            userSelect: "none",
            whiteSpace: "nowrap",
          }}
        >
          Ground Control
        </span>
      </m.div>

    </div>
  );
}

