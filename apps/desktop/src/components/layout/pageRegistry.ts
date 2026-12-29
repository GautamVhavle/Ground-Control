/**
 * Page registry: maps each `PageId` to its component.
 *
 * `Dashboard` is bundled eagerly; every other page is a separate chunk loaded
 * through `React.lazy`. Shared by `Layout` (render) and `Sidebar` (prefetch).
 */

import { lazy, type ComponentType, type LazyExoticComponent } from "react";

import { Dashboard } from "@/pages/Dashboard";
import type { PageId } from "@/stores/navigation";

type LazyPageId = Exclude<PageId, "dashboard">;
type PageModule = { default: ComponentType };

const PAGE_LOADERS: Record<LazyPageId, () => Promise<PageModule>> = {
  onboarding: () => import("@/pages/Onboarding").then((m) => ({ default: m.Onboarding })),
  "ask-ai": () => import("@/pages/AskAI").then((m) => ({ default: m.AskAI })),
  voice: () => import("@/pages/VoiceAgent").then((m) => ({ default: m.VoiceAgent })),
  "speech-models": () => import("@/pages/SpeechModels").then((m) => ({ default: m.SpeechModels })),
  llms: () => import("@/pages/LLMs").then((m) => ({ default: m.LLMs })),
  modes: () => import("@/pages/Modes").then((m) => ({ default: m.Modes })),
  translation: () => import("@/pages/Translation").then((m) => ({ default: m.Translation })),
  history: () => import("@/pages/History").then((m) => ({ default: m.History })),
  productivity: () => import("@/pages/Productivity").then((m) => ({ default: m.Productivity })),
  audio: () => import("@/pages/Audio").then((m) => ({ default: m.Audio })),
  settings: () => import("@/pages/Settings").then((m) => ({ default: m.Settings })),
  developer: () => import("@/pages/Developer").then((m) => ({ default: m.Developer })),
  about: () => import("@/pages/About").then((m) => ({ default: m.About })),
};

const lazyPages = new Map<LazyPageId, LazyExoticComponent<ComponentType>>();

function isLazyPage(page: PageId): page is LazyPageId {
  return page !== "dashboard";
}

/** Returns the component for a page, creating its lazy wrapper on first use. */
export function getPageComponent(page: PageId): ComponentType {
  if (!isLazyPage(page)) return Dashboard;
  let component = lazyPages.get(page);
  if (!component) {
    component = lazy(PAGE_LOADERS[page]);
    lazyPages.set(page, component);
  }
  return component;
}

/** Starts fetching a page's chunk; failures are ignored (the real render retries). */
export function preloadPage(page: PageId): void {
  if (!isLazyPage(page)) return;
  PAGE_LOADERS[page]().catch(() => {});
}

/** Drops the cached lazy wrapper so the next render re-imports a chunk that failed. */
export function resetPage(page: PageId): void {
  if (isLazyPage(page)) lazyPages.delete(page);
}
