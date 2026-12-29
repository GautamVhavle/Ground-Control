"""Unit tests for :mod:`groundcontrol.voice._worker_client` (voice worker supervision)."""

from __future__ import annotations

import io
import subprocess
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from loguru import logger

from groundcontrol.voice import SubprocessVoiceEngine, create_voice_engine
from groundcontrol.voice import __main__ as voice_main
from groundcontrol.voice._mock import MockVoiceEngine
from groundcontrol.voice._types import VoiceEngineError, VoiceEvent
from groundcontrol.voice._worker_client import (
    GRAPH_OPTIMIZATION,
    SHUTDOWN_GRACE_S,
    SubprocessVoiceTransport,
)
from groundcontrol_ipc import write_frame

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from loguru import Message

pytestmark = pytest.mark.unit

_WAIT_S = 2.0
_COMMAND = ["voice-worker.exe", "--serve"]
_MODEL = (Path("models") / "kokoro.onnx", Path("models") / "voices.bin")
_IDLE_S = 600.0
_LOAD_S = 30.0
_BACKOFF = (1.0, 3.0, 9.0)
_WINDOW_S = 300.0


def _wait_for(predicate: Callable[[], bool], timeout: float = _WAIT_S) -> None:
    """Poll *predicate* until it holds or fail after *timeout* seconds."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail("condition not met in time")
        time.sleep(0.002)


# ----------------------------------------------------------------------
# Fakes
# ----------------------------------------------------------------------


class FakeTimer(threading.Timer):
    """Timer that never runs by itself; tests fire it manually."""

    def __init__(self, interval: float, function: Callable[[], None]) -> None:
        super().__init__(interval, function)
        self.callback = function
        self.started = False
        self.cancelled = False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True

    def fire(self) -> None:
        self.callback()


class FakeTimerFactory:
    """Creates and remembers :class:`FakeTimer` objects."""

    def __init__(self) -> None:
        self.timers: list[FakeTimer] = []

    def __call__(self, interval: float, function: Callable[[], None]) -> threading.Timer:
        timer = FakeTimer(interval, function)
        self.timers.append(timer)
        return timer

    def live(self, interval: float) -> list[FakeTimer]:
        """Started, uncancelled timers with *interval*."""
        return [t for t in self.timers if t.interval == interval and t.started and not t.cancelled]

    def last(self, interval: float) -> FakeTimer:
        live = self.live(interval)
        assert live, f"no live timer with interval {interval}"
        return live[-1]


class FakeClock:
    """Manually advanced monotonic clock."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeTransport:
    """Records sent headers; driven through the callbacks captured by the factory."""

    def __init__(
        self,
        command: list[str],
        on_event: Callable[[dict[str, object]], None],
        on_exit: Callable[[], None],
    ) -> None:
        self.command = command
        self.on_event = on_event
        self.on_exit = on_exit
        self.sent: list[dict[str, object]] = []
        self.stopped: list[float] = []
        self.fail_ops: set[str] = set()
        self.fail_with: Exception = OSError("pipe closed")

    def send(self, header: Mapping[str, object]) -> None:
        if header.get("op") in self.fail_ops:
            raise self.fail_with
        self.sent.append(dict(header))

    def is_alive(self) -> bool:
        return not self.stopped

    def stop(self, grace_s: float) -> int | None:
        self.stopped.append(grace_s)
        return 0

    def ops(self) -> list[object]:
        return [h.get("op") for h in self.sent]


class FakeTransportFactory:
    """Creates :class:`FakeTransport` objects; can fail or block."""

    def __init__(self) -> None:
        self.transports: list[FakeTransport] = []
        self.error: OSError | None = None
        self.gate: threading.Event | None = None
        self.calls = 0

    def __call__(
        self,
        command: list[str],
        on_event: Callable[[dict[str, object]], None],
        on_exit: Callable[[], None],
    ) -> FakeTransport:
        self.calls += 1
        if self.gate is not None:
            self.gate.wait(_WAIT_S)
        if self.error is not None:
            raise self.error
        transport = FakeTransport(command, on_event, on_exit)
        self.transports.append(transport)
        return transport


