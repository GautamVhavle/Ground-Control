"""Speech engine that dispatches to a concrete engine chosen by model id.

:class:`RoutingSpeechEngine` lets the rest of the sidecar keep a single
:class:`~groundcontrol.speech.SpeechEngine`: the registry decides which engine owns a model id,
the router loads that engine and forwards every other call to it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from loguru import logger

from groundcontrol.models import FALLBACK_SPEECH_MODEL_ID
from groundcontrol.speech._types import SpeechError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import numpy as np
    from numpy.typing import NDArray

    from groundcontrol.speech._types import ModelMetadata, SpeechEngine, TranscriptionResult

_NOT_LOADED_MESSAGE: Final = "Model is not loaded. Call load() first."


class RoutingSpeechEngine:
    """Routes :class:`SpeechEngine` calls to the engine that owns the loaded model.

    At most one engine holds a model at a time: loading a model that belongs to a different
    engine first unloads the previous one. Callers (the coordinator) already serialise loads.
    """

    def __init__(
        self,
        engines: Mapping[str, SpeechEngine],
        engine_for: Callable[[str], str],
    ) -> None:
        """Create a router.

        Args:
            engines: Concrete engines keyed by engine name (e.g. ``"whisper"``, ``"phonon"``).
                The first entry answers :meth:`languages` while nothing is loaded.
            engine_for: Maps a model id to the name of the engine that runs it (normally the
                model registry); raises :class:`SpeechError` for an unknown id.
        """
        self._engines = dict(engines)
        self._engine_for = engine_for
        self._active: str | None = None
        self._target: str | None = None
        self._switching = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @property
    def is_loading(self) -> bool:
        """Return ``True`` while a load or an engine switch is in progress."""
        return self._switching or any(engine.is_loading for engine in self._engines.values())

    def is_loaded(self) -> bool:
        """Return ``True`` when the active engine holds a model."""
        engine = self._active_engine()
        return engine is not None and engine.is_loaded()

    def load(self, model_id: str = FALLBACK_SPEECH_MODEL_ID, device: str = "auto") -> None:
        """Load *model_id* on the engine that owns it, unloading a different engine first.

        The engine is resolved before anything is unloaded, so an unknown id leaves the
        currently loaded model untouched.

        Raises:
            SpeechError: If *model_id* is unknown or the engine fails to load it.
        """
        name = self._engine_for(model_id)
        engine = self._engines.get(name)
        if engine is None:
            raise SpeechError(f"No speech engine is available for model '{model_id}'")

        self._switching = True
        self._target = name
        try:
            previous = self._active
            if previous is not None and previous != name:
                logger.info("Switching speech engine", previous=previous, engine=name)
                self._engines[previous].unload()
                self._active = None
            engine.load(model_id=model_id, device=device)
            self._active = name
        finally:
            self._target = None
            self._switching = False

    def unload(self) -> None:
        """Unload the active engine and any engine whose load is still in flight."""
        names = {name for name in (self._active, self._target) if name is not None}
        for name in names:
            self._engines[name].unload()
        self._active = None

    def configure(self, *, cpu_threads: int, beam_size: int | None, gpu_enabled: bool) -> None:
        """Forward decode and load options to every engine that supports live configuration."""
        for engine in self._engines.values():
            configure = getattr(engine, "configure", None)
            if configure is not None:
                configure(cpu_threads=cpu_threads, beam_size=beam_size, gpu_enabled=gpu_enabled)

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def transcribe(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe *audio* with the active engine.

        Raises:
            SpeechError: If no model is loaded or the engine fails.
        """
        return self._require_active().transcribe(audio, sample_rate, language)

    def transcribe_streaming(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
        *,
        on_segment: Callable[[str], None],
    ) -> TranscriptionResult:
        """Transcribe *audio* with the active engine, calling *on_segment* per segment.

        Raises:
            SpeechError: If no model is loaded or the engine fails.
        """
        return self._require_active().transcribe_streaming(
            audio, sample_rate, language, on_segment=on_segment
        )

    def benchmark(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Return the active engine's mean inference latency in seconds.

        Raises:
            SpeechError: If no model is loaded.
        """
        return self._require_active().benchmark(audio, sample_rate)

    def polish(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        model_dir: str,
        max_tokens: int = 192,
        temperature: float = 0.0,
    ) -> str | None:
        """Run the active engine's on-device polish model when it supports one."""
        engine = self._active_engine()
        polish = getattr(engine, "polish", None) if engine is not None else None
        if polish is None:
            return None
        result = polish(
            messages,
            model_dir=model_dir,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return None if result is None else str(result)

    def polish_unload(self) -> None:
        """Ask the active engine to release any MLX polish model."""
        engine = self._active_engine()
        unload = getattr(engine, "polish_unload", None) if engine is not None else None
        if unload is not None:
            unload()

    def metadata(self) -> ModelMetadata:
        """Return the active engine's loaded-model metadata.

        Raises:
            SpeechError: If no model is loaded.
        """
        return self._require_active().metadata()

    def languages(self) -> list[str]:
        """Return the active engine's languages (the first engine's while nothing is loaded)."""
        engine = self._active_engine()
        if engine is None:
            engine = next(iter(self._engines.values()), None)
        return [] if engine is None else engine.languages()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _active_engine(self) -> SpeechEngine | None:
        """Return the engine holding the loaded model, or ``None``."""
        active = self._active
        return None if active is None else self._engines.get(active)

    def _require_active(self) -> SpeechEngine:
        """Return the active engine or raise :class:`SpeechError` when none was loaded.

        An active engine that no longer reports a model (e.g. a Phonon engine in its error
        state) still answers, so its own, more specific error reaches the caller.
        """
        engine = self._active_engine()
        if engine is None:
            raise SpeechError(_NOT_LOADED_MESSAGE)
        return engine
