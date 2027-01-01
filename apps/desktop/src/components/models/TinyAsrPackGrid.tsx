import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import type { ModelInfoResponse } from "@/types/api";

interface TinyAsrPackGridProps {
  visibleModels: readonly ModelInfoResponse[];
  totalCount: number;
  showAll: boolean;
  onToggleShowAll: () => void;
  renderModel: (model: ModelInfoResponse) => ReactNode;
}

export function TinyAsrPackGrid({
  visibleModels,
  totalCount,
  showAll,
  onToggleShowAll,
  renderModel,
}: TinyAsrPackGridProps): React.JSX.Element {
  const canCollapse = totalCount > 6 && visibleModels.length !== totalCount;
  return (
    <div>
      <div className="grid gap-2.5 lg:grid-cols-2">
        {visibleModels.map((model) => renderModel(model))}
      </div>
      {(canCollapse || showAll) && totalCount > 6 && (
        <div className="mt-2.5 flex flex-col items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onToggleShowAll}
            className="h-7 rounded-md px-3 text-[11px] text-zinc-400 hover:text-zinc-100"
          >
            {showAll ? "Show fewer packs" : `Show all ${totalCount} TinyASR packs`}
          </Button>
          <span className="text-[10px] text-zinc-600">
            Showing {visibleModels.length} of {totalCount} packs
          </span>
        </div>
      )}
    </div>
  );
}
