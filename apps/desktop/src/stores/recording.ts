/**
 * Zustand store managing recording state.
 *
 * Tracks whether the capture engine is actively recording and provides
 * actions to start, stop, and toggle recording via the backend API.
 */

import { create } from "zustand";

import { startRecording, stopRecording } from "@/services/http";

interface RecordingState {
  isRecording: boolean;
  isProcessing: boolean;
  pending: boolean;
  error: string | null;
}

interface RecordingActions {
  start: (backendUrl: string) => Promise<void>;
  stop: (backendUrl: string) => Promise<void>;
  toggle: (backendUrl: string) => Promise<void>;
  setRecording: (isRecording: boolean) => void;
}

export type RecordingStore = RecordingState & RecordingActions;

export const useRecordingStore = create<RecordingStore>((set, get) => ({
  isRecording: false,
  isProcessing: false,
  pending: false,
  error: null,

  start: async (backendUrl: string) => {
    try {
      set({ error: null });
      const result = await startRecording(backendUrl);
      set({ isRecording: result.is_recording, isProcessing: false });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to start recording";
      set({ isRecording: false, isProcessing: false, error: message });
      throw err;
    }
  },

  stop: async (backendUrl: string) => {
    try {
      set({ error: null });
      const result = await stopRecording(backendUrl);
      set({ isRecording: result.is_recording, isProcessing: !result.is_recording });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to stop recording";
      set({ isRecording: false, isProcessing: false, error: message });
      throw err;
    }
  },

  toggle: async (backendUrl: string) => {
    if (get().pending || get().isProcessing) return;
    set({ pending: true });
    try {
      if (get().isRecording) await get().stop(backendUrl);
      else await get().start(backendUrl);
    } finally {
      set({ pending: false });
    }
  },

  setRecording: (isRecording: boolean) => {
    set({ isRecording });
  },
}));
