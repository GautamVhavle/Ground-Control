"""Unit tests for the voice worker server loop with a fake synthesiser and player."""

from __future__ import annotations

import io
import threading
import time
from typing import TYPE_CHECKING

import numpy as np
import pytest

from groundcontrol_ipc import read_frame, write_frame
from groundcontrol_voice_worker.engine import SynthError, SynthLoadError
from groundcontrol_voice_worker.protocol import (
    ERR_BAD_REQUEST,
    ERR_DEVICE,
    ERR_INTERNAL,
    ERR_LOAD_FAILED,
    ERR_NOT_LOADED,
    ERR_PROTOCOL,
    ERR_SYNTH_FAILED,
    ERR_UNKNOWN_OP,
    EVENT_CHUNK_SYNTHESIZED,
    EVENT_ERROR,
    EVENT_HELLO,
    EVENT_READY,
    EVENT_UTTERANCE_FINISHED,
    PROTOCOL_VERSION,
    SAMPLE_RATE,
)
from groundcontrol_voice_worker.server import WorkerServer

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from numpy.typing import NDArray

    from groundcontrol_voice_worker.protocol import GraphOptimization

pytestmark = pytest.mark.unit

WAIT_S = 5.0
type Event = dict[str, object]
type Step = bytes | Callable[[], bool]


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeSynth:
    """Returns a constant tone; texts containing ``fail`` raise, ``slow`` waits for release."""

    def __init__(self, load_error: Exception | None = None) -> None:
        self.load_error = load_error
        self.loads: list[tuple[str, str, int, str]] = []
        self.calls: list[tuple[str, str, float, str]] = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.finished = threading.Event()

    def load(
        self, model_path: str, voices_path: str, threads: int, graph_opt: GraphOptimization
    ) -> list[str]:
        self.loads.append((model_path, voices_path, threads, graph_opt))
        if self.load_error is not None:
            raise self.load_error
        return ["af_heart", "bf_emma"]

    def synth(self, text: str, voice: str, speed: float, lang: str) -> NDArray[np.float32]:
        self.calls.append((text, voice, speed, lang))
        if "slow" in text:
            self.started.set()
            assert self.release.wait(WAIT_S)
            self.finished.set()
        if "fail" in text:
            raise SynthError("boom")
        return np.full(SAMPLE_RATE // 10, 0.5, dtype=np.float32)


class FakePlayer:
    """Records every call the server makes."""

    def __init__(self, emit: Callable[[Event], None]) -> None:
        self.emit = emit
        self.opened = False
        self.fail_devices: set[str | None] = set()
        self.open_calls: list[str | None] = []
        self.volumes: list[float] = []
        self.enqueued: list[tuple[str, int, NDArray[np.float32], bool]] = []
        self.stop_calls: list[set[str] | None] = []
        self.stop_result: set[str] = set()
        self.stop_error: Exception | None = None
        self.replay_result = False
        self.replay_error: Exception | None = None
        self.replays: list[str] = []
        self.closed = 0

    @property
    def is_open(self) -> bool:
        return self.opened

    def open(self, device: str | None) -> None:
        self.open_calls.append(device)
        if device in self.fail_devices:
            raise OSError(f"cannot open {device}")
        self.opened = True

    def close(self) -> None:
        self.closed += 1

    def set_volume(self, volume: float) -> None:
        self.volumes.append(volume)

    def enqueue(
        self, utterance_id: str, seq: int, samples: NDArray[np.float32], *, final: bool
    ) -> None:
        self.enqueued.append((utterance_id, seq, samples, final))

    def stop(self, utterance_ids: set[str] | None) -> set[str]:
        self.stop_calls.append(None if utterance_ids is None else set(utterance_ids))
        if self.stop_error is not None:
            raise self.stop_error
        return set(self.stop_result)

    def replay(self, utterance_id: str) -> bool:
        self.replays.append(utterance_id)
        if self.replay_error is not None:
            raise self.replay_error
        return self.replay_result


class ScriptedInput(io.BytesIO):
    """Input pipe fed from steps: bytes are delivered, callables are polled until true."""

    def __init__(self, steps: Sequence[Step]) -> None:
        super().__init__()
        self._steps = list(steps)
        self._buffer = b""

    def read(self, size: int | None = -1, /) -> bytes:
        while not self._buffer:
            if not self._steps:
                return b""
            step = self._steps.pop(0)
            if isinstance(step, bytes):
                self._buffer = step
            else:
                _wait(step)
        n = len(self._buffer) if size is None or size < 0 else size
        chunk, self._buffer = self._buffer[:n], self._buffer[n:]
        return chunk


class BrokenOutput(io.BytesIO):
    """Output pipe whose reader has gone away."""

    def write(self, data: object, /) -> int:
        raise OSError("broken pipe")


def _wait(predicate: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not predicate():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.002)


def _frame(**header: object) -> bytes:
    buf = io.BytesIO()
    write_frame(buf, header)
    return buf.getvalue()


def _parse(raw: bytes) -> list[Event]:
    stream = io.BytesIO(raw)
    events: list[Event] = []
    while True:
        try:
            events.append(read_frame(stream)[0])
        except EOFError:
            return events


class Harness:
    """Runs a WorkerServer over scripted input and collects the emitted events."""

    def __init__(self, synth: FakeSynth | None = None) -> None:
        self.synth = synth or FakeSynth()
        self.out = io.BytesIO()
        self.player: FakePlayer | None = None
        self.server: WorkerServer | None = None

    def _factory(self, emit: Callable[[Event], None]) -> FakePlayer:
        self.player = FakePlayer(emit)
        return self.player

    def build(self, steps: Sequence[Step], out: io.BytesIO | None = None) -> WorkerServer:
        self.server = WorkerServer(
            self.synth,
            self._factory,
            ScriptedInput(steps),
            out or self.out,
            worker_version="1.2.3",
            ort_version="1.20.0",
        )
        return self.server

    @property
    def fake_player(self) -> FakePlayer:
        assert self.player is not None
        return self.player

    def events(self) -> list[Event]:
        return _parse(self.out.getvalue())

    def has(self, **match: object) -> Callable[[], bool]:
        return lambda: any(_matches(e, match) for e in self.events())

    def find(self, **match: object) -> list[Event]:
        return [e for e in self.events() if _matches(e, match)]


def _matches(event: Event, match: dict[str, object]) -> bool:
    return all(event.get(key) == value for key, value in match.items())


def _run(harness: Harness, steps: Sequence[Step]) -> list[Event]:
    assert harness.build(steps).serve_forever() == 0
    return harness.events()


LOAD = _frame(op="load", model_path="m.onnx", voices_path="v.bin", threads=2, graph_opt="all")


def _speak(utterance_id: str, seq: int, text: str, *, final: bool) -> bytes:
    return _frame(
        op="speak",
        utterance_id=utterance_id,
        seq=seq,
        text=text,
        voice="af_heart",
        speed=1.0,
        lang="en-us",
        final=final,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_hello_event_and_clean_exit_on_eof() -> None:
    harness = Harness()
    events = _run(harness, [_frame(op="hello")])
    assert events[0] == {
        "event": EVENT_HELLO,
        "protocol": PROTOCOL_VERSION,
        "worker_version": "1.2.3",
        "ort_version": "1.20.0",
    }
    assert harness.fake_player.closed == 1
    assert harness.fake_player.stop_calls == [None]


def test_load_emits_ready() -> None:
    harness = Harness()
    events = _run(harness, [LOAD])
    ready = [e for e in events if e["event"] == EVENT_READY]
    assert len(ready) == 1
    assert ready[0]["voices"] == ["af_heart", "bf_emma"]
    assert ready[0]["sample_rate"] == SAMPLE_RATE
    assert isinstance(ready[0]["load_ms"], int)
    assert harness.synth.loads == [("m.onnx", "v.bin", 2, "all")]


def test_load_failure_emits_load_failed() -> None:
    harness = Harness(FakeSynth(load_error=SynthLoadError("missing model")))
    events = _run(harness, [LOAD])
    assert {"event": EVENT_ERROR, "code": ERR_LOAD_FAILED, "message": "missing model"} in events
    assert EVENT_READY not in [e["event"] for e in events]


def test_unexpected_job_error_emits_internal_error() -> None:
    harness = Harness(FakeSynth(load_error=RuntimeError("kaput")))
    events = _run(harness, [LOAD])
    errors = [e for e in events if e["event"] == EVENT_ERROR]
    assert errors == [
        {"event": EVENT_ERROR, "code": ERR_INTERNAL, "message": "RuntimeError: kaput"}
    ]


def test_speak_before_load_is_rejected() -> None:
    harness = Harness()
    events = _run(
        harness,
        [
            _speak("u1", 0, "Hello", final=False),
            harness.has(event=EVENT_UTTERANCE_FINISHED, utterance_id="u1"),
            _speak("u1", 1, "Again", final=True),
        ],
    )
    relevant = [e for e in events if e["event"] in {EVENT_ERROR, EVENT_UTTERANCE_FINISHED}]
    assert relevant == [
        {
            "event": EVENT_ERROR,
            "code": ERR_NOT_LOADED,
            "message": "model is not loaded",
            "utterance_id": "u1",
        },
        {
            "event": EVENT_UTTERANCE_FINISHED,
            "utterance_id": "u1",
            "interrupted": True,
            "played_ms": 0,
        },
    ]
    assert harness.fake_player.enqueued == []
    assert harness.synth.calls == []


def test_speak_happy_path_synthesises_and_enqueues() -> None:
    harness = Harness()

    def enqueued(count: int) -> Callable[[], bool]:
        return lambda: harness.player is not None and len(harness.player.enqueued) >= count

    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "  Hello there. ", final=False),
            _speak("u1", 1, "Bye.", final=True),
            enqueued(2),
        ],
    )
    player = harness.fake_player
    assert player.open_calls == [None]
    assert [(u, s, f) for u, s, _, f in player.enqueued] == [("u1", 0, False), ("u1", 1, True)]
    assert harness.synth.calls == [
        ("Hello there.", "af_heart", 1.0, "en-us"),
        ("Bye.", "af_heart", 1.0, "en-us"),
    ]
    synthesized = [e for e in events if e["event"] == EVENT_CHUNK_SYNTHESIZED]
    assert [(e["utterance_id"], e["seq"], e["audio_ms"]) for e in synthesized] == [
        ("u1", 0, 100),
        ("u1", 1, 100),
    ]
    assert all(isinstance(e["synth_ms"], int) for e in synthesized)
    names = [e["event"] for e in events]
    assert names.index(EVENT_READY) < names.index(EVENT_CHUNK_SYNTHESIZED)