class Harness:
    """An engine wired to fakes, plus the events its listener received."""

    def __init__(
        self,
        *,
        command: list[str] | None = _COMMAND,
        model: tuple[Path, Path] | None = _MODEL,
        idle_unload_s: float = _IDLE_S,
    ) -> None:
        self.factory = FakeTransportFactory()
        self.timers = FakeTimerFactory()
        self.clock = FakeClock()
        self.events: list[VoiceEvent] = []
        self._lock = threading.Lock()
        self.engine = SubprocessVoiceEngine(
            command_resolver=lambda: command,
            model_resolver=lambda: model,
            transport_factory=self.factory,
            output=lambda: ("Speakers", 0.7),
            clock=self.clock,
            idle_unload_s=idle_unload_s,
            load_timeout_s=_LOAD_S,
            restart_backoff_s=_BACKOFF,
            restart_window_s=_WINDOW_S,
            timer_factory=self.timers,
        )
        self.engine.subscribe(self._record)

    def _record(self, event: VoiceEvent) -> None:
        with self._lock:
            self.events.append(event)

    def snapshot(self) -> list[VoiceEvent]:
        with self._lock:
            return list(self.events)

    def wait_event(self, predicate: Callable[[VoiceEvent], bool]) -> VoiceEvent:
        found: list[VoiceEvent] = []

        def check() -> bool:
            found[:] = [e for e in self.snapshot() if predicate(e)]
            return bool(found)

        _wait_for(check)
        return found[0]

    def wait_state(self, state: str) -> None:
        self.wait_event(lambda e: e.kind == "state" and e.state == state)
        _wait_for(lambda: self.engine.state == state)

    def start(self) -> FakeTransport:
        """ensure_started and wait until the start-up ops were sent."""
        count = len(self.factory.transports)
        self.engine.ensure_started()
        _wait_for(lambda: len(self.factory.transports) == count + 1)
        transport = self.factory.transports[-1]
        _wait_for(lambda: len(transport.sent) >= 3)
        return transport

    def start_ready(self) -> FakeTransport:
        transport = self.start()
        transport.on_event({"event": "ready", "load_ms": 12})
        self.wait_state("ready")
        return transport

    def clear(self) -> None:
        with self._lock:
            self.events.clear()


@pytest.fixture
def harness() -> Iterator[Harness]:
    h = Harness()
    yield h
    h.engine.shutdown()


@pytest.fixture
def log_messages() -> Iterator[list[str]]:
    messages: list[str] = []

    def sink(message: Message) -> None:
        messages.append(f"{message.record['level'].name}:{message.record['message']}")

    handler = logger.add(sink, level="DEBUG")
    yield messages
    logger.remove(handler)


# ----------------------------------------------------------------------
# Start-up
# ----------------------------------------------------------------------


def test_initial_state_is_stopped(harness: Harness) -> None:
    assert harness.engine.state == "stopped"
    assert harness.engine.last_error is None
    assert harness.factory.calls == 0


@pytest.mark.parametrize(
    ("command", "model"),
    [(None, _MODEL), (_COMMAND, None), (None, None)],
)
def test_missing_worker_or_model_is_unavailable(
    command: list[str] | None, model: tuple[Path, Path] | None
) -> None:
    h = Harness(command=command, model=model)
    try:
        h.engine.ensure_started()
        assert h.engine.state == "unavailable"
        assert h.engine.last_error
        h.wait_event(lambda e: e.kind == "state" and e.state == "unavailable")
        assert h.factory.calls == 0
        assert h.engine.wait_until_ready(0.01) is False
    finally:
        h.engine.shutdown()


def test_ensure_started_sends_hello_load_and_output(harness: Harness) -> None:
    transport = harness.start()
    assert harness.engine.state == "loading"
    assert transport.command == _COMMAND
    assert transport.sent == [
        {"op": "hello"},
        {
            "op": "load",
            "model_path": str(_MODEL[0]),
            "voices_path": str(_MODEL[1]),
            "threads": 0,
            "graph_opt": GRAPH_OPTIMIZATION,
        },
        {"op": "set_output", "device": "Speakers", "volume": 0.7},
    ]
    assert GRAPH_OPTIMIZATION == "basic"
    load_timer = harness.timers.last(_LOAD_S)
    assert load_timer.daemon is True
    harness.wait_event(lambda e: e.kind == "state" and e.state == "loading")


