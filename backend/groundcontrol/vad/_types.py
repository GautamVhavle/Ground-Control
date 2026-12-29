"""Shared types for the VAD package.

Defines the :class:`VoiceActivityDetector` Protocol and the
:class:`VadError` exception without importing from ``vad/__init__.py``,
preventing circular imports.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

from groundcontrol.exceptions import GroundControlError

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class VadError(GroundControlError):
    """Raised when a VAD operation fails."""


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class VoiceActivityDetector(Protocol):
    """Detects speech in audio samples."""

    def load(self) -> None:
        """Load the underlying model into memory."""
        ...

    def unload(self) -> None:
        """Release model resources."""
        ...

    def is_loaded(self) -> bool:
        """Return ``True`` when the model is ready to process audio."""
        ...

    def detect(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Return the mean speech probability (0.0-1.0) for *audio*.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate in Hz (must be 16000 for Silero).

        Returns:
            Mean speech probability across all processed chunks.
        """
        ...

    def speech_probabilities(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        """Return per-512-sample-window speech probabilities for 16 kHz *audio*.

        Args:
            audio: Float32 mono audio samples at 16 kHz; zero-padded to a multiple of 512.

        Returns:
            One probability per window, or an empty array for empty input.
        """
        ...

    def filter_speech(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        threshold: float,
    ) -> NDArray[np.float32]:
        """Return only the speech segments of *audio* above *threshold*.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate in Hz (must be 16000 for Silero).
            threshold: Speech probability cutoff.

        Returns:
            Concatenated speech-only samples, or an empty array if none found.
        """
        ...
