/** Shared content frame used by every full application page. */

import { cn } from "@/lib/utils";

type PageWidth = "standard" | "history" | "wide";
type PageSpacing = "compact" | "default" | "relaxed";

interface PageShellProps {
  children: React.ReactNode;
  width?: PageWidth;
  spacing?: PageSpacing;
  fill?: boolean;
  className?: string;
}

const WIDTH_CLASS: Record<PageWidth, string> = {
  standard: "max-w-[900px]",
  history: "max-w-[980px]",
  wide: "max-w-[1040px]",
};

const SPACING_CLASS: Record<PageSpacing, string> = {
  compact: "gap-4",
  default: "gap-5",
  relaxed: "gap-6",
};

/** Centers a page in the shell and applies one consistent width and rhythm. */
export function PageShell({
  children,
  width = "standard",
  spacing = "default",
  fill = false,
  className,
}: PageShellProps): React.JSX.Element {
  return (
    <div
      data-page-shell="true"
      className={cn(
        "mx-auto flex w-full flex-col py-4",
        WIDTH_CLASS[width],
        SPACING_CLASS[spacing],
        fill && "h-[calc(100vh-56px)] min-h-0",
        className,
      )}
    >
      {children}
    </div>
  );
}
