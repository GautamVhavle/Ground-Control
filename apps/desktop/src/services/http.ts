/**
 * Typed HTTP client for the Ground Control backend REST API.
 */

import {
  type AppleFoundationStatusResponse,
  type AgentResultResponse,
  type AgentStatus,
  type AgentTurnAcceptedResponse,
  type AudioDeviceListResponse,
  type AudioOutputDeviceListResponse,
  type ConversationResponse,
  type CorrectionProcessRequest,
  type CorrectionProcessResponse,
  type CorrectionStatusResponse,
  type DeleteManyResponse,
  type DetectedProvidersResponse,
  type DiskUsageResponse,
  type DownloadJobResponse,
  type EngineInfoResponse,
  type ExportResponse,
  type HealthResponse,
  type HistoryStats,
  HttpError,
  type HotkeyListResponse,
  type HotkeyReloadResponse,
  type HotkeyRegistrationInfo,
  type ImportModelRequest,
  type ImportResponse,
  type LLMGenerateRequest,
  type LLMGenerateResponse,
  type LLMMode,
  type LLMModesListResponse,
  type LLMModeCreateRequest,
  type LLMModeUpdateRequest,
  type LLMProviderStatusResponse,
  type LoadModelRequest,
  type MicTestAudioResponse,
  type MicTestStatusResponse,
  type ModelDownloadResponse,
  type ModelInfoResponse,
  type ProviderModelsRequest,
  type ProviderModelsResponse,
  type PermissionsStatus,
  type RecordingStatusResponse,
  type SettingsPatch,
  type SettingsResponse,
  type SpeechEngineStatus,
  type StartDownloadRequest,
  type SystemCapabilitiesResponse,
  type SystemInfoResponse,
  type TranscriptFiltersQuery,
  type TranscriptPage,
  type TranscriptRecord,
  type VoiceInfo,
} from "@/types/api";

export const DEFAULT_BACKEND_URL = "http://127.0.0.1:8741";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (cause) {
    throw new HttpError(0, "NetworkError", `Failed to connect to ${url}`, { cause });
  }

  if (!response.ok) {
    let message: string;
    try {
      const body = (await response.json()) as { detail?: string };
      message = body.detail ?? response.statusText;
    } catch {
      message = response.statusText;
    }
    throw new HttpError(response.status, response.statusText, message);
  }

  // 204 No Content has no body - return undefined cast to T (callers use Promise<void>).
  if (response.status === 204 || response.headers.get("content-length") === "0") {
    return undefined as unknown as T;
  }

  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export function fetchHealth(baseUrl: string = DEFAULT_BACKEND_URL): Promise<HealthResponse> {
  return request<HealthResponse>(`${baseUrl}/api/health`);
}

// ---------------------------------------------------------------------------
// System info
// ---------------------------------------------------------------------------