def test_ready_event_makes_engine_ready(harness: Harness) -> None:
    transport = harness.start()
    load_timer = harness.timers.last(_LOAD_S)
    transport.on_event({"event": "ready", "load_ms": 5})
    harness.wait_state("ready")
    assert harness.engine.wait_until_ready(0.1) is True
    assert load_timer.cancelled
    assert harness.timers.live(_IDLE_S)


def test_wait_until_ready_times_out_while_loading(harness: Harness) -> None:
    harness.start()
    assert harness.engine.wait_until_ready(0.02) is False


def test_wait_until_ready_wakes_on_ready(harness: Harness) -> None:
    transport = harness.start()
    result: list[bool] = []
    waiter = threading.Thread(target=lambda: result.append(harness.engine.wait_until_ready(2.0)))
    waiter.start()
    transport.on_event({"event": "ready"})
    waiter.join(_WAIT_S)
    assert result == [True]


def test_ensure_started_when_loading_or_ready_does_not_respawn(harness: Harness) -> None:
    harness.start()
    harness.engine.ensure_started()
    harness.factory.transports[0].on_event({"event": "ready"})
    harness.wait_state("ready")
    harness.engine.ensure_started()
    assert harness.factory.calls == 1


def test_spawn_failure_sets_error(harness: Harness) -> None:
    harness.factory.error = OSError("cannot spawn")
    harness.engine.ensure_started()
    harness.wait_state("error")
    assert harness.engine.last_error


def test_load_failed_error_unloads_worker(harness: Harness) -> None:
    transport = harness.start()
    transport.on_event({"event": "error", "code": "load_failed", "message": "bad model"})
    harness.wait_state("error")
    assert harness.engine.last_error
    assert transport.stopped == [SHUTDOWN_GRACE_S]
    assert transport.ops()[-1] == "shutdown"
    assert not any(e.kind == "error" for e in harness.snapshot())


def test_load_timeout_sets_error(harness: Harness) -> None:
    transport = harness.start()
    harness.timers.last(_LOAD_S).fire()
    harness.wait_state("error")
    assert transport.stopped == [SHUTDOWN_GRACE_S]


def test_load_timeout_after_ready_is_ignored(harness: Harness) -> None:
    harness.start()
    timer = harness.timers.last(_LOAD_S)
    harness.factory.transports[0].on_event({"event": "ready"})
    harness.wait_state("ready")
    timer.fire()
    assert harness.engine.state == "ready"


def test_stale_spawn_after_shutdown_stops_transport(harness: Harness) -> None:
    harness.factory.gate = threading.Event()
    harness.engine.ensure_started()
    _wait_for(lambda: harness.factory.calls == 1)
    harness.engine.shutdown()
    harness.factory.gate.set()
    _wait_for(lambda: len(harness.factory.transports) == 1)
    transport = harness.factory.transports[0]
    _wait_for(lambda: transport.stopped == [SHUTDOWN_GRACE_S])
    assert transport.sent == []


# ----------------------------------------------------------------------
# Requests
# ----------------------------------------------------------------------


def test_speak_before_ready_raises(harness: Harness) -> None:
    with pytest.raises(VoiceEngineError, match="not_ready"):
        harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=True)
    harness.start()
    with pytest.raises(VoiceEngineError, match="not_ready"):
        harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=True)


@pytest.mark.parametrize(("voice", "lang"), [("af_heart", "en-us"), ("bf_emma", "en-gb")])
def test_speak_sends_header_with_catalog_language(harness: Harness, voice: str, lang: str) -> None:
    transport = harness.start_ready()
    harness.engine.speak("u1", 2, "Hello there.", voice=voice, speed=1.1, final=False)
    assert transport.sent[-1] == {
        "op": "speak",
        "utterance_id": "u1",
        "seq": 2,
        "text": "Hello there.",
        "voice": voice,
        "speed": 1.1,
        "lang": lang,
        "final": False,
    }


