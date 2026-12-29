"""Output stream factories: the real sounddevice device and a silent real-time sink for tests."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Any, Final

import numpy as np
from loguru import logger

from groundcontrol_voice_worker.player import BLOCK_FRAMES, OutputStreamLike
from groundcontrol_voice_worker.protocol import SAMPLE_RATE

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

_WASAPI_NAME: Final = "Windows WASAPI"


class DeviceError(Exception):
    """Raised when no output stream can be opened on the requested device."""


def _device_arg(device: str | None) -> int | str | None:
    """Map a stored device id (PortAudio index as string, or a name) to a sounddevice argument."""
    if device is None:
        return None
    return int(device) if device.isdigit() else device


def sounddevice_stream_factory(
    device: str | None, render: Callable[[NDArray[np.float32], int], None]
) -> tuple[OutputStreamLike, int]:
    """Open a low-latency mono float32 stream, preferring the model's native 24 kHz.

    Falls back to WASAPI auto-conversion and then to the device's default rate (the player
    resamples) because shared-mode WASAPI devices often reject 24 kHz.

    Raises:
        DeviceError: If the device cannot be opened at any rate.
    """
    import sounddevice as sd

    def callback(outdata: Any, frames: int, _time: Any, status: Any) -> None:
        if status:
            logger.debug("Audio output status", status=str(status))
        render(outdata, frames)

    target = _device_arg(device)
    info: Any = (
        sd.query_devices(target, kind="output")
        if target is not None
        else sd.query_devices(kind="output")
    )
    hostapi_name = str(sd.query_hostapis(int(info["hostapi"]))["name"])
    attempts: list[tuple[int, Any]] = [(SAMPLE_RATE, None)]
    if hostapi_name == _WASAPI_NAME:
        attempts.append((SAMPLE_RATE, sd.WasapiSettings(auto_convert=True)))
    attempts.append((int(info["default_samplerate"]), None))

    last_error: Exception | None = None
    for rate, extra in attempts:
        try:
            stream = sd.OutputStream(
                samplerate=rate,
                channels=1,
                dtype="float32",
                device=target,
                blocksize=BLOCK_FRAMES * rate // SAMPLE_RATE,
                latency="low",
                callback=callback,
                extra_settings=extra,
            )
            stream.start()
        except (sd.PortAudioError, ValueError) as exc:
            last_error = exc
            continue
        return stream, rate
    raise DeviceError(f"cannot open output device {device or 'default'}: {last_error}")


class NullOutputStream:
    """Silent sink that pulls audio at real-time pace on a background thread."""

    def __init__(self, render: Callable[[NDArray[np.float32], int], None]) -> None:
        """Create the sink; :meth:`start` begins pulling blocks."""
        self._render = render
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the pacing thread."""
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="null-audio", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the pacing thread."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def close(self) -> None:
        """Nothing to release."""

    def _run(self) -> None:
        block = np.zeros((BLOCK_FRAMES, 1), dtype=np.float32)
        period = BLOCK_FRAMES / SAMPLE_RATE
        deadline = time.perf_counter()
        while not self._stop.is_set():
            self._render(block, BLOCK_FRAMES)
            deadline += period
            delay = deadline - time.perf_counter()
            if delay > 0:
                time.sleep(delay)


def null_stream_factory(
    _device: str | None, render: Callable[[NDArray[np.float32], int], None]
) -> tuple[OutputStreamLike, int]:
    """Return a started :class:`NullOutputStream` at the protocol sample rate."""
    stream = NullOutputStream(render)
    stream.start()
    return stream, SAMPLE_RATE
