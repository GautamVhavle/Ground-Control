/**
 * ContextChip: a small pill showing what context the AI can see
 * (copied text, a screenshot or a file).
 */
import { motion } from "framer-motion";
import { ClipboardList, FileText, Image, type LucideIcon } from "lucide-react";

/** Kinds of context Ground Control can attach to a question. */
export type ContextKind = "text" | "screenshot" | "file";

/** Surface the chip sits on. */
export type ContextChipTone = "dark" | "light";

/** Props for {@link ContextChip}. */
export interface ContextChipProps {
  /** Type of context, controls the icon and colour. */
  kind: ContextKind;
  /** Label, e.g. "error.png" or "Q3-report.pdf". */
  label: string;
  /** Surface tone. Defaults to dark. */
  tone?: ContextChipTone;
  /** Extra wrapper classes. */
  className?: string;
}

const STYLE: Record<ContextChipTone, Record<ContextKind, { icon: LucideIcon; tone: string }>> = {
  dark: {
    text: { icon: ClipboardList, tone: "border-[#00ff88]/25 bg-[#00ff88]/[0.06] text-[#7dffc0]" },
    screenshot: { icon: Image, tone: "border-[#00d4ff]/25 bg-[#00d4ff]/[0.06] text-[#8be9ff]" },
    file: { icon: FileText, tone: "border-[#a78bfa]/25 bg-[#a78bfa]/[0.06] text-[#cdbcff]" },
  },
  light: {
    text: { icon: ClipboardList, tone: "border-emerald-200 bg-emerald-50 text-emerald-700" },
    screenshot: { icon: Image, tone: "border-blue-200 bg-blue-50 text-blue-700" },
    file: { icon: FileText, tone: "border-violet-200 bg-violet-50 text-violet-700" },
  },
};

/** A context attachment pill that slides in when mounted. */
export function ContextChip({
  kind,
  label,
  tone = "dark",
  className = "",
}: ContextChipProps) {
  const { icon: Icon, tone: toneClass } = STYLE[tone][kind];
  return (
    <motion.span
      initial={{ opacity: 0, y: 6, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -4, scale: 0.95 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px] ${toneClass} ${className}`}
    >
      <Icon className="h-3 w-3" aria-hidden="true" />
      {label}
    </motion.span>
  );
}
