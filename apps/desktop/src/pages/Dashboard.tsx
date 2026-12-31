/**
 * Dashboard page - system status overview with live stats.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, ChevronRight, ShieldAlert } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { LocalLlmConfirmDialog } from "@/components/llm/LocalLlmConfirmDialog";
import { isLocalBackendProvider } from "@/constants/providerPresets";
import { hotkeyLabels } from "@/lib/platform";
import { llmStatusRefetchInterval } from "@/lib/llmStatus";
import { useMacPermissions } from "@/hooks/useMacPermissions";
import { toPlainSpeechText } from "@/components/voice-agent/agentFormat";
import { ASK_AI_MODE_ID, mergeWithBuiltinModes } from "@/constants/builtin-modes";
import {
  fetchSettings,
  fetchHistory,
  fetchLLMModes,
  fetchLLMStatus,
  fetchCorrectionStatus,
  setActiveLLMMode,
} from "@/services/http";
import { Button } from "@/components/ui/button";
import { VoiceBars } from "@/components/voice/VoiceBars";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { useRecordingStore } from "@/stores/recording";
import { VOICE_AGENT_MODE_ID } from "@/stores/voiceAgent";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useSpeechStatus } from "@/hooks/useSpeechStatus";
import { UNKNOWN_MODEL_ID, formatLatencyMs } from "@/hooks/useModelNames";
import { notify } from "@/stores/notifications";
import { cn } from "@/lib/utils";
import type { PipelineResultPayload, SettingsResponse, WebSocketMessage } from "@/types/api";

type ResultFeedback = "idle" | "done" | "skipped";

/**
 * Build the `Phonon-2 · 118 ms` caption for a result; parts that are unknown are omitted.
 *
 * @param model - Model display name or id.
 * @param latencyMs - Total pipeline latency in ms.
 * @returns The caption, or null when nothing is known.
 */
function describeResult(model: string | null | undefined, latencyMs: number | null): string | null {
  const parts = [model || null, latencyMs === null ? null : formatLatencyMs(latencyMs)].filter(
    (part): part is string => part !== null,
  );
  return parts.length > 0 ? parts.join(" · ") : null;
}

