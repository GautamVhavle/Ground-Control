/**
 * TypeScript interfaces for the Ground Control backend HTTP and WebSocket API.
 * These mirror the Pydantic models defined in backend/groundcontrol/api/models.py.
 */

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type HealthStatus = "ok" | "degraded" | "error";

/** Lifecycle state of the speech model as reported by GET /api/health. */
export type SpeechModelState = "idle" | "loading" | "ready" | "error";

export type WebSocketMessageType =
  | "ping"
  | "pong"
  | "error"
  | "pipeline_started"
  | "pipeline_stage"
  | "pipeline_skipped"
  | "transcription_result"
  | "transcription_progress"
  | "status_update"
  | "device_change"
  | "vad_result"
  | "download_progress"
  | "download_complete"
  | "download_error"
  | "speech_model_loading"
  | "speech_model_loaded"
  | "speech_model_error"
  | "speech_model_unloaded"
  | "agent_turn_started"
  | "agent_response_delta"
  | "agent_speech_started"
  | "agent_speech_level"
  | "agent_speech_finished"
  | "agent_turn_completed"
  | "agent_error"
  | "agent_notice"
  | "voice_engine_status";

// ---------------------------------------------------------------------------
// HTTP responses
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: HealthStatus;
  version: string;
  uptime_seconds: number;
  modules: string[];
  /** Absent on backends that predate background model loading. */
  speech_model?: SpeechModelState;
}

// ---------------------------------------------------------------------------
// System info
// ---------------------------------------------------------------------------

export interface GpuDeviceInfo {
  index: number;
  name: string;
  vram_mb: number;
  compute_capability: string;
  driver_version: string | null;
  cuda_version: string | null;
}

export interface GpuInfo {
  cuda_available: boolean;
  has_gpu: boolean;
  devices: GpuDeviceInfo[];
  error: string | null;
}

export interface DiskInfo {
  path: string;
  free_mb: number;
  free_gb: number;
  total_gb: number;
  used_percent: number;
}

export interface ProcessStats {
  pid: number;
  memory_mb: number;
  cpu_percent: number;
}

export interface PlatformInfo {
  os_name: string;
  os_version: string;
  os_build: string;
  architecture: string;
  processor: string;
  cpu_count: number;
  total_ram_gb: number;
  hostname: string;
  python_version: string;
}

export interface SystemInfoResponse {
  app_version: string;
  gpu: GpuInfo;
  disk: DiskInfo;
  process: ProcessStats;
  platform: PlatformInfo;
}

