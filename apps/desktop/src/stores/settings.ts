/**
 * Zustand store for application settings loaded from and persisted to the backend.
 */

import { create } from "zustand";

import { DEFAULT_BACKEND_URL, fetchSettings, patchSettings } from "@/services/http";
import { type SettingsPatch, type SettingsResponse } from "@/types/api";

interface SettingsState {
  settings: SettingsResponse | null;
  isLoading: boolean;
  error: string | null;
}

interface SettingsActions {
  /** Fetch the full settings snapshot from the backend. */
  load: (backendUrl?: string) => Promise<void>;
  /** Merge a partial patch into settings and persist to the backend. */
  update: (patch: SettingsPatch, backendUrl?: string) => Promise<void>;
}

export type SettingsStore = SettingsState & SettingsActions;

export const useSettingsStore = create<SettingsStore>((set) => ({
  // State
  settings: null,
  isLoading: false,
  error: null,

  // Actions
  load: async (backendUrl = DEFAULT_BACKEND_URL) => {
    set({ isLoading: true, error: null });
    try {
      const settings = await fetchSettings(backendUrl);
      set({ settings, isLoading: false });
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : "Failed to load settings",
      });
    }
  },

  update: async (patch: SettingsPatch, backendUrl = DEFAULT_BACKEND_URL) => {
    set({ isLoading: true, error: null });
    try {
      const settings = await patchSettings(patch, backendUrl);
      set({ settings, isLoading: false });
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : "Failed to update settings",
      });
    }
  },
}));
