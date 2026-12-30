/**
 * Transformations page - manage LLM processing modes.
 *
 * Displays all built-in and custom LLM modes as cards. Users can activate a
 * mode, favourite it (floats to top), pin it to the Dashboard quick-switcher,
 * and create or edit custom modes. The Ground Control Voice Agent is shown first
 * as a hero card with its own settings. Navigates here from the sidebar.
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Layers, Sparkles } from "lucide-react";

import {
  fetchCorrectionStatus,
  fetchLLMModes,
  fetchSettings,
  patchSettings,
  createLLMMode,
  updateLLMMode,
  deleteLLMMode,
  setActiveLLMMode,
  toggleLLMModeFavourite,
  toggleLLMModePin,
} from "@/services/http";
import { ModeCard } from "@/components/llm/ModeCard";
import { ModeDialog } from "@/components/llm/ModeDialog";
import { ASK_AI_MODE_ID, mergeWithBuiltinModes } from "@/constants/builtin-modes";
import type { LLMMode } from "@/types/api";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { VOICE_AGENT_MODE_ID } from "@/stores/voiceAgent";
import { notify } from "@/stores/notifications";

/** Transformations page - lists all LLM modes and lets users manage them. */
export function Modes() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();

  // ── dialog state ─────────────────────────────────────────────────────────
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingMode, setEditingMode] = useState<LLMMode | undefined>(undefined);
  const [viewingMode, setViewingMode] = useState<LLMMode | undefined>(undefined);
  const navigate = useNavigationStore((s) => s.navigate);
  // ── data ─────────────────────────────────────────────────────────────────
  const { data: modesData, isLoading } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
  });

  const { data: settings } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  const { data: correctionStatus } = useQuery({
    queryKey: ["correction-status", backendUrl],
    queryFn: () => fetchCorrectionStatus(backendUrl),
    refetchInterval: (query) => {
      const current = query.state.data;
      if (!current?.installed || !current.enabled) return false;
      const warming = current.state ? current.state === "warming" : !current.ready;
      return warming ? 2_000 : false;
    },
    refetchIntervalInBackground: true,
  });

  const invalidateModes = () => {
    void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
  };

  // ── mutations ─────────────────────────────────────────────────────────────
  const activateMutation = useMutation({
    mutationFn: (modeId: string) => setActiveLLMMode(modeId, backendUrl),
    onSuccess: (data) => {
      const active = data.modes.find((m) => m.is_active);
      notify.success("Mode activated", active?.name ?? "");
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to activate mode", err.message),
  });

  const favouriteMutation = useMutation({
    mutationFn: (modeId: string) => toggleLLMModeFavourite(modeId, backendUrl),
    onSuccess: (mode) => {
      notify.success(mode.is_favourite ? "Added to favourites" : "Removed from favourites");
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to update favourite", err.message),
  });

  const pinMutation = useMutation({
    mutationFn: (modeId: string) => toggleLLMModePin(modeId, backendUrl),
    onSuccess: (mode) => {
      notify.success(mode.is_pinned ? "Pinned to Dashboard" : "Unpinned from Dashboard");
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to update pin", err.message),
  });

  const createMutation = useMutation({
    mutationFn: (values: { name: string; emoji: string; prompt_template: string }) =>
      createLLMMode(values, backendUrl),
    onSuccess: (mode) => {
      notify.success("Mode created", mode.name);
      setDialogOpen(false);
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to create mode", err.message),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      values,
    }: {
      id: string;
      values: { name: string; emoji: string; prompt_template: string };
    }) => updateLLMMode(id, values, backendUrl),
    onSuccess: (mode) => {
      notify.success("Mode updated", mode.name);
      setDialogOpen(false);
      setEditingMode(undefined);
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to update mode", err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (modeId: string) => deleteLLMMode(modeId, backendUrl),
    onSuccess: () => {
      notify.success("Mode deleted");
      invalidateModes();
    },
    onError: (err: Error) => notify.error("Failed to delete mode", err.message),
  });

  const correctionsMutation = useMutation({
    mutationFn: (enabled: boolean) => patchSettings({ corrections: { enabled } }, backendUrl),
    onSuccess: (_data, enabled) => {
      notify.success(enabled ? "Smart Corrections on" : "Smart Corrections off");
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      void queryClient.invalidateQueries({ queryKey: ["correction-status"] });
    },
    onError: (err: Error) => notify.error("Failed to update Smart Corrections", err.message),
  });

  // ── derived ──────────────────────────────────────────────────────────────
  const allModes = mergeWithBuiltinModes(modesData?.modes, modesData?.active_mode_id);
  // Ask AI and Voice Agent have dedicated pages; this grid only lists text transformations.
  const modes = allModes.filter(
    (m) => m.id !== VOICE_AGENT_MODE_ID && m.id !== ASK_AI_MODE_ID,
  );
  const customCount = modes.filter((m) => !m.is_builtin).length;
  const anyPending =
    activateMutation.isPending ||
    favouriteMutation.isPending ||
    pinMutation.isPending ||
    deleteMutation.isPending;

  function handleOpenCreate() {
    setEditingMode(undefined);
    setDialogOpen(true);
  }

  function handleOpenEdit(mode: LLMMode) {
    setEditingMode(mode);
    setDialogOpen(true);
  }

  function handleOpenView(mode: LLMMode) {
    setViewingMode(mode);
  }

  function handleUseAsTemplate(values: { name: string; emoji: string; prompt_template: string }) {
    setViewingMode(undefined);
    // Pre-fill the create dialog with the built-in mode's values (name gets "Copy of …").
    setEditingMode({
      ...values,
      id: "",
      is_builtin: false,
      is_active: false,
      is_favourite: false,
      is_pinned: false,
      name: `Copy of ${values.name}`,
    } as LLMMode);
    setDialogOpen(true);
  }

  function handleDialogSave(values: { name: string; emoji: string; prompt_template: string }) {
    if (editingMode) {
      updateMutation.mutate({ id: editingMode.id, values });
    } else {
      createMutation.mutate(values);
    }
  }

  // ── render ────────────────────────────────────────────────────────────────
  return (
    <PageShell>
      {/* ── Header ─────────────────────────────────────────────────────── */}
      <PageHeader
        title="Transformations"
        description="Shape how your dictation reads. Everything runs on this Mac."
        actions={
          <Button
            size="sm"
            onClick={handleOpenCreate}
            disabled={customCount >= 10}
            title={customCount >= 10 ? "Maximum 10 custom modes reached" : "Create a new custom mode"}
            className="h-8 shrink-0 rounded-lg"
          >
            <Plus className="mr-1.5 h-4 w-4" />
            New mode
            {customCount > 0 && (
              <span className="ml-1.5 rounded-full bg-white/20 px-1.5 py-0.5 text-[10px] font-medium">
                {customCount}/10
              </span>
            )}
          </Button>
        }
      />

      {/* ── Smart Corrections (on-device Local Polish) ─────────────────── */}
      <section
        aria-labelledby="smart-corrections-heading"
        className="settings-group flex items-center gap-3 px-4 py-3.5"
      >
        <span className="settings-icon" data-tone="accent" aria-hidden>
          <Sparkles className="h-[15px] w-[15px]" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="smart-corrections-heading" className="settings-title">
              Smart Corrections
            </h2>
            <span className="rounded bg-white/[0.055] px-1.5 py-0.5 text-[9px] font-medium text-zinc-400">
              On-device
            </span>
          </div>
          <p className="settings-description">
            Cleans up grammar, filler words and punctuation before applying the active tone.
          </p>
          {correctionStatus?.installed ? (
            <p className="mt-1.5 flex items-center gap-1.5 text-[10.5px] text-zinc-500">
              <span
                className={
                  correctionStatus.enabled
                    ? "h-1.5 w-1.5 rounded-full bg-[#30D158]"
                    : "h-1.5 w-1.5 rounded-full bg-zinc-600"
                }
                aria-hidden
              />
              <span>
                {correctionStatus.enabled ? "On" : "Off"} · {correctionStatus.model_name}
                {correctionStatus.enabled &&
                (correctionStatus.state ?? (correctionStatus.ready ? "ready" : "warming")) ===
                  "warming"
                  ? " · warming…"
                  : ""}
              </span>
            </p>
          ) : (
            <div className="mt-1.5 flex items-center gap-2 text-[10.5px] text-zinc-500">
              <span className="h-1.5 w-1.5 rounded-full bg-[#FFD60A]" aria-hidden />
              <span>No Local Polish model downloaded yet</span>
              <Button
                size="sm"
                variant="outline"
                className="h-6 rounded-md px-2 text-[10px]"
                onClick={() => navigate("speech-models")}
              >
                Get model
              </Button>
            </div>
          )}
        </div>
        <Switch
          checked={settings?.corrections.enabled ?? true}
          disabled={!settings || correctionsMutation.isPending}
          onCheckedChange={(enabled) => correctionsMutation.mutate(enabled)}
          aria-label="Enable Smart Corrections"
        />
      </section>

      {/* ── Content ────────────────────────────────────────────────────── */}
      <div>
        <h2 className="section-label">TEXT TRANSFORMATIONS</h2>
      {isLoading ? (
        <div className="flex items-center gap-3 py-12">
          <Spinner size={20} />
          <p className="text-sm text-muted-foreground">Loading modes…</p>
        </div>
      ) : modes.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border py-16 text-center">
          <Layers className="h-10 w-10 text-muted-foreground/40" />
          <p className="text-sm text-muted-foreground">
            No modes found. Create one to get started.
          </p>
        </div>
      ) : (
        <div className="settings-group">
            {modes.map((mode) => (
              <ModeCard
                key={mode.id}
                mode={mode}
                isLoading={anyPending}
                onActivate={(m) => activateMutation.mutate(m.id)}
                onToggleFavourite={(m) => favouriteMutation.mutate(m.id)}
                onTogglePin={(m) => pinMutation.mutate(m.id)}
                onView={mode.is_builtin ? handleOpenView : undefined}
                onEdit={!mode.is_builtin ? handleOpenEdit : undefined}
                onDelete={!mode.is_builtin ? (m) => deleteMutation.mutate(m.id) : undefined}
              />
            ))}
        </div>
      )}
      </div>

      {/* ── Edit / Create Dialog ───────────────────────────────────────── */}
      <ModeDialog
        open={dialogOpen}
        mode={editingMode?.id ? editingMode : undefined}
        onClose={() => {
          setDialogOpen(false);
          setEditingMode(undefined);
        }}
        onSave={handleDialogSave}
        isSaving={createMutation.isPending || updateMutation.isPending}
      />

      {/* ── View Dialog (built-in modes, read-only) ──────────────────── */}
      <ModeDialog
        open={viewingMode !== undefined}
        mode={viewingMode}
        readOnly
        onClose={() => setViewingMode(undefined)}
        onSave={() => undefined}
        onUseAsTemplate={handleUseAsTemplate}
      />
    </PageShell>
  );
}

