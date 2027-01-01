import type { EngineInfoResponse, ModelInfoResponse } from "@/types/api";
import { cn } from "@/lib/utils";

import { ModelMark } from "./ModelMark";

interface EngineOverviewProps {
  engines: readonly EngineInfoResponse[];
  models: readonly ModelInfoResponse[];
  selectedEngine: string;
  activeEngine?: string | null;
  onSelect: (engineId: string) => void;
}

export function EngineOverview({
  engines,
  models,
  selectedEngine,
  activeEngine,
  onSelect,
}: EngineOverviewProps): React.JSX.Element | null {
  if (engines.length === 0) return null;

  return (
    <section aria-labelledby="model-engines-heading">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-2 gap-y-1 px-1">
        <h2 id="model-engines-heading" className="section-label !mb-0">
          ENGINES
        </h2>
        <p className="text-[10.5px] text-zinc-500">
          Runtime readiness, hardware and installed model counts.
        </p>
      </div>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        {engines.map((engine) => {
          const installed = models.filter(
            (model) => model.engine === engine.id && model.is_installed,
          ).length;
          const selected = selectedEngine === engine.id;
          const running = activeEngine === engine.id;
          return (
            <button
              key={engine.id}
              type="button"
              aria-pressed={selected}
              title={`${engine.runtime}. ${engine.formats[0] ?? ""}`}
              onClick={() => onSelect(engine.id)}
              className={cn(
                "group flex min-h-[106px] flex-col rounded-[13px] border px-3 py-2.5 text-left transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0A84FF]/55",
                selected
                  ? "border-[#0A84FF]/40 bg-[#0A84FF]/[0.09]"
                  : "border-white/[0.07] bg-white/[0.032] hover:border-white/[0.14] hover:bg-white/[0.052]",
                !engine.available && "opacity-80",
              )}
            >
              <span className="flex w-full items-start gap-2.5">
                <ModelMark engine={engine.id} size="sm" active={selected || running} />
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1.5">
                    <span className="truncate text-[12px] font-semibold text-zinc-100">
                      {engine.name}
                    </span>
                    {running && (
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#0A84FF] shadow-[0_0_8px_rgba(10,132,255,0.8)]" />
                    )}
                  </span>
                  <span className="mt-0.5 block truncate text-[10px] text-zinc-500">
                    {engine.provider}
                  </span>
                </span>
              </span>
              <span className="mt-2.5 block text-[10px] leading-4 text-zinc-500">
                {engine.hardware || engine.runtime}
              </span>
              <span className="mt-auto flex w-full items-center justify-between gap-2 pt-1.5 text-[10px]">
                <span className={engine.available ? "text-[#30D158]" : "text-[#FFD60A]"}>
                  {engine.available ? "Ready" : "Unavailable"}
                </span>
                <span className="text-zinc-500">
                  {installed === 0 ? "No models yet" : `${installed} installed`}
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
