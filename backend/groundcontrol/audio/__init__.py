"""Audio capture and device management.

Exported symbols
----------------
- :class:`AudioDevice` - immutable snapshot of an input device
- :class:`AudioOutputDevice` - immutable snapshot of an output device
- :class:`AudioBuffer` - block of captured PCM samples
- :class:`AudioError` - domain exception for audio failures
- :class:`DeviceManager` - Protocol for device enumeration / monitoring
- :class:`AudioCaptureEngine` - Protocol for audio capture
- :func:`get_device_manager` - singleton accessor
- :func:`set_device_manager` - singleton injector (used in tests / bootstrap)
- :func:`get_capture_engine` - singleton accessor
- :func:`set_capture_engine` - singleton injector (used in tests / bootstrap)
- :func:`resolve_sample_rate` - pick the best sample rate for a device
- :func:`resample` - shared anti-aliased mono sample-rate conversion
- :func:`list_output_devices` - enumerate WASAPI output devices
"""

from __future__ import annotations

from groundcontrol.audio._devices import SounddeviceDeviceManager
from groundcontrol.audio._devices import resolve_sample_rate as resolve_sample_rate
from groundcontrol.audio._resample import resample as resample
from groundcontrol.audio._types import (
    AudioBuffer,
    AudioCaptureEngine,
    AudioDevice,
    AudioError,
    AudioOutputDevice,
    DeviceManager,
)

__all__ = [
    "AudioBuffer",
    "AudioCaptureEngine",
    "AudioDevice",
    "AudioError",
    "AudioOutputDevice",
    "DeviceManager",
    "get_capture_engine",
    "get_device_manager",
    "list_output_devices",
    "resample",
    "resolve_sample_rate",
    "set_capture_engine",
    "set_device_manager",
]

# ---------------------------------------------------------------------------
# Singletons
# ---------------------------------------------------------------------------

_device_manager: DeviceManager | None = None
_capture_engine: AudioCaptureEngine | None = None


def _audio_busy() -> bool:
    """Keep PortAudio rescans away from active and briefly warm input streams."""
    engine = get_capture_engine()
    if engine.is_recording():
        return True
    has_open_stream = getattr(engine, "has_open_stream", None)
    return bool(callable(has_open_stream) and has_open_stream())


def get_device_manager() -> DeviceManager:
    """Return the application-scoped :class:`DeviceManager` instance.

    Creates a :class:`~groundcontrol.audio._devices.SounddeviceDeviceManager`
    on first call.
    """
    global _device_manager
    if _device_manager is None:
        _device_manager = SounddeviceDeviceManager(is_audio_busy=_audio_busy)
    return _device_manager


def set_device_manager(manager: DeviceManager) -> None:
    """Replace the singleton :class:`DeviceManager` (tests and bootstrap only)."""
    global _device_manager
    _device_manager = manager


def get_capture_engine() -> AudioCaptureEngine:
    """Return the application-scoped :class:`AudioCaptureEngine` instance.

    Creates a :class:`~groundcontrol.audio._capture.SounddeviceCaptureEngine`
    on first call.
    """
    global _capture_engine
    if _capture_engine is None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        _capture_engine = SounddeviceCaptureEngine()
    return _capture_engine


def set_capture_engine(engine: AudioCaptureEngine) -> None:
    """Replace the singleton :class:`AudioCaptureEngine` (tests and bootstrap only)."""
    global _capture_engine
    _capture_engine = engine


def list_output_devices() -> list[AudioOutputDevice]:
    """Return all available audio output devices (WASAPI-preferred).

    Used by the audio settings API to populate the speaker selector.
    """
    manager = get_device_manager()
    if isinstance(manager, SounddeviceDeviceManager):
        return manager.list_output_devices()
    return _get_output_manager().list_output_devices()


_output_manager: SounddeviceDeviceManager | None = None


def _get_output_manager() -> SounddeviceDeviceManager:
    """Keep output enumeration independent of an injected input-only manager."""
    global _output_manager
    if _output_manager is None:
        _output_manager = SounddeviceDeviceManager(is_audio_busy=_audio_busy)
    return _output_manager


__all__ = [
    "AudioBuffer",
    "AudioCaptureEngine",
    "AudioDevice",
    "AudioError",
    "DeviceManager",
    "get_capture_engine",
    "get_device_manager",
    "list_output_devices",
    "resample",
    "set_capture_engine",
    "set_device_manager",
]
