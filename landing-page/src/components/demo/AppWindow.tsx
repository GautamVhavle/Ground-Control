/**
 * AppWindow: minimal window chrome used to frame every demo scene.
 * Styled like the Ground Control desktop app (dark surface, blue accent), so the
 * demos read as real product screenshots on the light landing page.
 */
import type { ReactNode } from "react";

/** Props for {@link AppWindow}. */
export interface AppWindowProps {
  /** Title shown in the bar, e.g. "Outlook: New message". */
  title?: string;
  /** Optional element on the right side of the title bar. */
  accessory?: ReactNode;
  /** Window body. */
  children: ReactNode;
  /** Extra wrapper classes. */
  className?: string;
  /** Extra body classes. */
  bodyClassName?: string;
}

/** A dark product window frame with muted traffic-light dots. */
export function AppWindow({
  title,
  accessory,
  children,
  className = "",
  bodyClassName = "",
}: AppWindowProps) {
  return (
    <div
      className={`overflow-hidden rounded-xl border border-white/[0.08] bg-[#0d0d12] shadow-[inset_0_1px_0_0_rgba(255,255,255,0.04),0_20px_50px_-24px_rgba(0,0,0,0.55)] ${className}`}
    >
      <div className="flex items-center gap-3 border-b border-white/[0.06] px-3.5 py-2.5">
        <span className="flex gap-1.5" aria-hidden="true">
          <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]/75" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]/75" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]/75" />
        </span>
        {title && <span className="truncate font-mono text-[11px] text-white/40">{title}</span>}
        {accessory && <span className="ml-auto">{accessory}</span>}
      </div>
      <div className={bodyClassName}>{children}</div>
    </div>
  );
}
