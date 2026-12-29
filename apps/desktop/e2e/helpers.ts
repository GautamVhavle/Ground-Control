/**
 * Shared helpers and mock data for Playwright E2E tests.
 *
 * All backend API calls are intercepted via page.route() so tests run without
 * a live Python sidecar.  The WebSocket is mocked via page.routeWebSocket() to
 * simulate a connected backend.
 */

import type { Page } from "@playwright/test";

// ---------------------------------------------------------------------------
// Mock API responses
// ---------------------------------------------------------------------------

export const MOCK_HEALTH = {
  status: "ok",
  version: "1.2.3",
  uptime_seconds: 42.0,
  modules: ["audio", "speech", "database"],
};

export const MOCK_SETTINGS = {
  general: {
    start_on_login: false,
    start_minimized: false,
    onboarding_completed: true,
    hourly_rate: 50,
  },
  speech: {
    active_model_id: null,
    language: "auto",
    vad_enabled: true,
    vad_sensitivity: 0.5,
    streaming_transcription: false,
  },
  llm: {
    enabled: false,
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
    azure_api_version: "2024-02-01",
    translation_enabled: false,
    translation_language: "English",
  },
  audio: {
    device_id: "default",
    output_device_id: null,
    sample_rate: 16000,
    gain: 1.0,
    noise_suppression: false,
    whisper_mode: false,
  },
  clipboard: { auto_copy: true, auto_paste: false, paste_delay_ms: 50 },
  downloads: { custom_model_dir: null, max_concurrent_downloads: 2 },
  advanced: { gpu_enabled: false, cpu_threads: 4, log_level: "INFO" },
  hotkeys: { record_combination: "Ctrl+Shift+R", cancel_combination: null },
  updates: { auto_check: true, dismissed_version: null },
};

export const MOCK_SPEECH_STATUS = {
  is_loaded: false,
  model_size: null,
  device: null,
  compute_type: null,
  is_loading: false,
};

export const MOCK_HISTORY_EMPTY = {
  items: [],
  total: 0,
  page: 1,
  page_size: 20,
  total_pages: 0,
};

export const MOCK_AUDIO_DEVICES = {
  devices: [
    {
      id: "default",
      name: "Built-in Microphone",
      is_default: true,
      max_input_channels: 2,
      default_sample_rate: 16000,
    },
  ],
  default_device_id: "default",
};

export const MOCK_DISK_USAGE = {
  used_bytes: 0,
  model_dir: "C:\\Users\\user\\AppData\\Local\\Ground Control\\models",
};

/** Empty model registry (`GET /api/models`). */
export const MOCK_MODELS: unknown[] = [];

/** Built-in transformations only (`GET /api/llm/modes`). */
export const MOCK_LLM_MODES = { modes: [], active_mode_id: "default" };

export const MOCK_HISTORY_STATS = {
  total_count: 0,
  total_audio_duration_ms: 0,
  average_latency_ms: 0,
  total_word_count: 0,
};

/** A bundled, installed Whisper model as returned by `GET /api/models`. */
export const MOCK_WHISPER_BASE_MODEL = {
  id: "whisper-base",
  name: "Whisper Base",
  model_type: "whisper",
  path: "C:\\models\\base",
  size_bytes: 148_000_000,
  is_installed: true,
  is_active: false,
  description: "Balanced speed and accuracy",
  tags: ["recommended"],
  download_url: null,
};

export const MOCK_LLM_STATUS = {
  provider_id: "ollama",
  display_name: "Ollama",
  is_local: true,
  model_id: null,
  model_name: null,
  is_available: false,
  llm_enabled: false,
};

// ---------------------------------------------------------------------------
// Route setup helpers
// ---------------------------------------------------------------------------

