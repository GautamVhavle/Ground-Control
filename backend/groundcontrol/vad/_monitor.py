"""VAD monitor - bridges audio capture output to the VAD engine.

Subscribes to raw audio chunks from an :class:`~groundcontrol.audio.AudioCaptureEngine`.
The chunk callback runs on the PortAudio thread and only enqueues a copy of the
audio; a ``vad-monitor`` worker thread ticks at ~20 Hz, resamples a rolling window to
16 kHz, runs the :class:`VoiceActivityDetector` over it and fires a throttled result
callback with the speech probability.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, Final

from loguru import logger

from groundcontrol.audio import resample
from groundcontrol.vad._types import VadError, VoiceActivityDetector

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np
    from numpy.typing import NDArray

    from groundcontrol.audio._types import AudioCaptureEngine

_VAD_CHUNK_SIZE: Final = 512  # Silero VAD requirement at 16 kHz
_VAD_SAMPLE_RATE: Final = 16_000  # Silero VAD expected sample rate
_WINDOW_SAMPLES: Final = _VAD_CHUNK_SIZE * 8  # ~256 ms of 16 kHz audio given to the model
_METER_WINDOWS: Final = 4  # the meter reports the max over this many trailing windows
_QUEUE_MAXLEN: Final = 64  # ~2 s of chunks; the oldest are dropped if the worker stalls
_TICK_INTERVAL_S: Final = 0.05
_HEARTBEAT_INTERVAL_S: Final = 0.1
_MIN_DELTA: Final = 0.02
_JOIN_TIMEOUT_S: Final = 1.0
_ERROR_LOG_INTERVAL_S: Final = 1.0
# resample() distorts the first/last ~26 * max(1, src/dst) samples; keep twice that as
# lead-in so the distorted output falls outside the window handed to the model.
_EDGE_SAMPLES: Final = 26


class VadMonitor:
    """Subscribes to audio chunks and broadcasts throttled VAD results.

    The *result_callback* receives the speech probability (0.0-1.0).  It is called
    from the ``vad-monitor`` worker thread, only when the value moved by at least
    *min_delta* since the last call or *heartbeat_interval_s* elapsed, so it fires
    at most ~20 times per second.

    Args:
        vad: A loaded (or loadable) :class:`VoiceActivityDetector`.
        capture: The active :class:`~groundcontrol.audio.AudioCaptureEngine`.
        result_callback: Called with ``(probability: float)``.
        threshold: Informational speech probability threshold.
        tick_interval_s: Seconds between worker ticks.
        heartbeat_interval_s: Maximum seconds between callbacks while audio flows.
        min_delta: Minimum probability change that triggers an early callback.
        clock: Monotonic time source in seconds.
    """

    def __init__(
        self,
        vad: VoiceActivityDetector,
        capture: AudioCaptureEngine,
        result_callback: Callable[[float], None],
        threshold: float = 0.5,
        tick_interval_s: float = _TICK_INTERVAL_S,
        heartbeat_interval_s: float = _HEARTBEAT_INTERVAL_S,
        min_delta: float = _MIN_DELTA,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialise without starting monitoring."""
        self._vad = vad
        self._capture = capture
        self._result_callback = result_callback
        self._threshold = threshold
        self._tick_interval_s = tick_interval_s
        self._heartbeat_interval_s = heartbeat_interval_s
        self._min_delta = min_delta
        self._clock = clock

        self._queue: deque[tuple[NDArray[np.float32], int]] = deque(maxlen=_QUEUE_MAXLEN)
        self._buffer: NDArray[np.float32] | None = None  # rolling source-rate samples
        self._buffer_rate = 0
        self._fresh = False  # new audio arrived since the last inference
        self._last_sent: float | None = None
        self._last_sent_at = 0.0
        self._last_error_at: float | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def set_threshold(self, threshold: float) -> None:
        """Update the speech probability threshold.

        Args:
            threshold: New probability cutoff (0.0-1.0).
        """
        self._threshold = threshold

    def start(self) -> None:
        """Ensure the VAD model is loaded, register the chunk callback, start the worker."""
        if self._thread is not None and self._thread.is_alive():
            return

        if not self._vad.is_loaded():
            try:
                self._vad.load()
            except VadError:
                logger.exception("Failed to load VAD model - monitor inactive")
                return

        self._reset_state()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(self._stop_event,), name="vad-monitor", daemon=True
        )
        self._thread.start()
        self._capture.register_chunk_callback(self._on_chunk)
        logger.info("VAD monitor started", threshold=self._threshold)

    def stop(self) -> None:
        """Unregister the chunk callback, stop the worker and discard buffered audio."""
        self._capture.unregister_chunk_callback(self._on_chunk)
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=_JOIN_TIMEOUT_S)
            if thread.is_alive():
                logger.warning("VAD monitor worker did not stop within timeout")
            else:
                self._thread = None
        self._reset_state()
        logger.info("VAD monitor stopped")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _reset_state(self) -> None:
        """Drop queued audio and throttling state."""
        self._queue.clear()
        self._buffer = None
        self._buffer_rate = 0
        self._fresh = False
        self._last_sent = None
        self._last_sent_at = 0.0
        self._last_error_at = None

    def _on_chunk(self, chunk: NDArray[np.float32], sample_rate: int) -> None:
        """Enqueue a copy of *chunk*; runs on the PortAudio thread so it must stay O(1)."""
        self._queue.append((chunk.copy(), sample_rate))

    def _run(self, stop_event: threading.Event) -> None:
        """Worker loop: one :meth:`_tick` per interval until *stop_event* is set."""
        while not stop_event.wait(self._tick_interval_s):
            now = self._clock()
            try:
                self._tick(now)
            except VadError:
                self._log_error("VAD inference error", now)
            except Exception:  # keep the worker alive whatever the VAD or callback raises
                self._log_error("Unexpected error in VAD monitor", now)

    def _log_error(self, message: str, now: float) -> None:
        """Log the active exception with traceback, at most once per second."""
        if self._last_error_at is not None and now - self._last_error_at < _ERROR_LOG_INTERVAL_S:
            return
        self._last_error_at = now
        logger.exception(message)

    def _tick(self, now: float) -> None:
        """Drain queued audio, run the VAD on the trailing window, emit if due."""
        self._drain()
        window = self._window()
        if window is None:
            return

        probabilities = self._vad.speech_probabilities(window)
        if len(probabilities) == 0:
            return
        probability = float(probabilities[-_METER_WINDOWS:].max())

        if (
            self._last_sent is not None
            and abs(probability - self._last_sent) < self._min_delta
            and now - self._last_sent_at < self._heartbeat_interval_s
        ):
            return
        self._last_sent = probability
        self._last_sent_at = now
        self._result_callback(probability)

    def _drain(self) -> None:
        """Move queued chunks into the rolling buffer, keeping only what a window needs."""
        import numpy as np

        parts: list[NDArray[np.float32]] = []
        while True:
            try:
                chunk, rate = self._queue.popleft()
            except IndexError:
                break
            if rate != self._buffer_rate:
                # Device switched rate: older samples cannot be mixed with the new ones.
                parts.clear()
                self._buffer = None
                self._buffer_rate = rate
            parts.append(chunk)

        if not parts or self._buffer_rate <= 0:
            return
        if self._buffer is not None:
            parts.insert(0, self._buffer)
        merged = np.concatenate(parts) if len(parts) > 1 else parts[0]
        self._buffer = merged[-self._source_samples_needed(self._buffer_rate) :]
        self._fresh = True

    @staticmethod
    def _source_samples_needed(rate: int) -> int:
        """Return the source-rate samples to retain: one window plus a lead-in."""
        ratio = rate / _VAD_SAMPLE_RATE
        lead_in = 2 * math.ceil(_EDGE_SAMPLES * max(1.0, ratio))
        return math.ceil(_WINDOW_SAMPLES * ratio) + lead_in

    def _window(self) -> NDArray[np.float32] | None:
        """Return the trailing 16 kHz window, or ``None`` if there is no new audio.

        The whole retained buffer is resampled every tick (sub-millisecond for the
        numpy path) rather than stitching per-chunk results, which avoids edge
        artefacts at chunk boundaries.  The distorted lead-in is cut off afterwards.
        """
        if not self._fresh or self._buffer is None:
            return None
        self._fresh = False
        samples = resample(self._buffer, self._buffer_rate, _VAD_SAMPLE_RATE)
        if len(samples) < _VAD_CHUNK_SIZE:
            return None
        return samples[-_WINDOW_SAMPLES:]
