/**
 * Reusable surface card used across landing page feature grids.
 * White paper card with a hairline border and a soft hover shadow.
 */
import type { ReactNode } from "react";

/**
 * Shared Tailwind className string for the standard landing page card style.
 * Import this into animated (`motion.div`) cards where the `Card` component
 * cannot be used directly.
 *
 * @example
 * ```tsx
 * <motion.div className={`${CARD_CLASS} p-6 sm:p-8 col-span-2`}>…</motion.div>
 * ```
 */
export const CARD_CLASS =
  "rounded-2xl border border-line bg-card shadow-[0_1px_2px_rgba(17,17,19,0.04)] transition-[border-color,box-shadow] duration-300 hover:border-line-strong hover:shadow-[0_12px_32px_-20px_rgba(17,17,19,0.18)]";

interface CardProps {
  children: ReactNode;
  /** Additional Tailwind classes (padding, column span, etc.) */
  className?: string;
}

/**
 * Standard landing page card with consistent border, background, and hover transition.
 * Use `className` to extend with padding, grid span, or other layout utilities.
 */
export function Card({ children, className = "" }: CardProps) {
  return <div className={`${CARD_CLASS} ${className}`}>{children}</div>;
}
