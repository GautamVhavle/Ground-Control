"""Voice engine backed by the isolated voice worker process.

The worker is spawned lazily, loads and warms up Kokoro in the background, and is supervised:
an unexpected exit marks every in-flight utterance as interrupted (so callers never hang),
then the worker is restarted with backoff a limited number of times. After a period without
speech the worker is shut down to free memory and restarted on the next request.
"""

from __future__ import annotations

import queue
import subprocess
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, BinaryIO, Final, Protocol, cast

from loguru import logger

from groundcontrol.voice._catalog import lang_for_voice
from groundcontrol.voice._types import (
    VoiceEngineError,
    VoiceEngineState,
    VoiceEvent,
    VoiceEventKind,
)
from groundcontrol_ipc import ProtocolError, read_frame, write_frame

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

LOAD_TIMEOUT_S: Final = 90.0
IDLE_UNLOAD_S: Final = 15 * 60.0
RESTART_BACKOFF_S: Final[tuple[float, ...]] = (1.0, 3.0, 9.0)
RESTART_WINDOW_S: Final = 5 * 60.0
SHUTDOWN_GRACE_S: Final = 2.0
GRAPH_OPTIMIZATION: Final = "basic"

_CREATE_NO_WINDOW: Final = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_WORKER_EXITED: Final = "The voice engine stopped unexpectedly."
_LOAD_FAILED: Final = "The voice model could not be loaded."
_UNAVAILABLE: Final = "The voice engine is not installed."
_EVENT_KINDS: Final[dict[str, VoiceEventKind]] = {
    "chunk_synthesized": "chunk_synthesized",
    "utterance_started": "utterance_started",
    "chunk_started": "chunk_started",
    "level": "level",
    "utterance_finished": "utterance_finished",
}


class VoiceTransport(Protocol):
    """A running worker process that exchanges protocol frames."""

    def send(self, header: Mapping[str, object]) -> None:
        """Write one op frame.

        Raises:
            OSError: If the worker's stdin is closed.
        """
        ...

    def is_alive(self) -> bool:
        """``True`` while the process runs."""
        ...

    def stop(self, grace_s: float) -> int | None:
        """Close stdin, wait up to *grace_s* seconds, then kill; return the exit code."""
        ...


