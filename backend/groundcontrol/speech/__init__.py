"""Speech-to-text engine abstraction and implementations.

Exported symbols
----------------
SpeechEngine
    Protocol that all STT engine implementations must satisfy.
TranscriptionResult
    Data class returned by :meth:`SpeechEngine.transcribe`.
ModelMetadata
    Immutable snapshot of a loaded model's characteristics.
ModelCoordinator
    Protocol for the component that owns speech model loading.
ModelWarmupCoordinator
    Default coordinator: loads the model, VAD and optional tasks in the background.
ModelLoadState
    ``idle | loading | ready | error`` lifecycle state.
ModelLoadBusyError
    Raised when a load is requested while another is in flight.
StartupTask
    Optional background startup work (e.g. LLM initialisation).
WordTimestamp
    Per-word timing information.
SpeechError
    Exception raised by speech engine operations.
RoutingSpeechEngine
    Engine that dispatches to Whisper or Phonon-2 by model id.
get_speech_engine
    Return (and lazily create) the process-wide routing speech engine singleton.
configure_speech_engine
    Push decode/load option changes to the singleton without recreating it.
set_speech_engine
    Replace the singleton - primarily used in tests.
"""

from __future__ import annotations

from groundcontrol.speech._router import RoutingSpeechEngine
from groundcontrol.speech._startup import (
    EVENT_MODEL_ERROR,
    EVENT_MODEL_LOADED,
    EVENT_MODEL_LOADING,
    EVENT_MODEL_UNLOADED,
    PIPELINE_READY_TIMEOUT_SECONDS,
    EventPublisher,
    ModelWarmupCoordinator,
    StartupTask,
)
from groundcontrol.speech._types import (
    ModelCoordinator,
    ModelLoadBusyError,
    ModelLoadState,
    ModelMetadata,
    SpeechEngine,
    SpeechError,
    TranscriptionResult,
    WordTimestamp,
)

__all__ = [
    "EVENT_MODEL_ERROR",
    "EVENT_MODEL_LOADED",
    "EVENT_MODEL_LOADING",
    "EVENT_MODEL_UNLOADED",
    "PIPELINE_READY_TIMEOUT_SECONDS",
    "EventPublisher",
    "ModelCoordinator",
    "ModelLoadBusyError",
    "ModelLoadState",
    "ModelMetadata",
    "ModelWarmupCoordinator",
    "RoutingSpeechEngine",
    "SpeechEngine",
    "SpeechError",
    "StartupTask",
    "TranscriptionResult",
    "WordTimestamp",
    "configure_speech_engine",
    "get_speech_engine",
    "set_speech_engine",
]

_speech_engine: SpeechEngine | None = None


def get_speech_engine() -> SpeechEngine:
    """Return the global speech engine instance, creating it if necessary.

    The first call composes a :class:`RoutingSpeechEngine` over a
    :class:`~groundcontrol.speech._whisper.WhisperEngine` (from the current settings) and a
    :class:`~groundcontrol.speech._phonon.PhononEngine` (isolated worker process, spawned only
    when Phonon-2 is loaded) and stores it as the singleton.  Subsequent calls return the
    same object.  faster-whisper is imported lazily so the module can be imported even
    when the speech extra is not installed, and the main sidecar never imports fermion.
    """
    global _speech_engine
    if _speech_engine is None:
        _speech_engine = _build_routing_engine()
    return _speech_engine


def _build_routing_engine() -> RoutingSpeechEngine:
    """Compose the production engines behind a :class:`RoutingSpeechEngine`."""
    from pathlib import Path

    from groundcontrol.config.settings import get_settings
    from groundcontrol.models import (
        ENGINE_PHONON,
        ENGINE_TINYASR,
        ENGINE_WHISPER,
        get_model_registry,
        normalize_speech_model_id,
    )
    from groundcontrol.speech._phonon import (
        PhononEngine,
        SubprocessWorkerTransport,
        WorkerTransport,
        build_worker_env,
        default_phonon_threads,
    )
    from groundcontrol.speech._tinyasr import (
        TinyAsrEngine,
        build_tinyasr_worker_env,
        default_tinyasr_threads,
    )
    from groundcontrol.speech._types import PhononUnavailableError
    from groundcontrol.speech._whisper import WhisperEngine
    from groundcontrol.system.paths import (
        resolve_cache_dir,
        resolve_phonon_worker_command,
        resolve_tinyasr_native_library,
        resolve_tinyasr_worker_command,
    )

    cfg = get_settings()
    phonon_threads = default_phonon_threads()
    tinyasr_threads = default_tinyasr_threads()

    def phonon_transport() -> WorkerTransport:
        command = resolve_phonon_worker_command()
        if command is None:
            raise PhononUnavailableError("The Phonon-2 worker is not installed")
        env = build_worker_env(threads=phonon_threads, cache_dir=resolve_cache_dir() / "fermion")
        return SubprocessWorkerTransport(command, env)

    def phonon_model_dir(model_id: str) -> Path | None:
        info = get_model_registry().get_model(model_id)
        if info is None or not info.is_installed or not info.path:
            return None
        return Path(info.path)

    def tinyasr_transport() -> WorkerTransport:
        command = resolve_tinyasr_worker_command()
        if command is None:
            raise PhononUnavailableError("The TinyASR worker is not installed")
        env = build_tinyasr_worker_env(library_path=resolve_tinyasr_native_library())
        return SubprocessWorkerTransport(command, env)

    def tinyasr_model_dir(model_id: str) -> Path | None:
        info = get_model_registry().get_model(model_id)
        if info is None or not info.is_installed or not info.path:
            return None
        return Path(info.path)

    def engine_for(model_id: str) -> str:
        registry = get_model_registry()
        info = registry.get_model(model_id) or registry.get_model(
            normalize_speech_model_id(model_id)
        )
        if info is None or not info.engine:
            raise SpeechError(f"Unknown speech model '{model_id}'")
        return info.engine

    return RoutingSpeechEngine(
        {
            ENGINE_WHISPER: WhisperEngine(
                cpu_threads=cfg.advanced.cpu_threads,
                beam_size=cfg.speech.beam_size,
                gpu_enabled=cfg.advanced.gpu_enabled,
            ),
            ENGINE_PHONON: PhononEngine(
                transport_factory=phonon_transport,
                model_dir_resolver=phonon_model_dir,
                threads=phonon_threads,
            ),
            ENGINE_TINYASR: TinyAsrEngine(
                transport_factory=tinyasr_transport,
                model_dir_resolver=tinyasr_model_dir,
                threads=tinyasr_threads,
            ),
        },
        engine_for,
    )


def configure_speech_engine(
    *,
    cpu_threads: int,
    beam_size: int | None,
    gpu_enabled: bool,
) -> None:
    """Apply changed settings to the existing engine, if it supports live configuration.

    ``beam_size`` affects the next transcription; ``cpu_threads`` and ``gpu_enabled``
    apply the next time a model is loaded.  The model is never reloaded here.
    """
    engine = get_speech_engine()
    configure = getattr(engine, "configure", None)
    if configure is not None:
        configure(cpu_threads=cpu_threads, beam_size=beam_size, gpu_enabled=gpu_enabled)


def set_speech_engine(engine: SpeechEngine | None) -> None:
    """Replace the global speech engine instance.

    Pass ``None`` to reset to the default lazy-initialised engine on the next
    :func:`get_speech_engine` call.  Primarily used in tests.
    """
    global _speech_engine
    _speech_engine = engine
