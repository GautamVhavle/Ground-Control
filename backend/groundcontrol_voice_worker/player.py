"""Gapless streaming playback through a callback-driven output stream.

Synthesised chunks are queued as PCM segments; the audio callback pulls from the queue, so
chunk *n+1* can be synthesised while chunk *n* plays. Stopping fades the playing segment out over
a few milliseconds (no click) and drops everything else of the stopped utterances.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, Protocol

import numpy as np
from loguru import logger

from groundcontrol_voice_worker.protocol import (
    EVENT_CHUNK_STARTED,
    EVENT_LEVEL,
    EVENT_UTTERANCE_FINISHED,
    EVENT_UTTERANCE_STARTED,
    SAMPLE_RATE,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

BLOCK_FRAMES: Final = 480
FADE_MS: Final = 15
LEVEL_INTERVAL_S: Final = 0.05
REPLAY_CAP_SECONDS: Final = 120


class OutputStreamLike(Protocol):
    """The subset of ``sounddevice.OutputStream`` the player needs."""

    def start(self) -> None:
        """Start pulling audio from the render callback."""
        ...

    def stop(self) -> None:
        """Stop pulling audio."""
        ...

    def close(self) -> None:
        """Release the device."""
        ...


type RenderFn = Callable[[NDArray[np.float32], int], None]
type StreamFactory = Callable[[str | None, RenderFn], tuple[OutputStreamLike, int]]
"""Opens a started output stream on a device; returns it and its actual sample rate."""


@dataclass
class _Segment:
    utterance_id: str
    seq: int
    samples: NDArray[np.float32]
    final: bool
    pos: int = 0


@dataclass
class _UtteranceState:
    started: bool = False
    played_frames: int = 0
    recorded: list[NDArray[np.float32]] = field(default_factory=list)
    recorded_frames: int = 0


def resample_linear(
    samples: NDArray[np.float32], src_rate: int, dst_rate: int
) -> NDArray[np.float32]:
    """Resample mono audio with linear interpolation (adequate for speech playback)."""
    if src_rate == dst_rate or samples.size == 0:
        return samples
    duration = samples.size / src_rate
    dst_len = max(1, round(duration * dst_rate))
    src_x = np.arange(samples.size, dtype=np.float64) / src_rate
    dst_x = np.arange(dst_len, dtype=np.float64) / dst_rate
    return np.interp(dst_x, src_x, samples).astype(np.float32)


class StreamingPlayer:
    """Queue-based player that reports utterance lifecycle and level events through *emit*.

    *emit* is called from the audio thread and must never block.
    """

    def __init__(
        self,
        stream_factory: StreamFactory,
        emit: Callable[[dict[str, object]], None],
        *,
        clock: Callable[[], float] = time.monotonic,
        level_interval_s: float = LEVEL_INTERVAL_S,
        fade_ms: int = FADE_MS,
        replay_cap_seconds: int = REPLAY_CAP_SECONDS,
    ) -> None:
        """Create a player; no device is opened until :meth:`open`."""
        self._stream_factory = stream_factory
        self._emit = emit
        self._clock = clock
        self._level_interval_s = level_interval_s
        self._fade_ms = fade_ms
        self._replay_cap_seconds = replay_cap_seconds
        self._lock = threading.Lock()
        self._queue: deque[_Segment] = deque()
        self._utterances: dict[str, _UtteranceState] = {}
        self._fade_tail: NDArray[np.float32] = np.zeros(0, dtype=np.float32)
        self._volume = 1.0
        self._rate = SAMPLE_RATE
        self._stream: OutputStreamLike | None = None
        self._device: str | None = None
        self._last_level_at = 0.0
        self._starved = False
        self._underruns = 0
        self._replay: tuple[str, NDArray[np.float32]] | None = None

    @property
    def underruns(self) -> int:
        """Number of times an active utterance ran out of audio mid-playback."""
        return self._underruns

    @property
    def sample_rate(self) -> int:
        """Sample rate the output device runs at."""
        return self._rate

    @property
    def is_open(self) -> bool:
        """``True`` once an output stream is open."""
        with self._lock:
            return self._stream is not None

    def open(self, device: str | None) -> None:
        """Open (or reopen) the output stream on *device* (``None`` = system default)."""
        with self._lock:
            self._close_locked()
        stream, rate = self._stream_factory(device, self.render)
        with self._lock:
            self._stream = stream
            self._rate = rate
            self._device = device
        logger.info("Audio output opened", device=device or "default", sample_rate=rate)

    def close(self) -> None:
        """Stop and release the output stream."""
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        stream, self._stream = self._stream, None
        if stream is None:
            return
        try:
            stream.stop()
            stream.close()
        except Exception:
            logger.exception("Failed to close the audio output stream")

    def set_volume(self, volume: float) -> None:
        """Set the playback volume (0-1); applies from the next audio block."""
        with self._lock:
            self._volume = min(max(volume, 0.0), 1.0)

    def has_utterance(self, utterance_id: str) -> bool:
        """Return ``True`` while *utterance_id* has queued or playing audio."""
        with self._lock:
            return utterance_id in self._utterances

    def enqueue(
        self, utterance_id: str, seq: int, samples: NDArray[np.float32], *, final: bool
    ) -> None:
        """Queue synthesised samples (at the protocol sample rate) for playback."""
        audio = resample_linear(samples, SAMPLE_RATE, self._rate)
        with self._lock:
            self._utterances.setdefault(utterance_id, _UtteranceState())
            self._queue.append(_Segment(utterance_id, seq, audio, final))

    def stop(self, utterance_ids: set[str] | None) -> set[str]:
        """Fade out and drop the given utterances (all when ``None``).

        Returns the ids that had queued or playing audio; ``utterance_finished`` with
        ``interrupted=True`` is emitted for each of them.
        """
        with self._lock:
            targets = (
                set(self._utterances)
                if utterance_ids is None
                else (utterance_ids & set(self._utterances))
            )
            if not targets:
                return set()
            head = self._queue[0] if self._queue else None
            if head is not None and head.utterance_id in targets and head.pos > 0:
                fade_len = int(self._rate * self._fade_ms / 1000)
                tail = head.samples[head.pos : head.pos + fade_len].copy()
                tail *= np.linspace(1.0, 0.0, tail.size, dtype=np.float32)
                self._fade_tail = tail
            self._queue = deque(s for s in self._queue if s.utterance_id not in targets)
            for utterance_id in targets:
                state = self._utterances.pop(utterance_id)
                self._finish(utterance_id, state, interrupted=True)
            self._starved = False
            return targets

    def replay(self, utterance_id: str) -> bool:
        """Queue the cached audio of *utterance_id* again; ``False`` if it is not cached."""
        with self._lock:
            cached = self._replay
            if cached is None or cached[0] != utterance_id:
                return False
            self._utterances.setdefault(utterance_id, _UtteranceState())
            self._queue.append(_Segment(utterance_id, 0, cached[1], final=True))
            return True

    def render(self, outdata: NDArray[np.float32], frames: int) -> None:
        """Fill *outdata* (``frames`` x 1) from the queue; called on the audio thread."""
        with self._lock:
            buffer = np.zeros(frames, dtype=np.float32)
            pos = self._render_fade(buffer)
            wrote_queue = False
            while pos < frames and self._queue:
                pos, wrote = self._render_segment(buffer, pos)
                wrote_queue = wrote_queue or wrote
            active = bool(self._utterances)
            if active and pos < frames and not self._queue:
                if not self._starved:
                    self._underruns += 1
                    self._starved = True
            elif wrote_queue:
                self._starved = False
            buffer *= self._volume
            outdata[:frames, 0] = buffer
            self._maybe_emit_level(buffer)

    def _render_fade(self, buffer: NDArray[np.float32]) -> int:
        if self._fade_tail.size == 0:
            return 0
        count = min(buffer.size, self._fade_tail.size)
        buffer[:count] = self._fade_tail[:count]
        self._fade_tail = self._fade_tail[count:]
        return count

    def _render_segment(self, buffer: NDArray[np.float32], pos: int) -> tuple[int, bool]:
        segment = self._queue[0]
        state = self._utterances.setdefault(segment.utterance_id, _UtteranceState())
        if segment.samples.size and not state.started:
            state.started = True
            self._emit({"event": EVENT_UTTERANCE_STARTED, "utterance_id": segment.utterance_id})
        if segment.samples.size and segment.pos == 0:
            self._emit(
                {
                    "event": EVENT_CHUNK_STARTED,
                    "utterance_id": segment.utterance_id,
                    "seq": segment.seq,
                }
            )
        count = min(buffer.size - pos, segment.samples.size - segment.pos)
        if count > 0:
            piece = segment.samples[segment.pos : segment.pos + count]
            buffer[pos : pos + count] = piece
            segment.pos += count
            state.played_frames += count
            self._record(state, piece)
        if segment.pos >= segment.samples.size:
            self._queue.popleft()
            if segment.final:
                self._utterances.pop(segment.utterance_id, None)
                self._finish(segment.utterance_id, state, interrupted=False)
        return pos + count, count > 0

    def _record(self, state: _UtteranceState, piece: NDArray[np.float32]) -> None:
        if state.recorded_frames < self._replay_cap_seconds * self._rate:
            state.recorded.append(piece.copy())
            state.recorded_frames += piece.size

    def _finish(self, utterance_id: str, state: _UtteranceState, *, interrupted: bool) -> None:
        if not interrupted and state.recorded:
            self._replay = (utterance_id, np.concatenate(state.recorded))
        self._emit(
            {
                "event": EVENT_UTTERANCE_FINISHED,
                "utterance_id": utterance_id,
                "interrupted": interrupted,
                "played_ms": round(state.played_frames * 1000 / self._rate),
            }
        )

    def _maybe_emit_level(self, buffer: NDArray[np.float32]) -> None:
        if not self._utterances:
            return
        now = self._clock()
        if now - self._last_level_at < self._level_interval_s:
            return
        self._last_level_at = now
        rms = float(np.sqrt(np.mean(np.square(buffer, dtype=np.float64)))) if buffer.size else 0.0
        playing = self._queue[0].utterance_id if self._queue else next(iter(self._utterances))
        self._emit(
            {"event": EVENT_LEVEL, "utterance_id": playing, "rms": round(min(rms * 4, 1.0), 3)}
        )
