import { RotateCcw, Search } from "lucide-react";

import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { TASK_LABELS, TASK_ORDER } from "@/lib/modelCatalog";
import type {
  HardwareFilter,
  ModelFilters,
  ModelSort,
  ModelStatusFilter,
  ModelTask,
} from "@/lib/modelCatalog";
import { cn } from "@/lib/utils";

interface ModelsToolbarProps {
  filters: ModelFilters;
  counts: Record<ModelTask, number>;
  providers: string[];
  languages: Array<{ code: string; label: string }>;
  resultCount: number;
  totalCount: number;
  hasActiveFilters: boolean;
  onChange: (patch: Partial<ModelFilters>) => void;
  onReset: () => void;
}

const SELECT_CLASS =
  "h-8 rounded-lg border border-white/[0.075] bg-[#17181d] px-2 text-[11px] text-zinc-300 outline-none transition-colors hover:border-white/[0.14] focus:ring-2 focus:ring-[#0A84FF]/45";

export function ModelsToolbar({
  filters,
  counts,
  providers,
  languages,
  resultCount,
  totalCount,
  hasActiveFilters,
  onChange,
  onReset,
}: ModelsToolbarProps): React.JSX.Element {
  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative min-w-0 flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500"
            aria-hidden="true"
          />
          <Input
            value={filters.search}
            onChange={(event) => onChange({ search: event.currentTarget.value })}
            placeholder="Search models, languages, providers"
            aria-label="Search models"
            className="h-9 rounded-[10px] border-white/[0.075] bg-white/[0.035] pl-8 text-xs placeholder:text-zinc-600"
          />
        </div>
        <div
          role="tablist"
          aria-label="Model category"
          className="flex max-w-full shrink-0 items-center gap-0.5 overflow-x-auto rounded-[10px] border border-white/[0.07] bg-white/[0.03] p-1"
        >
          {TASK_ORDER.map((task) => {
            const selected = filters.task === task;
            return (
              <button
                key={task}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => onChange({ task })}
                className={cn(
                  "inline-flex min-h-7 shrink-0 items-center gap-1.5 rounded-[7px] px-2.5 text-[11px] font-medium transition-colors",
                  selected
                    ? "bg-white/[0.11] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                    : "text-zinc-500 hover:text-zinc-200",
                )}
              >
                {TASK_LABELS[task]}
                <span
                  className={cn(
                    "text-[9.5px] tabular-nums",
                    selected ? "text-zinc-400" : "text-zinc-600",
                  )}
                >
                  {counts[task]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        {providers.length > 1 && (
          <select
            value={filters.provider}
            onChange={(event) => onChange({ provider: event.currentTarget.value })}
            aria-label="Filter by provider"
            className={SELECT_CLASS}
          >
            <option value="all">All providers</option>
            {providers.map((provider) => (
              <option key={provider} value={provider}>
                {provider}
              </option>
            ))}
          </select>
        )}
        {languages.length > 0 && (
          <select
            value={filters.language}
            onChange={(event) => onChange({ language: event.currentTarget.value })}
            aria-label="Filter by language"
            className={SELECT_CLASS}
          >
            <option value="all">All languages</option>
            {languages.map((language) => (
              <option key={language.code} value={language.code}>
                {language.label}
              </option>
            ))}
          </select>
        )}
        <select
          value={filters.hardware}
          onChange={(event) => onChange({ hardware: event.currentTarget.value as HardwareFilter })}
          aria-label="Filter by hardware"
          className={SELECT_CLASS}
        >
          <option value="all">Any hardware</option>
          <option value="metal">Apple GPU</option>
          <option value="cuda">NVIDIA CUDA</option>
          <option value="cpu-only">CPU only</option>
        </select>
        <select
          value={filters.status}
          onChange={(event) => onChange({ status: event.currentTarget.value as ModelStatusFilter })}
          aria-label="Filter by status"
          className={SELECT_CLASS}
        >
          <option value="all">Any status</option>
          <option value="installed">Installed</option>
          <option value="compatible">Compatible</option>
        </select>
        <select
          value={filters.sort}
          onChange={(event) => onChange({ sort: event.currentTarget.value as ModelSort })}
          aria-label="Sort models"
          className={SELECT_CLASS}
        >
          <option value="recommended">Recommended</option>
          <option value="smallest">Smallest first</option>
          <option value="name">Name A to Z</option>
        </select>
        {hasActiveFilters && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={onReset}
            className="h-8 gap-1.5 rounded-lg px-2 text-[11px] text-zinc-400 hover:text-zinc-100"
          >
            <RotateCcw className="h-3 w-3" aria-hidden="true" />
            Reset
          </Button>
        )}
        <span
          aria-live="polite"
          aria-atomic="true"
          className="ml-auto text-[10.5px] tabular-nums text-zinc-500"
        >
          Showing {resultCount} of {totalCount}
        </span>
      </div>
    </div>
  );
}
