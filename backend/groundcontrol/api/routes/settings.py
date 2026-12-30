"""Settings CRUD endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path  # noqa: TC003
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger
from pydantic import BaseModel, ValidationError

from groundcontrol.config import (
    SETTINGS_SECTIONS,
    AdvancedSettings,
    AudioSettings,
    ClipboardSettings,
    CorrectionSettings,
    DownloadsSettings,
    GeneralSettings,
    HotkeySettings,
    LLMSettings,
    Settings,
    SettingsDep,
    SpeechSettings,
    UpdateSettings,
    VoiceAgentSettings,
    save_settings_to_db,
)
from groundcontrol.system.paths import resolve_db_path
from groundcontrol.system.startup_registration import set_start_on_login

router = APIRouter()


class SettingsResponse(BaseModel):
    """Full settings snapshot returned by GET /api/settings."""

    general: GeneralSettings
    speech: SpeechSettings
    llm: LLMSettings
    corrections: CorrectionSettings
    audio: AudioSettings
    clipboard: ClipboardSettings
    downloads: DownloadsSettings
    advanced: AdvancedSettings
    hotkeys: HotkeySettings
    updates: UpdateSettings
    voice_agent: VoiceAgentSettings


class SettingsPatchRequest(BaseModel):
    """Partial settings update - only provided sections are merged."""

    general: dict[str, Any] | None = None
    speech: dict[str, Any] | None = None
    llm: dict[str, Any] | None = None
    corrections: dict[str, Any] | None = None
    audio: dict[str, Any] | None = None
    clipboard: dict[str, Any] | None = None
    downloads: dict[str, Any] | None = None
    advanced: dict[str, Any] | None = None
    hotkeys: dict[str, Any] | None = None
    updates: dict[str, Any] | None = None
    voice_agent: dict[str, Any] | None = None


def _get_db_path() -> Path:
    return resolve_db_path()


def _stop_capture_stream(capture: Any, vad_monitor: Any | None) -> None:
    """Stop the VAD monitor and capture stream, then drain queued audio (blocking)."""
    if vad_monitor is not None:
        vad_monitor.stop()
    capture.stop()
    capture.drain()


def _settings_to_response(settings: Settings) -> SettingsResponse:
    return SettingsResponse(
        general=settings.general,
        speech=settings.speech,
        llm=settings.llm,
        corrections=settings.corrections,
        audio=settings.audio,
        clipboard=settings.clipboard,
        downloads=settings.downloads,
        advanced=settings.advanced,
        hotkeys=settings.hotkeys,
        updates=settings.updates,
        voice_agent=settings.voice_agent,
    )


@router.get("/settings", response_model=SettingsResponse, tags=["settings"])
async def get_settings_endpoint(settings: SettingsDep) -> SettingsResponse:
    """Return the current settings snapshot."""
    return _settings_to_response(settings)


@router.patch("/settings", response_model=SettingsResponse, tags=["settings"])
async def patch_settings_endpoint(
    body: SettingsPatchRequest,
    http_request: Request,
    settings: SettingsDep,
    db_path: Annotated[Path, Depends(_get_db_path)],
) -> SettingsResponse:
    """Merge partial section updates into the current settings and persist them.

    Each section field in the request body is optional; only provided sections
    are merged.  Within a section, only the provided keys are overwritten.
    """
    from groundcontrol.config import override_settings

    # Build a dict of current section values and overlay the patch.
    current: dict[str, Any] = settings.model_dump()
    patch_data: dict[str, Any | None] = body.model_dump()

    for section in SETTINGS_SECTIONS:
        incoming: dict[str, Any] | None = patch_data.get(section)
        if incoming is not None:
            current[section] = {**current[section], **incoming}

    try:
        new_settings = Settings(**current)
    except ValidationError as exc:
        # exc.errors() in Pydantic v2 may include Exception instances in 'ctx'
        # which are not JSON-serializable; round-trip through JSON to sanitise.
        import json as _json

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=_json.loads(exc.json()),
        ) from exc

    try:
        await asyncio.to_thread(save_settings_to_db, new_settings, db_path)
    except Exception as exc:
        logger.exception("Failed to persist settings to database")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist settings",
        ) from exc

    override_settings(new_settings)
    logger.info("Settings updated and persisted")

    # Apply side effects for settings that require OS-level actions.
    if body.general is not None and "start_on_login" in body.general:
        await asyncio.to_thread(set_start_on_login, new_settings.general.start_on_login)

    # Push decode/load options into the live engine; the model is never reloaded here.
    if (body.speech is not None and "beam_size" in body.speech) or (
        body.advanced is not None and {"cpu_threads", "gpu_enabled"} & body.advanced.keys()
    ):
        from groundcontrol.speech import configure_speech_engine

        await asyncio.to_thread(
            configure_speech_engine,
            cpu_threads=new_settings.advanced.cpu_threads,
            beam_size=new_settings.speech.beam_size,
            gpu_enabled=new_settings.advanced.gpu_enabled,
        )

    # Local Polish reads its enable flag/temperature dynamically, but model choice,
    # disabling, and thread-count changes unload the loaded GGUF so memory is released
    # (and the next run reloads with the new model/threads).
    _corrections_changed = body.corrections is not None and (
        "model_id" in body.corrections
        or "provider" in body.corrections
        or body.corrections.get("enabled") is False
    )
    _threads_changed = body.advanced is not None and bool(
        {"cpu_threads", "gpu_enabled"} & body.advanced.keys()
    )
    if _corrections_changed or _threads_changed:
        from groundcontrol.corrections import reset_correction_runtime

        await asyncio.to_thread(reset_correction_runtime)
    if body.corrections is not None and new_settings.corrections.enabled:
        from groundcontrol.corrections import get_correction_runtime

        runtime = get_correction_runtime()
        import threading

        def _warm_correction_runtime() -> None:
            try:
                runtime.warm_up()
            except Exception:
                logger.exception("Failed to warm the selected correction runtime")

        threading.Thread(
            target=_warm_correction_runtime,
            daemon=True,
            name="correction-enable-warm",
        ).start()

    # Warn once if the new language is not supported by the already-loaded model.
    if body.speech is not None and "language" in body.speech:
        language_tracker = getattr(http_request.app.state, "speech_language_tracker", None)
        if language_tracker is not None:
            await asyncio.to_thread(language_tracker.refresh)

    # If the audio device or sample rate changed while a stream is open
    # (e.g. during a mic test), stop the stream so it is cleanly released.
    # The next hotkey press or mic-test/start call will reopen it on the
    # new device.  We do NOT reopen the stream here - doing so would leave
    # a dangling stream that conflicts with the hotkey recording path.
    if body.audio is not None and ("device_id" in body.audio or "sample_rate" in body.audio):
        capture = getattr(http_request.app.state, "capture_engine", None)
        vad_monitor = getattr(http_request.app.state, "vad_monitor", None)
        if capture is not None and capture.is_recording():
            logger.info(
                "Audio device/rate changed - stopping active capture stream",
                device_id=new_settings.audio.device_id,
            )
            try:
                await asyncio.to_thread(_stop_capture_stream, capture, vad_monitor)
                logger.info("Audio capture stopped; will reopen on next recording start")
            except Exception as exc:
                logger.error("Failed to stop audio capture after device change", error=str(exc))

    # Reset LLM provider and pipeline singletons when LLM settings change
    # so they pick up the new configuration on next use.
    if body.llm is not None:
        from groundcontrol.pipeline import set_pipeline

        # Fields that require a full provider teardown + reinit because they
        # change the provider identity or credentials.  Pure pipeline params
        # (translation_enabled, translation_language, temperature, prompt
        # templates, enabled flag, modes) do NOT need a provider reset - only
        # the pipeline singleton needs to be rebuilt to pick them up.
        _provider_identity_fields: frozenset[str] = frozenset(
            {
                "provider",
                "api_base_url",
                "api_key",
                "api_model_name",
                "active_model_id",
                "azure_endpoint",
                "azure_deployment_name",
                "azure_api_version",
            }
        )
        _provider_changed = bool(set(body.llm.keys()) & _provider_identity_fields)

        if _provider_changed:
            from groundcontrol.llm import set_llm_provider

            set_llm_provider(None)
            set_pipeline(None)
            logger.info("LLM provider and pipeline reset due to provider identity change")

            # Re-initialise the new provider eagerly so it is ready for the
            # next recording rather than adding latency on first use.
            if new_settings.llm.enabled or new_settings.llm.translation_enabled:
                try:
                    from groundcontrol.llm import get_llm_provider

                    provider = get_llm_provider()
                    await asyncio.to_thread(provider.initialize)
                    logger.info("LLM provider re-initialised after settings update")
                except Exception as exc:
                    logger.warning("LLM provider failed to re-initialise", error=str(exc))
        else:
            # Only pipeline params changed (e.g. translation_enabled, language,
            # temperature).  Rebuild the pipeline so it picks up the new config
            # on next use - but keep the already-initialised provider in place.
            set_pipeline(None)
            logger.info("Pipeline reset due to LLM settings change (provider unchanged)")

        if "active_mode_id" in body.llm:
            from groundcontrol.api.routes.llm import _sync_polish_runtime_for_mode

            await asyncio.to_thread(
                _sync_polish_runtime_for_mode,
                new_settings.llm.active_mode_id,
            )

    if body.speech is not None or body.audio is not None:
        from groundcontrol.pipeline import set_pipeline

        set_pipeline(None)

    if body.voice_agent is not None or body.audio is not None:
        voice_engine = getattr(http_request.app.state, "voice_engine", None)
        if voice_engine is not None:
            agent_cfg = new_settings.voice_agent
            voice_engine.set_output(
                agent_cfg.output_device_id or new_settings.audio.output_device_id,
                agent_cfg.volume,
            )

    return _settings_to_response(new_settings)
