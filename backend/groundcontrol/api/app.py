"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
from groundcontrol.api.routes import audio as audio_route
from groundcontrol.api.routes import corrections as corrections_route
from groundcontrol.api.routes import downloads as downloads_route
from groundcontrol.api.routes import health, websocket
from groundcontrol.api.routes import history as history_route
from groundcontrol.api.routes import hotkeys as hotkeys_route
from groundcontrol.api.routes import llm as llm_route
from groundcontrol.api.routes import logs as logs_route
from groundcontrol.api.routes import models as models_route
from groundcontrol.api.routes import recording as recording_route
from groundcontrol.api.routes import settings as settings_route
from groundcontrol.api.routes import speech as speech_route
from groundcontrol.api.routes import system as system_route
from groundcontrol.api.routes.websocket import ConnectionManager, set_connection_manager
from groundcontrol.models import (
    DEFAULT_SPEECH_MODEL_ID,
    FALLBACK_SPEECH_MODEL_ID,
    get_model_registry,
    normalize_speech_model_id,
)
from groundcontrol.voice_agent import router as voice_agent_router

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from groundcontrol.config.settings import Settings
    from groundcontrol.context import CapturedContext
    from groundcontrol.database import AgentTurnCreate, TranscriptRepository
    from groundcontrol.llm import LLMProvider
    from groundcontrol.pipeline._types import PipelineResult
    from groundcontrol.recording import RecordingController
    from groundcontrol.recording._controller import VadMonitorLike
    from groundcontrol.service import ServiceManager
    from groundcontrol.speech import SpeechEngine
    from groundcontrol.voice_agent import VoiceAgentService


def resolve_startup_model_id(active_model_id: str | None) -> str:
    """Return the speech model id to load at startup.

    Preserve explicit model choices and use the English default for unset profiles.
    """
    if active_model_id:
        registered = get_model_registry().get_model(active_model_id)
        if registered is not None and "imported" in registered.tags:
            return active_model_id
        return normalize_speech_model_id(active_model_id)
    return DEFAULT_SPEECH_MODEL_ID


def _play_beep(frequency: int, duration_ms: int) -> None:
    """Play a short confirmation beep without blocking the caller.

    Windows uses ``winsound.Beep``; macOS plays the system Glass sound with ``afplay``
    (the frequency/duration arguments only apply to the Windows API). Unsupported
    platforms do nothing.
    """
    import threading

    def _beep() -> None:
        try:
            if sys.platform == "win32":
                import winsound

                winsound.Beep(frequency, duration_ms)
                return
            # macOS feedback is visual (the floating five-bar meter); never play a
            # system sound over the user's audio.
            if sys.platform == "darwin":
                return
        except (ImportError, OSError, RuntimeError):
            logger.debug("Beep unavailable")

    threading.Thread(target=_beep, daemon=True).start()