def test_speak_does_not_reopen_open_player() -> None:
    harness = Harness()
    _run(
        harness,
        [
            _frame(op="set_output", device=None, volume=0.5),
            LOAD,
            _speak("u1", 0, "Hi", final=True),
            lambda: harness.player is not None and len(harness.player.enqueued) == 1,
        ],
    )
    assert harness.fake_player.open_calls == [None]


def test_blank_final_chunk_enqueues_silence_without_synth() -> None:
    harness = Harness()
    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "   ", final=True),
            lambda: harness.player is not None and len(harness.player.enqueued) == 1,
        ],
    )
    utterance_id, seq, samples, final = harness.fake_player.enqueued[0]
    assert (utterance_id, seq, final) == ("u1", 0, True)
    assert samples.size == 0
    assert samples.dtype == np.float32
    assert harness.synth.calls == []
    assert EVENT_CHUNK_SYNTHESIZED not in [e["event"] for e in events]


def test_synth_failure_skips_chunk_and_final_enqueues_silence() -> None:
    harness = Harness()
    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "fail me", final=False),
            _speak("u1", 1, "fail again", final=True),
            lambda: harness.player is not None and len(harness.player.enqueued) == 1,
        ],
    )
    errors = [e for e in events if e.get("code") == ERR_SYNTH_FAILED]
    assert len(errors) == 2
    assert all(e["utterance_id"] == "u1" and e["message"] == "boom" for e in errors)
    utterance_id, seq, samples, final = harness.fake_player.enqueued[0]
    assert (utterance_id, seq, final, samples.size) == ("u1", 1, True, 0)
    assert EVENT_CHUNK_SYNTHESIZED not in [e["event"] for e in events]


