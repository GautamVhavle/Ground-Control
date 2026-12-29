/**
 * Full-screen splash shown on launch until the backend is ready.
 *
 * Logo pulses with a heartbeat scale animation; the title fades in after
 * the first beat. Both fade out together at the end.
 * Dismissed once the backend is up (and the minimum display time has passed),
 * or after the maximum display time regardless of backend state.
 * Respects `prefers-reduced-motion` - shows a simple fade only.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { m, AnimatePresence, useReducedMotion } from "framer-motion";

import { useBackendHealth } from "@/hooks/useBackendHealth";
import { LOGO_SRC } from "@/lib/assets";

/** Minimum time in ms before the splash begins fading, so it never flashes. */
export const SPLASH_MIN_MS = 800;
/** Hard cap in ms including fade-out; after this the app shows its connecting indicator. */
export const SPLASH_MAX_MS = 5_000;
/** Fade-out duration in ms. */
export const FADE_OUT_MS = 800;

interface SplashScreenProps {
  /** Called after the splash has fully faded out. */
  onDone: () => void;
}

/**
 * Heartbeat splash screen shown at app launch.
 */
export function SplashScreen({ onDone }: SplashScreenProps): React.JSX.Element {
  // Latched so a later backend restart cannot bring the splash back.
  const [dismissed, setDismissed] = useState(false);
  const { isUp } = useBackendHealth();
  const visible = !dismissed;
  const prefersReduced = useReducedMotion();

  // Refs (not state) so timer callbacks can read the latest values and act
  // synchronously, without waiting on an extra render/effect round-trip.
  const isUpRef = useRef(isUp);
  isUpRef.current = isUp;
  const minElapsedRef = useRef(false);
  const dismissedRef = useRef(false);
  const doneTimerRef = useRef<number | null>(null);

  const dismiss = useCallback(() => {
    if (dismissedRef.current) return;
    dismissedRef.current = true;
    setDismissed(true);
    doneTimerRef.current = window.setTimeout(onDone, FADE_OUT_MS);
  }, [onDone]);

  useEffect(() => {
    const minTimer = window.setTimeout(() => {
      minElapsedRef.current = true;
      if (isUpRef.current) dismiss();
    }, SPLASH_MIN_MS);
    const maxTimer = window.setTimeout(dismiss, SPLASH_MAX_MS - FADE_OUT_MS);

    return () => {
      window.clearTimeout(minTimer);
      window.clearTimeout(maxTimer);
      if (doneTimerRef.current !== null) window.clearTimeout(doneTimerRef.current);
    };
  }, [dismiss]);

  useEffect(() => {
    if (minElapsedRef.current && isUp) dismiss();
  }, [isUp, dismiss]);

  // Heartbeat keyframes: quick double-pump then settle
  const heartbeatScale = prefersReduced
    ? [1]
    : [1, 1.14, 1, 1.10, 1, 1.14, 1, 1.10, 1];

  const heartbeatTimes = [0, 0.08, 0.18, 0.26, 0.36, 0.58, 0.68, 0.76, 1];

  return (
    <AnimatePresence>
      {visible && (
        <m.div
          key="splash"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: FADE_OUT_MS / 1000, ease: "easeInOut" }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 9999,
            background:
              "radial-gradient(circle at 28% 12%, rgba(41,202,235,.28), transparent 42%), linear-gradient(145deg, #07172c, #050918 65%, #15103a)",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: "28px",
            userSelect: "none",
          }}
        >
          {/* Logo with heartbeat */}
          <m.img
            src={LOGO_SRC}
            alt="Ground Control"
            draggable={false}
            initial={{ opacity: 0, scale: 0.8 }}
            animate={{
              opacity: 1,
              scale: heartbeatScale,
            }}
            transition={
              prefersReduced
                ? { duration: 0.4, ease: "easeOut" }
                : {
                    opacity: { duration: 0.5, ease: "easeOut" },
                    scale: {
                      duration: 3.6,
                      repeat: Infinity,
                      repeatDelay: 0.2,
                      times: heartbeatTimes,
                      ease: "easeInOut",
                    },
                  }
            }
            style={{
              width: 120,
              height: 120,
              objectFit: "contain",
              filter: "drop-shadow(0 0 32px rgba(92,231,255,0.42))",
            }}
          />

          {/* App title fades in after first heartbeat */}
          <m.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={
              prefersReduced
                ? { duration: 0.4 }
                : { delay: 0.5, duration: 0.6, ease: "easeOut" }
            }
            style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "6px" }}
          >
            <span
              style={{
                fontSize: "28px",
                fontWeight: 700,
                color: "#F5F5F7",
                fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Display, sans-serif",
                letterSpacing: "0.03em",
              }}
            >
              Ground Control
            </span>
            <span
              style={{
                fontSize: "13px",
                color: "#A1A1AB",
                letterSpacing: "0.04em",
                fontFamily: "inherit",
              }}
            >
              Local-first AI transcription
            </span>
          </m.div>

          {/* Subtle loading dots */}
          <m.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.2, duration: 0.4 }}
            style={{ display: "flex", gap: "6px", marginTop: "8px" }}
          >
            {[0, 1, 2].map((i) => (
              <m.span
                key={i}
                animate={
                  prefersReduced
                    ? { opacity: 0.4 }
                    : { opacity: [0.25, 1, 0.25] }
                }
                transition={
                  prefersReduced
                    ? {}
                    : {
                        duration: 1.2,
                        repeat: Infinity,
                        delay: i * 0.2,
                        ease: "easeInOut",
                      }
                }
                style={{
                  display: "block",
                  width: "5px",
                  height: "5px",
                  borderRadius: "50%",
                  background: "#0A84FF",
                }}
              />
            ))}
          </m.div>
        </m.div>
      )}
    </AnimatePresence>
  );
}