def _build_voice_agent(
    app: FastAPI,
    repository: TranscriptRepository,
    publish: Callable[[str, dict[str, Any]], None],
) -> Callable[[PipelineResult, CapturedContext | None], None] | None:
    """Compose the Voice Agent and return the pipeline dispatch for spoken questions.

    The voice worker is not started here; it warms up when the Voice Agent mode is active.
    Returns ``None`` (agent unavailable) if composition fails, so dictation keeps working.
    """
    from datetime import UTC, datetime

    from groundcontrol.config.settings import VOICE_AGENT_MODE_ID, get_settings
    from groundcontrol.database import (
        SQLiteAgentTurnRepository,
        TranscriptCreateData,
        get_database_manager,
    )
    from groundcontrol.llm import get_llm_provider
    from groundcontrol.voice import create_voice_engine
    from groundcontrol.voice_agent import (
        AgentQuestion,
        ConversationMemory,
        DefaultVoiceAgentService,
    )

    try:
        voice_engine = create_voice_engine(
            lambda: (
                get_settings().voice_agent.output_device_id
                or get_settings().audio.output_device_id,
                get_settings().voice_agent.volume,
            )
        )
        memory = ConversationMemory(
            SQLiteAgentTurnRepository(get_database_manager()),
            lambda: get_settings().voice_agent,
        )
    except Exception:
        logger.exception("Voice Agent could not be created - it will be unavailable")
        return None

    def _llm() -> LLMProvider | None:
        return get_llm_provider() if get_settings().llm.enabled else None

    def _persist(question: AgentQuestion, turn: AgentTurnCreate) -> None:
        if question.source != "voice":
            return
        cfg = get_settings()
        latency_ms = (turn.total_ms or 0.0) + (question.stt_ms or 0.0)
        repository.create(
            TranscriptCreateData(
                created_at=datetime.now(UTC).isoformat(),
                language=question.language,
                speech_model=question.speech_model or "unknown",
                llm_model=turn.llm_model,
                raw_text=turn.question,
                corrected_text=turn.answer,
                latency_ms=latency_ms,
                audio_duration_ms=question.audio_duration_ms or 0.0,
                device=str(cfg.audio.device_id or "default"),
                stt_latency_ms=question.stt_ms,
            )
        )

    agent = DefaultVoiceAgentService(
        llm_provider=_llm,
        voice_engine=voice_engine,
        memory=memory,
        publish=publish,
        persist_history=_persist,
        settings=get_settings,
    )
    app.state.voice_engine = voice_engine
    app.state.agent_memory = memory
    app.state.voice_agent = agent
    if get_settings().llm.active_mode_id == VOICE_AGENT_MODE_ID:
        voice_engine.ensure_started()
    logger.info("Voice Agent initialised")

    def _dispatch(result: PipelineResult, context: CapturedContext | None) -> None:
        agent.ask(
            AgentQuestion(
                text=result.raw_text,
                context=context,
                source="voice",
                stt_ms=result.latency.transcription_seconds * 1000,
                speech_model=result.model_id or None,
                language=result.language,
                audio_duration_ms=result.audio_duration_seconds * 1000,
            )
        )

    return _dispatch


def _build_recording_controller(
    app: FastAPI, vad_monitor: VadMonitorLike | None
) -> RecordingController | None:
    """Compose the recording controller, or return ``None`` when audio capture is unavailable."""
    capture = getattr(app.state, "capture_engine", None)
    if capture is None:
        return None
    from groundcontrol.audio import resolve_sample_rate
    from groundcontrol.config.settings import VOICE_AGENT_MODE_ID, get_settings
    from groundcontrol.context import (
        ClipboardContextCapturer,
        ContextSnapshotStore,
        Win32ClipboardReader,
    )
    from groundcontrol.recording import DefaultRecordingController
    from groundcontrol.vad import effective_vad_threshold

    snapshot_store = ContextSnapshotStore(ClipboardContextCapturer(Win32ClipboardReader()))
    app.state.context_snapshot_store = snapshot_store

    def _publish(message: WebSocketMessage) -> None:
        broadcast = getattr(app.state, "broadcast_ws_message", None)
        if broadcast is not None:
            broadcast(message)

    controller = DefaultRecordingController(
        capture=capture,
        vad_monitor=vad_monitor,
        snapshot_store=snapshot_store,
        session_provider=lambda: getattr(app.state, "pipeline_session", None),
        publish=_publish,
        settings=get_settings,
        sample_rate=resolve_sample_rate,
        vad_threshold=effective_vad_threshold,
        beep=_play_beep,
    )

    def _warm_models_for_recording() -> None:
        # Page hot weights back in while the user is already speaking. This is
        # idempotent, throttled and always non-blocking.
        from groundcontrol.runtime_warmup import get_runtime_warmup

        get_runtime_warmup().request()

    controller.add_before_start_hook(_warm_models_for_recording)

    agent: VoiceAgentService | None = getattr(app.state, "voice_agent", None)
    if agent is not None:

        def _barge_in() -> None:
            # Stop speaking before the microphone opens so the agent never hears itself.
            if get_settings().voice_agent.interrupt_on_hotkey:
                agent.interrupt("barge_in")
            if get_settings().llm.active_mode_id == VOICE_AGENT_MODE_ID:
                # While the user is still speaking: wake an idle-unloaded voice engine and open
                # the LLM connection so the answer's first request skips the TLS handshake.
                agent.warm_up()

        controller.add_before_start_hook(_barge_in)

        def _stop_agent() -> None:
            agent.interrupt("cancel")

        controller.add_cancel_hook(_stop_agent)
    return controller


