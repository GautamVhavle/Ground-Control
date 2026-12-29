/**
 * Unit tests for the settings Zustand store - state transitions and action behaviour.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useSettingsStore } from "@/stores/settings";
import { type SettingsResponse } from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

// ---------------------------------------------------------------------------
// Mock HTTP service
// ---------------------------------------------------------------------------

const mockFetchSettings = vi.fn();
const mockPatchSettings = vi.fn();

vi.mock("@/services/http", () => ({
  DEFAULT_BACKEND_URL: "http://127.0.0.1:8741",
  fetchSettings: (...args: unknown[]) => mockFetchSettings(...args) as unknown,
  patchSettings: (...args: unknown[]) => mockPatchSettings(...args) as unknown,
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_SETTINGS: SettingsResponse = {
  general: { start_on_login: false, start_minimized: false, onboarding_completed: true, hourly_rate: 50 },
  speech: { active_model_id: null, language: "en", vad_enabled: true, vad_sensitivity: 0.5, streaming_transcription: false },
  llm: {
    enabled: false,
    provider: "llama_cpp",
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
    gain: 1.0,
    noise_suppression: false,
    whisper_mode: false,
  },
  clipboard: { auto_copy: true, auto_paste: false, paste_delay_ms: 50 },
  downloads: { custom_model_dir: null, max_concurrent_downloads: 2 },
  advanced: { gpu_enabled: true, cpu_threads: 4, log_level: "INFO" },
  hotkeys: { record_combination: "Ctrl+Shift+R", cancel_combination: null },
  updates: { auto_check: true, dismissed_version: null },
  voice_agent: VOICE_AGENT_SETTINGS_FIXTURE,
};

function resetStore(): void {
  useSettingsStore.setState({ settings: null, isLoading: false, error: null });
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  resetStore();
});

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// Initial state
// ---------------------------------------------------------------------------

describe("useSettingsStore - initial state", () => {
  it("starts with null settings", () => {
    const { result } = renderHook(() => useSettingsStore((s) => s.settings));
    expect(result.current).toBeNull();
  });

  it("starts with isLoading false", () => {
    const { result } = renderHook(() => useSettingsStore((s) => s.isLoading));
    expect(result.current).toBe(false);
  });

  it("starts with null error", () => {
    const { result } = renderHook(() => useSettingsStore((s) => s.error));
    expect(result.current).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// load()
// ---------------------------------------------------------------------------

describe("useSettingsStore - load()", () => {
  it("sets settings on success", async () => {
    mockFetchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.settings).toEqual(BASE_SETTINGS);
  });

  it("clears isLoading after success", async () => {
    mockFetchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.isLoading).toBe(false);
  });

  it("clears error after success", async () => {
    // Pre-seed an error
    useSettingsStore.setState({ error: "previous error" });
    mockFetchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.error).toBeNull();
  });

  it("sets error on failure", async () => {
    mockFetchSettings.mockRejectedValue(new Error("network error"));
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.error).toBe("network error");
    expect(result.current.settings).toBeNull();
  });

  it("sets generic error message for non-Error thrown values", async () => {
    mockFetchSettings.mockRejectedValue("unexpected string");
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.error).toBe("Failed to load settings");
  });

  it("clears isLoading after failure", async () => {
    mockFetchSettings.mockRejectedValue(new Error("fail"));
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load();
    });

    expect(result.current.isLoading).toBe(false);
  });

  it("passes backendUrl to fetchSettings", async () => {
    mockFetchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.load("http://127.0.0.1:9000");
    });

    expect(mockFetchSettings).toHaveBeenCalledWith("http://127.0.0.1:9000");
  });
});

// ---------------------------------------------------------------------------
// update()
// ---------------------------------------------------------------------------

describe("useSettingsStore - update()", () => {
  it("sets updated settings on success", async () => {
    const updated: SettingsResponse = {
      ...BASE_SETTINGS,
      general: { ...BASE_SETTINGS.general, start_minimized: true },
    };
    mockPatchSettings.mockResolvedValue(updated);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.update({ general: { start_minimized: true } });
    });

    expect(result.current.settings?.general.start_minimized).toBe(true);
  });

  it("clears isLoading after success", async () => {
    mockPatchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.update({});
    });

    expect(result.current.isLoading).toBe(false);
  });

  it("sets error on failure", async () => {
    mockPatchSettings.mockRejectedValue(new Error("patch failed"));
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.update({});
    });

    expect(result.current.error).toBe("patch failed");
  });

  it("sets generic error message for non-Error thrown values", async () => {
    mockPatchSettings.mockRejectedValue(42);
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.update({});
    });

    expect(result.current.error).toBe("Failed to update settings");
  });

  it("clears isLoading after failure", async () => {
    mockPatchSettings.mockRejectedValue(new Error("fail"));
    const { result } = renderHook(() => useSettingsStore());

    await act(async () => {
      await result.current.update({});
    });

    expect(result.current.isLoading).toBe(false);
  });

  it("passes patch and backendUrl to patchSettings", async () => {
    mockPatchSettings.mockResolvedValue(BASE_SETTINGS);
    const { result } = renderHook(() => useSettingsStore());
    const patch = { audio: { gain: 2.0 } };

    await act(async () => {
      await result.current.update(patch, "http://127.0.0.1:9000");
    });

    expect(mockPatchSettings).toHaveBeenCalledWith(patch, "http://127.0.0.1:9000");
  });
});

