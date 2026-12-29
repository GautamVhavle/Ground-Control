import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { PageId } from "@/stores/navigation";

interface NavItemProps {
  id: PageId;
  label: string;
  icon: LucideIcon;
  isActive: boolean;
  onClick: (id: PageId) => void;
  /** Called on hover/focus so the page chunk can be fetched ahead of the click. */
  onPrefetch?: (id: PageId) => void;
}

export function NavItem({ id, label, icon: Icon, isActive, onClick, onPrefetch }: NavItemProps) {
  return (
    <button
      type="button"
      onClick={() => onClick(id)}
      onMouseEnter={() => onPrefetch?.(id)}
      onFocus={() => onPrefetch?.(id)}
      aria-current={isActive ? "page" : undefined}
      className={cn(
        "flex h-8 w-full items-center gap-2.5 rounded-[8px] px-2.5 text-[12.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        isActive
          ? "bg-white/[0.095] text-white shadow-[inset_0_1px_0_rgba(255,255,255,.055)]"
          : "text-[#a1a1aa] hover:bg-white/[0.045] hover:text-foreground",
      )}
    >
      <Icon className="h-[15px] w-[15px] shrink-0" strokeWidth={1.8} aria-hidden />
      <span>{label}</span>
    </button>
  );
}