def _shutdown_voice_agent(app: FastAPI) -> None:
    """Stop the agent, the voice worker and the context capture thread."""
    for name in ("voice_agent", "voice_engine", "context_snapshot_store"):
        component = getattr(app.state, name, None)
        if component is None:
            continue
        try:
            component.shutdown()
        except Exception:
            logger.exception("Component did not shut down cleanly", component=name)


def _make_lifespan(
    service_manager: ServiceManager,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Return a FastAPI lifespan context manager bound to *service_manager*."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        service_manager.startup("api")

        # Wire the ConnectionManager singleton for this process lifetime.
        connection_manager = ConnectionManager()
        set_connection_manager(connection_manager)
        app.state.connection_manager = connection_manager

        loop = asyncio.get_running_loop()
        app.state.event_loop = loop

        # Suppress noisy Windows ConnectionResetError on WebSocket teardown.
        # Python/Windows bug (BPO-39010): closing a socket inside an asyncio
        # callback raises an unraisable exception that floods stderr.
        def _suppress_connection_reset(loop: asyncio.AbstractEventLoop, context: dict) -> None:  # type: ignore[type-arg]
            exc = context.get("exception")
            if isinstance(exc, ConnectionResetError):
                return
            loop.default_exception_handler(context)

        loop.set_exception_handler(_suppress_connection_reset)

        # ------------------------------------------------------------------
        # Audio device monitoring (degrades gracefully if sounddevice/numpy
        # are not installed - audio extra is optional).
        # ------------------------------------------------------------------
        device_manager = None
        vad_monitor = None
        vad = None
        try:
            from groundcontrol.audio import AudioDevice, get_capture_engine, get_device_manager

            device_manager = get_device_manager()

            def _on_device_change(devices: list[AudioDevice]) -> None:
                msg = WebSocketMessage(
                    type=WebSocketMessageType.DEVICE_CHANGE,
                    payload={"device_count": len(devices)},
                )
                connection_manager.broadcast_from_thread(msg, loop)
                try:
                    get_capture_engine().handle_device_change(devices)
                except Exception:
                    logger.exception("Error forwarding device change to capture engine")

            device_manager.start_monitoring(_on_device_change)
            service_manager.startup("audio")

            # VAD monitor - started on-demand when recording begins.
            from groundcontrol.vad import get_vad
            from groundcontrol.vad._monitor import VadMonitor

            capture_engine = get_capture_engine()
            vad = get_vad()

            def _on_vad_result(probability: float) -> None:
                msg = WebSocketMessage(
                    type=WebSocketMessageType.VAD_RESULT,
                    payload={"probability": probability},
                )
                connection_manager.broadcast_from_thread(msg, loop)

            vad_monitor = VadMonitor(
                vad=vad,
                capture=capture_engine,
                result_callback=_on_vad_result,
            )
            app.state.vad_monitor = vad_monitor
            app.state.capture_engine = capture_engine
            logger.info("Audio and VAD subsystems initialised")
        except ImportError:
            logger.warning(
                "Audio/VAD dependencies not installed - "
                "audio features unavailable. Install with: pip install groundcontrol[audio,vad]"
            )

        # ------------------------------------------------------------------
        # Transcription pipeline (degrades gracefully if speech extra is
        # not installed - speech features are optional).
        # ------------------------------------------------------------------
        try:
            from datetime import UTC, datetime

            from groundcontrol.config.settings import get_settings as _gs
            from groundcontrol.database import (
                SQLiteTranscriptRepository,
                TranscriptCreateData,
                get_database_manager,
            )
            from groundcontrol.pipeline import PipelineSession, get_pipeline
            from groundcontrol.speech import PIPELINE_READY_TIMEOUT_SECONDS, ModelLoadState

            repository = SQLiteTranscriptRepository(get_database_manager())

            def _persist_pipeline_result(result: PipelineResult) -> None:
                cfg = _gs()
                repository.create(
                    TranscriptCreateData(
                        created_at=datetime.now(UTC).isoformat(),
                        language=result.language,
                        speech_model=result.model_id or "unknown",
                        llm_model=cfg.llm.active_model_id if cfg.llm.enabled else None,
                        raw_text=result.raw_text,
                        corrected_text=result.corrected_text,
                        latency_ms=result.latency.total_seconds * 1000,
                        audio_duration_ms=result.audio_duration_seconds * 1000,
                        device=str(cfg.audio.device_id or "default"),
                        stt_latency_ms=result.latency.transcription_seconds * 1000,
                    )
                )

            def _broadcast_ws_message(msg: WebSocketMessage) -> None:
                connection_manager.broadcast_from_thread(msg, loop)

            app.state.broadcast_ws_message = _broadcast_ws_message

            def _publish_pipeline(event_type: str, payload: dict[str, Any]) -> None:
                app.state.broadcast_ws_message(
                    WebSocketMessage(type=WebSocketMessageType(event_type), payload=payload)
                )

            def _speech_ready() -> str | None:
                coordinator = app.state.model_coordinator
                if coordinator is not None and not coordinator.wait_until_ready(
                    PIPELINE_READY_TIMEOUT_SECONDS
                ):
                    return "model_loading"
                if coordinator is not None and coordinator.state is ModelLoadState.ERROR:
                    return "model_error"
                return None

            app.state.pipeline_session = PipelineSession(
                get_pipeline,
                _publish_pipeline,
                _persist_pipeline_result,
                _speech_ready,
                agent_dispatch=_build_voice_agent(app, repository, _publish_pipeline),
            )
            logger.info("Transcription pipeline initialised")
        except ImportError:
            logger.warning(
                "Speech dependencies not installed - "
                "transcription unavailable. Install with: pip install groundcontrol[speech,vad]"
            )

        # ------------------------------------------------------------------
        # Model warm-up: speech model, VAD and (optionally) the LLM provider
        # load on background threads so the API serves requests immediately.
        # ------------------------------------------------------------------
        app.state.model_coordinator = None
        speech_engine: SpeechEngine | None = None
        try:
            from groundcontrol.config.settings import get_settings as _get_cfg
            from groundcontrol.speech import (
                EVENT_MODEL_LOADED,
                ModelWarmupCoordinator,
                StartupTask,
                get_speech_engine,
            )

            _cfg = _get_cfg()
            speech_engine = get_speech_engine()
            language_tracker = speech_route.LanguageSupportTracker(
                lambda: speech_engine, lambda: _get_cfg().speech.language
            )
            app.state.speech_language_tracker = language_tracker
            _startup_tasks: list[StartupTask] = []
            if vad is not None:
                _startup_tasks.append(
                    StartupTask(
                        "vad",
                        vad.load,
                        "Failed to preload VAD model - it will be retried when recording starts",
                    )
                )
            if _cfg.llm.enabled:

                def _init_llm() -> None:
                    from groundcontrol.llm import get_llm_provider

                    get_llm_provider().initialize()
                    logger.info("LLM provider initialised at startup")

                _startup_tasks.append(
                    StartupTask("llm", _init_llm, "LLM provider failed to initialise")
                )
            else:
                logger.info("LLM post-processing disabled - skipping provider initialisation")

            # Local Polish now uses the selected on-device LLM for Default corrections
            # too. Warm it off the startup path so intentional grammar and spelling
            # mistakes can be corrected as soon as the app is ready.
            _active_mode = next(
                (m for m in _cfg.llm.modes if m.id == _cfg.llm.active_mode_id),
                None,
            )
            _mode_needs_polish_model = _active_mode is not None and _active_mode.id not in {
                "ask_ai",
                "voice_agent",
            }
            if _cfg.corrections.enabled and _mode_needs_polish_model:
                from groundcontrol.corrections import get_correction_runtime

                correction_runtime = get_correction_runtime()
                _startup_tasks.append(
                    StartupTask(
                        "corrections",
                        correction_runtime.warm_up,
                        "Failed to preload the Local Polish model",
                    )
                )

            def _publish_speech_event(event_type: str, payload: dict[str, Any]) -> None:
                connection_manager.broadcast_from_thread(
                    WebSocketMessage(type=WebSocketMessageType(event_type), payload=payload),
                    loop,
                )
                if event_type == EVENT_MODEL_LOADED:
                    language_tracker.refresh()

            coordinator = ModelWarmupCoordinator(
                engine=speech_engine,
                publish=_publish_speech_event,
                startup_tasks=_startup_tasks,
            )
            app.state.model_coordinator = coordinator
            startup_model_id = resolve_startup_model_id(_cfg.speech.active_model_id)
            registry = get_model_registry()
            startup_info = registry.get_model(startup_model_id)
            if (
                _cfg.general.onboarding_completed
                and not _cfg.speech.active_model_id
                and (startup_info is None or not startup_info.is_installed)
            ):
                # Keep older installs with only the legacy Whisper download usable.
                legacy = registry.get_model(FALLBACK_SPEECH_MODEL_ID)
                if legacy is not None and legacy.is_installed:
                    startup_model_id, startup_info = legacy.id, legacy
            if startup_info is None or not startup_info.is_installed:
                logger.info(
                    "Startup speech model is not downloaded yet - "
                    "waiting for the user to choose and download one",
                    model_id=startup_model_id,
                )
            else:
                fallback = registry.get_model(FALLBACK_SPEECH_MODEL_ID)
                fallback_id = (
                    FALLBACK_SPEECH_MODEL_ID
                    if startup_model_id != FALLBACK_SPEECH_MODEL_ID
                    and fallback is not None
                    and fallback.is_installed
                    else None
                )
                coordinator.start(startup_model_id, fallback_id=fallback_id)
        except Exception as exc:
            logger.opt(exception=True).warning(
                "Model warm-up could not be started - "
                "load a model via the UI or API before using hotkeys",
                error=str(exc),
            )

        # ------------------------------------------------------------------
        # Recording controller: the single start/stop/cancel implementation
        # shared by the global hotkeys and the REST routes.
        # ------------------------------------------------------------------
        recording_controller = _build_recording_controller(app, vad_monitor)
        app.state.recording_controller = recording_controller

        # Load AppKit/Quartz in the background so the first auto-paste after launch does
        # not pay Python extension import latency on the release-to-paste hot path.
        if sys.platform == "darwin":
            import threading

            def _warm_clipboard() -> None:
                try:
                    from groundcontrol.system._clipboard_macos import warm_up

                    warm_up()
                except Exception as exc:  # pragma: no cover - optional warm-up
                    logger.debug("macOS clipboard warm-up failed", error=str(exc))

            threading.Thread(target=_warm_clipboard, daemon=True, name="clipboard-warmup").start()

        # macOS may page hot Metal/CPU model weights out during long active idle periods.
        # A quiet loaded-only keepalive avoids waiting for a cold page-in on the next hold.
        from groundcontrol.runtime_warmup import IdleWarmupScheduler, get_runtime_warmup

        idle_warmup = IdleWarmupScheduler(
            get_runtime_warmup(),
            should_skip=lambda: (
                recording_controller is not None and recording_controller.is_recording()
            ),
        )
        idle_warmup.start()
        app.state.idle_warmup = idle_warmup

        # ------------------------------------------------------------------
        # Hotkey system (degrades gracefully if pynput is not installed).
        # ------------------------------------------------------------------
        hotkey_manager = None
        try:
            from groundcontrol.config.settings import get_settings
            from groundcontrol.hotkeys import HotkeyAction, KeyCombination, get_hotkey_manager

            settings = get_settings()
            hotkey_manager = get_hotkey_manager()
            if recording_controller is None:
                raise RuntimeError("audio capture is unavailable")
            controller = recording_controller

            def _on_record_press() -> None:
                try:
                    controller.start("hotkey")
                except Exception as exc:
                    logger.exception("Failed to start recording via hotkey")
                    connection_manager.broadcast_from_thread(
                        WebSocketMessage(
                            type=WebSocketMessageType.ERROR, payload={"error": str(exc)}
                        ),
                        loop,
                    )

            def _on_record_release() -> None:
                try:
                    controller.stop("hotkey")
                except Exception as exc:
                    logger.exception("Failed to stop recording via hotkey")
                    connection_manager.broadcast_from_thread(
                        WebSocketMessage(
                            type=WebSocketMessageType.ERROR, payload={"error": str(exc)}
                        ),
                        loop,
                    )

            def _on_voice_agent_press() -> None:
                """Activate Voice Agent before opening the microphone for its shortcut."""
                try:
                    from groundcontrol.config import override_settings, save_settings_to_db
                    from groundcontrol.config.settings import VOICE_AGENT_MODE_ID
                    from groundcontrol.pipeline import set_pipeline
                    from groundcontrol.system.paths import resolve_db_path
                    from groundcontrol.voice import kokoro_model_available

                    current = get_settings()
                    if not current.llm.enabled:
                        raise RuntimeError("Enable an LLM in AI Provider before using Voice Agent")
                    if not kokoro_model_available():
                        raise RuntimeError("Download Kokoro-82M in Models before using Voice Agent")
                    updated_llm = current.llm.model_copy(
                        update={"active_mode_id": VOICE_AGENT_MODE_ID}
                    )
                    updated = current.model_copy(update={"llm": updated_llm})
                    override_settings(updated)
                    save_settings_to_db(updated, resolve_db_path())
                    set_pipeline(None)
                    from groundcontrol.api.routes.llm import _sync_polish_runtime_for_mode

                    _sync_polish_runtime_for_mode(VOICE_AGENT_MODE_ID)
                    _on_record_press()
                except Exception as exc:
                    logger.exception("Failed to start Voice Agent via hotkey")
                    connection_manager.broadcast_from_thread(
                        WebSocketMessage(
                            type=WebSocketMessageType.ERROR, payload={"error": str(exc)}
                        ),
                        loop,
                    )

            def _on_cancel_press() -> None:
                try:
                    controller.cancel("hotkey")
                except Exception:
                    logger.exception("Failed to cancel recording via hotkey")

            # Store the real callbacks on app.state so the hotkey API route
            # can re-wire them live when the user changes the combination.
            app.state.hotkey_on_record_press = _on_record_press
            app.state.hotkey_on_record_release = _on_record_release
            app.state.hotkey_on_voice_agent_press = _on_voice_agent_press
            app.state.hotkey_on_cancel_press = _on_cancel_press

            app.state.native_hotkeys = os.environ.get("GROUNDCONTROL_NATIVE_HOTKEYS") == "1"
            if app.state.native_hotkeys:
                # The Tauri shell owns macOS shortcuts (including bare Option hold).
                # Do not ask pynput to parse a modifier-only binding.
                logger.info(
                    "Native macOS hotkeys active",
                    record=settings.hotkeys.record_combination,
                )
            else:
                if settings.hotkeys.record_combination:
                    hotkey_manager.register(
                        action=HotkeyAction.RECORD,
                        combination=KeyCombination.parse(settings.hotkeys.record_combination),
                        on_press=_on_record_press,
                        on_release=_on_record_release,
                    )
                if settings.hotkeys.voice_agent_combination:
                    hotkey_manager.register(
                        action=HotkeyAction.VOICE_AGENT,
                        combination=KeyCombination.parse(settings.hotkeys.voice_agent_combination),
                        on_press=_on_voice_agent_press,
                        on_release=_on_record_release,
                    )
                if settings.hotkeys.cancel_combination:
                    hotkey_manager.register(
                        action=HotkeyAction.CANCEL,
                        combination=KeyCombination.parse(settings.hotkeys.cancel_combination),
                        on_press=_on_cancel_press,
                        on_release=lambda: None,
                    )
                hotkey_manager.start()
                logger.info("Hotkey system initialised", record=settings.hotkeys.record_combination)
        except ImportError:
            logger.warning(
                "pynput not installed - global hotkeys unavailable. "
                "Install with: pip install groundcontrol[hotkeys]"
            )
        except Exception as exc:
            logger.warning("Hotkey system failed to initialise", error=str(exc))

        logger.info("Ground Control API ready")
        try:
            yield
        finally:
            idle_warmup = getattr(app.state, "idle_warmup", None)
            if idle_warmup is not None:
                idle_warmup.stop()
            session = getattr(app.state, "pipeline_session", None)
            if session is not None:
                session.shutdown()
            try:
                from groundcontrol.corrections import reset_correction_runtime

                reset_correction_runtime()
            except Exception as exc:
                logger.debug("Could not unload Local Polish model at shutdown", error=str(exc))
            _shutdown_voice_agent(app)
            if hotkey_manager is not None:
                hotkey_manager.stop()
            if vad_monitor is not None:
                vad_monitor.stop()
            if speech_engine is not None:
                # Stops a Phonon worker even while its load is still in flight.
                try:
                    speech_engine.unload()
                except Exception as exc:
                    logger.opt(exception=True).warning(
                        "Speech engine did not unload cleanly at shutdown", error=str(exc)
                    )
            if device_manager is not None:
                device_manager.stop_monitoring()
                service_manager.shutdown("audio")
            service_manager.shutdown("api")
            logger.info("Ground Control API stopped")

    return lifespan


def create_app(settings: Settings, service_manager: ServiceManager | None = None) -> FastAPI:
    """Construct and configure the FastAPI application.

    All configuration is injected via *settings* - no global state is read here.
    This makes the factory fully testable in isolation.
    """
    from groundcontrol.service import get_service_manager

    manager = service_manager if service_manager is not None else get_service_manager()

    app = FastAPI(
        title="Ground Control",
        version=settings.version,
        description="Local-first AI transcription platform - backend service",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        openapi_url="/openapi.json" if settings.debug else None,
        lifespan=_make_lifespan(manager),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(settings_route.router, prefix="/api")
    app.include_router(audio_route.router, prefix="/api")
    app.include_router(speech_route.router, prefix="/api")
    app.include_router(llm_route.router, prefix="/api")
    app.include_router(corrections_route.router, prefix="/api")
    app.include_router(hotkeys_route.router, prefix="/api")
    app.include_router(downloads_route.router, prefix="/api")
    app.include_router(models_route.router, prefix="/api")
    app.include_router(history_route.router, prefix="/api")
    app.include_router(recording_route.router, prefix="/api")
    app.include_router(system_route.router, prefix="/api")
    app.include_router(logs_route.router, prefix="/api")
    app.include_router(voice_agent_router, prefix="/api")
    app.include_router(websocket.router)

    return app