/** macOS privacy permission status; fields are `null` off macOS or when unknown. */
export interface PermissionsStatus {
  platform: string;
  accessibility: boolean | null;
  input_monitoring?: boolean | null;
  hotkey_listener_active?: boolean | null;
  native_hotkeys?: boolean;
  post_events?: boolean | null;
  screen_recording: boolean | null;
  microphone: boolean | null;
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

export interface GeneralSettings {
  start_on_login: boolean;
  start_minimized: boolean;
  onboarding_completed: boolean;
  hourly_rate: number;
}

export interface SpeechSettings {
  active_model_id: string | null;
  language: string;
  vad_enabled: boolean;
  vad_sensitivity: number;
  streaming_transcription: boolean;
}

export interface LLMSettings {
  enabled: boolean;
  provider: string;
  active_model_id: string | null;
  prompt_template: string;
  temperature: number;
  max_tokens: number;
  api_base_url: string | null;
  api_model_name: string | null;
  api_key: string | null;
  azure_endpoint: string | null;
  azure_deployment_name: string | null;
  azure_api_version: string;
  translation_enabled: boolean;
  translation_language: string;
}

/** On-device Local Polish settings (`corrections` section). */
export interface CorrectionSettings {
  enabled: boolean;
  provider?: "auto" | "mlx" | "gguf" | "apple" | "cloud";
  model_id: string | null;
  temperature: number;
  max_tokens: number;
  cloud_max_tokens?: number;
  cloud_timeout_seconds?: number;
  cloud_timeout_max_seconds?: number;
}

export interface AudioSettings {
  device_id: string | null;
  output_device_id: string | null;
  sample_rate: number;
  gain: number;
  noise_suppression: boolean;
  whisper_mode: boolean;
}

export interface MicTestStatusResponse {
  is_active: boolean;
}

export interface MicTestAudioResponse {
  audio_base64: string;
  duration_seconds: number;
  sample_rate: number;
}

export interface ClipboardSettings {
  auto_copy: boolean;
  auto_paste: boolean;
  restore_clipboard?: boolean;
  paste_delay_ms: number;
}

export interface DownloadsSettings {
  custom_model_dir: string | null;
  max_concurrent_downloads: number;
}

export interface AdvancedSettings {
  gpu_enabled: boolean;
  cpu_threads: number;
  log_level: string;
}

export interface HotkeySettings {
  record_combination: string | null;
  cancel_combination: string | null;
  voice_agent_combination?: string | null;
}

/** In-app update check settings (`updates` section). */
export interface UpdateSettings {
  auto_check: boolean;
  dismissed_version: string | null;
}

/** How long spoken Voice Agent answers should be. */
export type AnswerLength = "short" | "balanced" | "detailed";

/** Ground Control Voice Agent settings (`voice_agent` section). */
export interface VoiceAgentSettings {
  system_prompt: string;
  voice: string;
  speed: number;
  volume: number;
  answer_length: AnswerLength;
  memory_turns: number;
  /** Minutes without activity before a new conversation starts; 0 = never. */
  idle_reset_minutes: number;
  include_clipboard_context: boolean;
  remember_last_image: boolean;
  interrupt_on_hotkey: boolean;
  show_captions: boolean;
  /** Playback device; null = the audio output device setting. */
  output_device_id: string | null;
}

export interface SettingsResponse {
  general: GeneralSettings;
  speech: SpeechSettings;
  llm: LLMSettings;
  corrections: CorrectionSettings;
  audio: AudioSettings;
  clipboard: ClipboardSettings;
  downloads: DownloadsSettings;
  advanced: AdvancedSettings;
  hotkeys: HotkeySettings;
  updates: UpdateSettings;
  voice_agent: VoiceAgentSettings;
}

/** Partial update payload - only include sections you want to change. */
export type SettingsPatch = Partial<{
  general: Partial<GeneralSettings>;
  speech: Partial<SpeechSettings>;
  llm: Partial<LLMSettings>;
  corrections: Partial<CorrectionSettings>;
  audio: Partial<AudioSettings>;
  clipboard: Partial<ClipboardSettings>;
  downloads: Partial<DownloadsSettings>;
  advanced: Partial<AdvancedSettings>;
  hotkeys: Partial<HotkeySettings>;
  updates: Partial<UpdateSettings>;
  voice_agent: Partial<VoiceAgentSettings>;
}>;

// ---------------------------------------------------------------------------
// Audio
// ---------------------------------------------------------------------------

export interface AudioDeviceInfo {
  id: string;
  name: string;
  host_api: string;
  is_default: boolean;
  max_input_channels: number;
  default_sample_rate: number;
}

export interface AudioDeviceListResponse {
  devices: AudioDeviceInfo[];
  default_device_id: string | null;
}

export interface AudioOutputDeviceInfo {
  id: string;
  name: string;
  host_api: string;
  is_default: boolean;
  max_output_channels: number;
  default_sample_rate: number;
}

export interface AudioOutputDeviceListResponse {
  devices: AudioOutputDeviceInfo[];
  default_device_id: string | null;
}

// ---------------------------------------------------------------------------
// Speech engine
// ---------------------------------------------------------------------------

/** Speech engine state returned by `GET /api/speech/status` and `POST /api/speech/load`. */
export interface SpeechEngineStatus {
  is_loaded: boolean;
  is_loading: boolean;
  /** Registry id of the loaded model (e.g. `phonon-2`); null while nothing is loaded. */
  model_id: string | null;
  /** Engine running the loaded model (`whisper` | `phonon`); null while nothing is loaded. */
  engine: string | null;
  display_name: string | null;
  /** ISO 639-1 codes the loaded model supports; null when unrestricted or unknown. */
  languages: string[] | null;
  /** Whisper size string (e.g. `small`); null for other engines or when nothing is loaded. */
  model_size: string | null;
  device: string | null;
  compute_type: string | null;
  /** Id that failed to load when the loaded model is the startup fallback, else null. */
  fallback_from: string | null;
  /** False when the configured language is not supported by the loaded model. */
  language_supported: boolean;
  /** Saved speech language while a model is loaded. */
  selected_language?: string | null;
}

/** Body of `POST /api/speech/load`. */
export interface LoadModelRequest {
  /** Registry id of the speech model to load (e.g. `phonon-2`, `whisper-small`). */
  model_id: string;
  device?: string;
}

// ---------------------------------------------------------------------------
// Model registry
// ---------------------------------------------------------------------------

/** How well a catalog model fits the current PC. */
export type CompatibilityLevel = "compatible" | "limited" | "unsupported";

/** Whether a model can run on this PC, and why. */
export interface ModelCompatibilityResponse {
  level: CompatibilityLevel;
  /** One-line plain-language verdict. */
  summary: string;
  /** Specific blockers or warnings; empty when fully compatible. */
  reasons: string[];
}

/** Registry entry returned by `GET /api/models`. */
export interface ModelInfoResponse {
  id: string;
  name: string;
  model_type: string;
  path: string;
  size_bytes: number;
  is_installed: boolean;
  is_active: boolean;
  description: string;
  tags: string[];
  download_url: string | null;
  /** Engine that runs the model (`whisper` | `phonon` | `voice`); empty for non-speech models. */
  engine: string;
  /** Provider or model company shown in the Models catalog. */
  provider?: string;
  /** ISO 639-1 codes the model supports; null when unrestricted or unknown. */
  languages: string[] | null;
  /** True for the model used on a fresh install. */
  is_default: boolean;
  /** Compatibility with this PC; null for models that are not in the catalog. */
  compatibility: ModelCompatibilityResponse | null;
}

/** Response from `POST /api/models/{model_id}/download`. */
export interface ModelDownloadResponse {
  model_id: string;
  /** IDs of the download jobs started for the model (one per file, or one archive). */
  job_ids: string[];
  state: string;
}

/** Hardware and worker capabilities used to judge model compatibility. */
export interface SystemCapabilitiesResponse {
  platform: string;
  arch: string;
  ram_total_mb: number;
  disk_free_mb: number;
  has_cuda_gpu: boolean;
  gpu_name: string | null;
  phonon_worker_available: boolean;
  tinyasr_worker_available?: boolean;
  voice_worker_available: boolean;
}

export interface ImportModelRequest {
  source_path: string;
  model_id?: string | null;
  engine?: string | null;
  model_type?: string | null;
  name?: string | null;
}

export interface EngineInfoResponse {
  id: string;
  name: string;
  provider?: string;
  runtime: string;
  accelerators?: string[];
  hardware?: string;
  description: string;
  model_types: string[];
  formats: string[];
  source_kind: "file" | "directory";
  importable: boolean;
  downloadable: boolean;
  requires_worker: string | null;
  available: boolean;
}

export interface DiskUsageResponse {
  used_bytes: number;
  model_dir: string;
}

// ---------------------------------------------------------------------------
// Downloads
// ---------------------------------------------------------------------------

export type DownloadJobState =
  "pending" | "downloading" | "paused" | "completed" | "failed" | "cancelled";

export interface DownloadJobResponse {
  id: string;
  url: string;
  filename: string;
  state: DownloadJobState;
  total_bytes: number;
  downloaded_bytes: number;
  progress: number;
  error_message: string | null;
  model_id: string | null;
}

export interface StartDownloadRequest {
  url: string;
  destination: string;
  filename?: string | null;
  checksum_sha256?: string | null;
  model_id?: string | null;
}

// ---------------------------------------------------------------------------
// LLM
// ---------------------------------------------------------------------------

export interface LLMProviderStatusResponse {
  provider_id: string;
  display_name: string;
  is_local: boolean;
  model_id: string | null;
  model_name: string | null;
  is_available: boolean;
  llm_enabled: boolean;
}

export interface DetectedProvidersResponse {
  providers: Record<string, boolean>;
}

export interface ProviderModelInfo {
  id: string;
  name: string;
  description: string;
}

export interface ProviderModelsRequest {
  provider_id: string;
  api_base_url?: string | null;
  api_key?: string | null;
}

export interface ProviderModelsResponse {
  provider_id: string;
  models: ProviderModelInfo[];
}

export interface LLMGenerateRequest {
  prompt: string;
  temperature?: number;
  max_tokens?: number;
}

export interface LLMGenerateResponse {
  text: string;
}

// ---------------------------------------------------------------------------
// Local corrections (on-device polish)
// ---------------------------------------------------------------------------

/** Response from `GET /api/corrections/status`. */
export interface CorrectionStatusResponse {
  enabled: boolean;
  provider?: string;
  model_id: string | null;
  model_name: string | null;
  installed: boolean;
  ready: boolean;
  fallback_ready?: boolean;
  state?: "ready" | "warming" | "fallback" | "standby" | "unavailable" | "disabled";
  size_bytes: number;
}

/** Eligibility returned by `GET /api/corrections/apple/status`. */
export interface AppleFoundationStatusResponse {
  platform_supported: boolean;
  os_supported: boolean;
  framework_available: boolean;
  model_available: boolean;
  reason: string;
  recommended_fallback: string;
}

/** Request for `POST /api/corrections/process`. */
export interface CorrectionProcessRequest {
  text: string;
  mode_id?: string;
}

/** Response from `POST /api/corrections/process`. */
export interface CorrectionProcessResponse {
  text: string;
  mode_id: string;
  latency_ms: number;
}

// ---------------------------------------------------------------------------
// LLM Modes
// ---------------------------------------------------------------------------

export interface LLMMode {
  id: string;
  name: string;
  emoji: string;
  prompt_template: string;
  is_builtin: boolean;
  is_favourite: boolean;
  is_pinned: boolean;
  sort_order: number;
  is_active: boolean;
}

export interface LLMModesListResponse {
  modes: LLMMode[];
  active_mode_id: string;
}

export interface LLMModeCreateRequest {
  name: string;
  emoji: string;
  prompt_template: string;
}

export interface LLMModeUpdateRequest {
  name?: string;
  emoji?: string;
  prompt_template?: string;
  is_favourite?: boolean;
  is_pinned?: boolean;
  sort_order?: number;
}

// ---------------------------------------------------------------------------
// History / Transcripts
// ---------------------------------------------------------------------------

/** A stored transcript as returned by the history endpoints. */
export interface TranscriptRecord {
  id: number;
  created_at: string;
  language: string | null;
  speech_model: string;
  llm_model: string | null;
  raw_text: string;
  corrected_text: string | null;
  latency_ms: number;
  /** Speech-to-text stage time in ms; null for records that predate the metric. */
  stt_latency_ms: number | null;
  audio_duration_ms: number;
  device: string;
  favorite: boolean;
  tags: string[];
}

export interface TranscriptPage {
  items: TranscriptRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

/** Aggregate transcript metrics returned by `GET /api/history/stats`. */
export interface HistoryStats {
  total_count: number;
  total_audio_duration_ms: number;
  average_latency_ms: number;
  total_word_count: number;
}

export interface TranscriptFiltersQuery {
  page?: number;
  page_size?: number;
  search?: string;
  language?: string;
  speech_model?: string;
  favorite?: boolean;
  date_from?: string;
  date_to?: string;
}

export interface ExportResponse {
  format: string;
  filename: string;
  record_count: number;
  content: string;
}

export interface ImportResponse {
  imported: number;
  skipped: number;
  total: number;
}

export interface DeleteManyResponse {
  deleted: number;
}

// ---------------------------------------------------------------------------
// Hotkeys
// ---------------------------------------------------------------------------

export interface HotkeyRegistrationInfo {
  action: string;
  combination: string | null;
}

export interface HotkeyListResponse {
  registrations: HotkeyRegistrationInfo[];
}

/** Response from `POST /api/hotkeys/reload`. */
export interface HotkeyReloadResponse {
  reloaded: boolean;
}

// ---------------------------------------------------------------------------
// WebSocket messages
// ---------------------------------------------------------------------------

export interface WebSocketMessage<T = Record<string, unknown>> {
  type: WebSocketMessageType;
  payload: T;
}

export interface PingMessage extends WebSocketMessage<Record<string, never>> {
  type: "ping";
}

export interface PongMessage extends WebSocketMessage<Record<string, never>> {
  type: "pong";
}

export interface ErrorMessage extends WebSocketMessage<{ detail: string }> {
  type: "error";
}

export interface VadResultPayload {
  probability: number;
}

/** Payload of the `transcription_result` WebSocket event. */
export interface PipelineResultPayload {
  text: string;
  raw_text: string;
  corrected_text: string | null;
  language: string | null;
  audio_duration_seconds: number;
  speech_ratio: number;
  /** Id of the model that produced the text; null if the engine did not report one. */
  model_id: string | null;
  /** Human-readable name of that model; null only when id and name are unknown. */
  model_name: string | null;
  /** `whisper` | `phonon`; null if not reported. */
  engine: string | null;
  stt_latency_seconds: number;
  total_latency_seconds: number;
  copied_to_clipboard: boolean;
  pasted: boolean;
  /** True when the Tauri shell must send Command+V after receiving this event. */
  paste_deferred?: boolean;
  /** Label of the context captured at record start (e.g. "screenshot"), if any. */
  context_summary?: string | null;
  /** `"voice_agent"` when the transcript is a question for the Voice Agent, else null. */
  mode_id?: string | null;
}

/** Payload of the `speech_model_loaded` WebSocket event. */
export interface SpeechModelLoadedPayload {
  model_id: string | null;
  engine: string | null;
  display_name: string | null;
  device: string | null;
  compute_type: string | null;
  load_ms: number;
  /** Id that failed when a fallback was loaded instead, else null. */
  fallback_from: string | null;
}

export interface DownloadProgressPayload {
  job_id: string;
  progress: number;
  downloaded_bytes: number;
  total_bytes: number;
}

export interface DownloadCompletePayload {
  job_id: string;
}

export interface DownloadErrorPayload {
  job_id: string;
  error: string;
}

export interface DeviceChangePayload {
  device_count: number;
}

// ---------------------------------------------------------------------------
// Recording
// ---------------------------------------------------------------------------

export interface RecordingStatusResponse {
  is_recording: boolean;
}

// ---------------------------------------------------------------------------
// HTTP error
// ---------------------------------------------------------------------------

export class HttpError extends Error {
  constructor(
    public readonly status: number,
    public readonly statusText: string,
    message: string,
    options?: ErrorOptions,
  ) {
    super(message, options);
    this.name = "HttpError";
  }
}

// ---------------------------------------------------------------------------
// Voice Agent
// ---------------------------------------------------------------------------

/** Voice engine lifecycle state. */
export type VoiceEngineState = "unavailable" | "stopped" | "loading" | "ready" | "error";

/** A selectable Kokoro voice. */
export interface VoiceInfo {
  id: string;
  display_name: string;
  language_code: string;
  language_label: string;
  gender: "female" | "male";
  grade: string | null;
  /** True for languages with thin upstream support. */
  beta: boolean;
}

/** Response of `GET /api/agent/status`. */
export interface AgentStatus {
  engine_state: VoiceEngineState;
  engine_error: string | null;
  thinking: boolean;
  speaking: boolean;
  conversation_id: string;
  turns: number;
  max_turns: number;
  last_question: string | null;
  last_answer: string | null;
  default_system_prompt: string;
}

/** One remembered exchange of the current conversation. */
export interface ConversationTurn {
  id: number;
  created_at: string;
  question: string;
  answer: string;
  interrupted: boolean;
  context_summary: string | null;
}

/** Response of `GET /api/agent/conversation`. */
export interface ConversationResponse {
  conversation_id: string;
  turns: ConversationTurn[];
  max_turns: number;
}

/** Remembered vs maximum exchanges. */
export interface AgentMemory {
  turns: number;
  max: number;
}

/** Latency of one agent turn in milliseconds. */
export interface AgentTurnMetrics {
  stt_ms: number | null;
  llm_ttft_ms: number | null;
  first_audio_ms: number | null;
  total_ms: number;
  chunks: number;
}

/** Payload of `agent_turn_started`. */
export interface AgentTurnStartedPayload {
  turn_id: string;
  question: string;
  context_summary: string | null;
  memory: AgentMemory;
}

/** Payload of `agent_response_delta`: the answer so far. */
export interface AgentResponseDeltaPayload {
  turn_id: string;
  text: string;
}

/** Payload of `agent_speech_started`. */
export interface AgentSpeechStartedPayload {
  turn_id: string;
}

/** Payload of `agent_speech_level`. */
export interface AgentSpeechLevelPayload {
  turn_id: string;
  level: number | null;
}

/** Payload of `agent_speech_finished`. */
export interface AgentSpeechFinishedPayload {
  turn_id: string;
  interrupted: boolean;
}

/** Payload of `agent_turn_completed`. */
export interface AgentTurnCompletedPayload {
  turn_id: string;
  answer: string;
  interrupted: boolean;
  error: string | null;
  text_only: boolean;
  metrics: AgentTurnMetrics;
  memory: AgentMemory;
}

/** Payload of `agent_error`. */
export interface AgentErrorPayload {
  turn_id: string;
  code: string;
  message: string;
}

/** Payload of `agent_notice`. */
export interface AgentNoticePayload {
  turn_id?: string;
  code: string;
  message?: string;
  memory?: AgentMemory;
}

/** Payload of `voice_engine_status`. */
export interface VoiceEngineStatusPayload {
  state: VoiceEngineState;
  error: string | null;
}

/** Response of the agent action endpoints. */
export interface AgentResultResponse {
  ok: boolean;
}

/** Response of `POST /api/agent/ask`. */
export interface AgentTurnAcceptedResponse {
  turn_id: string;
}
