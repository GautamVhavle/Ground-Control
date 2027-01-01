"""Pydantic models for HTTP and WebSocket API responses."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, cast

from pydantic import BaseModel, Field, model_validator

from groundcontrol.models import normalize_speech_model_id
from groundcontrol.speech import ModelLoadState


class HealthStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    ERROR = "error"


class HealthResponse(BaseModel):
    """Response body for GET /api/health."""

    status: HealthStatus = Field(description="Service health status")
    version: str = Field(description="Backend version string")
    uptime_seconds: float = Field(description="Seconds since the service started")
    modules: list[str] = Field(description="Names of loaded service modules")
    speech_model: ModelLoadState = Field(
        default=ModelLoadState.IDLE,
        description="Speech model state: idle, loading, ready or error",
    )


class WebSocketMessageType(StrEnum):
    PING = "ping"
    PONG = "pong"
    ERROR = "error"
    PIPELINE_STARTED = "pipeline_started"
    PIPELINE_STAGE = "pipeline_stage"
    PIPELINE_SKIPPED = "pipeline_skipped"
    TRANSCRIPTION_RESULT = "transcription_result"
    TRANSCRIPTION_PROGRESS = "transcription_progress"
    STATUS_UPDATE = "status_update"
    DEVICE_CHANGE = "device_change"
    VAD_RESULT = "vad_result"
    DOWNLOAD_PROGRESS = "download_progress"
    DOWNLOAD_COMPLETE = "download_complete"
    DOWNLOAD_ERROR = "download_error"
    SPEECH_MODEL_LOADING = "speech_model_loading"
    SPEECH_MODEL_LOADED = "speech_model_loaded"
    SPEECH_MODEL_ERROR = "speech_model_error"
    SPEECH_MODEL_UNLOADED = "speech_model_unloaded"
    AGENT_TURN_STARTED = "agent_turn_started"
    AGENT_RESPONSE_DELTA = "agent_response_delta"
    AGENT_SPEECH_STARTED = "agent_speech_started"
    AGENT_SPEECH_LEVEL = "agent_speech_level"
    AGENT_SPEECH_FINISHED = "agent_speech_finished"
    AGENT_TURN_COMPLETED = "agent_turn_completed"
    AGENT_ERROR = "agent_error"
    AGENT_NOTICE = "agent_notice"
    VOICE_ENGINE_STATUS = "voice_engine_status"


class WebSocketMessage(BaseModel):
    """Envelope for all WebSocket messages."""

    type: WebSocketMessageType = Field(description="Message type discriminator")
    payload: dict[str, Any] = Field(default_factory=dict, description="Message payload")


class AudioDeviceInfo(BaseModel):
    """Serialisable representation of a single audio input device."""

    id: str = Field(description="Unique device identifier")
    name: str = Field(description="Human-readable device name")
    host_api: str = Field(description="PortAudio host API name (e.g. 'Windows WASAPI')")
    is_default: bool = Field(description="True when this is the system default input device")
    max_input_channels: int = Field(description="Maximum simultaneous input channels")
    default_sample_rate: float = Field(description="Device-advertised native sample rate in Hz")


class AudioDeviceListResponse(BaseModel):
    """Response body for GET /api/audio/devices."""

    devices: list[AudioDeviceInfo] = Field(description="Available audio input devices")
    default_device_id: str | None = Field(
        default=None,
        description="ID of the current system default input device",
    )


class AudioOutputDeviceInfo(BaseModel):
    """Serialisable representation of a single audio output device."""

    id: str = Field(description="Unique device identifier")
    name: str = Field(description="Human-readable device name")
    host_api: str = Field(description="PortAudio host API name (e.g. 'Windows WASAPI')")
    is_default: bool = Field(description="True when this is the system default output device")
    max_output_channels: int = Field(description="Maximum simultaneous output channels")
    default_sample_rate: float = Field(description="Device-advertised native sample rate in Hz")


class AudioOutputDeviceListResponse(BaseModel):
    """Response body for GET /api/audio/output-devices."""

    devices: list[AudioOutputDeviceInfo] = Field(description="Available audio output devices")
    default_device_id: str | None = Field(
        default=None,
        description="ID of the current system default output device",
    )


class SpeechEngineStatus(BaseModel):
    """Current status of the speech engine singleton."""

    is_loaded: bool = Field(description="True when a model is loaded and ready")
    is_loading: bool = Field(default=False, description="True while a model load is in progress")
    model_size: str | None = Field(
        default=None, description="Whisper size variant of the loaded model; null for other engines"
    )
    device: str | None = Field(default=None, description="Execution device (cpu or cuda)")
    compute_type: str | None = Field(default=None, description="Quantisation type")
    model_id: str | None = Field(default=None, description="Registry id of the loaded model")
    engine: str | None = Field(default=None, description="Engine running the loaded model")
    display_name: str | None = Field(default=None, description="Human-readable model name")
    languages: list[str] | None = Field(
        default=None, description="ISO 639-1 codes the loaded model supports"
    )
    fallback_from: str | None = Field(
        default=None,
        description="Id of the model that failed to load when the loaded model is its fallback",
    )
    language_supported: bool = Field(
        default=True,
        description=(
            "False when the loaded model does not support the selected speech language; "
            "true for 'auto', when the model lists no languages, or when nothing is loaded"
        ),
    )
    selected_language: str | None = Field(
        default=None, description="Saved transcription language while a model is loaded"
    )


class LoadModelRequest(BaseModel):
    """Request body for POST /api/speech/load.

    The legacy ``model_size`` field is still accepted and mapped to a registry id
    (``"small"`` becomes ``"whisper-small"``); ``model_id`` wins when both are sent.
    """

    model_id: str = Field(min_length=1, description="Registry id of the speech model to load")
    device: str = Field(
        default="auto",
        description="Execution device: 'auto' detects GPU, 'cpu', or 'cuda'",
    )

    @model_validator(mode="before")
    @classmethod
    def _map_legacy_model_size(cls, data: object) -> object:
        """Fill ``model_id`` from the legacy ``model_size`` field when it is absent."""
        if not isinstance(data, dict):
            return data
        raw = cast("dict[str, Any]", data)
        legacy = raw.get("model_size")
        if raw.get("model_id") is None and isinstance(legacy, str) and legacy:
            return {**raw, "model_id": normalize_speech_model_id(legacy)}
        return raw


class TranscriptionResultResponse(BaseModel):
    """Response body for a completed transcription operation."""

    text: str = Field(description="Transcribed text")
    language: str | None = Field(default=None, description="Detected ISO 639-1 language code")
    duration_seconds: float = Field(description="Duration of the source audio in seconds")
    latency_seconds: float = Field(description="Inference latency in seconds")


class ModelCompatibilityResponse(BaseModel):
    """Whether a model can run on this PC, and why."""

    level: str = Field(description="Compatibility level: compatible, limited or unsupported")
    summary: str = Field(description="One-line plain-language verdict")
    reasons: list[str] = Field(
        default_factory=list, description="Specific blockers or warnings (empty when compatible)"
    )


class ModelInfoResponse(BaseModel):
    """Serialisable snapshot of a model registry entry."""

    id: str = Field(description="Unique model identifier")
    name: str = Field(description="Human-readable display name")
    model_type: str = Field(description="Model category (whisper, phonon, voice, gguf, unknown)")
    path: str = Field(description="Absolute local path to the model file or directory")
    size_bytes: int = Field(description="Size of the model in bytes")
    is_installed: bool = Field(description="True when the model file is present on disk")
    is_active: bool = Field(description="True when the model is currently loaded")
    description: str = Field(description="Human-readable description")
    tags: list[str] = Field(description="Arbitrary string tags")
    download_url: str | None = Field(default=None, description="Remote URL to fetch this model")
    engine: str = Field(
        default="", description="Engine that runs the model (empty for non-speech models)"
    )
    provider: str = Field(default="", description="Model or runtime provider")
    languages: list[str] | None = Field(
        default=None, description="ISO 639-1 codes supported, or null when unrestricted/unknown"
    )
    is_default: bool = Field(
        default=False, description="True for the model used when none has been chosen yet"
    )
    compatibility: ModelCompatibilityResponse | None = Field(
        default=None, description="Compatibility of this model with the current PC"
    )


class ModelDownloadResponse(BaseModel):
    """Response body for POST /api/models/{model_id}/download."""

    model_id: str = Field(description="Registry id of the model being downloaded")
    job_ids: list[str] = Field(description="IDs of the download jobs that were started")
    state: str = Field(description="State of the first job when the response was built")


class SystemCapabilitiesResponse(BaseModel):
    """Hardware and worker capabilities used for model compatibility checks."""

    platform: str = Field(description="Operating system: win32 or darwin")
    arch: str = Field(description="Normalised CPU architecture: x64 or arm64")
    ram_total_mb: int = Field(description="Total system RAM in megabytes")
    disk_free_mb: int = Field(description="Free space on the model volume in megabytes")
    has_cuda_gpu: bool = Field(description="True when a CUDA-capable GPU is available")
    gpu_name: str | None = Field(default=None, description="Primary CUDA GPU name, when known")
    phonon_worker_available: bool = Field(description="True when the Phonon-2 worker is installed")
    tinyasr_worker_available: bool = Field(
        default=False, description="True when the TinyASR worker is installed"
    )
    voice_worker_available: bool = Field(description="True when the voice worker is installed")


class ImportModelRequest(BaseModel):
    """Request body for POST /api/models/import."""

    source_path: str = Field(description="Absolute local path to the model file or directory")
    model_id: str | None = Field(
        default=None,
        description="Optional model ID override; derived from filename if omitted",
    )
    engine: str | None = Field(
        default=None,
        description=(
            "Runtime that executes the model (phonon, whisper, correction, llama_cpp, voice)"
        ),
    )
    model_type: str | None = Field(
        default=None,
        description="Optional model category override validated against the engine",
    )
    name: str | None = Field(default=None, description="Optional display name")


class EngineInfoResponse(BaseModel):
    """Capabilities and availability of one local model runtime."""

    id: str
    name: str
    provider: str = ""
    runtime: str
    accelerators: list[str] = Field(default_factory=list)
    hardware: str = ""
    description: str
    model_types: list[str]
    formats: list[str]
    source_kind: str
    importable: bool
    downloadable: bool
    requires_worker: str | None = None
    available: bool


class DownloadJobResponse(BaseModel):
    """Serialisable snapshot of a single download job."""

    id: str = Field(description="Unique download job identifier")
    url: str = Field(description="Remote URL being downloaded")
    filename: str = Field(description="Display filename")
    state: str = Field(description="Current lifecycle state")
    total_bytes: int = Field(description="Expected total file size in bytes (0 if unknown)")
    downloaded_bytes: int = Field(description="Bytes written so far")
    progress: float = Field(description="Download progress fraction (0.0-1.0)")
    error_message: str | None = Field(
        default=None, description="Error description if state is failed"
    )
    model_id: str | None = Field(default=None, description="Associated model ID if any")


class StartDownloadRequest(BaseModel):
    """Request body for POST /api/downloads/start."""

    url: str = Field(description="Remote URL to download")
    destination: str = Field(description="Absolute local path to save the file")
    filename: str | None = Field(default=None, description="Display filename override")
    checksum_sha256: str | None = Field(
        default=None, description="Expected SHA-256 hex digest for verification"
    )
    model_id: str | None = Field(
        default=None, description="Model ID to associate with this download"
    )


class PipelineResultResponse(BaseModel):
    """Response body broadcast via WebSocket after a pipeline run."""

    text: str = Field(description="Final output text (LLM-corrected if available, else raw STT)")
    raw_text: str = Field(description="Unmodified STT output")
    corrected_text: str | None = Field(
        default=None, description="LLM-corrected text, or None if LLM was not run or failed"
    )
    language: str | None = Field(default=None, description="Detected ISO 639-1 language code")
    audio_duration_seconds: float = Field(description="Duration of the source audio in seconds")
    speech_ratio: float = Field(description="Fraction of audio classified as speech (0.0-1.0)")
    model_id: str | None = Field(
        default=None, description="Registry id of the speech model that produced the text"
    )
    model_name: str | None = Field(
        default=None, description="Human-readable speech model name (falls back to the id)"
    )
    engine: str | None = Field(
        default=None, description="Speech engine that produced the text (whisper, phonon)"
    )
    stt_latency_seconds: float = Field(description="Speech-to-text stage latency in seconds")
    total_latency_seconds: float = Field(description="End-to-end pipeline latency in seconds")
    copied_to_clipboard: bool = Field(description="True if text was placed on the clipboard")
    pasted: bool = Field(description="True if Ctrl+V was sent after copying")


class LLMProviderStatusResponse(BaseModel):
    """Current status of the LLM provider singleton."""

    provider_id: str = Field(description="Machine-readable provider key")
    display_name: str = Field(description="Human-readable provider name")
    is_local: bool = Field(description="True when the provider runs locally")
    model_id: str | None = Field(default=None, description="Model identifier, if any")
    model_name: str | None = Field(default=None, description="Human-readable model name, if any")
    is_available: bool = Field(description="True when the provider is currently operational")
    llm_enabled: bool = Field(description="True when LLM post-processing is enabled in settings")


class DetectedProvidersResponse(BaseModel):
    """Availability map returned by the auto-detection probe."""

    providers: dict[str, bool] = Field(description="Mapping of provider_id to availability status")


class LLMGenerateRequest(BaseModel):
    """Request body for POST /api/llm/generate."""

    prompt: str = Field(description="Full prompt text to send to the LLM")
    temperature: float = Field(default=0.3, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int = Field(default=1024, ge=1, le=16384, description="Maximum tokens to generate")


class LLMGenerateResponse(BaseModel):
    """Response body for POST /api/llm/generate."""

    text: str = Field(description="Generated text from the LLM")


class LLMToggleRequest(BaseModel):
    """Request body for POST /api/llm/toggle."""

    enabled: bool = Field(description="New enabled state for LLM post-processing")


class LLMModeResponse(BaseModel):
    """Serialisable representation of a single LLM mode."""

    id: str = Field(description="Unique mode identifier")
    name: str = Field(description="Human-readable display name")
    emoji: str = Field(description="Single emoji character for the card icon")
    prompt_template: str = Field(description="Full prompt template (contains {text} placeholder)")
    is_builtin: bool = Field(description="True for factory-supplied modes that cannot be deleted")
    is_favourite: bool = Field(description="True when the mode is pinned to top of LLM page")
    is_pinned: bool = Field(description="True when the mode appears on the Dashboard")
    sort_order: int = Field(description="Display ordering index")
    is_active: bool = Field(description="True when this is the currently active mode")


class LLMModesListResponse(BaseModel):
    """Response body for GET /api/llm/modes."""

    modes: list[LLMModeResponse] = Field(description="All modes ordered for display")
    active_mode_id: str = Field(description="ID of the currently active mode")


class LLMModeCreateRequest(BaseModel):
    """Request body for POST /api/llm/modes (create custom mode)."""

    name: str = Field(min_length=1, max_length=50, description="Display name for the new mode")
    emoji: str = Field(min_length=1, max_length=4, description="Emoji icon for the mode card")
    prompt_template: str = Field(
        min_length=10,
        description="Prompt template; must contain {text} placeholder",
    )


class LLMModeUpdateRequest(BaseModel):
    """Request body for PATCH /api/llm/modes/{mode_id}."""

    name: str | None = Field(
        default=None, min_length=1, max_length=50, description="New display name"
    )
    emoji: str | None = Field(
        default=None, min_length=1, max_length=4, description="New emoji icon"
    )
    prompt_template: str | None = Field(
        default=None,
        min_length=10,
        description="New prompt template; must contain {text} placeholder if provided",
    )
    is_favourite: bool | None = Field(default=None, description="Set favourite state")
    is_pinned: bool | None = Field(default=None, description="Set dashboard pin state")
    sort_order: int | None = Field(default=None, description="Override display sort order")


class LLMSetActiveModeRequest(BaseModel):
    """Request body for POST /api/llm/modes/active."""

    mode_id: str = Field(description="ID of the mode to activate")


# ---------------------------------------------------------------------------
# Transcript / History models
# ---------------------------------------------------------------------------


class TranscriptRecordResponse(BaseModel):
    """Serialisable representation of a single transcript record."""

    id: int = Field(description="Auto-increment record identifier")
    created_at: str = Field(description="ISO 8601 creation timestamp")
    language: str | None = Field(default=None, description="Detected ISO 639-1 language code")
    speech_model: str = Field(description="Model identifier used for STT")
    llm_model: str | None = Field(
        default=None, description="Model identifier used for LLM correction"
    )
    raw_text: str = Field(description="Unmodified STT output")
    corrected_text: str | None = Field(default=None, description="LLM-corrected text if available")
    latency_ms: float = Field(description="Total processing time in milliseconds")
    stt_latency_ms: float | None = Field(
        default=None,
        description="Speech-to-text stage time in milliseconds; null for older records",
    )
    audio_duration_ms: float = Field(description="Audio length in milliseconds")
    device: str = Field(description="Audio input device used")
    favorite: bool = Field(
        description="True when the user has marked this transcript as a favourite"
    )
    tags: list[str] = Field(description="User-assigned tag strings")


class TranscriptPageResponse(BaseModel):
    """Paginated list of transcript records."""

    items: list[TranscriptRecordResponse] = Field(description="Transcript records for this page")
    total: int = Field(description="Total number of matching records")
    page: int = Field(description="Current page number (1-based)")
    page_size: int = Field(description="Maximum records per page")
    total_pages: int = Field(description="Total number of pages")


class HistoryStatsResponse(BaseModel):
    """Aggregate transcript metrics for GET /api/history/stats."""

    total_count: int = Field(description="Total number of stored transcripts")
    total_audio_duration_ms: float = Field(description="Summed audio length in milliseconds")
    average_latency_ms: float = Field(description="Mean transcription latency (0 when empty)")
    total_word_count: int = Field(description="Words across corrected (or raw) transcript text")


class TranscriptUpdateFavoriteRequest(BaseModel):
    """Request body for PATCH /api/history/{id}/favorite."""

    favorite: bool = Field(description="New favourite state")


class TranscriptUpdateTagsRequest(BaseModel):
    """Request body for PATCH /api/history/{id}/tags."""

    tags: list[str] = Field(description="Replacement tag list")


class TranscriptDeleteManyRequest(BaseModel):
    """Request body for POST /api/history/delete-many."""

    ids: list[int] = Field(description="List of transcript IDs to delete")


class TranscriptDeleteManyResponse(BaseModel):
    """Response body for POST /api/history/delete-many."""

    deleted: int = Field(description="Number of records deleted")


class ExportFormat(str):
    """Allowed export format values."""

    JSON = "json"
    CSV = "csv"


class ExportResponse(BaseModel):
    """Response body for GET /api/history/export."""

    format: str = Field(description="Export format: 'json' or 'csv'")
    filename: str = Field(description="Suggested filename for the download")
    record_count: int = Field(description="Number of records included in the export")
    content: str = Field(description="Exported content as a UTF-8 string")


class ImportResponse(BaseModel):
    """Response body for POST /api/history/import."""

    imported: int = Field(description="Number of new records imported")
    skipped: int = Field(description="Number of duplicate records skipped")
    total: int = Field(description="Total records in the import payload")