def test_speak_send_failure_raises_worker_unavailable(harness: Harness) -> None:
    transport = harness.start_ready()
    transport.fail_ops.add("speak")
    with pytest.raises(VoiceEngineError, match="worker_unavailable"):
        harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=True)


def test_replay_send_value_error_raises_worker_unavailable(harness: Harness) -> None:
    transport = harness.start_ready()
    transport.fail_ops.add("replay")
    transport.fail_with = ValueError("too big")
    with pytest.raises(VoiceEngineError, match="worker_unavailable"):
        harness.engine.replay("u1")


def test_stop_replay_set_output_send_headers(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.engine.stop("u1")
    harness.engine.stop()
    harness.engine.replay("u2")
    harness.engine.set_output(None, 0.3)
    assert transport.sent[-4:] == [
        {"op": "stop", "utterance_id": "u1"},
        {"op": "stop", "utterance_id": None},
        {"op": "replay", "utterance_id": "u2"},
        {"op": "set_output", "device": None, "volume": 0.3},
    ]


def test_stop_and_set_output_when_not_running_are_noops(harness: Harness) -> None:
    harness.engine.stop("u1")
    harness.engine.set_output("Speakers", 1.0)
    assert harness.factory.calls == 0
    with pytest.raises(VoiceEngineError, match="not_ready"):
        harness.engine.replay("u1")


def test_stop_send_failure_is_swallowed(harness: Harness) -> None:
    transport = harness.start_ready()
    transport.fail_ops.update({"stop", "set_output"})
    harness.engine.stop("u1")
    harness.engine.set_output(None, 0.5)


# ----------------------------------------------------------------------
# Events
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (
            {"event": "level", "utterance_id": "u1", "rms": 0.25},
            VoiceEvent(kind="level", utterance_id="u1", level=0.25),
        ),
        (
            {"event": "level", "utterance_id": "u1", "rms": 1},
            VoiceEvent(kind="level", utterance_id="u1", level=1.0),
        ),
        (
            {"event": "utterance_started", "utterance_id": "u1"},
            VoiceEvent(kind="utterance_started", utterance_id="u1"),
        ),
        (
            {"event": "chunk_started", "utterance_id": "u1", "seq": 3},
            VoiceEvent(kind="chunk_started", utterance_id="u1", seq=3),
        ),
        (
            {
                "event": "chunk_synthesized",
                "utterance_id": "u1",
                "seq": 0,
                "synth_ms": 120,
                "audio_ms": 900,
            },
            VoiceEvent(
                kind="chunk_synthesized", utterance_id="u1", seq=0, synth_ms=120, audio_ms=900
            ),
        ),
        (
            {
                "event": "utterance_finished",
                "utterance_id": "u1",
                "interrupted": True,
                "played_ms": 450,
            },
            VoiceEvent(
                kind="utterance_finished", utterance_id="u1", interrupted=True, played_ms=450
            ),
        ),
        (
            {"event": "chunk_started", "utterance_id": 7, "seq": True, "rms": "loud"},
            VoiceEvent(kind="chunk_started"),
        ),
        (
            {"event": "error", "utterance_id": "u1", "code": "synth_failed", "message": "boom"},
            VoiceEvent(kind="error", utterance_id="u1", code="synth_failed", message="boom"),
        ),
        (
            {"event": "error", "code": 5, "message": None},
            VoiceEvent(kind="error"),
        ),
    ],
)
def test_worker_events_are_mapped(
    harness: Harness, header: dict[str, object], expected: VoiceEvent
) -> None:
    transport = harness.start_ready()
    harness.clear()
    transport.on_event(header)
    assert harness.wait_event(lambda e: e.kind != "state") == expected