def test_stop_all_reports_unplayed_utterances() -> None:
    harness = Harness()
    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "Hello", final=False),
            lambda: harness.player is not None and len(harness.player.enqueued) == 1,
            _frame(op="stop"),
            _frame(op="hello"),
        ],
    )
    assert harness.fake_player.stop_calls[0] is None
    finished = [e for e in events if e["event"] == EVENT_UTTERANCE_FINISHED]
    assert finished == [
        {
            "event": EVENT_UTTERANCE_FINISHED,
            "utterance_id": "u1",
            "interrupted": True,
            "played_ms": 0,
        }
    ]
    names = [e["event"] for e in events]
    assert names.index(EVENT_UTTERANCE_FINISHED) < names.index(EVENT_HELLO)


def test_stop_does_not_duplicate_events_reported_by_player() -> None:
    harness = Harness()

    def enqueued_and_reported() -> bool:
        if harness.player is None or not harness.player.enqueued:
            return False
        harness.player.stop_result = {"u1"}
        return True

    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "Hello", final=True),
            enqueued_and_reported,
            _frame(op="stop", utterance_id="u1"),
        ],
    )
    assert harness.fake_player.stop_calls[0] == {"u1"}
    assert EVENT_UTTERANCE_FINISHED not in [e["event"] for e in events]


