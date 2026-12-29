"""Voice worker server: command loop, synthesis thread and serialised event writer.

The reader thread (``serve_forever``) handles control ops (stop, output, replay, shutdown)
immediately and queues ``load``/``speak`` for the synthesis thread, so a stop never waits for a
synthesis in progress. Events from every thread, including the audio callback, go through a
queue to a single writer thread, so stdout frames never interleave and the audio thread never
blocks on the pipe.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, BinaryIO, Final, Protocol

import numpy as np
from loguru import logger

from groundcontrol_ipc import ProtocolError, read_frame, write_frame
from groundcontrol_voice_worker.engine import SynthError, Synthesizer, SynthLoadError
from groundcontrol_voice_worker.protocol import (
    ERR_BAD_REQUEST,
    ERR_DEVICE,
    ERR_INTERNAL,
    ERR_LOAD_FAILED,
    ERR_NOT_LOADED,
    ERR_PROTOCOL,
    ERR_SYNTH_FAILED,
    EVENT_CHUNK_SYNTHESIZED,
    EVENT_HELLO,
    EVENT_READY,
    EVENT_UTTERANCE_FINISHED,
    PROTOCOL_VERSION,
    SAMPLE_RATE,
    HelloRequest,
    LoadRequest,
    ReplayRequest,
    RequestError,
    SetOutputRequest,
    ShutdownRequest,
    SpeakRequest,
    StopRequest,
    error_event,
    parse_request,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

_MAX_REMEMBERED_STOPS: Final = 256


class PlayerLike(Protocol):
    """The playback operations the server uses (see :class:`StreamingPlayer`)."""

    @property
    def is_open(self) -> bool:
        """``True`` once an output stream is open."""
        ...

    def open(self, device: str | None) -> None:
        """Open or reopen the output device."""
        ...

    def close(self) -> None:
        """Release the output device."""
        ...

    def set_volume(self, volume: float) -> None:
        """Set the playback volume (0-1)."""
        ...

    def enqueue(
        self, utterance_id: str, seq: int, samples: NDArray[np.float32], *, final: bool
    ) -> None:
        """Queue samples for playback."""
        ...

    def stop(self, utterance_ids: set[str] | None) -> set[str]:
        """Stop utterances; return those that had audio queued or playing."""
        ...

    def replay(self, utterance_id: str) -> bool:
        """Replay the cached last utterance."""
        ...


@dataclass(frozen=True)
class _LoadJob:
    request: LoadRequest


@dataclass(frozen=True)
class _SpeakJob:
    request: SpeakRequest


class WorkerServer:
    """Serves the voice protocol on a pair of binary streams until shutdown or EOF."""

    def __init__(
        self,
        synth: Synthesizer,
        player_factory: Callable[[Callable[[dict[str, object]], None]], PlayerLike],
        instream: BinaryIO,
        outstream: BinaryIO,
        *,
        worker_version: str,
        ort_version: str | None,
    ) -> None:
        """Wire the server; no thread starts before :meth:`serve_forever`."""
        self._synth = synth
        self._instream = instream
        self._outstream = outstream
        self._worker_version = worker_version
        self._ort_version = ort_version
        self._events: queue.SimpleQueue[dict[str, object] | None] = queue.SimpleQueue()
        self._jobs: queue.SimpleQueue[_LoadJob | _SpeakJob | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._known: set[str] = set()
        self._stopped: dict[str, None] = {}
        self._loaded = False
        self._player = player_factory(self._emit)

    # ------------------------------------------------------------------
    # Event plumbing
    # ------------------------------------------------------------------

    def _emit(self, event: dict[str, object]) -> None:
        """Queue *event* for the writer thread; safe from any thread, never blocks."""
        if event.get("event") == EVENT_UTTERANCE_FINISHED:
            utterance_id = event.get("utterance_id")
            with self._lock:
                if isinstance(utterance_id, str):
                    self._known.discard(utterance_id)
        self._events.put(event)

    def _write_events(self) -> None:
        while True:
            event = self._events.get()
            if event is None:
                return
            try:
                write_frame(self._outstream, event)
            except (OSError, ValueError):
                logger.warning("Event stream closed; dropping further events")
                return

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def serve_forever(self) -> int:
        """Run until ``shutdown`` or EOF on stdin; return the process exit code."""
        writer = threading.Thread(target=self._write_events, name="voice-events", daemon=True)
        synth = threading.Thread(target=self._synth_loop, name="voice-synth", daemon=True)
        writer.start()
        synth.start()
        try:
            while True:
                try:
                    header, _payload = read_frame(self._instream)
                except EOFError:
                    logger.info("Voice worker stdin closed; exiting")
                    break
                except ProtocolError as exc:
                    self._emit(error_event(ERR_PROTOCOL, str(exc)))
                    break
                if not self._dispatch(header):
                    break
        finally:
            self._stop_all()
            self._jobs.put(None)
            synth.join(timeout=5.0)
            self._player.close()
            self._events.put(None)
            writer.join(timeout=2.0)
        return 0

    def _dispatch(self, header: dict[str, object]) -> bool:
        """Handle one op; return ``False`` when the server must exit."""
        try:
            request = parse_request(header)
        except RequestError as exc:
            self._emit(error_event(exc.code, exc.message))
            return True
        try:
            return self._handle(request)
        except Exception as exc:
            logger.exception("Voice worker op failed", op=header.get("op"))
            self._emit(error_event(ERR_INTERNAL, f"{type(exc).__name__}: {exc}"))
            return True

    def _handle(
        self,
        request: HelloRequest
        | LoadRequest
        | SpeakRequest
        | StopRequest
        | SetOutputRequest
        | ReplayRequest
        | ShutdownRequest,
    ) -> bool:
        if isinstance(request, ShutdownRequest):
            return False
        if isinstance(request, HelloRequest):
            self._emit(
                {
                    "event": EVENT_HELLO,
                    "protocol": PROTOCOL_VERSION,
                    "worker_version": self._worker_version,
                    "ort_version": self._ort_version,
                }
            )
        elif isinstance(request, LoadRequest):
            self._jobs.put(_LoadJob(request))
        elif isinstance(request, SpeakRequest):
            with self._lock:
                if request.utterance_id in self._stopped:
                    return True
                self._known.add(request.utterance_id)
            self._jobs.put(_SpeakJob(request))
        elif isinstance(request, StopRequest):
            self._stop(request.utterance_id)
        elif isinstance(request, SetOutputRequest):
            self._set_output(request)
        elif not self._player.replay(request.utterance_id):
            self._emit(
                error_event(ERR_BAD_REQUEST, "nothing cached to replay", request.utterance_id)
            )
        return True

    # ------------------------------------------------------------------
    # Control ops
    # ------------------------------------------------------------------

    def _remember_stopped(self, utterance_ids: set[str]) -> None:
        for utterance_id in utterance_ids:
            self._stopped[utterance_id] = None
        while len(self._stopped) > _MAX_REMEMBERED_STOPS:
            del self._stopped[next(iter(self._stopped))]

    def _stop(self, utterance_id: str | None) -> None:
        with self._lock:
            targets = set(self._known) if utterance_id is None else {utterance_id}
            self._remember_stopped(targets)
            self._known -= targets
        reported = self._player.stop(None if utterance_id is None else targets)
        for pending in targets - reported:
            self._emit(
                {
                    "event": EVENT_UTTERANCE_FINISHED,
                    "utterance_id": pending,
                    "interrupted": True,
                    "played_ms": 0,
                }
            )

    def _stop_all(self) -> None:
        try:
            self._stop(None)
        except Exception:
            logger.exception("Failed to stop playback during shutdown")

    def _set_output(self, request: SetOutputRequest) -> None:
        self._player.set_volume(request.volume)
        try:
            self._player.open(request.device)
        except Exception as exc:
            logger.warning("Output device unavailable; using the default", error=str(exc))
            self._emit(error_event(ERR_DEVICE, f"{type(exc).__name__}: {exc}"))
            if request.device is not None:
                self._open_default()

    def _open_default(self) -> bool:
        try:
            self._player.open(None)
        except Exception as exc:
            logger.error("Default output device unavailable", error=str(exc))
            self._emit(error_event(ERR_DEVICE, f"{type(exc).__name__}: {exc}"))
            return False
        return True

    # ------------------------------------------------------------------
    # Synthesis thread
    # ------------------------------------------------------------------

    def _synth_loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            try:
                if isinstance(job, _LoadJob):
                    self._load(job.request)
                else:
                    self._speak(job.request)
            except Exception as exc:
                logger.exception("Voice synthesis job failed")
                self._emit(error_event(ERR_INTERNAL, f"{type(exc).__name__}: {exc}"))

    def _load(self, request: LoadRequest) -> None:
        started = time.perf_counter()
        try:
            voices = self._synth.load(
                request.model_path, request.voices_path, request.threads, request.graph_opt
            )
        except SynthLoadError as exc:
            self._emit(error_event(ERR_LOAD_FAILED, str(exc)))
            return
        self._loaded = True
        self._emit(
            {
                "event": EVENT_READY,
                "load_ms": round((time.perf_counter() - started) * 1000),
                "voices": voices,
                "sample_rate": SAMPLE_RATE,
            }
        )

    def _is_stopped(self, utterance_id: str) -> bool:
        with self._lock:
            return utterance_id in self._stopped

    def _abandon(self, utterance_id: str) -> None:
        """Give up on *utterance_id* and report it finished so the sidecar never waits on it."""
        with self._lock:
            self._remember_stopped({utterance_id})
            self._known.discard(utterance_id)
        self._emit(
            {
                "event": EVENT_UTTERANCE_FINISHED,
                "utterance_id": utterance_id,
                "interrupted": True,
                "played_ms": 0,
            }
        )

    def _speak(self, request: SpeakRequest) -> None:
        if self._is_stopped(request.utterance_id):
            return
        if not self._loaded:
            self._emit(error_event(ERR_NOT_LOADED, "model is not loaded", request.utterance_id))
            self._abandon(request.utterance_id)
            return
        if not self._player.is_open and not self._open_default():
            self._abandon(request.utterance_id)
            return
        samples = self._synthesise(request)
        if samples is None or self._is_stopped(request.utterance_id):
            return
        self._player.enqueue(request.utterance_id, request.seq, samples, final=request.final)

    def _synthesise(self, request: SpeakRequest) -> NDArray[np.float32] | None:
        """Return samples for *request*; an empty array for blank or failed final chunks."""
        text = request.text.strip()
        if not text:
            return np.zeros(0, dtype=np.float32)
        started = time.perf_counter()
        try:
            samples = self._synth.synth(text, request.voice, request.speed, request.lang)
        except SynthError as exc:
            self._emit(error_event(ERR_SYNTH_FAILED, str(exc), request.utterance_id))
            return np.zeros(0, dtype=np.float32) if request.final else None
        self._emit(
            {
                "event": EVENT_CHUNK_SYNTHESIZED,
                "utterance_id": request.utterance_id,
                "seq": request.seq,
                "synth_ms": round((time.perf_counter() - started) * 1000),
                "audio_ms": round(samples.size * 1000 / SAMPLE_RATE),
            }
        )
        return samples
