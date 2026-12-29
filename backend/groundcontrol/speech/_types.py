"""Shared types for the speech package.

Defines the :class:`SpeechEngine` Protocol, :class:`TranscriptionResult`,
:class:`ModelMetadata`, and :class:`SpeechError` without creating circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np
    from numpy.typing import NDArray

from groundcontrol.exceptions import GroundControlError
from groundcontrol.models import FALLBACK_SPEECH_MODEL_ID

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class SpeechError(GroundControlError):
    """Raised when a speech engine operation fails."""


class ModelLoadBusyError(SpeechError):
    """Raised when a model load is requested while another one is in flight."""


class PhononUnavailableError(SpeechError):
    """Raised when the Phonon-2 worker or model cannot be started, found or loaded."""


class WorkerCrashedError(SpeechError):
    """Raised when the Phonon-2 worker process dies, hangs or breaks the wire protocol."""


class ModelLoadState(StrEnum):
    """Lifecycle state of the speech model as seen by the load coordinator."""

    IDLE = "idle"
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WordTimestamp:
    """A single recognised word with timing and confidence information.

    Attributes:
        word: The recognised word string.
        start: Start time in seconds within the audio.
        end: End time in seconds within the audio.
        probability: Recognition confidence (0.0-1.0).
    """

    word: str
    start: float
    end: float
    probability: float


@dataclass
class TranscriptionResult:
    """Output of a single transcription operation.

    Attributes:
        text: The full transcribed text, whitespace-stripped.
        language: ISO 639-1 language code detected or forced, or ``None``.
        duration_seconds: Duration of the source audio in seconds.
        latency_seconds: Wall-clock time spent in inference.
        word_timestamps: Per-word timing, when available.
        model_id: Registry id of the model that produced the text (e.g. ``"whisper-small"``).
        engine: Identifier of the engine that produced the text (``"whisper"``, ``"phonon"``).
    """

    text: str
    language: str | None
    duration_seconds: float
    latency_seconds: float
    word_timestamps: list[WordTimestamp] = field(default_factory=list)
    model_id: str = ""
    engine: str = ""


@dataclass(frozen=True)
class ModelMetadata:
    """Immutable snapshot of a loaded speech model's characteristics.

    Attributes:
        model_size: Whisper size variant (e.g. ``"tiny"``, ``"base"``, ``"large-v3"``), or the
            model id for engines without size variants.
        device: Execution device (``"cpu"`` or ``"cuda"``).
        compute_type: Quantisation type (e.g. ``"int8"``, ``"float16"``).
        supported_languages: ISO 639-1 codes of all languages the model can handle.
        num_parameters: Approximate parameter count, or ``None`` if unavailable.
        model_id: Registry id of the loaded model (e.g. ``"phonon-2"``).
        engine: Identifier of the engine running the model (``"whisper"``, ``"phonon"``).
        display_name: Human-readable model name.
        threads: CPU threads the engine runs with, or ``0`` when the engine picks its own.
    """

    model_size: str
    device: str
    compute_type: str
    supported_languages: list[str] = field(default_factory=list)
    num_parameters: int | None = None
    model_id: str = ""
    engine: str = ""
    display_name: str = ""
    threads: int = 0


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class SpeechEngine(Protocol):
    """Converts raw audio samples to text.

    Implementations must be loadable, unloadable, and substitutable in tests.
    """

    def load(self, model_id: str = FALLBACK_SPEECH_MODEL_ID, device: str = "auto") -> None:
        """Load the underlying model into memory.

        Args:
            model_id: Registry id of the model (e.g. ``"whisper-small"``, ``"phonon-2"``).
            device: ``"auto"`` (detect GPU), ``"cpu"``, or ``"cuda"``.
        """
        ...

    def unload(self) -> None:
        """Release model resources and free memory."""
        ...

    @property
    def is_loading(self) -> bool:
        """Return ``True`` while a model load is in progress."""
        ...

    def is_loaded(self) -> bool:
        """Return ``True`` when the model is ready to process audio."""
        ...

    def transcribe(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe *audio* to text.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate of *audio* in Hz.
            language: ISO 639-1 code for forced-language decoding, or ``None``
                to let the model auto-detect the language.

        Returns:
            :class:`TranscriptionResult` containing the text and timing info.
        """
        ...

    def transcribe_streaming(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
        *,
        on_segment: Callable[[str], None],
    ) -> TranscriptionResult:
        """Transcribe *audio* and invoke *on_segment* for each completed segment.

        Implementations should call *on_segment* with each segment's text as
        soon as the model produces it, before the full transcript is assembled.
        Callers can use this for progressive UI updates.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate of *audio* in Hz.
            language: ISO 639-1 code for forced-language decoding, or ``None``.
            on_segment: Callback invoked with each segment text as it is produced.

        Returns:
            :class:`TranscriptionResult` with the complete assembled text.
        """
        ...

    def languages(self) -> list[str]:
        """Return all supported ISO 639-1 language codes."""
        ...

    def benchmark(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Measure mean inference latency in seconds over several runs.

        Args:
            audio: Representative audio sample used for timing.
            sample_rate: Sample rate of *audio* in Hz.

        Returns:
            Mean latency in seconds across benchmark runs.
        """
        ...

    def metadata(self) -> ModelMetadata:
        """Return metadata for the currently loaded model.

        Raises:
            SpeechError: If no model is loaded.
        """
        ...


class ModelCoordinator(Protocol):
    """Owns speech model loading so startup and user-triggered loads never race."""

    @property
    def state(self) -> ModelLoadState:
        """Return the current lifecycle state of the speech model."""
        ...

    @property
    def fallback_from(self) -> str | None:
        """Return the id that failed when the loaded model is its fallback, else ``None``."""
        ...

    def start(
        self,
        model_id: str,
        device: str = "auto",
        *,
        fallback_id: str | None = None,
    ) -> None:
        """Begin background startup work (model, VAD, optional tasks) without blocking.

        When loading *model_id* fails and *fallback_id* is given, the fallback model is loaded
        instead (the persisted setting is never changed).
        """
        ...

    def load_model(
        self,
        model_id: str,
        device: str = "auto",
        *,
        on_loaded: Callable[[], None] | None = None,
    ) -> bool:
        """Load *model_id* synchronously and return ``True`` on success.

        Raises:
            ModelLoadBusyError: If another load is already in progress.
        """
        ...

    def unload_model(self, *, on_unloaded: Callable[[], None] | None = None) -> bool:
        """Unload the current model synchronously; return ``True`` if one was loaded.

        Raises:
            ModelLoadBusyError: If a load or unload is already in progress.
        """
        ...

    def wait_until_ready(self, timeout: float | None = None) -> bool:
        """Block until no load is in flight; return ``False`` if *timeout* elapsed first."""
        ...
