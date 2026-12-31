"""Sounddevice-backed audio capture engine.

Captures PCM audio at 16 kHz (or a caller-specified rate) into a thread-safe
deque, applying a linear gain multiplier.  Registered chunk callbacks are
invoked synchronously in the PortAudio callback thread - keep them fast.
"""

from __future__ import annotations

import contextlib
import threading
import time
import weakref
from collections import deque
from typing import TYPE_CHECKING, Final

import numpy as np
from loguru import logger

from groundcontrol.audio._devices import PORTAUDIO_LOCK
from groundcontrol.audio._types import AudioBuffer, AudioDevice, AudioError

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

_STATUS_LOG_INTERVAL_S: Final[float] = 1.0
# PortAudio close occasionally wedges on macOS. The captured PCM is already in our
# buffer, so do not hold the release-to-paste path hostage to a native close call.
_STREAM_CLOSE_TIMEOUT_S: Final[float] = 0.75
_CALLBACK_STALL_TIMEOUT_S: Final[float] = 0.75
_WATCHDOG_TICK_S: Final[float] = 0.1
_RECOVERY_ATTEMPTS: Final[int] = 3
_RECOVERY_RETRY_DELAY_S: Final[float] = 0.1
_PORTAUDIO_RETRY_DELAY_S: Final[float] = 0.15
_PORTAUDIO_RETRY_SLOW_DELAY_S: Final[float] = 0.5
_PORTAUDIO_RETRYABLE: Final[tuple[str, ...]] = (
    "-9999",  # Unanticipated host error
    "-9992",  # Device reported unavailable by the OS
    "Error querying device -1",  # macOS: default input vanished during a device rescan
    "device unavailable",
)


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
        self._active: bool = False
        self._native_ops: int = 0
        self._stream_lock = threading.RLock()
        self._device_id: str | None = None
        self._sample_rate: int = 16000
        self._gain: float = 1.0
        self._buffer: deque[NDArray[np.float32]] = deque()
        self._lock = threading.Lock()
        self._chunk_callbacks: list[Callable[[NDArray[np.float32], int], None]] = []
        self._generation: int = 0
        self._session: int = 0
        self._last_callback_at: float | None = None
        self._watchdog_stop: threading.Event | None = None
        self._recovering: bool = False
        self._recovery_count: int = 0
        self._device_index: int | None = None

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

    @property
    def recovery_count(self) -> int:
        """Number of stream recoveries completed during the current recording."""
        return self._recovery_count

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
        device_index: int | None = None
        if device_id is not None:
            try:
                device_index = int(device_id)
            except ValueError as exc:
                raise AudioError(f"Invalid device_id: {device_id!r}") from exc

        sd = _require_sounddevice()
        watchdog_session: int | None = None
        with self._stream_lock:
            if self._active:
                logger.warning("start() called while already recording - ignoring")
                return

            self._status_last_logged = None
            self._status_suppressed = 0
            self._generation += 1
            generation = self._generation
            self._session += 1
            session = self._session
            self._last_callback_at = self._clock()
            self._recovering = False
            self._recovery_count = 0
            self._device_id = device_id
            self._device_index = device_index
            self._sample_rate = sample_rate
            self._gain = gain
            with self._lock:
                self._buffer.clear()

            callback = self._callback_for_generation(generation)

            with PORTAUDIO_LOCK:
                last_exc: Exception | None = None
                delay = _PORTAUDIO_RETRY_DELAY_S
                for attempt in range(3):
                    candidate: object | None = None
                    try:
                        candidate = sd.InputStream(  # type: ignore[attr-defined]
                            device=device_index,
                            samplerate=sample_rate,
                            channels=1,
                            dtype="float32",
                            callback=callback,
                        )
                        candidate.start()  # type: ignore[union-attr]
                        self._stream = candidate
                        self._active = True
                        self._last_callback_at = self._clock()
                        watchdog_session = session
                        logger.info(
                            "Audio capture started",
                            device_id=device_id,
                            sample_rate=sample_rate,
                            gain=gain,
                        )
                        return
                    except Exception as exc:
                        if candidate is not None:
                            self._close_native_stream(candidate)
                        last_exc = exc
                        exc_str = str(exc)
                        retryable = any(marker in exc_str for marker in _PORTAUDIO_RETRYABLE)
                        if retryable and attempt < 2:
                            retry_delay = (
                                _PORTAUDIO_RETRY_SLOW_DELAY_S
                                if "-9999" in exc_str or "-9992" in exc_str
                                else delay
                            )
                            logger.warning(
                                "PortAudio transient error - retrying",
                                attempt=attempt + 1,
                                delay_s=retry_delay,
                                error=exc_str,
                            )
                            time.sleep(retry_delay)
                            delay *= 2
                        else:
                            break

                self._active = False
                self._stream = None
                raise AudioError(f"Failed to open audio stream: {last_exc}") from last_exc

        if watchdog_session is not None:
            self._start_watchdog(watchdog_session)

    def stop(self) -> None:
        """Stop recording and close the PortAudio stream without blocking the caller.

        PortAudio can occasionally wedge inside both ``stop`` and ``abort`` on macOS.
        Detach the stream first, run the blocking close on a daemon worker, and make
        the abort escape hatch asynchronous too. The controller can then publish the
        stopped state and transcribe the buffer that was already captured.
        """
        with self._stream_lock:
            if not self._active:
                return
            stream = self._stream
            self._active = False
            self._stream = None
            self._generation += 1
            self._session += 1
            self._recovering = False
            watchdog_stop = self._watchdog_stop
            self._watchdog_stop = None
            if stream is not None:
                self._native_ops += 1

        if watchdog_stop is not None:
            watchdog_stop.set()
        if stream is None:
            logger.info("Audio capture stopped")
            return

        stopped = threading.Event()

        def _stop_stream() -> None:
            try:
                stream.stop()  # type: ignore[union-attr]
            except Exception as exc:
                logger.error("Error stopping audio stream", error=str(exc))
            finally:
                with self._stream_lock:
                    self._native_ops = max(0, self._native_ops - 1)
                stopped.set()

        worker = threading.Thread(target=_stop_stream, name="audio-capture-stop", daemon=True)
        worker.start()
        if not stopped.wait(timeout=_STREAM_CLOSE_TIMEOUT_S):
            logger.warning("Audio stream stop timed out; aborting capture stream")
            abort = getattr(stream, "abort", None)
            if callable(abort):

                def _abort_and_close() -> None:
                    try:
                        abort()
                        self._close_native_stream(stream)
                    except Exception:
                        logger.exception("Error aborting audio stream")

                threading.Thread(
                    target=_abort_and_close,
                    name="audio-capture-abort",
                    daemon=True,
                ).start()
            stopped.wait(timeout=0.05)
        else:
            self._close_native_stream(stream)
        logger.info("Audio capture stopped")

    def is_recording(self) -> bool:
        """Return ``True`` while a recording stream is open and active."""
        return self._active

    def has_open_stream(self) -> bool:
        """Return ``True`` while a native stream is active or being closed."""
        with self._stream_lock:
            return self._stream is not None or self._native_ops > 0 or self._recovering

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
        if not self.is_recording():
            return

        if self._device_id is None:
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

    def close(self) -> None:
        """Stop capture when still active."""
        if self.is_recording():
            self.stop()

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

    def _callback_for_generation(self, generation: int) -> Callable[..., None]:
        """Bind a PortAudio callback to one stream generation."""

        def callback(
            indata: NDArray[np.float32],
            frames: int,
            time_info: object,
            status: object,
        ) -> None:
            self._audio_callback(indata, frames, time_info, status, generation)

        return callback

    def _start_watchdog(self, session: int) -> None:
        """Watch one recording session for stalled PortAudio callbacks."""
        stop = threading.Event()
        with self._stream_lock:
            if self._session != session or not self._active:
                return
            previous = self._watchdog_stop
            self._watchdog_stop = stop
        if previous is not None:
            previous.set()

        engine_ref = weakref.ref(self)

        def watch() -> None:
            while not stop.wait(_WATCHDOG_TICK_S):
                engine = engine_ref()
                if engine is None:
                    return
                if engine._session != session or not engine._active:  # noqa: SLF001
                    return
                engine._check_callback_liveness()  # noqa: SLF001

        threading.Thread(target=watch, name="audio-capture-watchdog", daemon=True).start()

    def _check_callback_liveness(self, now: float | None = None) -> bool:
        """Start one bounded recovery when callbacks have been silent too long."""
        with self._stream_lock:
            if not self._active or self._recovering or self._last_callback_at is None:
                return False
            current = self._clock() if now is None else now
            stalled_for = current - self._last_callback_at
            if stalled_for < _CALLBACK_STALL_TIMEOUT_S:
                return False

            stalled_stream = self._stream
            self._stream = None
            self._generation += 1
            recovery_generation = self._generation
            session = self._session
            self._recovering = True
            self._last_callback_at = self._clock()
            device_index = self._device_index
            sample_rate = self._sample_rate

        logger.warning(
            "Audio capture callbacks stalled - recovering stream",
            stalled_ms=round(stalled_for * 1000),
            generation=recovery_generation,
        )
        if stalled_stream is not None:
            self._retire_stream_async(stalled_stream)
        threading.Thread(
            target=self._recover_stream,
            args=(session, recovery_generation, device_index, sample_rate),
            name="audio-capture-recovery",
            daemon=True,
        ).start()
        return True

    def _recover_stream(
        self,
        session: int,
        generation: int,
        device_index: int | None,
        sample_rate: int,
    ) -> None:
        """Open a replacement stream for the same recording session."""
        last_error: Exception | None = None
        for attempt in range(1, _RECOVERY_ATTEMPTS + 1):
            candidate: object | None = None
            try:
                sd = _require_sounddevice()
                callback = self._callback_for_generation(generation)
                with PORTAUDIO_LOCK:
                    candidate = sd.InputStream(  # type: ignore[attr-defined]
                        device=device_index,
                        samplerate=sample_rate,
                        channels=1,
                        dtype="float32",
                        callback=callback,
                    )
                    candidate.start()  # type: ignore[union-attr]

                with self._stream_lock:
                    stale = (
                        not self._active
                        or self._session != session
                        or self._generation != generation
                    )
                    if not stale:
                        self._stream = candidate
                        self._recovering = False
                        self._last_callback_at = self._clock()
                        self._recovery_count += 1
                        recovered = self._recovery_count
                    else:
                        recovered = 0
                if stale:
                    self._retire_stream_async(candidate)
                    return
                logger.info(
                    "Audio capture stream recovered",
                    attempt=attempt,
                    recovery_count=recovered,
                )
                return
            except Exception as exc:
                last_error = exc
                if candidate is not None:
                    self._retire_stream_async(candidate)
                if attempt < _RECOVERY_ATTEMPTS:
                    time.sleep(_RECOVERY_RETRY_DELAY_S * attempt)

        with self._stream_lock:
            if self._session == session and self._generation == generation:
                self._recovering = False
                self._last_callback_at = self._clock()
        logger.error(
            "Audio capture stream recovery failed; retaining captured audio",
            attempts=_RECOVERY_ATTEMPTS,
            error=str(last_error),
        )

    @staticmethod
    def _retire_stream_async(stream: object) -> None:
        """Abort and close a detached stream without blocking capture or stop."""

        def retire() -> None:
            abort = getattr(stream, "abort", None)
            if callable(abort):
                try:
                    abort()
                except Exception as exc:
                    logger.debug("Error aborting stalled audio stream", error=str(exc))
            try:
                stream.close()  # type: ignore[union-attr]
            except Exception as exc:
                logger.debug("Error closing stalled audio stream", error=str(exc))

        threading.Thread(target=retire, name="audio-capture-retire", daemon=True).start()

    def _close_native_stream(self, stream: object) -> None:
        with self._stream_lock:
            self._native_ops += 1
        try:
            stream.close()  # type: ignore[union-attr]
        except Exception as exc:
            logger.debug("Error closing audio stream", error=str(exc))
        finally:
            with self._stream_lock:
                self._native_ops = max(0, self._native_ops - 1)

    def _audio_callback(
        self,
        indata: NDArray[np.float32],
        frames: int,  # noqa: ARG002
        time_info: object,  # noqa: ARG002
        status: object,
        generation: int | None = None,
    ) -> None:
        """PortAudio callback - runs on a dedicated thread managed by sounddevice."""
        if generation is not None:
            with self._stream_lock:
                if not self._active or generation != self._generation:
                    return
        self._last_callback_at = self._clock()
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
        message = str(status)
        if "overflow" in message.lower():
            logger.warning(
                "sounddevice status",
                status=message,
                suppressed=self._status_suppressed,
                dropped=True,
            )
        else:
            logger.debug(
                "sounddevice status",
                status=message,
                suppressed=self._status_suppressed,
            )
        self._status_last_logged = now
        self._status_suppressed = 0
