/** Shared heading block for full application pages. */

import { cn } from "@/lib/utils";

interface PageHeaderProps {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}

/** Aligns page title, supporting text, and actions across every tab. */
export function PageHeader({
  title,
  description,
  actions,
  className,
}: PageHeaderProps): React.JSX.Element {
  return (
    <header className={cn("flex shrink-0 items-start justify-between gap-4 px-1", className)}>
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-[-0.025em] text-foreground">{title}</h1>
        {description && (
          <p className="mt-0.5 text-[13px] leading-5 text-muted-foreground">{description}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </header>
  );
}
