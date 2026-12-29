"""Shared types for the audio package.

Defines data classes, exception types, and Protocol interfaces used across
``_devices.py`` and ``_capture.py`` without creating circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np
    from numpy.typing import NDArray

from groundcontrol.exceptions import GroundControlError

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AudioError(GroundControlError):
    """Raised when an audio operation fails."""


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AudioDevice:
    """Immutable snapshot of a single audio input device.

    Attributes:
        id: Unique string identifier (str of sounddevice integer index).
        name: Human-readable device name.
        host_api: PortAudio host API name (e.g. "Windows WASAPI").
        is_default: True when this is the system default input device.
        max_input_channels: Maximum simultaneous input channels.
        default_sample_rate: Device-advertised native sample rate.
    """

    id: str
    name: str
    host_api: str
    is_default: bool
    max_input_channels: int
    default_sample_rate: float


@dataclass(frozen=True)
class AudioOutputDevice:
    """Immutable snapshot of a single audio output device.

    Attributes:
        id: Unique string identifier (str of sounddevice integer index).
        name: Human-readable device name.
        host_api: PortAudio host API name (e.g. "Windows WASAPI").
        is_default: True when this is the system default output device.
        max_output_channels: Maximum simultaneous output channels.
        default_sample_rate: Device-advertised native sample rate.
    """

    id: str
    name: str
    host_api: str
    is_default: bool
    max_output_channels: int
    default_sample_rate: float


@dataclass
class AudioBuffer:
    """A contiguous block of captured audio samples.

    Attributes:
        data: Float32 audio samples shaped ``(n_samples,)`` or
            ``(n_samples, n_channels)``.
        sample_rate: Sample rate in Hz.
        duration_seconds: Duration of the buffer in seconds.
    """

    data: NDArray[np.float32]
    sample_rate: int
    duration_seconds: float


# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------


@runtime_checkable
class DeviceManager(Protocol):
    """Enumerates audio input devices and monitors for changes."""

    def list_devices(self) -> list[AudioDevice]:
        """Return all available audio input devices."""
        ...

    def get_default_device(self) -> AudioDevice | None:
        """Return the current system default input device, or ``None``."""
        ...

    def get_device_by_id(self, device_id: str) -> AudioDevice | None:
        """Return the device with the given *device_id*, or ``None``."""
        ...

    def start_monitoring(self, callback: Callable[[list[AudioDevice]], None]) -> None:
        """Start background monitoring; call *callback* on device-list change."""
        ...

    def stop_monitoring(self) -> None:
        """Stop background monitoring."""
        ...


@runtime_checkable
class AudioCaptureEngine(Protocol):
    """Records audio from an input device into an in-memory buffer."""

    def start(
        self,
        device_id: str | None = None,
        sample_rate: int = 16000,
        gain: float = 1.0,
    ) -> None:
        """Begin recording.

        Args:
            device_id: Device to record from; ``None`` uses the system default.
            sample_rate: Target capture sample rate in Hz.
            gain: Linear gain multiplier applied to each captured sample.
        """
        ...

    def stop(self) -> None:
        """Stop recording."""
        ...

    def is_recording(self) -> bool:
        """Return ``True`` while a recording is active."""
        ...

    def drain(self) -> AudioBuffer:
        """Consume and return all accumulated audio data, clearing the buffer."""
        ...

    def handle_device_change(self, available_devices: list[AudioDevice]) -> None:
        """Called when the device list changes; auto-fallback to default if needed."""
        ...

    def register_chunk_callback(
        self,
        callback: Callable[[NDArray[np.float32], int], None],
    ) -> None:
        """Register *callback* to be called with each captured audio chunk.

        Args:
            callback: Called with ``(chunk, sample_rate)`` after each capture
                callback from sounddevice.
        """
        ...

    def unregister_chunk_callback(
        self,
        callback: Callable[[NDArray[np.float32], int], None],
    ) -> None:
        """Remove a previously registered chunk callback."""
        ...

    @property
    def device_id(self) -> str | None:
        """Active device ID, or ``None`` when using the system default."""
        ...

    @property
    def sample_rate(self) -> int:
        """Active capture sample rate in Hz."""
        ...