/** Dashboard page showing system status at a glance. */
export function Dashboard() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const status = useConnectionStore((s) => s.status);
  const hasConnected = useConnectionStore((s) => s.hasConnected);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();
  const isRecording = useRecordingStore((s) => s.isRecording);
  const isProcessing = useRecordingStore((s) => s.isProcessing);
  const processingStage = useRecordingStore((s) => s.processingStage);
  const toggleRecording = useRecordingStore((s) => s.toggle);
  const pending = useRecordingStore((s) => s.pending);
  const [lastTranscript, setLastTranscript] = useState<string>("");
  const [lastResultInfo, setLastResultInfo] = useState<string | null>(null);
  const [voiceLevel, setVoiceLevel] = useState(0);
  const [resultFeedback, setResultFeedback] = useState<ResultFeedback>("idle");
  const [confirmLocalOpen, setConfirmLocalOpen] = useState(false);
  const permissions = useMacPermissions();
  const micMissing =
    permissions.isMac && !!permissions.status && permissions.status.microphone !== true;
  const shortcutMissing =
    (!permissions.nativeHotkeys && permissions.status?.accessibility === false) || permissions.shortcutUnavailable;
  const lastTranscriptTime = useRef<string | null>(null);
  const resultFeedbackTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showResultFeedback = useCallback((feedback: ResultFeedback) => {
    if (resultFeedbackTimer.current) clearTimeout(resultFeedbackTimer.current);
    setResultFeedback(feedback);
    resultFeedbackTimer.current = setTimeout(() => {
      setResultFeedback("idle");
      resultFeedbackTimer.current = null;
    }, feedback === "done" ? 1100 : 850);
  }, []);

  const handleTranscriptMessage = useCallback((msg: WebSocketMessage) => {
    const payload = msg.payload as Partial<PipelineResultPayload>;
    if (payload.text) {
      setLastTranscript(payload.text);
      const totalMs =
        typeof payload.total_latency_seconds === "number"
          ? payload.total_latency_seconds * 1000
          : null;
      setLastResultInfo(describeResult(payload.model_name ?? payload.model_id, totalMs));
      lastTranscriptTime.current = new Date().toISOString();
      showResultFeedback("done");
    }
  }, [showResultFeedback]);
  const handleVoiceLevel = useCallback((msg: WebSocketMessage) => {
    const probability = msg.payload.probability;
    if (typeof probability === "number") {
      const next = Math.min(1, Math.max(0, probability));
      setVoiceLevel((previous) => previous * 0.48 + next * 0.52);
    }
  }, []);
  useWebSocketMessages("transcription_result", handleTranscriptMessage);
  useWebSocketMessages("vad_result", handleVoiceLevel);
  useWebSocketMessages("pipeline_skipped", () => showResultFeedback("skipped"));
  useWebSocketMessages("error", () => showResultFeedback("skipped"));

  useEffect(() => {
    if (!isRecording) setVoiceLevel(0);
    if (isRecording || isProcessing) {
      if (resultFeedbackTimer.current) clearTimeout(resultFeedbackTimer.current);
      setResultFeedback("idle");
    }
  }, [isRecording, isProcessing]);

  useEffect(
    () => () => {
      if (resultFeedbackTimer.current) clearTimeout(resultFeedbackTimer.current);
    },
    [],
  );

  useEffect(() => {
    if (status !== "connected") return;
    let cancelled = false;
    const previous = lastTranscriptTime.current;
    void fetchHistory({ page: 1, page_size: 1 }, backendUrl)
      .then(({ items }) => {
        const latest = items[0];
        if (cancelled || previous !== lastTranscriptTime.current) return;
        if (!latest) {
          setLastTranscript("");
          setLastResultInfo(null);
          return;
        }
        if (previous && latest.created_at < previous) return;
        setLastTranscript(latest.corrected_text ?? latest.raw_text);
        setLastResultInfo(
          describeResult(
            latest.speech_model === UNKNOWN_MODEL_ID ? null : latest.speech_model,
            latest.latency_ms,
          ),
        );
        lastTranscriptTime.current = latest.created_at;
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [status, backendUrl]);

  const handleCopyTranscript = useCallback(() => {
    if (!lastTranscript) return;
    void navigator.clipboard
      .writeText(lastTranscript)
      .then(() => {
        notify.success("Copied to clipboard");
      })
      .catch(() => notify.error("Could not copy the transcript"));
  }, [lastTranscript]);

  // ── queries ──────────────────────────────────────────────────────────────
  const { isUp: systemOk, state: backendState } = useBackendHealth();
  // Degraded only once the backend was up and is now lost; never during the initial connect.
  const systemDegraded =
    backendState === "failed" || backendState === "restarting" || (hasConnected && !systemOk);

  const {
    data: speechStatus,
    isLoading: speechLoading,
    isError: speechError,
    refetch: retrySpeech,
  } = useSpeechStatus(status === "connected");

  const {
    data: settings,
    isLoading: settingsLoading,
    isError: settingsError,
    refetch: retrySettings,
  } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
    enabled: status === "connected",
  });
  const loadedSettings: Partial<SettingsResponse> | undefined = settings;

  const { data: modesData } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
    enabled: status === "connected",
  });

  const { data: llmStatus } = useQuery({
    queryKey: ["llm-status", backendUrl],
    queryFn: () => fetchLLMStatus(backendUrl),
    enabled: status === "connected",
    refetchInterval: (query) => llmStatusRefetchInterval(query.state.data),
    refetchIntervalInBackground: true,
  });

  const { data: correctionStatus } = useQuery({
    queryKey: ["correction-status", backendUrl],
    queryFn: () => fetchCorrectionStatus(backendUrl),
    enabled: status === "connected",
    refetchInterval: (query) => {
      const current = query.state.data;
      if (!current?.installed || !current.enabled) return false;
      const warming = current.state ? current.state === "warming" : !current.ready;
      return warming ? 2_000 : false;
    },
    refetchIntervalInBackground: true,
  });

  // ── mutations ─────────────────────────────────────────────────────────────
  const activateModeMutation = useMutation({
    mutationFn: (modeId: string) => setActiveLLMMode(modeId, backendUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => notify.error("Failed to activate transformation", err.message),
  });

  // ── derived ───────────────────────────────────────────────────────────────
  const allModes = mergeWithBuiltinModes(modesData?.modes, modesData?.active_mode_id);
  const llmEnabled = loadedSettings?.llm?.enabled ?? false;
  const separateVoiceShortcut = Boolean(loadedSettings?.hotkeys?.voice_agent_combination);
  const correctionsEnabled =
    loadedSettings?.corrections?.enabled ?? correctionStatus?.enabled ?? true;
  const activeModeId = modesData?.active_mode_id ?? "default";
  const polishActive = correctionStatus?.installed === true && correctionsEnabled;
  const polishInstalled = correctionStatus?.installed === true;
  const polishState =
    correctionStatus?.state ?? (correctionStatus?.ready ? "ready" : "warming");
  const polishEngine =
    correctionStatus?.provider === "apple"
      ? "Apple"
      : correctionStatus?.provider === "cloud"
        ? "Cloud"
        : "Qwen";
  const polishReady = polishActive && polishState === "ready";
  const polishFallback = polishActive && polishState === "fallback";
  const polishDetail = polishFallback
    ? "Qwen fallback ready"
    : polishReady
      ? `${polishEngine} ready`
      : `${polishEngine} warming…`;
  const pinnedModes = allModes.filter(
    (mode) =>
      mode.is_pinned &&
      mode.id !== VOICE_AGENT_MODE_ID &&
      mode.id !== ASK_AI_MODE_ID,
  );
  const isAiMode = activeModeId === ASK_AI_MODE_ID || activeModeId === VOICE_AGENT_MODE_ID;
  const usesLocalForAi =
    isAiMode && loadedSettings?.llm
      ? isLocalBackendProvider(loadedSettings.llm.provider)
      : false;
  const handleRecordToggle = useCallback(async () => {
    try {
      await toggleRecording(backendUrl);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Recording action failed";
      notify.error("Recording error", message);
    }
  }, [toggleRecording, backendUrl]);
  const requestRecordToggle = useCallback(() => {
    if (!isRecording && usesLocalForAi) {
      setConfirmLocalOpen(true);
      return;
    }
    void handleRecordToggle();
  }, [handleRecordToggle, isRecording, usesLocalForAi]);
  // Agent answers are raw LLM markdown; show them as plain text (copying keeps the original).
  const displayTranscript =
    activeModeId === VOICE_AGENT_MODE_ID ? toPlainSpeechText(lastTranscript) : lastTranscript;
  const statsLoading = speechLoading || settingsLoading;

  const connected = status === "connected";
  const ready = speechStatus?.is_loaded && !speechStatus.is_loading;
  const hotkey = loadedSettings?.hotkeys?.record_combination;
  const modelLabel = speechError
    ? "Unavailable"
    : speechStatus?.is_loading
      ? "Loading model…"
      : ready
        ? (speechStatus.display_name ?? speechStatus.model_id ?? "Loaded")
        : "No model";
  const needsReview = permissions.isMac && (permissions.failed || micMissing || shortcutMissing);
  const stateLabel = isRecording
    ? "Recording"
    : isProcessing
      ? processingStage === "polishing"
        ? "Polishing your text…"
        : processingStage === "delivering"
          ? "Finishing up…"
          : "Transcribing…"
      : resultFeedback === "done" && ready
        ? "Done. Your text is ready"
        : resultFeedback === "skipped"
          ? "No speech detected"
      : !connected
        ? systemDegraded
          ? "Reconnecting…"
          : "Starting up…"
        : micMissing
          ? "Microphone access needed"
          : speechStatus?.is_loading
            ? "Preparing speech engine…"
            : settingsError
              ? "Could not load settings"
              : speechError
                ? "Speech engine unavailable"
                : !speechStatus
                  ? "Checking speech engine…"
                  : !ready
                    ? "Choose a speech model"
                    : permissions.failed
                      ? "Check macOS access"
                      : shortcutMissing
                        ? "Shortcut needs attention"
                        : isAiMode
                          ? activeModeId === ASK_AI_MODE_ID
                            ? "Ask AI ready"
                            : "Voice Agent ready"
                          : "Ready to dictate";

  return (
    <PageShell spacing="relaxed">
      <PageHeader
        title={
          <span className="flex items-center gap-2.5">
            Dashboard
          <span
            className={cn(
              "h-1.5 w-1.5 rounded-full",
              systemOk ? "bg-emerald-400" : systemDegraded ? "bg-red-400" : "bg-zinc-600",
            )}
          />
          {systemDegraded && <span className="text-xs text-red-400">System degraded</span>}
          </span>
        }
      />

      <section className="dashboard-surface overflow-hidden rounded-[22px]">
        <div className="flex items-center gap-4 px-6 py-6">
          <button
            onClick={requestRecordToggle}
            disabled={
              pending || (!isRecording && (isProcessing || !connected || !ready || micMissing))
            }
            aria-label={isRecording ? "Stop recording" : "Start recording"}
            data-recording={isRecording ? "true" : "false"}
            className={cn(
              "voice-control grid h-10 w-12 shrink-0 place-items-center rounded-[13px] transition-transform active:scale-95 disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
              isRecording && "voice-control--recording",
            )}
          >
            <VoiceBars
              mode={
                pending || isProcessing
                  ? "processing"
                  : isRecording
                    ? "recording"
                    : resultFeedback === "done"
                      ? "done"
                      : resultFeedback === "skipped"
                        ? "skipped"
                        : "idle"
              }
              level={voiceLevel}
              size={34}
            />
          </button>
          <div className="min-w-0 flex-1">
            <h2
              className="text-[19px] font-semibold tracking-[-0.02em] text-white"
              aria-live="polite"
            >
              {stateLabel}
            </h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[13px] text-zinc-400">
              {!connected ? (
                systemDegraded ? (
                  "Waiting for the local service"
                ) : (
                  "Connecting to backend…"
                )
              ) : isRecording ? (
                "Release the shortcut or click stop"
              ) : isProcessing ? (
                processingStage === "polishing"
                  ? correctionStatus?.provider === "cloud"
                      ? "Long dictation can take a few extra seconds. Your raw transcript stays safe."
                    : "Improving clarity while preserving your meaning"
                  : processingStage === "delivering"
                    ? "Almost ready"
                    : "Preparing your transcript"
              ) : resultFeedback === "done" ? (
                "Transcript ready below"
              ) : resultFeedback === "skipped" ? (
                "Nothing was transcribed. Hold Option and try again."
              ) : needsReview ? (
                <button
                  className="flex items-center gap-2 text-amber-200 hover:underline"
                  onClick={() => navigate("settings")}
                >
                  <ShieldAlert className="h-4 w-4" />
                  {permissions.restartRequired
                    ? "Restart to apply permissions"
                    : "Review permissions"}{" "}
                  →
                </button>
              ) : settingsError ? (
                <button
                  className="text-[#0A84FF] hover:underline"
                  onClick={() => void retrySettings()}
                >
                  Retry →
                </button>
              ) : speechError ? (
                <button
                  className="text-[#0A84FF] hover:underline"
                  onClick={() => void retrySpeech()}
                >
                  Retry →
                </button>
              ) : !ready ? (
                <button
                  className="text-[#0A84FF] hover:underline"
                  onClick={() => navigate("speech-models")}
                >
                  Manage speech models →
                </button>
              ) : hotkey ? (
                separateVoiceShortcut ? (
                  <>
                    <kbd className="rounded-md border border-white/10 bg-white/[0.045] px-1.5 py-0.5 font-sans text-[11px] font-medium text-zinc-200">
                      Option
                    </kbd>{" "}
                    to dictate.{" "}
                    <kbd className="rounded-md border border-white/10 bg-white/[0.045] px-1.5 py-0.5 font-sans text-[11px] font-medium text-zinc-200">
                      Option
                    </kbd>{" "}+{" "}
                    <kbd className="rounded-md border border-white/10 bg-white/[0.045] px-1.5 py-0.5 font-sans text-[11px] font-medium text-zinc-200">
                      Space
                    </kbd>{" "}
                    for Voice Agent
                  </>
                ) : (
                  <>
                    Hold{" "}
                    {hotkeyLabels(hotkey).map((key) => (
                      <kbd
                        key={key}
                        className="rounded-md border border-white/10 bg-white/[0.045] px-1.5 py-0.5 font-sans text-[11px] font-medium text-zinc-200"
                      >
                        {key}
                      </kbd>
                    ))}{" "}
                    {isAiMode ? "to ask" : "to speak"}
                  </>
                )
              ) : (
                "Click the bars to record"
              )}
            </div>
          </div>
        </div>

        <div className="border-t border-white/[0.055] px-6 pb-6 pt-5">
          <div className="mb-2.5 flex min-h-7 items-center justify-between gap-3">
            <h3 className="text-[10px] font-medium uppercase tracking-[0.16em] text-zinc-500">
              Latest transcript
            </h3>
            {lastTranscript && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleCopyTranscript}
                aria-label="Copy transcript"
                className="-mr-2 h-7 rounded-full px-2.5 text-[11px] text-zinc-400 hover:text-zinc-100"
              >
                <Copy className="mr-1.5 h-3.5 w-3.5" />
                Copy
              </Button>
            )}
          </div>
          <div
            className="max-h-48 min-h-14 overflow-y-auto whitespace-pre-wrap break-words text-[16px] leading-7 tracking-[-0.005em] text-zinc-100"
            aria-live="polite"
          >
            {displayTranscript || (
              <p className="text-sm text-zinc-500">
                Welcome. Hold Option and start speaking. Your words will appear here, ready to copy.
              </p>
            )}
          </div>
          {lastResultInfo && (
            <p className="mt-2 text-[11px] tabular-nums text-zinc-500">{lastResultInfo}</p>
          )}
        </div>
      </section>

      {connected && permissions.nativeHotkeys && permissions.pasteAvailable === false && loadedSettings?.clipboard?.auto_paste && (
        <button
          onClick={() => navigate("settings")}
          className="flex items-center gap-2 px-1 text-left text-[12px] text-amber-200/90"
        >
          <ShieldAlert className="h-4 w-4 shrink-0" /> Check Accessibility to paste into other apps
          <ChevronRight className="h-4 w-4" />
        </button>
      )}

      {connected && (polishActive || llmEnabled) && pinnedModes.length > 0 && (
        <section className="space-y-3 px-1">
          <div className="flex items-center justify-between">
            <h2 className="text-[12px] font-medium text-zinc-400">Transformations</h2>
            <button
              onClick={() => navigate("modes")}
              className="text-[11px] font-medium text-[#0A84FF]/90 hover:text-[#0A84FF]"
            >
              Manage
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {pinnedModes.map((mode) => (
              <button
                key={mode.id}
                onClick={() => activateModeMutation.mutate(mode.id)}
                disabled={activateModeMutation.isPending}
                aria-pressed={mode.id === activeModeId}
                className={cn(
                  "rounded-full border px-3.5 py-1.5 text-[12px] font-medium transition-colors",
                  mode.id === activeModeId
                    ? "border-[#0A84FF]/35 bg-[#0A84FF]/[0.08] text-[#409CFF]"
                    : "border-white/[0.07] bg-white/[0.022] text-zinc-400 hover:border-white/[0.12] hover:bg-white/[0.05] hover:text-zinc-200",
                )}
              >
                {mode.name}
              </button>
            ))}
          </div>
        </section>
      )}

      {connected && (
        <div className="flex items-center justify-between gap-4 border-t border-white/[0.07] px-1 pt-4 text-[11px] text-zinc-300">
          <button
            type="button"
            onClick={() => navigate("speech-models")}
            className="group flex min-w-0 items-center gap-2 rounded-md py-1 transition-colors hover:text-zinc-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <span
              className={cn(
                "h-1.5 w-1.5 shrink-0 rounded-full",
                ready ? "bg-emerald-400" : speechError ? "bg-rose-400" : "bg-amber-300",
              )}
            />
            {statsLoading ? (
              <span className="h-2.5 w-24 animate-pulse rounded bg-muted" />
            ) : (
              <span className="truncate">{modelLabel}</span>
            )}
            <ChevronRight className="h-3 w-3 shrink-0 opacity-40 group-hover:opacity-100" />
          </button>
          <button
            type="button"
            onClick={() => navigate(isAiMode ? "llms" : polishInstalled ? "modes" : "speech-models")}
            className="rounded-md px-2 py-1 transition-colors hover:text-zinc-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {isAiMode ? (
              <>
                {activeModeId === VOICE_AGENT_MODE_ID ? "Voice Agent" : "Ask AI"}{" "}
                <span className={llmEnabled ? "text-[#0A84FF]" : undefined}>
                  {llmEnabled ? "LLM on" : "LLM off"}
                </span>
                {llmEnabled && (
                  <span className="ml-1.5 font-medium text-zinc-100">
                    ·{" "}
                    {!llmStatus
                      ? "Checking provider…"
                      : llmStatus.is_available
                        ? `${llmStatus.model_name ?? llmStatus.display_name} ready`
                        : `${llmStatus.display_name} unavailable`}
                  </span>
                )}
              </>
            ) : polishInstalled ? (
              <>
                Polish{" "}
                <span className={polishActive ? "text-[#0A84FF]" : undefined}>
                  {polishActive ? "On" : "Off"}
                </span>
                {polishActive && (
                  <span className="ml-1.5 font-medium text-zinc-100">· {polishDetail}</span>
                )}
              </>
            ) : (
              <span>Get Polish model</span>
            )}
          </button>
        </div>
      )}
      <LocalLlmConfirmDialog
        open={confirmLocalOpen}
        onOpenChange={setConfirmLocalOpen}
        onConfirm={() => void handleRecordToggle()}
        feature={activeModeId === ASK_AI_MODE_ID ? "Ask AI" : "Voice Agent"}
      />
    </PageShell>
  );
}