export function fetchSystemInfo(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SystemInfoResponse> {
  return request<SystemInfoResponse>(`${baseUrl}/api/system/info`);
}

/**
 * Fetch hardware and worker capabilities used for model compatibility checks.
 *
 * @param baseUrl - Backend base URL.
 * @returns Platform, architecture, RAM, free disk, GPU, and worker availability.
 */
export function fetchSystemCapabilities(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SystemCapabilitiesResponse> {
  return request<SystemCapabilitiesResponse>(`${baseUrl}/api/system/capabilities`);
}

/**
 * Fetch the current macOS privacy permission statuses (all fields `null` off macOS).
 *
 * @param baseUrl - Backend base URL.
 * @returns Permission status for Accessibility and Screen Recording.
 */
export function fetchPermissions(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<PermissionsStatus> {
  return request<PermissionsStatus>(`${baseUrl}/api/system/permissions`);
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

export function fetchSettings(baseUrl: string = DEFAULT_BACKEND_URL): Promise<SettingsResponse> {
  return request<SettingsResponse>(`${baseUrl}/api/settings`);
}

export function patchSettings(
  patch: SettingsPatch,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SettingsResponse> {
  return request<SettingsResponse>(`${baseUrl}/api/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
}

// ---------------------------------------------------------------------------
// Audio
// ---------------------------------------------------------------------------

export function fetchAudioDevices(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AudioDeviceListResponse> {
  return request<AudioDeviceListResponse>(`${baseUrl}/api/audio/devices`);
}

export function fetchAudioOutputDevices(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AudioOutputDeviceListResponse> {
  return request<AudioOutputDeviceListResponse>(`${baseUrl}/api/audio/output-devices`);
}

// ---------------------------------------------------------------------------
// Mic Test
// ---------------------------------------------------------------------------

/** Start a temporary mic test capture. */
export function startMicTest(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<MicTestStatusResponse> {
  return request<MicTestStatusResponse>(`${baseUrl}/api/audio/mic-test/start`, { method: "POST" });
}

/** Stop the mic test capture. */
export function stopMicTest(baseUrl: string = DEFAULT_BACKEND_URL): Promise<MicTestStatusResponse> {
  return request<MicTestStatusResponse>(`${baseUrl}/api/audio/mic-test/stop`, { method: "POST" });
}

/** Get the recorded mic test audio as base64 WAV. */
export function fetchMicTestAudio(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<MicTestAudioResponse> {
  return request<MicTestAudioResponse>(`${baseUrl}/api/audio/mic-test/audio`);
}

/** Discard temporary mic test audio. */
export function discardMicTestAudio(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<MicTestStatusResponse> {
  return request<MicTestStatusResponse>(`${baseUrl}/api/audio/mic-test/audio`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Speech
// ---------------------------------------------------------------------------

/** Fetches the loaded speech model's status (id, engine, language support, fallback). */
export function fetchSpeechStatus(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SpeechEngineStatus> {
  return request<SpeechEngineStatus>(`${baseUrl}/api/speech/status`);
}

export function fetchSpeechLanguages(baseUrl: string = DEFAULT_BACKEND_URL): Promise<string[]> {
  return request<string[]>(`${baseUrl}/api/speech/languages`);
}

/**
 * Loads a speech model by registry id.
 * @param body - `{ model_id, device? }`.
 * @param baseUrl - Backend base URL.
 * @returns The speech engine status after loading.
 */
export function postSpeechLoad(
  body: LoadModelRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SpeechEngineStatus> {
  return request<SpeechEngineStatus>(`${baseUrl}/api/speech/load`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function postSpeechUnload(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<SpeechEngineStatus> {
  return request<SpeechEngineStatus>(`${baseUrl}/api/speech/unload`, { method: "POST" });
}

// ---------------------------------------------------------------------------
// Model registry
// ---------------------------------------------------------------------------

export function fetchModels(baseUrl: string = DEFAULT_BACKEND_URL): Promise<ModelInfoResponse[]> {
  return request<ModelInfoResponse[]>(`${baseUrl}/api/models`);
}

export function fetchEngines(baseUrl: string = DEFAULT_BACKEND_URL): Promise<EngineInfoResponse[]> {
  return request<EngineInfoResponse[]>(`${baseUrl}/api/models/engines`);
}

export function fetchModel(
  modelId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ModelInfoResponse> {
  return request<ModelInfoResponse>(`${baseUrl}/api/models/${encodeURIComponent(modelId)}`);
}

export function fetchDiskUsage(baseUrl: string = DEFAULT_BACKEND_URL): Promise<DiskUsageResponse> {
  return request<DiskUsageResponse>(`${baseUrl}/api/models/disk-usage`);
}

export function importModel(
  body: ImportModelRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ModelInfoResponse> {
  return request<ModelInfoResponse>(`${baseUrl}/api/models/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function refreshModels(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<{ status: string }> {
  return request<{ status: string }>(`${baseUrl}/api/models/refresh`, { method: "POST" });
}

export function deleteModel(modelId: string, baseUrl: string = DEFAULT_BACKEND_URL): Promise<void> {
  return request<void>(`${baseUrl}/api/models/${encodeURIComponent(modelId)}`, {
    method: "DELETE",
  });
}

/**
 * Start downloading only the chosen catalog model into the managed models directory.
 *
 * @param modelId - Registry id of the model to download.
 * @param baseUrl - Backend base URL.
 * @returns The started download job ids.
 */
export function downloadModel(
  modelId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ModelDownloadResponse> {
  return request<ModelDownloadResponse>(
    `${baseUrl}/api/models/${encodeURIComponent(modelId)}/download`,
    { method: "POST" },
  );
}

// ---------------------------------------------------------------------------
// Downloads
// ---------------------------------------------------------------------------

export function startDownload(
  body: StartDownloadRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DownloadJobResponse> {
  return request<DownloadJobResponse>(`${baseUrl}/api/downloads/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function fetchDownloads(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DownloadJobResponse[]> {
  return request<DownloadJobResponse[]>(`${baseUrl}/api/downloads`);
}

export function fetchDownload(
  jobId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DownloadJobResponse> {
  return request<DownloadJobResponse>(`${baseUrl}/api/downloads/${encodeURIComponent(jobId)}`);
}

export function pauseDownload(
  jobId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DownloadJobResponse> {
  return request<DownloadJobResponse>(
    `${baseUrl}/api/downloads/${encodeURIComponent(jobId)}/pause`,
    { method: "POST" },
  );
}

export function resumeDownload(
  jobId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DownloadJobResponse> {
  return request<DownloadJobResponse>(
    `${baseUrl}/api/downloads/${encodeURIComponent(jobId)}/resume`,
    { method: "POST" },
  );
}

export function cancelDownload(
  jobId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<void> {
  return request<void>(`${baseUrl}/api/downloads/${encodeURIComponent(jobId)}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// LLM
// ---------------------------------------------------------------------------

export function fetchLLMStatus(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMProviderStatusResponse> {
  return request<LLMProviderStatusResponse>(`${baseUrl}/api/llm/status`);
}

export function initializeLLM(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMProviderStatusResponse> {
  return request<LLMProviderStatusResponse>(`${baseUrl}/api/llm/initialize`, { method: "POST" });
}

export function shutdownLLM(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMProviderStatusResponse> {
  return request<LLMProviderStatusResponse>(`${baseUrl}/api/llm/shutdown`, { method: "POST" });
}

export function toggleLLM(
  enabled: boolean,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMProviderStatusResponse> {
  return request<LLMProviderStatusResponse>(`${baseUrl}/api/llm/toggle`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

export function fetchLLMProviders(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DetectedProvidersResponse> {
  return request<DetectedProvidersResponse>(`${baseUrl}/api/llm/providers`);
}

export function generateLLM(
  body: LLMGenerateRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMGenerateResponse> {
  return request<LLMGenerateResponse>(`${baseUrl}/api/llm/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function fetchProviderModels(
  body: ProviderModelsRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ProviderModelsResponse> {
  return request<ProviderModelsResponse>(`${baseUrl}/api/llm/provider-models`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// ---------------------------------------------------------------------------
// Local corrections (on-device polish)
// ---------------------------------------------------------------------------

export function fetchCorrectionStatus(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<CorrectionStatusResponse> {
  return request<CorrectionStatusResponse>(`${baseUrl}/api/corrections/status`);
}

export function fetchAppleFoundationStatus(
  refresh = false,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AppleFoundationStatusResponse> {
  const query = refresh ? "?refresh=true" : "";
  return request<AppleFoundationStatusResponse>(
    `${baseUrl}/api/corrections/apple/status${query}`,
  );
}

export function processCorrection(
  body: CorrectionProcessRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<CorrectionProcessResponse> {
  return request<CorrectionProcessResponse>(`${baseUrl}/api/corrections/process`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// ---------------------------------------------------------------------------
// LLM Modes
// ---------------------------------------------------------------------------

export function fetchLLMModes(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMModesListResponse> {
  return request<LLMModesListResponse>(`${baseUrl}/api/llm/modes`);
}

export function createLLMMode(
  body: LLMModeCreateRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMMode> {
  return request<LLMMode>(`${baseUrl}/api/llm/modes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateLLMMode(
  modeId: string,
  body: LLMModeUpdateRequest,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMMode> {
  return request<LLMMode>(`${baseUrl}/api/llm/modes/${encodeURIComponent(modeId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteLLMMode(
  modeId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<void> {
  return request<void>(`${baseUrl}/api/llm/modes/${encodeURIComponent(modeId)}`, {
    method: "DELETE",
  });
}

export function setActiveLLMMode(
  modeId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMModesListResponse> {
  return request<LLMModesListResponse>(`${baseUrl}/api/llm/modes/active`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode_id: modeId }),
  });
}

export function toggleLLMModeFavourite(
  modeId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMMode> {
  return request<LLMMode>(`${baseUrl}/api/llm/modes/${encodeURIComponent(modeId)}/favourite`, {
    method: "POST",
  });
}

export function toggleLLMModePin(
  modeId: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<LLMMode> {
  return request<LLMMode>(`${baseUrl}/api/llm/modes/${encodeURIComponent(modeId)}/pin`, {
    method: "POST",
  });
}

// ---------------------------------------------------------------------------
// History
// ---------------------------------------------------------------------------

export function fetchHistory(
  filters: TranscriptFiltersQuery = {},
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<TranscriptPage> {
  // The list endpoint has no text filter: free-text queries go to the search endpoint.
  const query = filters.search?.trim();
  if (query) {
    return searchHistory(query, filters, baseUrl);
  }
  const params = new URLSearchParams();
  if (filters.page !== undefined) params.set("page", String(filters.page));
  if (filters.page_size !== undefined) params.set("page_size", String(filters.page_size));
  if (filters.language) params.set("language", filters.language);
  if (filters.speech_model) params.set("speech_model", filters.speech_model);
  if (filters.favorite) params.set("favorite_only", "true");
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  const qs = params.toString();
  return request<TranscriptPage>(`${baseUrl}/api/history${qs ? `?${qs}` : ""}`);
}

/** Fetch aggregate transcript statistics computed by the backend. */
export function fetchHistoryStats(baseUrl: string = DEFAULT_BACKEND_URL): Promise<HistoryStats> {
  return request<HistoryStats>(`${baseUrl}/api/history/stats`);
}

export function searchHistory(
  query: string,
  filters: Omit<TranscriptFiltersQuery, "search"> = {},
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<TranscriptPage> {
  const params = new URLSearchParams({ q: query });
  if (filters.page !== undefined) params.set("page", String(filters.page));
  if (filters.page_size !== undefined) params.set("page_size", String(filters.page_size));
  if (filters.language) params.set("language", filters.language);
  if (filters.speech_model) params.set("speech_model", filters.speech_model);
  if (filters.favorite) params.set("favorite_only", "true");
  return request<TranscriptPage>(`${baseUrl}/api/history/search?${params.toString()}`);
}

export function fetchTranscript(
  id: number,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<TranscriptRecord> {
  return request<TranscriptRecord>(`${baseUrl}/api/history/${id}`);
}

export function updateFavorite(
  id: number,
  favorite: boolean,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<TranscriptRecord> {
  return request<TranscriptRecord>(`${baseUrl}/api/history/${id}/favorite`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ favorite }),
  });
}

export function updateTags(
  id: number,
  tags: string[],
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<TranscriptRecord> {
  return request<TranscriptRecord>(`${baseUrl}/api/history/${id}/tags`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tags }),
  });
}

export function deleteTranscript(id: number, baseUrl: string = DEFAULT_BACKEND_URL): Promise<void> {
  return request<void>(`${baseUrl}/api/history/${id}`, { method: "DELETE" });
}

export function deleteTranscripts(
  ids: number[],
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<DeleteManyResponse> {
  return request<DeleteManyResponse>(`${baseUrl}/api/history/delete-many`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
}

export function exportHistory(
  format: "json" | "csv" = "json",
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ExportResponse> {
  return request<ExportResponse>(`${baseUrl}/api/history/export?format=${format}`);
}

export function importHistory(
  payload: unknown,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ImportResponse> {
  return request<ImportResponse>(`${baseUrl}/api/history/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// Recording
// ---------------------------------------------------------------------------

/** Fetch current recording state. */
export function fetchRecordingStatus(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<RecordingStatusResponse> {
  return request<RecordingStatusResponse>(`${baseUrl}/api/recording/status`);
}

/** Start audio capture. */
export function startRecording(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<RecordingStatusResponse> {
  return request<RecordingStatusResponse>(`${baseUrl}/api/recording/start`, { method: "POST" });
}

/** Stop audio capture and trigger transcription pipeline. */
export function stopRecording(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<RecordingStatusResponse> {
  return request<RecordingStatusResponse>(`${baseUrl}/api/recording/stop`, { method: "POST" });
}

// ---------------------------------------------------------------------------
// Voice Agent
// ---------------------------------------------------------------------------

/** Fetch the Voice Agent status (voice engine state, thinking/speaking, memory). */
export function fetchAgentStatus(baseUrl: string = DEFAULT_BACKEND_URL): Promise<AgentStatus> {
  return request<AgentStatus>(`${baseUrl}/api/agent/status`);
}

/** Fetch the selectable voices. */
export function fetchVoices(baseUrl: string = DEFAULT_BACKEND_URL): Promise<VoiceInfo[]> {
  return request<VoiceInfo[]>(`${baseUrl}/api/agent/voices`);
}

/** Speak a short sample with a voice (409 while the voice engine is still loading). */
export function previewVoice(
  voice: string,
  speed: number,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AgentResultResponse> {
  return request<AgentResultResponse>(`${baseUrl}/api/agent/voices/preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ voice, speed }),
  });
}

/** Ask the agent a typed question; it answers out loud. */
export function askAgent(
  text: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AgentTurnAcceptedResponse> {
  return request<AgentTurnAcceptedResponse>(`${baseUrl}/api/agent/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}

/** Stop the agent speaking and cancel the answer in progress. */
export function stopAgent(baseUrl: string = DEFAULT_BACKEND_URL): Promise<AgentResultResponse> {
  return request<AgentResultResponse>(`${baseUrl}/api/agent/stop`, { method: "POST" });
}

/** Speak the last answer again. */
export function replayAgent(baseUrl: string = DEFAULT_BACKEND_URL): Promise<AgentResultResponse> {
  return request<AgentResultResponse>(`${baseUrl}/api/agent/replay`, { method: "POST" });
}

/** Start loading the voice engine in the background. */
export function startVoiceEngine(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<AgentResultResponse> {
  return request<AgentResultResponse>(`${baseUrl}/api/agent/engine/start`, { method: "POST" });
}

/** Fetch the exchanges the agent currently remembers. */
export function fetchConversation(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<ConversationResponse> {
  return request<ConversationResponse>(`${baseUrl}/api/agent/conversation`);
}

/** Forget the current conversation and start a new one. */
export function resetConversation(baseUrl: string = DEFAULT_BACKEND_URL): Promise<void> {
  return request<void>(`${baseUrl}/api/agent/conversation`, { method: "DELETE" });
}

// ---------------------------------------------------------------------------
// Hotkeys
// ---------------------------------------------------------------------------

export function fetchHotkeys(baseUrl: string = DEFAULT_BACKEND_URL): Promise<HotkeyListResponse> {
  return request<HotkeyListResponse>(`${baseUrl}/api/hotkeys`);
}

/** Update a hotkey binding for a given action (e.g. "record", "cancel"). */
export function updateHotkey(
  action: string,
  combination: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<HotkeyRegistrationInfo> {
  return request<HotkeyRegistrationInfo>(`${baseUrl}/api/hotkeys/${encodeURIComponent(action)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ combination }),
  });
}

/** Remove a hotkey binding for a given action. */
export function deleteHotkey(
  action: string,
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<HotkeyRegistrationInfo> {
  return request<HotkeyRegistrationInfo>(`${baseUrl}/api/hotkeys/${encodeURIComponent(action)}`, {
    method: "DELETE",
  });
}

/** Restart the global hotkey listener so it re-checks macOS Accessibility trust. */
export function reloadHotkeys(
  baseUrl: string = DEFAULT_BACKEND_URL,
): Promise<HotkeyReloadResponse> {
  return request<HotkeyReloadResponse>(`${baseUrl}/api/hotkeys/reload`, { method: "POST" });
}

// ---------------------------------------------------------------------------
// Logs
// ---------------------------------------------------------------------------

/** @returns The last `lines` entries from the current backend log file. */
export function fetchLogs(
  lines: number = 3000,
  baseUrl: string = DEFAULT_BACKEND_URL,
  hours: number = 24,
): Promise<LogEntriesResponse> {
  return request<LogEntriesResponse>(`${baseUrl}/api/logs?lines=${lines}&hours=${hours}`);
}

export interface LogEntriesResponse {
  /** Log lines in chronological order (oldest first). */
  lines: string[];
  /** Absolute path of the log file that was read. */
  log_file: string;
  /** Total number of lines in the file before the tail limit. */
  total_lines: number;
  files?: string[];
  hours?: number;
  truncated?: boolean;
}

