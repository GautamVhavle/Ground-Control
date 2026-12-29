/**
 * TypingBox: text that types itself character by character, with a caret.
 * Used for "your words appear where the cursor is" moments.
 */
import { useEffect, useState } from "react";
import { useReducedMotion } from "framer-motion";

/** Props for {@link TypingBox}. */
export interface TypingBoxProps {
  /** Text to type. Changing it restarts typing. */
  text: string;
  /** Start typing when true; when false nothing is shown except the caret. */
  active?: boolean;
  /** Milliseconds per character. */
  speed?: number;
  /** Show a blinking caret. */
  caret?: boolean;
  /** Text shown while not active. */
  placeholder?: string;
  /** Extra classes. */
  className?: string;
}

/**
 * Types `text` progressively while `active`.
 * @param text Full text to reveal.
 * @param active Whether typing runs.
 * @param speed Milliseconds per character.
 * @returns Number of characters currently visible.
 */
function useTypewriter(text: string, active: boolean, speed: number): number {
  const reduce = useReducedMotion() ?? false;
  const [count, setCount] = useState(0);
  const [typedText, setTypedText] = useState(text);

  // Restart typing when the text changes (React's "adjust state during render" pattern).
  if (typedText !== text) {
    setTypedText(text);
    setCount(0);
  }

  useEffect(() => {
    if (!active || reduce || count >= text.length) return;
    const id = window.setTimeout(() => setCount((c) => c + 1), speed);
    return () => window.clearTimeout(id);
  }, [active, reduce, count, text, speed]);

  if (!active) return 0;
  return reduce ? text.length : count;
}

/** A self-typing line of text. */
export function TypingBox({
  text,
  active = true,
  speed = 28,
  caret = true,
  placeholder = "",
  className = "",
}: TypingBoxProps) {
  const count = useTypewriter(text, active, speed);
  const shown = text.slice(0, count);
  return (
    <span className={className}>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true">
        {shown || (!active && placeholder ? <span className="opacity-40">{placeholder}</span> : null)}
        {caret && (
          <span className="animate-caret ml-px inline-block h-[1.05em] w-[2px] translate-y-[0.15em] bg-[#3B82F6]" />
        )}
      </span>
    </span>
  );
}