def test_unknown_events_are_ignored(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.clear()
    transport.on_event({"event": "mystery"})
    transport.on_event({"no_event": True})
    transport.on_event({"event": "level", "rms": 0.5})
    event = harness.wait_event(lambda e: True)
    assert event.kind == "level"
    assert len(harness.snapshot()) == 1


def test_finished_utterance_is_no_longer_active(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=True)
    transport.on_event({"event": "utterance_finished", "utterance_id": "u1", "played_ms": 5})
    harness.wait_event(lambda e: e.kind == "utterance_finished")
    harness.timers.last(_IDLE_S).fire()
    harness.wait_state("stopped")


def test_listener_exception_is_logged_and_others_still_called(
    harness: Harness, log_messages: list[str]
) -> None:
    def broken(event: VoiceEvent) -> None:
        raise RuntimeError("listener bug")

    second: list[VoiceEvent] = []
    harness.engine.subscribe(broken)
    harness.engine.subscribe(second.append)
    harness.engine.ensure_started()
    _wait_for(lambda: any(e.state == "loading" for e in second))
    assert any("Voice event listener failed" in m for m in log_messages)
    assert any(e.state == "loading" for e in harness.snapshot())


def test_unsubscribe_stops_delivery(harness: Harness) -> None:
    removed: list[VoiceEvent] = []
    unsubscribe = harness.engine.subscribe(removed.append)
    unsubscribe()
    unsubscribe()
    harness.engine.ensure_started()
    harness.wait_event(lambda e: e.state == "loading")
    assert removed == []


# ----------------------------------------------------------------------
# Supervision
# ----------------------------------------------------------------------


def test_unexpected_exit_interrupts_and_schedules_restart(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.engine.speak("u2", 0, "Hi", voice="af_heart", speed=1.0, final=False)
    harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=False)
    harness.clear()
    transport.on_exit()
    harness.wait_state("error")
    finished = [e for e in harness.snapshot() if e.kind == "utterance_finished"]
    assert finished == [
        VoiceEvent(kind="utterance_finished", utterance_id="u1", interrupted=True),
        VoiceEvent(kind="utterance_finished", utterance_id="u2", interrupted=True),
    ]
    restart = harness.timers.last(_BACKOFF[0])
    assert restart.daemon is True
    restart.fire()
    _wait_for(lambda: len(harness.factory.transports) == 2)
    assert harness.engine.state == "loading"


def test_restart_backoff_and_budget(harness: Harness) -> None:
    transport = harness.start()
    for delay in _BACKOFF:
        transport.on_exit()
        harness.wait_state("error")
        timer = harness.timers.last(delay)
        count = len(harness.factory.transports)
        timer.fire()
        _wait_for(lambda count=count: len(harness.factory.transports) == count + 1)
        transport = harness.factory.transports[-1]
        _wait_for(lambda transport=transport: len(transport.sent) >= 3)
    assert harness.factory.calls == len(_BACKOFF) + 1
    timers_before = len(harness.timers.timers)
    transport.on_exit()
    harness.wait_state("error")
    assert len(harness.timers.timers) == timers_before
    harness.engine.ensure_started()
    assert harness.factory.calls == len(_BACKOFF) + 1
    harness.clock.now += _WINDOW_S + 1
    harness.engine.ensure_started()
    _wait_for(lambda: harness.factory.calls == len(_BACKOFF) + 2)


def test_restart_timer_ignored_when_already_restarted(harness: Harness) -> None:
    transport = harness.start()
    transport.on_exit()
    harness.wait_state("error")
    timer = harness.timers.last(_BACKOFF[0])
    harness.start()
    timer.fire()
    assert harness.factory.calls == 2


def test_events_from_old_generation_are_ignored(harness: Harness) -> None:
    old = harness.start_ready()
    old.on_exit()
    harness.wait_state("error")
    harness.timers.last(_BACKOFF[0]).fire()
    _wait_for(lambda: len(harness.factory.transports) == 2)
    _wait_for(lambda: harness.snapshot()[-1].state == "loading")
    harness.clear()
    old.on_event({"event": "ready"})
    old.on_event({"event": "level", "rms": 0.5})
    old.on_exit()
    assert harness.engine.state == "loading"
    new = harness.factory.transports[1]
    new.on_event({"event": "ready"})
    harness.wait_state("ready")
    assert [e.kind for e in harness.snapshot()] == ["state"]


def test_idle_timer_unloads_worker(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.timers.last(_IDLE_S).fire()
    harness.wait_state("stopped")
    assert transport.ops()[-1] == "shutdown"
    assert transport.stopped == [SHUTDOWN_GRACE_S]
    harness.start()
    assert harness.factory.calls == 2


def test_idle_timer_with_active_utterance_rearms(harness: Harness) -> None:
    harness.start_ready()
    harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=False)
    timer = harness.timers.last(_IDLE_S)
    timer.fire()
    assert harness.engine.state == "ready"
    rearmed = harness.timers.last(_IDLE_S)
    assert rearmed is not timer


def test_idle_timer_when_not_ready_does_nothing(harness: Harness) -> None:
    transport = harness.start_ready()
    idle = harness.timers.last(_IDLE_S)
    transport.on_exit()
    harness.wait_state("error")
    idle.fire()
    assert harness.engine.state == "error"


def test_zero_idle_disables_idle_timer() -> None:
    h = Harness(idle_unload_s=0)
    try:
        h.start_ready()
        assert h.timers.live(0) == []
    finally:
        h.engine.shutdown()


def test_unload_tolerates_send_failure(harness: Harness) -> None:
    transport = harness.start_ready()
    transport.fail_ops.add("shutdown")
    harness.timers.last(_IDLE_S).fire()
    harness.wait_state("stopped")
    assert transport.stopped == [SHUTDOWN_GRACE_S]


def test_shutdown_stops_worker_and_ignores_later_starts(harness: Harness) -> None:
    transport = harness.start_ready()
    harness.engine.speak("u1", 0, "Hi", voice="af_heart", speed=1.0, final=False)
    harness.engine.shutdown()
    assert transport.ops()[-1] == "shutdown"
    assert transport.stopped == [SHUTDOWN_GRACE_S]
    assert harness.engine.state == "stopped"
    harness.wait_event(lambda e: e.kind == "utterance_finished" and e.interrupted)
    transport.on_exit()
    harness.engine.ensure_started()
    assert harness.factory.calls == 1
    assert harness.engine.state == "stopped"


# ----------------------------------------------------------------------
# SubprocessVoiceTransport
# ----------------------------------------------------------------------


class RecordingStdin(io.BytesIO):
    """BytesIO that keeps its contents after close."""

    def __init__(self, close_error: bool = False) -> None:
        super().__init__()
        self.data = b""
        self.close_error = close_error

    def close(self) -> None:
        if self.close_error:
            raise OSError("already closed")
        self.data = self.getvalue()
        super().close()


class FakeProcess:
    """Stand-in for :class:`subprocess.Popen` with scripted wait results."""

    def __init__(
        self,
        stdout: bytes,
        stderr: bytes | None = b"",
        waits: list[int | None] | None = None,
        stdin: RecordingStdin | None = None,
    ) -> None:
        self.stdin: RecordingStdin | None = stdin if stdin is not None else RecordingStdin()
        self.stdout: io.BytesIO | None = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr) if stderr is not None else None
        self.pid = 4242
        self.returncode: int | None = None
        self.killed = False
        self._waits = list(waits) if waits is not None else [0]
        self.wait_timeouts: list[float | None] = []

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.wait_timeouts.append(timeout)
        result = self._waits.pop(0)
        if result is None:
            raise subprocess.TimeoutExpired("voice-worker", timeout or 0)
        self.returncode = result
        return result

    def kill(self) -> None:
        self.killed = True


