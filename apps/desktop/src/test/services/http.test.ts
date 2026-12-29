/**
 * Unit tests for the HTTP client - error handling, response parsing.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  downloadModel,
  fetchHealth,
  fetchHistory,
  fetchHistoryStats,
  fetchSettings,
  fetchSpeechStatus,
  fetchSystemCapabilities,
  patchSettings,
  postSpeechLoad,
} from "@/services/http";
import { HttpError, type SettingsResponse, type SpeechEngineStatus } from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

const BASE = "http://127.0.0.1:8741";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function mockFetch(status: number, body: unknown): void {
  const response = new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
  vi.mocked(fetch).mockResolvedValue(response);
}

describe("fetchHealth", () => {
  it("returns parsed HealthResponse on 200", async () => {
    mockFetch(200, { status: "ok", version: "1.2.3" });
    const result = await fetchHealth(BASE);
    expect(result.status).toBe("ok");
    expect(result.version).toBe("1.2.3");
  });

  it("throws HttpError with status 500 on server error", async () => {
    mockFetch(500, { detail: "Internal server error" });
    await expect(fetchHealth(BASE)).rejects.toBeInstanceOf(HttpError);
    await expect(fetchHealth(BASE)).rejects.toMatchObject({ status: 500 });
  });

  it("throws HttpError with status 404 on not found", async () => {
    mockFetch(404, { detail: "Not found" });
    await expect(fetchHealth(BASE)).rejects.toMatchObject({ status: 404 });
  });

  it("throws HttpError with status 0 on network failure", async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(fetchHealth(BASE)).rejects.toMatchObject({ status: 0 });
  });

  it("uses default base URL when not specified", async () => {
    mockFetch(200, { status: "ok", version: "1.2.3" });
    await fetchHealth();
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("/api/health"),
      undefined,
    );
  });
});

// ---------------------------------------------------------------------------
// Shared fixture
// ---------------------------------------------------------------------------

const MOCK_SETTINGS: SettingsResponse = {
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

describe("fetchHistoryStats", () => {
  it("requests /api/history/stats and returns the parsed stats", async () => {
    const stats = {
      total_count: 3,
      total_audio_duration_ms: 9000,
      average_latency_ms: 250.5,
      total_word_count: 42,
    };
    mockFetch(200, stats);
    await expect(fetchHistoryStats(BASE)).resolves.toEqual(stats);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(`${BASE}/api/history/stats`, undefined);
  });

  it("throws HttpError on server error", async () => {
    mockFetch(500, { detail: "db failure" });
    await expect(fetchHistoryStats(BASE)).rejects.toMatchObject({ status: 500 });
  });
});

describe("fetchHistory", () => {
  const PAGE = { items: [], total: 0, page: 1, page_size: 20 };

  function requestedUrl(): string {
    const target = vi.mocked(fetch).mock.calls[0]?.[0];
    return typeof target === "string" ? target : "";
  }

  it("lists transcripts from /api/history when no search text is given", async () => {
    mockFetch(200, PAGE);
    await fetchHistory({ page: 1, page_size: 20 }, BASE);
    expect(requestedUrl()).toBe(`${BASE}/api/history?page=1&page_size=20`);
  });

  it("routes a search query to /api/history/search with q", async () => {
    mockFetch(200, PAGE);
    await fetchHistory({ page: 2, search: "  fox " }, BASE);
    const url = new URL(requestedUrl());
    expect(url.pathname).toBe("/api/history/search");
    expect(url.searchParams.get("q")).toBe("fox");
    expect(url.searchParams.get("page")).toBe("2");
  });

  it("sends favorite_only when the favorites filter is on", async () => {
    mockFetch(200, PAGE);
    await fetchHistory({ favorite: true }, BASE);
    expect(new URL(requestedUrl()).searchParams.get("favorite_only")).toBe("true");
  });

  it("sends favorite_only to the search endpoint too", async () => {
    mockFetch(200, PAGE);
    await fetchHistory({ search: "fox", favorite: true }, BASE);
    const url = new URL(requestedUrl());
    expect(url.pathname).toBe("/api/history/search");
    expect(url.searchParams.get("favorite_only")).toBe("true");
  });

  it("omits favorite_only when the filter is off", async () => {
    mockFetch(200, PAGE);
    await fetchHistory({ favorite: false }, BASE);
    expect(requestedUrl()).not.toContain("favorite");
  });
});

describe("fetchSettings", () => {
  it("returns parsed SettingsResponse on 200", async () => {
    mockFetch(200, MOCK_SETTINGS);
    const result = await fetchSettings(BASE);
    expect(result.general.start_on_login).toBe(false);
    expect(result.llm.enabled).toBe(false);
  });

  it("throws HttpError with status 500 on server error", async () => {
    mockFetch(500, { detail: "Internal server error" });
    await expect(fetchSettings(BASE)).rejects.toBeInstanceOf(HttpError);
    await expect(fetchSettings(BASE)).rejects.toMatchObject({ status: 500 });
  });

  it("throws HttpError with status 0 on network failure", async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(fetchSettings(BASE)).rejects.toMatchObject({ status: 0 });
  });

  it("uses default base URL when not specified", async () => {
    mockFetch(200, MOCK_SETTINGS);
    await fetchSettings();
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("/api/settings"),
      undefined,
    );
  });
});

describe("patchSettings", () => {
  it("sends PATCH with JSON body and returns updated settings", async () => {
    const updated = {
      ...MOCK_SETTINGS,
      general: { ...MOCK_SETTINGS.general, start_minimized: true },
    };
    mockFetch(200, updated);
    const result = await patchSettings({ general: { start_minimized: true } }, BASE);
    expect(result.general.start_minimized).toBe(true);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      `${BASE}/api/settings`,
      expect.objectContaining({
        method: "PATCH",
        headers: expect.objectContaining({ "Content-Type": "application/json" }),
        body: JSON.stringify({ general: { start_minimized: true } }),
      }),
    );
  });

  it("throws HttpError with status 422 on validation failure", async () => {
    mockFetch(422, { detail: [{ msg: "value error" }] });
    await expect(patchSettings({ speech: { vad_sensitivity: 99 } }, BASE)).rejects.toMatchObject({
      status: 422,
    });
  });

  it("throws HttpError with status 0 on network failure", async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(patchSettings({}, BASE)).rejects.toMatchObject({ status: 0 });
  });

  it("uses default base URL when not specified", async () => {
    mockFetch(200, MOCK_SETTINGS);
    await patchSettings({});
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("/api/settings"),
      expect.any(Object),
    );
  });
});

const PHONON_STATUS: SpeechEngineStatus = {
  is_loaded: true,
  is_loading: false,
  model_id: "phonon-2",
  engine: "phonon",
  display_name: "Phonon-2",
  languages: ["en"],
  model_size: null,
  device: "cpu",
  compute_type: "int6-packed",
  fallback_from: null,
  language_supported: true,
};

describe("fetchSpeechStatus", () => {
  it("returns the model id, engine and language fields", async () => {
    mockFetch(200, PHONON_STATUS);
    await expect(fetchSpeechStatus(BASE)).resolves.toEqual(PHONON_STATUS);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(`${BASE}/api/speech/status`, undefined);
  });
});

describe("postSpeechLoad", () => {
  it("POSTs the model_id body to /api/speech/load", async () => {
    mockFetch(200, PHONON_STATUS);
    const result = await postSpeechLoad({ model_id: "phonon-2" }, BASE);
    expect(result.model_id).toBe("phonon-2");
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      `${BASE}/api/speech/load`,
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ "Content-Type": "application/json" }),
        body: JSON.stringify({ model_id: "phonon-2" }),
      }),
    );
  });

  it.each([404, 409, 503])("throws HttpError with status %i", async (status) => {
    mockFetch(status, { detail: "nope" });
    await expect(postSpeechLoad({ model_id: "x" }, BASE)).rejects.toMatchObject({ status });
  });
});

describe("HttpError", () => {
  it("has the correct name", () => {
    const err = new HttpError(404, "Not Found", "Resource missing");
    expect(err.name).toBe("HttpError");
  });

  it("preserves status and statusText", () => {
    const err = new HttpError(503, "Service Unavailable", "down");
    expect(err.status).toBe(503);
    expect(err.statusText).toBe("Service Unavailable");
  });

  it("is an instance of Error", () => {
    expect(new HttpError(400, "Bad Request", "bad")).toBeInstanceOf(Error);
  });
});



describe("downloadModel", () => {
  it("POSTs to the model download endpoint and returns the job ids", async () => {
    mockFetch(202, { model_id: "whisper-tiny", job_ids: ["a", "b"], state: "pending" });
    const result = await downloadModel("whisper-tiny", BASE);
    expect(result).toEqual({ model_id: "whisper-tiny", job_ids: ["a", "b"], state: "pending" });
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      `${BASE}/api/models/whisper-tiny/download`,
      { method: "POST" },
    );
  });

  it("surfaces the backend compatibility detail on 409", async () => {
    mockFetch(409, { detail: "Model 'phonon-2' is not compatible with this PC." });
    await expect(downloadModel("phonon-2", BASE)).rejects.toMatchObject({
      status: 409,
      message: "Model 'phonon-2' is not compatible with this PC.",
    });
  });
});

describe("fetchSystemCapabilities", () => {
  it("fetches hardware and worker capabilities", async () => {
    const capabilities = {
      platform: "darwin",
      arch: "arm64",
      ram_total_mb: 16384,
      disk_free_mb: 50000,
      has_cuda_gpu: false,
      gpu_name: null,
      phonon_worker_available: true,
      voice_worker_available: true,
    };
    mockFetch(200, capabilities);
    await expect(fetchSystemCapabilities(BASE)).resolves.toEqual(capabilities);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(`${BASE}/api/system/capabilities`, undefined);
  });
});