/** JSON response helper for page.route() handlers. */
function jsonResponse(body: unknown, status = 200) {
  return {
    status,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

/**
 * Register all backend HTTP mock routes.  Call at the start of each test
 * before navigating to the page.  Individual tests may call page.route()
 * afterwards to override specific endpoints.
 */
export async function mockBackendRoutes(
  page: Page,
  overrides: Partial<Record<string, unknown>> = {},
): Promise<void> {
  const defaults: Record<string, unknown> = {
    "/api/health": MOCK_HEALTH,
    "/api/settings": MOCK_SETTINGS,
    "/api/speech/status": MOCK_SPEECH_STATUS,
    "/api/audio/devices": MOCK_AUDIO_DEVICES,
    "/api/history": MOCK_HISTORY_EMPTY,
    "/api/history/search": MOCK_HISTORY_EMPTY,
    "/api/history/stats": MOCK_HISTORY_STATS,
    "/api/models": MOCK_MODELS,
    "/api/models/disk-usage": MOCK_DISK_USAGE,
    "/api/llm/status": MOCK_LLM_STATUS,
    "/api/llm/modes": MOCK_LLM_MODES,
    ...overrides,
  };

  await page.route("http://127.0.0.1:8741/**", (route) => {
    const url = new URL(route.request().url());

    // Match by pathname (query string ignored); the most specific (longest) key wins so
    // that e.g. `/api/models/disk-usage` is not shadowed by `/api/models`.
    const mockKey = Object.keys(defaults)
      .filter((k) => url.pathname === k || url.pathname.startsWith(k + "/"))
      .sort((a, b) => b.length - a.length)
      .at(0);

    if (mockKey !== undefined) {
      void route.fulfill(jsonResponse(defaults[mockKey]));
    } else {
      // Fall through - return 404 for unknown endpoints
      void route.fulfill({ status: 404, body: '{"detail":"not found"}' });
    }
  });
}

/**
 * Mock the backend WebSocket so the connection store reports "connected".
 * The mock WS server accepts the connection and stays open.
 */
export async function mockBackendWebSocket(page: Page): Promise<void> {
  await page.routeWebSocket("ws://127.0.0.1:8741/ws", (ws) => {
    // Accept the connection - the WebSocketClient's onopen fires → status "connected"
    ws.onMessage(() => {
      // Silently consume any messages sent by the client (e.g. ping frames)
    });
  });
}

/**
 * Stub the Tauri IPC globals so `getCurrentWindow()`, `invoke()` and `listen()`
 * work in a plain browser context (they throw on render without them).
 */
export async function mockTauriInternals(page: Page): Promise<void> {
  await page.addInitScript(() => {
    let nextCallbackId = 1;
    const callbacks = new Map<number, (payload: unknown) => void>();
    const target = globalThis as unknown as Record<string, unknown>;
    target["__TAURI_INTERNALS__"] = {
      metadata: {
        currentWindow: { label: "main" },
        currentWebview: { windowLabel: "main", label: "main" },
      },
      transformCallback: (callback: (payload: unknown) => void) => {
        const id = nextCallbackId++;
        callbacks.set(id, callback);
        return id;
      },
      unregisterCallback: (id: number) => {
        callbacks.delete(id);
      },
      invoke: (cmd: string, args?: { event?: string; handler?: number }) => {
        if (cmd === "plugin:window|is_maximized") return Promise.resolve(false);
        if (cmd === "plugin:event|listen" && args?.event === "backend-status-changed") {
          // Report the sidecar as healthy so the app opens its (mocked) WebSocket immediately
          // instead of waiting for the 5 s fallback timer.
          const handler = args.handler;
          setTimeout(() => {
            if (handler === undefined) return;
            callbacks.get(handler)?.({
              event: "backend-status-changed",
              id: handler,
              payload: { state: "running" },
            });
          }, 0);
        }
        return Promise.resolve(0);
      },
    };
    target["__TAURI_EVENT_PLUGIN_INTERNALS__"] = { unregisterListener: () => undefined };
  });
}

/**
 * Click a primary sidebar navigation item by its exact label.
 * Scoped to the navigation landmark so page content with similar names is never matched.
 */
export async function navigateTo(page: Page, label: string): Promise<void> {
  await page
    .getByLabel("Application navigation")
    .getByRole("button", { name: label, exact: true })
    .click();
}

/** Full backend mock: Tauri IPC stub, HTTP routes and WebSocket. */
export async function mockBackend(
  page: Page,
  overrides: Partial<Record<string, unknown>> = {},
): Promise<void> {
  await mockTauriInternals(page);
  await mockBackendWebSocket(page);
  await mockBackendRoutes(page, overrides);
}