def _frames(*headers: Mapping[str, object]) -> bytes:
    buffer = io.BytesIO()
    for header in headers:
        write_frame(buffer, header)
    return buffer.getvalue()


class TransportProbe:
    """Builds a transport around a :class:`FakeProcess` and records callbacks."""

    def __init__(self, process: FakeProcess) -> None:
        self.process = process
        self.events: list[dict[str, object]] = []
        self.exited = threading.Event()
        self.popen_args: list[object] = []
        self.popen_kwargs: dict[str, object] = {}

    def popen(self, *args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        self.popen_args = list(args)
        self.popen_kwargs = kwargs
        return cast("subprocess.Popen[bytes]", self.process)

    def build(self) -> SubprocessVoiceTransport:
        return SubprocessVoiceTransport(
            list(_COMMAND), self.events.append, self.exited.set, popen=self.popen
        )


def test_transport_delivers_frames_then_exit(log_messages: list[str]) -> None:
    probe = TransportProbe(
        FakeProcess(
            _frames({"event": "hello", "version": 1}, {"event": "ready"}),
            stderr=b"worker booting\n\nloaded\n",
        )
    )
    probe.build()
    assert probe.exited.wait(_WAIT_S)
    assert probe.events == [{"event": "hello", "version": 1}, {"event": "ready"}]
    assert probe.popen_args == [_COMMAND]
    assert probe.popen_kwargs["stdin"] == subprocess.PIPE
    assert probe.popen_kwargs["stdout"] == subprocess.PIPE
    _wait_for(lambda: any("worker booting" in m for m in log_messages))
    _wait_for(lambda: any("loaded" in m for m in log_messages))


def test_transport_corrupt_stream_still_reports_exit(log_messages: list[str]) -> None:
    probe = TransportProbe(FakeProcess(b"\x05\x00\x00\x00{bad}", stderr=None))
    probe.build()
    assert probe.exited.wait(_WAIT_S)
    assert probe.events == []
    _wait_for(lambda: any("ended abnormally" in m for m in log_messages))


def test_transport_send_writes_frame() -> None:
    process = FakeProcess(b"")
    probe = TransportProbe(process)
    transport = probe.build()
    transport.send({"op": "hello"})
    assert process.stdin is not None
    assert process.stdin.getvalue() == _frames({"op": "hello"})


def test_transport_is_alive_and_stop() -> None:
    process = FakeProcess(b"", waits=[0])
    transport = TransportProbe(process).build()
    assert transport.is_alive() is True
    assert transport.stop(1.5) == 0
    assert process.stdin is not None
    assert process.stdin.closed
    assert process.wait_timeouts == [1.5]
    assert process.killed is False
    assert transport.is_alive() is False


def test_transport_stop_kills_after_timeout() -> None:
    process = FakeProcess(b"", waits=[None, 9])
    transport = TransportProbe(process).build()
    assert transport.stop(0.5) == 9
    assert process.killed is True


def test_transport_stop_returns_none_when_kill_does_not_help(log_messages: list[str]) -> None:
    process = FakeProcess(b"", waits=[None, None], stdin=RecordingStdin(close_error=True))
    transport = TransportProbe(process).build()
    assert transport.stop(0.1) is None
    assert process.killed is True
    assert any("did not exit after kill" in m for m in log_messages)


def test_transport_requires_pipes() -> None:
    process = FakeProcess(b"")
    process.stdout = None
    with pytest.raises(OSError, match="pipes"):
        TransportProbe(process).build()


# ----------------------------------------------------------------------
# Factory and developer demo
# ----------------------------------------------------------------------


def test_create_voice_engine_returns_unstarted_subprocess_engine() -> None:
    engine = create_voice_engine(lambda: (None, 1.0))
    try:
        assert isinstance(engine, SubprocessVoiceEngine)
        assert engine.state == "stopped"
    finally:
        engine.shutdown()


def test_demo_speaks_text_through_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = MockVoiceEngine("stopped")
    outputs: list[tuple[str | None, float]] = []

    def factory(output: Callable[[], tuple[str | None, float]]) -> MockVoiceEngine:
        outputs.append(output())
        return engine

    monkeypatch.setattr(voice_main, "create_voice_engine", factory)
    monkeypatch.setattr(voice_main, "_DELTA_DELAY_S", 0.0)
    engine.subscribe(
        lambda e: (
            engine.emit(VoiceEvent(kind="chunk_synthesized", seq=0, synth_ms=1, audio_ms=2))
            if e.kind == "utterance_started"
            else None
        )
    )
    code = voice_main.main(["--say", "Hello there, this is a test. It has two sentences."])
    assert code == 0
    assert outputs == [(None, 0.9)]
    assert engine.spoken[-1].final is True
    assert "Hello there" in " ".join(c.text for c in engine.spoken)
    assert engine.shutdown_calls == 1


def test_demo_fails_when_engine_not_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = MockVoiceEngine("unavailable")
    monkeypatch.setattr(voice_main, "create_voice_engine", lambda output: engine)
    assert voice_main.main(["--say", "Hi"]) == 1
    assert engine.shutdown_calls == 1
