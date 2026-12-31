import { useCallback, useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

import { isMacOS } from "@/lib/platform";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { fetchRecordingStatus, toggleLLM } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import { useRecordingStore } from "@/stores/recording";
import type { SettingsResponse, WebSocketMessage } from "@/types/api";

/** Whether a completed transcript must be pasted by the native Tauri process. */
export function shouldRequestNativePaste(
  type: WebSocketMessage["type"],
  payload: WebSocketMessage["payload"],
  tauriAvailable: boolean = isTauri(),
): boolean {
  return (
    tauriAvailable &&
    type === "transcription_result" &&
    payload.paste_deferred === true
  );
}

/** Extract a safe user-facing message from a Rust shortcut-error event payload. */
export function shortcutErrorMessage(payload: unknown): string {
  if (typeof payload === "string" && payload.trim()) return payload;
  if (typeof payload === "object" && payload !== null) {
    const message = (payload as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) return message;
  }
  return "Ground Control could not start recording. Try again in a moment.";
}

/** Keep the tray, hotkeys and recording controls synchronized across navigation. */
export function useDesktopEvents(settings: SettingsResponse | undefined) {
  const llmEnabled = settings?.llm.enabled;
  const record = settings?.hotkeys.record_combination;
  const voiceAgent = settings?.hotkeys.voice_agent_combination ?? null;
  const cancel = settings?.hotkeys.cancel_combination;
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const connected = useConnectionStore((s) => s.status === "connected");
  const recording = useRecordingStore((s) => s.isRecording);
  const queryClient = useQueryClient();
  const changingLLM = useRef(false);

  useEffect(() => {
    if (!isTauri() || !isMacOS() || record === undefined) return;
    void invoke("configure_hotkeys", { record, cancel, voiceAgent }).catch((err: unknown) => {
      notify.error("Could not register the shortcut", String(err));
    });
  }, [record, cancel, voiceAgent]);

  const handleEvent = useCallback(({ type, payload }: WebSocketMessage) => {
    if (type === "status_update") {
      switch (payload.status) {
        case "recording_started":
          useRecordingStore.setState({
            isRecording: true,
            isProcessing: false,
            processingStage: null,
          });
          break;
        case "recording_stopped":
          useRecordingStore.setState({
            isRecording: false,
            isProcessing: true,
            processingStage: "transcribing",
          });
          break;
        case "recording_cancelled":
          useRecordingStore.setState({
            isRecording: false,
            isProcessing: false,
            processingStage: null,
          });
          break;
      }
    } else if (type === "pipeline_started") {
      useRecordingStore.setState({ isProcessing: true, processingStage: "transcribing" });
    } else if (type === "pipeline_stage") {
      const stage = payload.stage;
      if (stage === "transcribing" || stage === "polishing" || stage === "delivering") {
        useRecordingStore.setState({ isProcessing: true, processingStage: stage });
      }
    } else if (type === "transcription_result" || type === "pipeline_skipped" || type === "error") {
      if (shouldRequestNativePaste(type, payload)) {
        void invoke<void>("paste_clipboard").catch((err: unknown) => {
          notify.error(
            "Could not paste the transcript",
            err instanceof Error ? err.message : String(err),
          );
        });
      }
      useRecordingStore.setState({ isProcessing: false, processingStage: null });
      // Apple can fall back to Qwen after the startup warm-up looked healthy. Refresh
      // the engine badge after every completed or skipped dictation so it stays honest.
      void queryClient.invalidateQueries({ queryKey: ["correction-status", backendUrl] });
      if (type === "error")
        notify.error(
          "Transcription failed",
          typeof payload.error === "string" ? payload.error : undefined,
        );
      if (type === "pipeline_skipped") {
        notify.info(
          payload.reason === "no_speech" ? "No speech detected" : "Transcription skipped",
        );
      }
    }
  }, [backendUrl, queryClient]);
  useWebSocketMessages("*", handleEvent);

  useEffect(() => {
    if (!connected) {
      useRecordingStore.setState({ isRecording: false, isProcessing: false, processingStage: null });
      return;
    }
    // A hotkey can be held while the app launches. Let newer events win the race.
    let cancelled = false;
    const initial = useRecordingStore.getState();
    void fetchRecordingStatus(backendUrl)
      .then((result) => {
        if (!cancelled && initial === useRecordingStore.getState()) {
          initial.setRecording(result.is_recording);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [connected, backendUrl]);

  useEffect(() => {
    if (!isTauri()) return;
    void invoke("sync_tray", { recording, llmEnabled: llmEnabled ?? false }).catch(console.error);
  }, [recording, llmEnabled]);

  useEffect(() => {
    if (!isTauri()) return;
    let disposed = false;
    const cleanups: (() => void)[] = [];
    const subscribe = (event: string, handler: (payload: unknown) => void) => {
      void listen(event, (message) => handler(message.payload))
        .then((unlisten) => {
          if (disposed) unlisten();
          else cleanups.push(unlisten);
        })
        .catch(console.error);
    };
    subscribe("recording-intent", (payload) => {
      const intent = typeof payload === "string" ? payload : "";
      if (intent === "start") {
        useRecordingStore.setState({
          isRecording: true,
          isProcessing: false,
          processingStage: null,
          error: null,
        });
      } else if (intent === "stop") {
        useRecordingStore.setState({
          isRecording: false,
          isProcessing: true,
          processingStage: "transcribing",
          error: null,
        });
      } else if (intent === "cancel") {
        useRecordingStore.setState({
          isRecording: false,
          isProcessing: false,
          processingStage: null,
          error: null,
        });
      }
    });
    subscribe("shortcut-error", (payload) => {
      // The optimistic intent must never leave the dashboard stuck in Recording.
      useRecordingStore.setState({ isRecording: false, isProcessing: false, processingStage: null });
      notify.error("Could not record", shortcutErrorMessage(payload));
      void fetchRecordingStatus(backendUrl)
        .then((result) => {
          useRecordingStore.setState({
            isRecording: result.is_recording,
            isProcessing: false,
            processingStage: null,
          });
        })
        .catch(() => {});
    });
    subscribe("navigate", () => useNavigationStore.getState().navigate("settings"));
    subscribe("llm-mode-changed", () => {
      void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
    });
    subscribe("recording-toggled", () => {
      void useRecordingStore
        .getState()
        .toggle(backendUrl)
        .catch((err: unknown) => {
          notify.error("Recording error", err instanceof Error ? err.message : undefined);
        });
    });
    subscribe("tray-llm-toggle", () => {
      if (changingLLM.current) return;
      changingLLM.current = true;
      const settings = queryClient.getQueryData<SettingsResponse>(["settings", backendUrl]);
      const enabled = settings?.llm.enabled ?? false;
      void toggleLLM(!enabled, backendUrl)
        .then(({ llm_enabled }) => {
          queryClient.setQueryData<SettingsResponse>(
            ["settings", backendUrl],
            (old) => old && { ...old, llm: { ...old.llm, enabled: llm_enabled } },
          );
          void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] });
          void queryClient.invalidateQueries({ queryKey: ["llm-status", backendUrl] });
        })
        .catch((err: unknown) => {
          notify.error(
            "Could not change LLM correction",
            err instanceof Error ? err.message : undefined,
          );
          void invoke("sync_tray", {
            recording: useRecordingStore.getState().isRecording,
            llmEnabled: enabled,
          }).catch(console.error);
        })
        .finally(() => {
          changingLLM.current = false;
        });
    });
    return () => {
      disposed = true;
      cleanups.forEach((cleanup) => cleanup());
    };
  }, [backendUrl, queryClient]);
}
