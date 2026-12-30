"""Sounddevice-backed device manager.

Enumerates PortAudio input devices via ``sounddevice`` and monitors for
hot-plug changes using a background polling thread.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.audio._types import AudioDevice, AudioError, AudioOutputDevice

if TYPE_CHECKING:
    from collections.abc import Callable

_POLL_INTERVAL_SECONDS = 3.0
_CACHE_TTL_SECONDS = 2.0

# PortAudio keeps process-global state. Device rescans terminate and reinitialize it,
# so every native open, probe, stop, and rescan must be serialized through this lock.
PORTAUDIO_LOCK = threading.RLock()


def _require_sounddevice() -> object:
    """Import and return the sounddevice module or raise :class:`AudioError`."""
    try:
        import sounddevice as sd  # type: ignore[import-untyped]

        return sd
    except ImportError as exc:
        raise AudioError("sounddevice not installed. Run: pip install sounddevice") from exc


# Device names that should be filtered out - they are virtual loopback
# or mapper devices that confuse users.
_HIDDEN_DEVICE_PATTERNS: list[str] = [
    "microsoft sound mapper",
    "primary sound capture driver",
    "stereo mix",
]

_WINDOWS_PREFERRED_HOST_API = "Windows WASAPI"
_MACOS_PREFERRED_HOST_API = "Core Audio"


def _preferred_host_api() -> str:
    """Return the preferred PortAudio host API name for the running platform.

    Windows exposes each physical device once per host API (MME, DirectSound,
    WASAPI, WDM-KS); WASAPI is the modern one. macOS exposes Core Audio, which is
    already deduplicated. Other platforms use every host API without filtering.
    """
    if sys.platform == "win32":
        return _WINDOWS_PREFERRED_HOST_API
    if sys.platform == "darwin":
        return _MACOS_PREFERRED_HOST_API
    return ""


def _rescan_devices() -> None:
    """Force PortAudio to re-enumerate devices.

    This picks up Bluetooth or USB devices connected after the process
    started.  If the private ``_terminate``/``_initialize`` helpers are
    not available we silently skip - the worst case is stale devices.
    """
    sd = _require_sounddevice()
    try:
        terminate = getattr(sd, "_terminate", None)
        initialize = getattr(sd, "_initialize", None)
        if terminate is not None and initialize is not None:
            with PORTAUDIO_LOCK:
                terminate()
                initialize()
    except Exception:  # noqa: S110
        pass  # Best-effort; not all sounddevice versions expose these.


def _query_input_devices(*, rescan: bool = True) -> list[AudioDevice]:
    """Return available audio input devices, preferring the platform host API.

    On Windows, PortAudio exposes every physical device once per host API
    (MME, DirectSound, WASAPI, WDM-KS), so we filter to **Windows WASAPI**.
    On macOS the preferred API is **Core Audio**. If the preferred API
    yields nothing we fall back to all host APIs.

    Virtual loopback / mapper devices are always hidden.

    Args:
        rescan: When ``True`` (the default) force PortAudio to
            re-enumerate devices first.  Set to ``False`` during background
            polling while audio capture is active to avoid terminating the
            active PortAudio stream.
    """
    sd = _require_sounddevice()

    if rescan:
        _rescan_devices()

    try:
        default_info = sd.query_devices(kind="input")  # type: ignore[attr-defined]
        default_name: str = default_info["name"]
        default_hostapi: int = int(default_info["hostapi"])
    except Exception:
        default_name = ""
        default_hostapi = -1

    try:
        all_devices = sd.query_devices()  # type: ignore[attr-defined]
        hostapis = sd.query_hostapis()  # type: ignore[attr-defined]
    except Exception as exc:
        raise AudioError(f"Failed to query audio devices: {exc}") from exc

    # Determine the preferred host API index (if present).
    preferred_host_api = _preferred_host_api()
    preferred_idx: int | None = None
    if preferred_host_api:
        for i, api in enumerate(hostapis):
            if preferred_host_api.lower() in api["name"].lower():
                preferred_idx = i
                break

    def _build_device(idx: int, info: dict) -> AudioDevice | None:  # type: ignore[type-arg]
        """Build an AudioDevice from a raw PortAudio device dict."""
        if info.get("max_input_channels", 0) < 1:
            return None
        name: str = info["name"]
        # Hide Windows virtual / loopback devices.
        name_lower = name.lower()
        if sys.platform == "win32":
            for pattern in _HIDDEN_DEVICE_PATTERNS:
                if pattern in name_lower:
                    return None
        api_index = int(info["hostapi"])
        api_name: str = hostapis[api_index]["name"] if api_index < len(hostapis) else "Unknown"
        is_default = name == default_name and api_index == default_hostapi
        return AudioDevice(
            id=str(idx),
            name=name,
            host_api=api_name,
            is_default=is_default,
            max_input_channels=int(info["max_input_channels"]),
            default_sample_rate=float(info["default_samplerate"]),
        )

    # First pass: preferred-host-API devices.
    preferred_devices: list[AudioDevice] = []
    all_input_devices: list[AudioDevice] = []
    for idx, info in enumerate(all_devices):
        device = _build_device(idx, info)
        if device is None:
            continue
        all_input_devices.append(device)
        if preferred_idx is not None and int(info["hostapi"]) == preferred_idx:
            preferred_devices.append(device)

    # Prefer the platform host API; fall back to everything if it returned nothing.
    devices = preferred_devices if preferred_devices else all_input_devices

    # Ensure at least one device is marked as default.
    if devices and not any(d.is_default for d in devices):
        # Pick the first WASAPI device as default.
        devices = [
            AudioDevice(
                id=devices[0].id,
                name=devices[0].name,
                host_api=devices[0].host_api,
                is_default=True,
                max_input_channels=devices[0].max_input_channels,
                default_sample_rate=devices[0].default_sample_rate,
            ),
            *devices[1:],
        ]

    return devices


def _query_output_devices(*, rescan: bool = True) -> list[AudioOutputDevice]:
    """Return available audio output devices, preferring the platform host API.

    Mirrors :func:`_query_input_devices` but filters for ``max_output_channels > 0``.
    Preferred host API devices (WASAPI on Windows, Core Audio on macOS) come first;
    falls back to all host APIs if none are found. Windows virtual mapper devices
    are hidden.

    Args:
        rescan: When ``True`` (the default) force PortAudio to re-enumerate
            devices first.  Set to ``False`` during background polling while
            audio capture is active.
    """
    sd = _require_sounddevice()

    if rescan:
        _rescan_devices()

    try:
        default_info = sd.query_devices(kind="output")  # type: ignore[attr-defined]
        default_name: str = default_info["name"]
        default_hostapi: int = int(default_info["hostapi"])
    except Exception:
        default_name = ""
        default_hostapi = -1

    try:
        all_devices = sd.query_devices()  # type: ignore[attr-defined]
        hostapis = sd.query_hostapis()  # type: ignore[attr-defined]
    except Exception as exc:
        raise AudioError(f"Failed to query audio devices: {exc}") from exc

    preferred_host_api = _preferred_host_api()
    preferred_idx: int | None = None
    if preferred_host_api:
        for i, api in enumerate(hostapis):
            if preferred_host_api.lower() in api["name"].lower():
                preferred_idx = i
                break

    def _build_output(idx: int, info: dict) -> AudioOutputDevice | None:  # type: ignore[type-arg]
        if info.get("max_output_channels", 0) < 1:
            return None
        name: str = info["name"]
        name_lower = name.lower()
        if sys.platform == "win32":
            for pattern in _HIDDEN_DEVICE_PATTERNS:
                if pattern in name_lower:
                    return None
        api_index = int(info["hostapi"])
        api_name: str = hostapis[api_index]["name"] if api_index < len(hostapis) else "Unknown"
        is_default = name == default_name and api_index == default_hostapi
        return AudioOutputDevice(
            id=str(idx),
            name=name,
            host_api=api_name,
            is_default=is_default,
            max_output_channels=int(info["max_output_channels"]),
            default_sample_rate=float(info["default_samplerate"]),
        )

    preferred_outputs: list[AudioOutputDevice] = []
    all_outputs: list[AudioOutputDevice] = []
    for idx, info in enumerate(all_devices):
        device = _build_output(idx, info)
        if device is None:
            continue
        all_outputs.append(device)
        if preferred_idx is not None and int(info["hostapi"]) == preferred_idx:
            preferred_outputs.append(device)

    outputs = preferred_outputs if preferred_outputs else all_outputs

    if outputs and not any(d.is_default for d in outputs):
        outputs = [
            AudioOutputDevice(
                id=outputs[0].id,
                name=outputs[0].name,
                host_api=outputs[0].host_api,
                is_default=True,
                max_output_channels=outputs[0].max_output_channels,
                default_sample_rate=outputs[0].default_sample_rate,
            ),
            *outputs[1:],
        ]

    return outputs


def resolve_sample_rate(device_id: str | None, requested_rate: int) -> int:
    """Return the best sample rate to use for *device_id*.

    Some devices (e.g. Bluetooth headsets via WASAPI) only support their
    native sample rate and will raise ``Invalid sample rate`` if a different
    rate is requested.  This helper checks the device's
    ``default_samplerate`` and returns it when it differs from
    *requested_rate*, so callers never hardcode 16 kHz against an
    incompatible device.

    The speech engine already handles resampling to 16 kHz internally, so
    using a higher native rate is safe.

    Args:
        device_id: PortAudio device index as a string, or ``None`` for the
            system default.
        requested_rate: The sample rate the caller would prefer (e.g. 16000).

    Returns:
        *requested_rate* if the device supports it, otherwise the device's
        native ``default_samplerate`` cast to ``int``.
    """
    sd = _require_sounddevice()
    device_index: int | None = int(device_id) if device_id is not None else None
    with PORTAUDIO_LOCK:
        try:
            # Probe whether the device accepts the requested rate.
            sd.check_input_settings(  # type: ignore[attr-defined]
                device=device_index,
                channels=1,
                dtype="float32",
                samplerate=requested_rate,
            )
            return requested_rate
        except Exception:
            # Device doesn't support the requested rate - fall back to native.
            try:
                native = int(
                    sd.query_devices(device_index)["default_samplerate"]  # type: ignore[attr-defined]
                )
                logger.info(
                    "Device does not support requested sample rate - using native rate",
                    device_id=device_id,
                    requested=requested_rate,
                    native=native,
                )
                return native
            except Exception:
                return requested_rate


class SounddeviceDeviceManager:
    """Implements :class:`DeviceManager` using ``sounddevice`` and PortAudio.

    Device change detection is performed by a background thread that, every
    :data:`_POLL_INTERVAL_SECONDS` seconds while audio is idle, refreshes the
    device cache (re-initialising PortAudio) and fires registered callbacks
    when the device-ID set changes.  Polls are skipped entirely while audio is
    busy, so an active stream is never disturbed.
    """

    def __init__(
        self,
        is_audio_busy: Callable[[], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
        poll_interval: float = _POLL_INTERVAL_SECONDS,
    ) -> None:
        """Initialise the manager in a stopped state (no monitoring thread)."""
        self._is_audio_busy = is_audio_busy or (lambda: False)
        self._clock = clock
        self._poll_interval = poll_interval
        self._cached_devices: list[AudioDevice] | None = None
        self._cached_at = 0.0
        self._cached_outputs: list[AudioOutputDevice] | None = None
        self._outputs_cached_at = 0.0
        self._last_rescan_at: float | None = None
        self._callbacks: list[Callable[[list[AudioDevice]], None]] = []
        self._monitor_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # DeviceManager protocol
    # ------------------------------------------------------------------

    def list_devices(self) -> list[AudioDevice]:
        """Return all available audio input devices."""
        with self._lock:
            now = self._clock()
            busy = self._is_audio_busy()
            if self._cached_devices is None or (
                not busy and now - self._cached_at >= _CACHE_TTL_SECONDS
            ):
                rescan = not busy and (
                    self._last_rescan_at is None or now - self._last_rescan_at >= _CACHE_TTL_SECONDS
                )
                with PORTAUDIO_LOCK:
                    devices = _query_input_devices(rescan=rescan)
                self._cached_devices = devices
                self._cached_at = now
                if rescan:
                    self._last_rescan_at = now
            return list(self._cached_devices)

    def get_default_device(self) -> AudioDevice | None:
        """Return the current system default input device, or ``None``."""
        devices = self.list_devices()
        for device in devices:
            if device.is_default:
                return device
        return devices[0] if devices else None

    def get_device_by_id(self, device_id: str) -> AudioDevice | None:
        """Return the device with *device_id*, or ``None`` if not found."""
        for device in self.list_devices():
            if device.id == device_id:
                return device
        return None

    def list_output_devices(self) -> list[AudioOutputDevice]:
        """Return cached output devices, rescanning only when audio is idle."""
        with self._lock:
            now = self._clock()
            busy = self._is_audio_busy()
            if self._cached_outputs is None or (
                not busy and now - self._outputs_cached_at >= _CACHE_TTL_SECONDS
            ):
                rescan = not busy and (
                    self._last_rescan_at is None or now - self._last_rescan_at >= _CACHE_TTL_SECONDS
                )
                with PORTAUDIO_LOCK:
                    outputs = _query_output_devices(rescan=rescan)
                self._cached_outputs = outputs
                self._outputs_cached_at = now
                if rescan:
                    self._last_rescan_at = now
            return list(self._cached_outputs)

    def start_monitoring(self, callback: Callable[[list[AudioDevice]], None]) -> None:
        """Register *callback* and start the background polling thread if needed."""
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)
            if self._monitor_thread is None or not self._monitor_thread.is_alive():
                self._stop_event.clear()
                self._monitor_thread = threading.Thread(
                    target=self._poll_loop,
                    name="audio-device-monitor",
                    daemon=True,
                )
                self._monitor_thread.start()
                logger.info("Audio device monitoring started")

    def stop_monitoring(self) -> None:
        """Stop the background polling thread and clear all callbacks."""
        with self._lock:
            self._callbacks.clear()
            self._stop_event.set()
        thread = self._monitor_thread
        if thread is not None:
            # A callback may call stop_monitoring() from the monitor thread itself.
            if thread is not threading.current_thread():
                thread.join(timeout=self._poll_interval * 2)
            self._monitor_thread = None
        logger.info("Audio device monitoring stopped")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _poll_loop(self) -> None:
        """Background thread: poll for device changes and fire callbacks."""
        try:
            previous_ids: set[str] = {d.id for d in self.list_devices()}
        except AudioError:
            logger.warning("sounddevice unavailable - device monitoring inactive")
            return

        while not self._stop_event.wait(timeout=self._poll_interval):
            # PortAudio re-init would kill an active stream; defer until idle.
            if self._is_audio_busy():
                continue
            try:
                current_devices = self.list_devices()
                if self._stop_event.is_set():
                    break
                current_ids = {d.id for d in current_devices}
                if current_ids != previous_ids:
                    logger.info(
                        "Audio device list changed",
                        added=current_ids - previous_ids,
                        removed=previous_ids - current_ids,
                    )
                    previous_ids = current_ids
                    with self._lock:
                        callbacks = list(self._callbacks)
                    for cb in callbacks:
                        try:
                            cb(current_devices)
                        except Exception:
                            logger.exception("Error in device-change callback")
            except AudioError:
                logger.warning("sounddevice error during device poll")
            except Exception:
                logger.exception("Unexpected error in device monitoring loop")