def test_speak_for_stopped_utterance_is_ignored() -> None:
    harness = Harness()
    events = _run(
        harness,
        [
            _frame(op="stop", utterance_id="u1"),
            _speak("u1", 0, "Hello", final=True),
        ],
    )
    assert harness.synth.calls == []
    assert harness.fake_player.enqueued == []
    assert [e for e in events if e["event"] == EVENT_ERROR] == []
    finished = [e for e in events if e["event"] == EVENT_UTTERANCE_FINISHED]
    assert [e["utterance_id"] for e in finished] == ["u1"]


def test_stop_during_synthesis_drops_the_chunk() -> None:
    harness = Harness()
    synth = harness.synth

    def release() -> bool:
        synth.release.set()
        return True

    events = _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "slow", final=True),
            synth.started.is_set,
            _frame(op="stop", utterance_id="u1"),
            release,
            synth.finished.is_set,
            harness.has(event=EVENT_CHUNK_SYNTHESIZED),
        ],
    )
    assert harness.fake_player.enqueued == []
    assert [e["utterance_id"] for e in events if e["event"] == EVENT_UTTERANCE_FINISHED] == ["u1"]


def test_queued_chunk_of_stopped_utterance_is_skipped() -> None:
    harness = Harness()
    synth = harness.synth

    def release() -> bool:
        synth.release.set()
        return True

    _run(
        harness,
        [
            LOAD,
            _speak("u1", 0, "slow", final=True),
            synth.started.is_set,
            _speak("u2", 0, "Queued", final=True),
            _frame(op="stop", utterance_id="u2"),
            release,
            lambda: harness.player is not None and len(harness.player.enqueued) == 1,
            _frame(op="hello"),
        ],
    )
    assert [u for u, _, _, _ in harness.fake_player.enqueued] == ["u1"]
    assert [call[0] for call in synth.calls] == ["slow"]


def test_set_output_sets_volume_and_opens_device() -> None:
    harness = Harness()
    events = _run(harness, [_frame(op="set_output", device="5", volume=0.3)])
    assert harness.fake_player.volumes == [0.3]
    assert harness.fake_player.open_calls == ["5"]
    assert [e for e in events if e["event"] == EVENT_ERROR] == []


def test_set_output_failure_falls_back_to_default() -> None:
    harness = Harness()
    steps: list[Step] = [_frame(op="set_output", device="5", volume=1.0)]
    server = harness.build(steps)
    harness.fake_player.fail_devices = {"5"}
    assert server.serve_forever() == 0
    assert harness.fake_player.open_calls == ["5", None]
    assert harness.fake_player.opened
    errors = [e for e in harness.events() if e["event"] == EVENT_ERROR]
    assert [e["code"] for e in errors] == [ERR_DEVICE]
    assert errors[0]["message"] == "OSError: cannot open 5"


def test_set_output_default_failure_does_not_retry() -> None:
    harness = Harness()
    server = harness.build([_frame(op="set_output", volume=1.0)])
    harness.fake_player.fail_devices = {None}
    server.serve_forever()
    assert harness.fake_player.open_calls == [None]
    assert [e["code"] for e in harness.find(event=EVENT_ERROR)] == [ERR_DEVICE]


def test_set_output_and_default_both_fail() -> None:
    harness = Harness()
    server = harness.build([_frame(op="set_output", device="5", volume=1.0)])
    harness.fake_player.fail_devices = {"5", None}
    server.serve_forever()
    assert harness.fake_player.open_calls == ["5", None]
    assert [e["code"] for e in harness.find(event=EVENT_ERROR)] == [ERR_DEVICE, ERR_DEVICE]


