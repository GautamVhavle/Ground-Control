/**
 * Shared Framer Motion animation variants used across landing page sections.
 * The easing curve is a soft exponential ease-out for a restrained, editorial feel.
 */

/** Shared ease-out curve used by scroll reveals. */
export const EASE_OUT = [0.16, 1, 0.3, 1] as const;

const reveal = { duration: 0.6, ease: EASE_OUT };

/** Fade in while sliding up from 18px below. */
export const fadeUp = {
  hidden: { opacity: 0, y: 18 },
  visible: { opacity: 1, y: 0, transition: reveal },
};

/** Fade in from the left. */
export const fadeLeft = {
  hidden: { opacity: 0, x: -24 },
  visible: { opacity: 1, x: 0, transition: reveal },
};

/** Fade in from the right. */
export const fadeRight = {
  hidden: { opacity: 0, x: 24 },
  visible: { opacity: 1, x: 0, transition: reveal },
};

/** Scale up from 97%. */
export const scaleUp = {
  hidden: { opacity: 0, scale: 0.97 },
  visible: { opacity: 1, scale: 1, transition: reveal },
};

/** Blur in. */
export const blurIn = {
  hidden: { opacity: 0, filter: "blur(8px)" },
  visible: { opacity: 1, filter: "blur(0px)", transition: reveal },
};

/** Stagger children animations with 80ms delay between each. */
export const stagger = {
  visible: { transition: { staggerChildren: 0.08 } },
};

/** Faster stagger for dense grids. */
export const staggerFast = {
  visible: { transition: { staggerChildren: 0.05 } },
};

export const defaultTransition = reveal;
export const heroTransition = { duration: 0.8, ease: EASE_OUT };
export const smoothSpring = { type: "spring", stiffness: 120, damping: 22 };
