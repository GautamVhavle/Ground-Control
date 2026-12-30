"""Sounddevice-backed audio capture engine.

Captures PCM audio at 16 kHz (or a caller-specified rate) into a thread-safe
deque, applying a linear gain multiplier.  Registered chunk callbacks are
invoked synchronously in the PortAudio callback thread - keep them fast.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, Final

import numpy as np
from loguru import logger

from groundcontrol.audio._types import AudioBuffer, AudioDevice, AudioError

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

_STATUS_LOG_INTERVAL_S: Final[float] = 1.0
# PortAudio close occasionally wedges on macOS. The captured PCM is already in our
# buffer, so do not hold the release-to-paste path hostage to a native close call.
_STREAM_CLOSE_TIMEOUT_S: Final[float] = 0.25


def _require_sounddevice() -> object:
    """Import and return the sounddevice module or raise :class:`AudioError`."""
    try:
        import sounddevice as sd  # type: ignore[import-untyped]

        return sd
    except ImportError as exc:
        raise AudioError("sounddevice not installed. Run: pip install sounddevice") from exc


class SounddeviceCaptureEngine:
    """Implements :class:`AudioCaptureEngine` using ``sounddevice``.

    Audio is captured on a PortAudio callback thread and accumulated in a
    :class:`~collections.deque`.  Callers drain accumulated data with
    :meth:`drain`.  Chunk callbacks are called on the PortAudio thread.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Initialise in a stopped state.

        Args:
            clock: Monotonic time source in seconds, used to rate-limit status logs.
        """
        self._clock = clock
        self._status_last_logged: float | None = None
        self._status_suppressed: int = 0
        self._stream: object | None = None
        self._device_id: str | None = None
        self._sample_rate: int = 16000
        self._gain: float = 1.0
        self._buffer: deque[NDArray[np.float32]] = deque()
        self._lock = threading.Lock()
        self._chunk_callbacks: list[Callable[[NDArray[np.float32], int], None]] = []

    # ------------------------------------------------------------------
    # AudioCaptureEngine protocol
    # ------------------------------------------------------------------

    @property
    def device_id(self) -> str | None:
        """Active device ID or ``None`` for the system default."""
        return self._device_id

    @property
    def sample_rate(self) -> int:
        """Active capture sample rate in Hz."""
        return self._sample_rate

    def start(
        self,
        device_id: str | None = None,
        sample_rate: int = 16000,
        gain: float = 1.0,
    ) -> None:
        """Open the PortAudio input stream and begin recording.

        Args:
            device_id: Device to record from; ``None`` uses the system default.
            sample_rate: Target capture sample rate in Hz.
            gain: Linear gain multiplier applied to each captured sample.

        Raises:
            :class:`AudioError`: If sounddevice is not installed or if the
                stream cannot be opened.
        """
        sd = _require_sounddevice()
        self._status_last_logged = None
        self._status_suppressed = 0
        if self.is_recording():
            logger.warning("start() called while already recording - ignoring")
            return

        self._device_id = device_id
        self._sample_rate = sample_rate
        self._gain = gain
        with self._lock:
            self._buffer.clear()

        device_index: int | None = None
        if device_id is not None:
            try:
                device_index = int(device_id)
            except ValueError as exc:
                raise AudioError(f"Invalid device_id: {device_id!r}") from exc

        # PortAudio transient errors occur on Windows when a Bluetooth device is
        # mid-profile-switch (A2DP ↔ HFP) or temporarily unavailable:
        #   -9999  Unanticipated host error (WdmSyncIoctl)
        #   -9992  Insufficient memory (device reported unavailable by OS)
        # The device typically recovers within ~2 s.  Retry with backoff.
        _PA_TRANSIENT = {-9999, -9992}  # noqa: N806
        _retries = 3
        _delay = 0.5  # seconds between attempts
        last_exc: Exception | None = None

        for attempt in range(_retries):
            try:
                self._stream = sd.InputStream(  # type: ignore[attr-defined]
                    device=device_index,
                    samplerate=sample_rate,
                    channels=1,
                    dtype="float32",
                    callback=self._audio_callback,
                )
                self._stream.start()  # type: ignore[union-attr]
                logger.info(
                    "Audio capture started",
                    device_id=device_id,
                    sample_rate=sample_rate,
                    gain=gain,
                )
                return  # success
            except Exception as exc:
                self._stream = None
                last_exc = exc
                exc_str = str(exc)
                is_transient = any(str(code) in exc_str for code in _PA_TRANSIENT)
                if is_transient and attempt < _retries - 1:
                    logger.warning(
                        "PortAudio transient error - retrying",
                        attempt=attempt + 1,
                        delay_s=_delay,
                        error=exc_str,
                    )
                    time.sleep(_delay)
                    _delay *= 2  # exponential backoff: 0.5 → 1.0 → 2.0 s
                else:
                    break

        raise AudioError(f"Failed to open audio stream: {last_exc}") from last_exc

    def stop(self) -> None:
        """Stop recording and close the PortAudio stream without blocking the caller.

        PortAudio can occasionally wedge inside both ``stop`` and ``abort`` on macOS.
        Detach the stream first, run the blocking close on a daemon worker, and make
        the abort escape hatch asynchronous too. The controller can then publish the
        stopped state and transcribe the buffer that was already captured.
        """
        stream = self._stream
        if stream is None:
            return
        self._stream = None
        stopped = threading.Event()

        def _stop_and_close() -> None:
            try:
                stream.stop()  # type: ignore[union-attr]
                stream.close()  # type: ignore[union-attr]
            except Exception as exc:
                logger.error("Error closing audio stream", error=str(exc))
            finally:
                stopped.set()

        worker = threading.Thread(target=_stop_and_close, name="audio-capture-stop", daemon=True)
        worker.start()
        if not stopped.wait(timeout=_STREAM_CLOSE_TIMEOUT_S):
            logger.warning("Audio stream stop timed out; aborting capture stream")
            abort = getattr(stream, "abort", None)
            if callable(abort):

                def _abort() -> None:
                    try:
                        abort()
                    except Exception:
                        logger.exception("Error aborting audio stream")

                threading.Thread(
                    target=_abort,
                    name="audio-capture-abort",
                    daemon=True,
                ).start()
            # Never wait indefinitely for abort either. Both native calls have daemon
            # workers, while the logical capture state is already stopped.
            stopped.wait(timeout=0.05)
        logger.info("Audio capture stopped")

    def is_recording(self) -> bool:
        """Return ``True`` while a recording stream is open and active."""
        return self._stream is not None

    def drain(self) -> AudioBuffer:
        """Consume all accumulated audio and return it as an :class:`AudioBuffer`.

        The internal buffer is cleared.  Returns an empty buffer when nothing
        has been captured yet.
        """
        with self._lock:
            chunks = list(self._buffer)
            self._buffer.clear()

        data = np.concatenate(chunks, axis=0) if chunks else np.empty(0, dtype=np.float32)

        duration = len(data) / self._sample_rate if self._sample_rate > 0 else 0.0
        return AudioBuffer(data=data, sample_rate=self._sample_rate, duration_seconds=duration)

    def handle_device_change(self, available_devices: list[AudioDevice]) -> None:
        """React to a device-list change; fall back to default if active device removed.

        Args:
            available_devices: Current list of available input devices.
        """
        if not self.is_recording() or self._device_id is None:
            return

        available_ids = {d.id for d in available_devices}
        if self._device_id not in available_ids:
            logger.warning(
                "Active recording device removed - falling back to system default",
                removed_device_id=self._device_id,
            )
            self.stop()
            try:
                self.start(device_id=None, sample_rate=self._sample_rate, gain=self._gain)
            except AudioError:
                logger.exception("Failed to restart capture on default device after device removal")

    def register_chunk_callback(
        self,
        callback: Callable[[NDArray[np.float32], int], None],
    ) -> None:
        """Register *callback* to receive each captured audio chunk."""
        with self._lock:
            if callback not in self._chunk_callbacks:
                self._chunk_callbacks.append(callback)

    def unregister_chunk_callback(
        self,
        callback: Callable[[NDArray[np.float32], int], None],
    ) -> None:
        """Remove a previously registered chunk callback."""
        with self._lock, contextlib.suppress(ValueError):
            self._chunk_callbacks.remove(callback)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _audio_callback(
        self,
        indata: NDArray[np.float32],
        frames: int,  # noqa: ARG002
        time_info: object,  # noqa: ARG002
        status: object,
    ) -> None:
        """PortAudio callback - runs on a dedicated thread managed by sounddevice."""
        if status:
            self._log_status(status)

        # PortAudio reuses indata, so the chunk must own its memory. The buffer and all
        # callbacks share this one array: treat it as read-only.
        mono = indata[:, 0]
        gain = self._gain
        chunk: NDArray[np.float32] = (
            mono.copy() if gain == 1.0 else np.multiply(mono, gain, dtype=np.float32)
        )

        with self._lock:
            self._buffer.append(chunk)
            callbacks = list(self._chunk_callbacks)

        for cb in callbacks:
            try:
                cb(chunk, self._sample_rate)
            except Exception:
                logger.exception("Error in audio chunk callback")

    def _log_status(self, status: object) -> None:
        """Log a PortAudio status at most once per interval, counting suppressed repeats."""
        now = self._clock()
        last = self._status_last_logged
        if last is not None and now - last < _STATUS_LOG_INTERVAL_S:
            self._status_suppressed += 1
            return
        logger.debug(
            "sounddevice status",
            status=str(status),
            suppressed=self._status_suppressed,
        )
        self._status_last_logged = now
        self._status_suppressed = 0