def test_speak_without_any_output_device_is_dropped() -> None:
    harness = Harness()
    server = harness.build(
        [
            LOAD,
            _speak("u1", 0, "Hello", final=True),
            harness.has(event=EVENT_UTTERANCE_FINISHED, utterance_id="u1"),
            _speak("u1", 1, "More", final=True),
        ]
    )
    harness.fake_player.fail_devices = {None}
    server.serve_forever()
    relevant = [
        e for e in harness.events() if e["event"] in {EVENT_ERROR, EVENT_UTTERANCE_FINISHED}
    ]
    assert relevant == [
        {
            "event": EVENT_ERROR,
            "code": ERR_DEVICE,
            "message": "OSError: cannot open None",
        },
        {
            "event": EVENT_UTTERANCE_FINISHED,
            "utterance_id": "u1",
            "interrupted": True,
            "played_ms": 0,
        },
    ]
    assert harness.synth.calls == []
    assert harness.fake_player.enqueued == []
    assert harness.fake_player.open_calls == [None]


def test_replay() -> None:
    harness = Harness()
    server = harness.build(
        [_frame(op="replay", utterance_id="u1"), _frame(op="replay", utterance_id="u2")]
    )
    harness.fake_player.replay_result = False
    server.serve_forever()
    assert harness.fake_player.replays == ["u1", "u2"]
    errors = harness.find(event=EVENT_ERROR)
    assert [(e["code"], e["utterance_id"]) for e in errors] == [
        (ERR_BAD_REQUEST, "u1"),
        (ERR_BAD_REQUEST, "u2"),
    ]


def test_replay_success_emits_nothing() -> None:
    harness = Harness()
    server = harness.build([_frame(op="replay", utterance_id="u1")])
    harness.fake_player.replay_result = True
    server.serve_forever()
    assert harness.find(event=EVENT_ERROR) == []


def test_unexpected_op_error_emits_internal_error_and_continues() -> None:
    harness = Harness()
    server = harness.build([_frame(op="replay", utterance_id="u1"), _frame(op="hello")])
    harness.fake_player.replay_error = RuntimeError("bad")
    server.serve_forever()
    events = harness.events()
    assert events[0] == {"event": EVENT_ERROR, "code": ERR_INTERNAL, "message": "RuntimeError: bad"}
    assert events[1]["event"] == EVENT_HELLO


def test_invalid_ops_report_errors_and_continue() -> None:
    harness = Harness()
    events = _run(
        harness,
        [_frame(op="dance"), _frame(op="speak", utterance_id="u1"), _frame(op="hello")],
    )
    assert [e.get("code") for e in events[:2]] == [ERR_UNKNOWN_OP, ERR_BAD_REQUEST]
    assert events[2]["event"] == EVENT_HELLO


def test_malformed_frame_emits_protocol_error_and_exits() -> None:
    harness = Harness()
    garbage = b"\x05\x00\x00\x00ab"
    events = _run(harness, [_frame(op="hello"), garbage, _frame(op="hello")])
    assert [e["event"] for e in events] == [EVENT_HELLO, EVENT_ERROR]
    assert events[1]["code"] == ERR_PROTOCOL


def test_shutdown_exits_before_later_ops() -> None:
    harness = Harness()
    events = _run(harness, [_frame(op="shutdown"), _frame(op="hello")])
    assert events == []
    assert harness.fake_player.closed == 1


def test_shutdown_stop_failure_is_logged() -> None:
    harness = Harness()
    server = harness.build([_frame(op="hello")])
    harness.fake_player.stop_error = RuntimeError("audio dead")
    assert server.serve_forever() == 0
    assert harness.fake_player.closed == 1
    assert harness.events()[0]["event"] == EVENT_HELLO


def test_broken_output_pipe_does_not_hang() -> None:
    harness = Harness()
    server = harness.build([_frame(op="hello"), _frame(op="hello")], out=BrokenOutput())
    assert server.serve_forever() == 0


def test_remembered_stops_are_bounded() -> None:
    harness = Harness()
    server = harness.build([_frame(op="stop", utterance_id=f"s{i}") for i in range(300)])
    server.serve_forever()
    stopped = list(server._stopped)
    assert len(stopped) == 256
    assert stopped[0] == "s44"
    assert stopped[-1] == "s299"