class SubprocessVoiceTransport:
    """Runs the worker with piped stdio; reader threads deliver events and the exit."""

    def __init__(
        self,
        command: list[str],
        on_event: Callable[[dict[str, object]], None],
        on_exit: Callable[[], None],
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen,
    ) -> None:
        """Spawn the worker immediately.

        Raises:
            OSError: If the process cannot be started.
        """
        self._process = popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW,
        )
        if self._process.stdin is None or self._process.stdout is None:
            raise OSError("voice worker pipes are unavailable")
        self._stdin = cast("BinaryIO", self._process.stdin)
        self._write_lock = threading.Lock()
        stdout = cast("BinaryIO", self._process.stdout)
        threading.Thread(
            target=self._read,
            args=(stdout, on_event, on_exit),
            name="voice-worker-out",
            daemon=True,
        ).start()
        if self._process.stderr is not None:
            stderr = cast("BinaryIO", self._process.stderr)
            threading.Thread(
                target=self._forward_stderr, args=(stderr,), name="voice-worker-err", daemon=True
            ).start()

    def send(self, header: Mapping[str, object]) -> None:
        """Write one op frame (thread-safe)."""
        with self._write_lock:
            write_frame(self._stdin, header)

    def is_alive(self) -> bool:
        """``True`` while the process runs."""
        return self._process.poll() is None

    def stop(self, grace_s: float) -> int | None:
        """Close stdin so the worker exits; kill it after *grace_s* seconds."""
        try:
            with self._write_lock:
                self._stdin.close()
        except OSError:
            logger.debug("Voice worker stdin already closed")
        try:
            return self._process.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            self._process.kill()
            try:
                return self._process.wait(timeout=grace_s)
            except subprocess.TimeoutExpired:
                logger.error("Voice worker did not exit after kill", pid=self._process.pid)
                return None

    @staticmethod
    def _read(
        stdout: BinaryIO,
        on_event: Callable[[dict[str, object]], None],
        on_exit: Callable[[], None],
    ) -> None:
        try:
            while True:
                header, _payload = read_frame(stdout)
                on_event(header)
        except EOFError:
            pass
        except (ProtocolError, OSError, ValueError) as exc:
            logger.warning("Voice worker stream ended abnormally", error=str(exc))
        finally:
            on_exit()

    @staticmethod
    def _forward_stderr(stderr: BinaryIO) -> None:
        for raw in iter(stderr.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip()
            if line:
                logger.debug("voice-worker | {}", line)


class SubprocessVoiceEngine:
    """:class:`~groundcontrol.voice.VoiceEngine` running Kokoro in the isolated voice worker.

    Args:
        command_resolver: Returns the worker command line, or ``None`` when not installed.
        model_resolver: Returns ``(model, voices)`` paths, or ``None`` when not staged.
        transport_factory: Starts a worker; injectable so tests need no real process.
        output: Returns the initial ``(device, volume)`` sent after loading.
        clock: Monotonic clock (seconds).
        idle_unload_s: Seconds without speech before the worker is unloaded.
        load_timeout_s: Seconds to wait for ``ready`` before the start counts as failed.
        restart_backoff_s: Delays before successive automatic restarts.
        restart_window_s: Window in which ``len(restart_backoff_s)`` restarts are allowed.
        timer_factory: Creates a started-on-demand timer; injectable for tests.
    """

    def __init__(
        self,
        command_resolver: Callable[[], list[str] | None],
        model_resolver: Callable[[], tuple[Path, Path] | None],
        transport_factory: Callable[
            [list[str], Callable[[dict[str, object]], None], Callable[[], None]], VoiceTransport
        ] = SubprocessVoiceTransport,
        output: Callable[[], tuple[str | None, float]] = lambda: (None, 1.0),
        *,
        clock: Callable[[], float] = time.monotonic,
        idle_unload_s: float = IDLE_UNLOAD_S,
        load_timeout_s: float = LOAD_TIMEOUT_S,
        restart_backoff_s: tuple[float, ...] = RESTART_BACKOFF_S,
        restart_window_s: float = RESTART_WINDOW_S,
        timer_factory: Callable[[float, Callable[[], None]], threading.Timer] = threading.Timer,
    ) -> None:
        """Create the engine without starting the worker."""
        self._command_resolver = command_resolver
        self._model_resolver = model_resolver
        self._transport_factory = transport_factory
        self._output = output
        self._clock = clock
        self._idle_unload_s = idle_unload_s
        self._load_timeout_s = load_timeout_s
        self._restart_backoff_s = restart_backoff_s
        self._restart_window_s = restart_window_s
        self._timer_factory = timer_factory

        self._lock = threading.RLock()
        self._ready = threading.Condition(self._lock)
        self._listeners: list[Callable[[VoiceEvent], None]] = []
        self._transport: VoiceTransport | None = None
        self._generation = 0
        self._state: VoiceEngineState = "stopped"
        self._last_error: str | None = None
        self._active: set[str] = set()
        self._starts: deque[float] = deque()
        self._closing = False
        self._idle_timer: threading.Timer | None = None
        self._load_timer: threading.Timer | None = None
        self._restart_timer: threading.Timer | None = None
        self._events: queue.SimpleQueue[VoiceEvent | None] = queue.SimpleQueue()
        threading.Thread(target=self._dispatch_events, name="voice-events", daemon=True).start()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def state(self) -> VoiceEngineState:
        """Current lifecycle state."""
        with self._lock:
            return self._state

    @property
    def last_error(self) -> str | None:
        """User-safe description of the last failure, or ``None``."""
        with self._lock:
            return self._last_error

    def ensure_started(self) -> None:
        """Spawn and load the worker in the background unless it is loading or ready."""
        with self._lock:
            if self._closing:
                return
            if self._state in ("loading", "ready"):
                self._touch_locked()
                return
            if not self._restart_allowed_locked():
                logger.warning("Voice worker restart budget exhausted")
                return
            self._start_locked()

    def wait_until_ready(self, timeout: float) -> bool:
        """Block up to *timeout* seconds until the engine is ready."""
        deadline = time.monotonic() + timeout
        with self._ready:
            while self._state == "loading":
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._ready.wait(remaining)
            return self._state == "ready"

    def speak(
        self,
        utterance_id: str,
        seq: int,
        text: str,
        *,
        voice: str,
        speed: float,
        final: bool,
    ) -> None:
        """Send one chunk to the worker.

        Raises:
            VoiceEngineError: If the engine is not ready or the worker pipe is closed.
        """
        header: dict[str, object] = {
            "op": "speak",
            "utterance_id": utterance_id,
            "seq": seq,
            "text": text,
            "voice": voice,
            "speed": speed,
            "lang": lang_for_voice(voice),
            "final": final,
        }
        with self._lock:
            transport = self._transport
            if self._state != "ready" or transport is None:
                raise VoiceEngineError("not_ready")
            self._active.add(utterance_id)
            self._touch_locked()
        self._send(transport, header)

    def stop(self, utterance_id: str | None = None) -> None:
        """Stop one utterance or all speech; a no-op when the worker is not running."""
        transport = self._current_transport()
        if transport is not None:
            self._send(transport, {"op": "stop", "utterance_id": utterance_id}, required=False)

    def replay(self, utterance_id: str) -> None:
        """Replay the last finished utterance if the worker still caches it.

        Raises:
            VoiceEngineError: If the engine is not ready.
        """
        with self._lock:
            transport = self._transport
            if self._state != "ready" or transport is None:
                raise VoiceEngineError("not_ready")
            self._active.add(utterance_id)
            self._touch_locked()
        self._send(transport, {"op": "replay", "utterance_id": utterance_id})

    def set_output(self, device: str | None, volume: float) -> None:
        """Apply the output device and volume now if the worker runs (and on every start)."""
        transport = self._current_transport()
        if transport is not None:
            self._send(
                transport, {"op": "set_output", "device": device, "volume": volume}, required=False
            )

    def subscribe(self, listener: Callable[[VoiceEvent], None]) -> Callable[[], None]:
        """Register *listener*; the returned function unsubscribes it."""
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def shutdown(self) -> None:
        """Stop the worker for good; later calls to :meth:`ensure_started` are ignored."""
        with self._lock:
            self._closing = True
            self._cancel_timers_locked()
        self._unload("stopped")
        self._events.put(None)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _restart_allowed_locked(self) -> bool:
        now = self._clock()
        while self._starts and now - self._starts[0] > self._restart_window_s:
            self._starts.popleft()
        return len(self._starts) <= len(self._restart_backoff_s)

    def _start_locked(self) -> None:
        command = self._command_resolver()
        model = self._model_resolver()
        if command is None or model is None:
            missing = "worker" if command is None else "model"
            logger.warning("Voice engine unavailable", missing=missing)
            self._set_state_locked("unavailable", _UNAVAILABLE)
            return
        self._starts.append(self._clock())
        self._generation += 1
        generation = self._generation
        self._set_state_locked("loading", None)
        threading.Thread(
            target=self._spawn,
            args=(generation, command, model),
            name="voice-engine-start",
            daemon=True,
        ).start()

    def _spawn(self, generation: int, command: list[str], model: tuple[Path, Path]) -> None:
        try:
            transport = self._transport_factory(
                command,
                lambda header: self._on_worker_event(generation, header),
                lambda: self._on_worker_exit(generation),
            )
        except OSError as exc:
            logger.error("Failed to start the voice worker", error=str(exc))
            with self._lock:
                if generation == self._generation:
                    self._set_state_locked("error", _WORKER_EXITED)
            return
        with self._lock:
            if generation != self._generation or self._closing:
                stale = True
            else:
                stale = False
                self._transport = transport
                self._load_timer = self._timer_factory(
                    self._load_timeout_s, lambda: self._on_load_timeout(generation)
                )
                self._load_timer.daemon = True
                self._load_timer.start()
        if stale:
            transport.stop(SHUTDOWN_GRACE_S)
            return
        model_path, voices_path = model
        device, volume = self._output()
        self._send(transport, {"op": "hello"}, required=False)
        self._send(
            transport,
            {
                "op": "load",
                "model_path": str(model_path),
                "voices_path": str(voices_path),
                "threads": 0,
                "graph_opt": GRAPH_OPTIMIZATION,
            },
            required=False,
        )
        self._send(
            transport, {"op": "set_output", "device": device, "volume": volume}, required=False
        )

    def _on_load_timeout(self, generation: int) -> None:
        with self._lock:
            if generation != self._generation or self._state != "loading":
                return
            logger.error(
                "Voice worker did not become ready in time", timeout_s=self._load_timeout_s
            )
        self._unload("error", _LOAD_FAILED)

    def _unload(self, state: VoiceEngineState, error: str | None = None) -> None:
        """Stop the current worker and settle in *state* (no automatic restart)."""
        with self._lock:
            transport = self._transport
            self._transport = None
            self._generation += 1
            interrupted = self._drain_active_locked()
            self._set_state_locked(state, error)
        if transport is not None:
            try:
                transport.send({"op": "shutdown"})
            except (OSError, ValueError):
                logger.debug("Voice worker already gone at shutdown")
            transport.stop(SHUTDOWN_GRACE_S)
        self._publish_interrupted(interrupted)

    def _on_worker_exit(self, generation: int) -> None:
        with self._lock:
            if generation != self._generation:
                return
            self._transport = None
            self._generation += 1
            interrupted = self._drain_active_locked()
            self._cancel_timer_locked("_load_timer")
            self._cancel_timer_locked("_idle_timer")
            if self._closing:
                self._set_state_locked("stopped", None)
                restart_delay = None
            else:
                logger.error("Voice worker exited unexpectedly")
                self._set_state_locked("error", _WORKER_EXITED)
                restart_delay = self._next_backoff_locked()
        self._publish_interrupted(interrupted)
        if restart_delay is not None:
            self._schedule_restart(restart_delay)

    def _next_backoff_locked(self) -> float | None:
        if not self._restart_allowed_locked():
            return None
        attempt = min(len(self._starts), len(self._restart_backoff_s)) - 1
        return self._restart_backoff_s[max(attempt, 0)]

    def _schedule_restart(self, delay: float) -> None:
        with self._lock:
            self._cancel_timer_locked("_restart_timer")
            timer = self._timer_factory(delay, self._restart)
            timer.daemon = True
            self._restart_timer = timer
            timer.start()
        logger.info("Restarting the voice worker", delay_s=delay)

    def _restart(self) -> None:
        with self._lock:
            if self._closing or self._state not in ("error", "stopped"):
                return
            if not self._restart_allowed_locked():
                logger.error("Voice worker restart budget exhausted")
                return
            self._start_locked()

    def _touch_locked(self) -> None:
        self._cancel_timer_locked("_idle_timer")
        if self._closing or self._idle_unload_s <= 0:
            return
        timer = self._timer_factory(self._idle_unload_s, self._on_idle)
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _on_idle(self) -> None:
        with self._lock:
            if self._state != "ready" or self._active:
                if self._active:
                    self._touch_locked()
                return
        logger.info("Unloading the idle voice worker")
        self._unload("stopped")

    def _cancel_timer_locked(self, name: str) -> None:
        timer: threading.Timer | None = getattr(self, name)
        if timer is not None:
            timer.cancel()
            setattr(self, name, None)

    def _cancel_timers_locked(self) -> None:
        for name in ("_idle_timer", "_load_timer", "_restart_timer"):
            self._cancel_timer_locked(name)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------

    def _on_worker_event(self, generation: int, header: dict[str, object]) -> None:
        kind = header.get("event")
        with self._lock:
            if generation != self._generation:
                return
            if kind == "ready":
                self._cancel_timer_locked("_load_timer")
                self._set_state_locked("ready", None)
                self._touch_locked()
                logger.info("Voice engine ready", load_ms=header.get("load_ms"))
                return
            if kind == "error" and header.get("code") == "load_failed":
                logger.error("Voice model failed to load", detail=header.get("message"))
                failed = True
            else:
                failed = False
            if kind == "utterance_finished":
                utterance_id = header.get("utterance_id")
                if isinstance(utterance_id, str):
                    self._active.discard(utterance_id)
        if failed:
            self._unload("error", _LOAD_FAILED)
            return
        event = self._to_event(header)
        if event is not None:
            self._publish(event)

    @staticmethod
    def _to_event(header: Mapping[str, object]) -> VoiceEvent | None:
        kind = header.get("event")
        utterance = header.get("utterance_id")
        utterance_id = utterance if isinstance(utterance, str) else None

        def _int(key: str) -> int | None:
            value = header.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) else None

        if kind == "error":
            code = header.get("code")
            message = header.get("message")
            logger.warning("Voice worker reported an error", code=code, detail=message)
            return VoiceEvent(
                kind="error",
                utterance_id=utterance_id,
                code=code if isinstance(code, str) else None,
                message=message if isinstance(message, str) else None,
            )
        event_kind = _EVENT_KINDS.get(kind) if isinstance(kind, str) else None
        if event_kind is None:
            return None
        rms = header.get("rms")
        return VoiceEvent(
            kind=event_kind,
            utterance_id=utterance_id,
            seq=_int("seq"),
            level=float(rms) if isinstance(rms, int | float) else None,
            interrupted=header.get("interrupted") is True,
            played_ms=_int("played_ms"),
            synth_ms=_int("synth_ms"),
            audio_ms=_int("audio_ms"),
        )

    def _set_state_locked(self, state: VoiceEngineState, error: str | None) -> None:
        changed = state != self._state or error != self._last_error
        self._state = state
        self._last_error = error
        self._ready.notify_all()
        if changed:
            self._publish(VoiceEvent(kind="state", state=state, message=error))

    def _drain_active_locked(self) -> list[str]:
        interrupted = sorted(self._active)
        self._active.clear()
        return interrupted

    def _publish_interrupted(self, utterance_ids: list[str]) -> None:
        for utterance_id in utterance_ids:
            self._publish(
                VoiceEvent(
                    kind="utterance_finished",
                    utterance_id=utterance_id,
                    interrupted=True,
                    played_ms=None,
                )
            )

    def _publish(self, event: VoiceEvent) -> None:
        """Queue *event* for the dispatcher thread, which preserves the publication order."""
        self._events.put(event)

    def _dispatch_events(self) -> None:
        while True:
            event = self._events.get()
            if event is None:
                return
            with self._lock:
                listeners = list(self._listeners)
            for listener in listeners:
                try:
                    listener(event)
                except Exception:
                    logger.exception("Voice event listener failed", kind=event.kind)

    # ------------------------------------------------------------------
    # Transport helpers
    # ------------------------------------------------------------------

    def _current_transport(self) -> VoiceTransport | None:
        with self._lock:
            return self._transport

    def _send(
        self, transport: VoiceTransport, header: Mapping[str, object], *, required: bool = True
    ) -> None:
        try:
            transport.send(header)
        except (OSError, ValueError) as exc:
            logger.warning("Voice worker pipe closed", op=header.get("op"), error=str(exc))
            if required:
                raise VoiceEngineError("worker_unavailable") from exc
