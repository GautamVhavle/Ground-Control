/**
 * Shared helpers for the Voice Agent component tests: providers and data factories.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import { LazyMotion, domMax } from "framer-motion";
import { createElement, type ReactElement, type ReactNode } from "react";

import { INITIAL_AGENT_STATE, useVoiceAgentStore } from "@/stores/voiceAgent";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";
import type { SettingsResponse, VoiceAgentSettings, VoiceInfo } from "@/types/api";

/** A fresh QueryClient without retries (so error states show immediately). */
export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  });
}

/**
 * Render `ui` inside QueryClientProvider and `<LazyMotion features={domMax} strict>`
 * exactly like the app root, so any stray `motion.*` usage throws.
 */
export function renderWithProviders(
  ui: ReactElement,
  client: QueryClient = makeQueryClient(),
): RenderResult & { client: QueryClient } {
  const wrap = (node: ReactNode): ReactElement =>
    createElement(
      QueryClientProvider,
      { client },
      createElement(LazyMotion, { features: domMax, strict: true }, node),
    );
  const result = render(wrap(ui));
  return {
    ...result,
    client,
    rerender: (next: ReactNode) => result.rerender(wrap(next)),
  };
}

/** Full settings response with optional `voice_agent` overrides. */
export function makeSettings(voiceAgent: Partial<VoiceAgentSettings> = {}): SettingsResponse {
  return {
    general: {
      start_on_login: false,
      start_minimized: false,
      onboarding_completed: true,
      hourly_rate: 50,
    },
    speech: {
      active_model_id: null,
      language: "en",
      vad_enabled: true,
      vad_sensitivity: 0.5,
      streaming_transcription: false,
    },
    llm: {
      enabled: true,
      provider: "ollama",
      active_model_id: null,
      prompt_template: "{text}",
      temperature: 0.3,
      max_tokens: 1024,
      api_base_url: null,
      api_model_name: null,
      api_key: null,
      azure_endpoint: null,
      azure_deployment_name: null,
      azure_api_version: "",
      translation_enabled: false,
      translation_language: "de",
    },
    corrections: {
      enabled: true,
      model_id: null,
      temperature: 0.0,
      max_tokens: 1024,
    },
    audio: {
      device_id: null,
      output_device_id: null,
      sample_rate: 16000,
      gain: 1,
      noise_suppression: false,
      whisper_mode: false,
    },
    clipboard: { auto_copy: true, auto_paste: false, paste_delay_ms: 50 },
    downloads: { custom_model_dir: null, max_concurrent_downloads: 2 },
    advanced: { gpu_enabled: false, cpu_threads: 4, log_level: "INFO" },
    hotkeys: { record_combination: "Ctrl+Space", cancel_combination: null },
    updates: { auto_check: true, dismissed_version: null },
    voice_agent: { ...VOICE_AGENT_SETTINGS_FIXTURE, ...voiceAgent },
  };
}

/** A small, mixed-language voice catalogue. */
export const VOICES_FIXTURE: VoiceInfo[] = [
  {
    id: "jf_alpha",
    display_name: "Alpha",
    language_code: "ja",
    language_label: "Japanese",
    gender: "female",
    grade: "C+",
    beta: true,
  },
  {
    id: "af_heart",
    display_name: "Heart",
    language_code: "en-us",
    language_label: "American English",
    gender: "female",
    grade: "A",
    beta: false,
  },
  {
    id: "am_adam",
    display_name: "Adam",
    language_code: "en-us",
    language_label: "American English",
    gender: "male",
    grade: null,
    beta: false,
  },
  {
    id: "bf_emma",
    display_name: "Emma",
    language_code: "en-gb",
    language_label: "British English",
    gender: "female",
    grade: "B-",
    beta: false,
  },
  {
    id: "ff_siwis",
    display_name: "Siwis",
    language_code: "fr",
    language_label: "French",
    gender: "female",
    grade: "B",
    beta: false,
  },
];

/** Reset the live Voice Agent store to its initial state. */
export function resetAgentStore(): void {
  useVoiceAgentStore.setState({ ...INITIAL_AGENT_STATE });
}

/** Deferred promise for controlling when a mocked request settles. */
export function deferred<T>(): {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason: unknown) => void;
} {
  let resolve: (value: T) => void = () => undefined;
  let reject: (reason: unknown) => void = () => undefined;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}
