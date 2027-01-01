import { useId } from "react";
import { AlertTriangle, CheckCircle, FolderOpen, Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import type { EngineInfoResponse } from "@/types/api";
import { cn } from "@/lib/utils";

interface ImportModelDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  engines: readonly EngineInfoResponse[];
  engine: string;
  path: string;
  name: string;
  modelId: string;
  pending: boolean;
  onEngineChange: (engine: string) => void;
  onPathChange: (path: string) => void;
  onNameChange: (name: string) => void;
  onModelIdChange: (modelId: string) => void;
  onSubmit: () => void;
}

const FIELD_CLASS =
  "h-9 rounded-lg border-white/[0.08] bg-white/[0.035] text-xs text-zinc-200 placeholder:text-zinc-600 focus:ring-[#0A84FF]/50";

export function ImportModelDialog({
  open,
  onOpenChange,
  engines,
  engine,
  path,
  name,
  modelId,
  pending,
  onEngineChange,
  onPathChange,
  onNameChange,
  onModelIdChange,
  onSubmit,
}: ImportModelDialogProps): React.JSX.Element {
  const baseId = useId();
  const engineId = `${baseId}-engine`;
  const pathId = `${baseId}-path`;
  const nameId = `${baseId}-name`;
  const modelIdField = `${baseId}-model-id`;
  const selected = engines.find((item) => item.id === engine);
  const available = selected?.available ?? true;
  const sourceIsFile = selected?.source_kind === "file";
  const placeholder =
    engine === "tinyasr"
      ? "/Users/you/Models/tinyasr-en-ru-uk"
      : sourceIsFile
        ? "/Users/you/Models/model.gguf"
        : "/Users/you/Models/my-model";
  const choices = engines.length
    ? engines
    : [
        {
          id: "phonon",
          name: "Phonon",
          runtime: "MLX",
          description: "",
          source_kind: "directory",
          formats: [],
          available: true,
          model_types: [],
          importable: true,
          downloadable: true,
          requires_worker: null,
        },
        {
          id: "tinyasr",
          name: "TinyASR",
          runtime: "Rust SIMD CPU",
          description: "",
          source_kind: "directory",
          formats: [],
          available: true,
          model_types: [],
          importable: true,
          downloadable: true,
          requires_worker: "tinyasr",
        },
        {
          id: "whisper",
          name: "Whisper",
          runtime: "CTranslate2",
          description: "",
          source_kind: "directory",
          formats: [],
          available: true,
          model_types: [],
          importable: true,
          downloadable: true,
          requires_worker: null,
        },
      ];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[560px] gap-0 border-white/[0.09] bg-[#16171c] p-0 text-zinc-100 shadow-[0_28px_80px_-24px_rgba(0,0,0,0.85),inset_0_1px_0_rgba(255,255,255,0.06)] sm:rounded-[18px]">
        <div className="flex items-start gap-3 px-5 pb-4 pt-5">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-[10px] bg-[#0A84FF]/15 text-[#64b5ff]">
            <FolderOpen className="h-4 w-4" aria-hidden="true" />
          </span>
          <DialogHeader className="min-w-0 flex-1">
            <DialogTitle className="text-[15px] tracking-[-0.015em]">
              Import a local model
            </DialogTitle>
            <DialogDescription className="text-[11.5px] leading-5 text-zinc-500">
              Ground Control validates the folder or file and links it in place. Your files are not
              copied or modified.
            </DialogDescription>
          </DialogHeader>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (path.trim() && !pending) onSubmit();
          }}
        >
          <div className="grid gap-3 border-t border-white/[0.065] px-5 py-4 sm:grid-cols-2">
            <label
              htmlFor={engineId}
              className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300 sm:col-span-2"
            >
              Import engine
              <select
                id={engineId}
                value={engine}
                onChange={(event) => onEngineChange(event.currentTarget.value)}
                aria-label="Import engine"
                className="h-9 rounded-lg border border-white/[0.08] bg-[#191a1f] px-2.5 text-xs text-zinc-200 outline-none focus:ring-2 focus:ring-[#0A84FF]/45"
              >
                {choices.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
              {selected && (
                <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] font-normal text-zinc-500">
                  <span
                    className={cn(
                      "inline-flex items-center gap-1",
                      available ? "text-[#30D158]" : "text-[#FFD60A]",
                    )}
                  >
                    {available ? (
                      <CheckCircle className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    )}
                    {available ? "Runtime ready" : "Runtime unavailable"}
                  </span>
                  <span>{selected.hardware || selected.runtime}</span>
                </span>
              )}
            </label>

            <label
              htmlFor={pathId}
              className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300 sm:col-span-2"
            >
              Model source path
              <Input
                id={pathId}
                value={path}
                onChange={(event) => onPathChange(event.currentTarget.value)}
                placeholder={placeholder}
                aria-label="Model source path"
                className={FIELD_CLASS}
              />
            </label>

            {selected && selected.formats.length > 0 && (
              <p className="sm:col-span-2 -mt-1 text-[10px] leading-4 text-zinc-500">
                {sourceIsFile ? "File" : "Folder"} format: {selected.formats[0]}
              </p>
            )}

            <label
              htmlFor={nameId}
              className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300"
            >
              Display name <span className="font-normal text-zinc-500">(optional)</span>
              <Input
                id={nameId}
                value={name}
                onChange={(event) => onNameChange(event.currentTarget.value)}
                placeholder="My local model"
                aria-label="Imported model name"
                className={FIELD_CLASS}
              />
            </label>
            <label
              htmlFor={modelIdField}
              className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300"
            >
              Model ID <span className="font-normal text-zinc-500">(optional)</span>
              <Input
                id={modelIdField}
                value={modelId}
                onChange={(event) => onModelIdChange(event.currentTarget.value)}
                placeholder="my-local-model"
                aria-label="Imported model ID"
                className={FIELD_CLASS}
              />
            </label>

            {selected && !available && (
              <p className="sm:col-span-2 text-[10.5px] leading-4 text-[#FFD60A]">
                This runtime is not installed. You can still link the model, but it will not run
                until the engine is available.
              </p>
            )}
          </div>

          <DialogFooter className="border-t border-white/[0.065] px-5 py-3.5">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
              className="h-8 rounded-lg px-3 text-xs text-zinc-400"
            >
              Cancel
            </Button>
            <Button
              type="submit"
              size="sm"
              disabled={!path.trim() || pending}
              className="h-8 gap-1.5 rounded-lg px-3 text-xs"
            >
              {pending ? (
                <Spinner size={12} aria-hidden="true" />
              ) : (
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {pending ? "Validating..." : "Link model"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
