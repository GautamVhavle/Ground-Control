/**
 * Zustand store for client-side page navigation.
 *
 * Tauri desktop apps don't use URL-based routing - navigation state is kept
 * entirely in memory.  This store is the single source of truth for which
 * page is currently visible.
 */

import { create } from "zustand";

export type PageId =
  | "onboarding"
  | "dashboard"
  | "ask-ai"
  | "voice"
  | "speech-models"
  | "llms"
  | "modes"
  | "translation"
  | "history"
  | "productivity"
  | "audio"
  | "settings"
  | "developer"
  | "about";

interface NavigationState {
  currentPage: PageId;
}

interface NavigationActions {
  navigate: (page: PageId) => void;
}

export type NavigationStore = NavigationState & NavigationActions;

export const useNavigationStore = create<NavigationStore>((set) => ({
  currentPage: "dashboard",
  navigate: (page) => set({ currentPage: page }),
}));

