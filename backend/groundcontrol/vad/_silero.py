"""Silero VAD implementation.

Runs the Silero VAD ONNX model bundled with ``faster-whisper`` through
``onnxruntime``, so there is no torch or ``silero-vad`` dependency.  The model
consumes 16 kHz float32 audio in fixed 512-sample windows; inputs are
zero-padded to a multiple of 512.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import numpy as np
from loguru import logger

from groundcontrol.vad._types import VadError

if TYPE_CHECKING:
    from types import ModuleType

    from numpy.typing import NDArray

_WINDOW_SIZE: Final[int] = 512
_SUPPORTED_RATES: Final[tuple[int, ...]] = (16000,)
_MIN_SILENCE_DURATION_MS: Final[int] = 300
_SPEECH_PAD_MS: Final[int] = 200
_MIN_SPEECH_DURATION_MS: Final[int] = 100


def _require_backend() -> ModuleType:
    """Import and return ``faster_whisper.vad`` or raise :class:`VadError`."""
    try:
        from faster_whisper import vad as fw_vad
    except ImportError as exc:
        raise VadError("faster-whisper not installed. Run: pip install faster-whisper") from exc
    return fw_vad


def _check_sample_rate(sample_rate: int) -> None:
    """Raise :class:`VadError` unless *sample_rate* is supported."""
    if sample_rate not in _SUPPORTED_RATES:
        raise VadError(
            f"Unsupported sample rate {sample_rate} Hz. Silero VAD supports: {_SUPPORTED_RATES}"
        )


def _pad_to_window(audio: NDArray[np.float32]) -> NDArray[np.float32]:
    """Zero-pad *audio* so its length is a multiple of the model window size."""
    remainder = len(audio) % _WINDOW_SIZE
    if remainder == 0:
        return audio
    return np.pad(audio, (0, _WINDOW_SIZE - remainder))


class SileroVoiceActivityDetector:
    """Implements :class:`VoiceActivityDetector` using the Silero VAD ONNX model.

    Call :meth:`load` explicitly for eager loading; :meth:`detect`,
    :meth:`filter_speech` and :meth:`speech_probabilities` load lazily.
    """

    def __init__(self) -> None:
        """Initialise in an unloaded state."""
        self._model: object | None = None

    # ------------------------------------------------------------------
    # VoiceActivityDetector protocol
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load the Silero VAD model (cached process-wide by faster-whisper).

        Raises:
            :class:`VadError`: If faster-whisper is not installed or loading fails.
        """
        if self._model is not None:
            return
        fw_vad = _require_backend()
        try:
            self._model = fw_vad.get_vad_model()
        except Exception as exc:
            logger.exception("Failed to load Silero VAD model")
            raise VadError(f"Failed to load Silero VAD model: {exc}") from exc
        logger.info("Silero VAD (ONNX) loaded")

    def unload(self) -> None:
        """Drop this instance's model reference (the shared ~2 MB cache is kept)."""
        self._model = None
        logger.info("Silero VAD model unloaded")

    def is_loaded(self) -> bool:
        """Return ``True`` when the model is ready to process audio."""
        return self._model is not None

    def speech_probabilities(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        """Return the per-512-sample-window speech probabilities for 16 kHz *audio*.

        Audio is zero-padded to a multiple of 512 samples.  The model state is
        reset on every call.

        Args:
            audio: Float32 mono audio samples at 16 kHz.

        Returns:
            One probability per window, or an empty array for empty input.

        Raises:
            :class:`VadError`: If the model cannot be loaded or inference fails.
        """
        if len(audio) == 0:
            return np.empty(0, dtype=np.float32)
        if not self.is_loaded():
            self.load()

        padded = _pad_to_window(np.asarray(audio, dtype=np.float32))
        try:
            probs = np.asarray(self._model(padded))  # type: ignore[operator]
        except Exception as exc:
            logger.exception("VAD inference failed")
            raise VadError(f"VAD inference failed: {exc}") from exc
        return probs.reshape(-1).astype(np.float32, copy=False)

    def detect(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Return the mean speech probability across all 512-sample windows.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate in Hz; must be 16000.

        Returns:
            Mean speech probability (0.0-1.0); ``0.0`` for empty input.

        Raises:
            :class:`VadError`: If the sample rate is unsupported or inference fails.
        """
        _check_sample_rate(sample_rate)
        probs = self.speech_probabilities(audio)
        if probs.size == 0:
            return 0.0
        return float(probs.mean())

    def filter_speech(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        threshold: float,
    ) -> NDArray[np.float32]:
        """Return only the speech segments of *audio* above *threshold*.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate in Hz; must be 16000.
            threshold: Speech probability cutoff.

        Returns:
            Concatenated, padded speech-only samples, or an empty array if none found.

        Raises:
            :class:`VadError`: If the sample rate is unsupported or inference fails.
        """
        _check_sample_rate(sample_rate)
        if len(audio) == 0:
            return np.empty(0, dtype=np.float32)
        if not self.is_loaded():
            self.load()

        fw_vad = _require_backend()
        options = fw_vad.VadOptions(
            threshold=threshold,
            min_speech_duration_ms=_MIN_SPEECH_DURATION_MS,
            min_silence_duration_ms=_MIN_SILENCE_DURATION_MS,
            speech_pad_ms=_SPEECH_PAD_MS,
        )
        try:
            stamps = fw_vad.get_speech_timestamps(audio, options, sampling_rate=sample_rate)
        except Exception as exc:
            logger.exception("VAD filter_speech failed")
            raise VadError(f"VAD filter_speech failed: {exc}") from exc

        if not stamps:
            return np.empty(0, dtype=np.float32)
        return np.concatenate([audio[s["start"] : s["end"]] for s in stamps]).astype(
            np.float32, copy=False
        )
