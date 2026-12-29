"""Voice activity detection (VAD).

Exported symbols
----------------
- :class:`VoiceActivityDetector` - Protocol for VAD implementations
- :class:`VadError` - domain exception for VAD failures
- :func:`get_vad` - singleton accessor
- :func:`set_vad` - singleton injector (used in tests / bootstrap)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from groundcontrol.vad._types import VadError, VoiceActivityDetector

if TYPE_CHECKING:
    from groundcontrol.config.settings import Settings

WHISPER_MODE_VAD_THRESHOLD: Final[float] = 0.15

_vad: VoiceActivityDetector | None = None


def effective_vad_threshold(cfg: Settings) -> float:
    """Return the speech threshold, lowered for whisper mode."""
    return WHISPER_MODE_VAD_THRESHOLD if cfg.audio.whisper_mode else cfg.speech.vad_sensitivity


def get_vad() -> VoiceActivityDetector:
    """Return the application-scoped :class:`VoiceActivityDetector` instance.

    Creates a :class:`~groundcontrol.vad._silero.SileroVoiceActivityDetector`
    (faster-whisper ONNX backend, no torch) on first call.
    """
    global _vad
    if _vad is None:
        from groundcontrol.vad._silero import SileroVoiceActivityDetector

        _vad = SileroVoiceActivityDetector()
    return _vad


def set_vad(detector: VoiceActivityDetector) -> None:
    """Replace the singleton :class:`VoiceActivityDetector` (tests and bootstrap only)."""
    global _vad
    _vad = detector


__all__ = [
    "WHISPER_MODE_VAD_THRESHOLD",
    "VadError",
    "VoiceActivityDetector",
    "effective_vad_threshold",
    "get_vad",
    "set_vad",
]
