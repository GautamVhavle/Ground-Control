"""Unit tests for :class:`groundcontrol.recording.DefaultRecordingController`."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

import numpy as np
import pytest
from loguru import logger

from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
from groundcontrol.audio._types import AudioBuffer
from groundcontrol.config.settings import (
    ASK_AI_MODE_ID,
    VOICE_AGENT_MODE_ID,
    Settings,
)
from groundcontrol.context import CapturedContext, ContextSnapshotStore
from groundcontrol.llm import ImageAttachment
from groundcontrol.recording import (
    DefaultRecordingController,
    RecordingController,
    RecordingError,
)
from groundcontrol.recording._controller import MAX_GAIN, WHISPER_MODE_GAIN_FACTOR

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from groundcontrol.pipeline import PipelineSession

# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeCapture:
    """In-memory capture engine recording every call."""

    def __init__(self, *, recording: bool = False) -> None:
        self.recording = recording
        self.calls: list[str] = []
        self.start_args: dict[str, Any] | None = None
        self.start_error: Exception | None = None
        self.stop_error: Exception | None = None
        self.audio = AudioBuffer(
            data=np.zeros(160, dtype=np.float32), sample_rate=16000, duration_seconds=0.01
        )

    def is_recording(self) -> bool:
        return self.recording

    def start(self, device_id: str | None, sample_rate: int, gain: float) -> None:
        self.calls.append("start")
        if self.start_error is not None:
            raise self.start_error
        self.start_args = {"device_id": device_id, "sample_rate": sample_rate, "gain": gain}
        self.recording = True

    def stop(self) -> None:
        self.calls.append("stop")
        if self.stop_error is not None:
            raise self.stop_error
        self.recording = False

    def drain(self) -> AudioBuffer:
        self.calls.append("drain")
        return self.audio


class FakeVadMonitor:
    """Records threshold changes and start/stop calls."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.threshold: float | None = None

    def set_threshold(self, threshold: float) -> None:
        self.calls.append("set_threshold")
        self.threshold = threshold

    def start(self) -> None:
        self.calls.append("start")

    def stop(self) -> None:
        self.calls.append("stop")


class FakeCapturer:
    """Context capturer returning a fixed snapshot."""

    def __init__(self, context: CapturedContext) -> None:
        self.context = context
        self.calls = 0

    def snapshot(self) -> CapturedContext:
        self.calls += 1
        return self.context


@dataclass
class FakeSession:
    """Pipeline session stand-in that records submissions and streaming callbacks."""

    submits: list[tuple[AudioBuffer, dict[str, Any]]] = field(default_factory=list)
    streaming_args: list[dict[str, Any]] = field(default_factory=list)

    def submit(self, audio_buf: AudioBuffer, **kwargs: Any) -> None:
        self.submits.append((audio_buf, kwargs))

    def streaming_callback(self, *, auto_paste: bool, paste_delay_ms: int) -> Callable[[str], None]:
        self.streaming_args.append({"auto_paste": auto_paste, "paste_delay_ms": paste_delay_ms})
        return self.on_segment

    def on_segment(self, _segment: str) -> None:
        """Streaming callback handed to ``submit``."""


@dataclass
class Harness:
    """A controller wired to fakes, plus handles to inspect them."""

    controller: DefaultRecordingController
    capture: FakeCapture
    vad_monitor: FakeVadMonitor
    capturer: FakeCapturer
    store: ContextSnapshotStore
    session: FakeSession
    published: list[WebSocketMessage]
    beeps: list[tuple[int, int]]
    state: dict[str, Any]
    cleared: list[int]

    @property
    def settings(self) -> Settings:
        return cast("Settings", self.state["settings"])

    def configure(self, **sections: dict[str, Any]) -> None:
        """Replace settings sections, e.g. ``configure(llm={"active_mode_id": "ask_ai"})``."""
        cfg = self.settings
        update = {
            name: getattr(cfg, name).model_copy(update=values) for name, values in sections.items()
        }
        self.state["settings"] = cfg.model_copy(update=update)

    def statuses(self) -> list[str]:
        return [
            str(m.payload["status"])
            for m in self.published
            if m.type is WebSocketMessageType.STATUS_UPDATE
        ]


CONTEXT = CapturedContext(text="copied context")


@pytest.fixture
def harness() -> Iterator[Harness]:
    capture = FakeCapture()
    vad_monitor = FakeVadMonitor()
    capturer = FakeCapturer(CONTEXT)
    store = ContextSnapshotStore(capturer, take_timeout_s=2.0)
    session = FakeSession()
    published: list[WebSocketMessage] = []
    beeps: list[tuple[int, int]] = []
    state: dict[str, Any] = {"settings": Settings(), "session": session, "clear_error": None}
    cleared: list[int] = []

    controller = DefaultRecordingController(
        capture=capture,
        vad_monitor=vad_monitor,
        snapshot_store=store,
        session_provider=lambda: cast("PipelineSession | None", state["session"]),
        publish=published.append,
        settings=lambda: cast("Settings", state["settings"]),
        sample_rate=lambda _device, rate: rate * 2,
        vad_threshold=lambda cfg: cfg.speech.vad_sensitivity / 2,
        beep=lambda freq, ms: beeps.append((freq, ms)),
    )
    yield Harness(
        controller, capture, vad_monitor, capturer, store, session, published, beeps, state, cleared
    )
    store.shutdown()


@pytest.fixture
def log_messages() -> Iterator[list[str]]:
    messages: list[str] = []
    sink_id = logger.add(lambda m: messages.append(str(m)), level="ERROR")
    yield messages
    logger.remove(sink_id)


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_controller_satisfies_protocol(harness: Harness) -> None:
    assert isinstance(harness.controller, RecordingController)


@pytest.mark.unit
def test_is_recording_reflects_capture(harness: Harness) -> None:
    assert harness.controller.is_recording() is False
    harness.capture.recording = True
    assert harness.controller.is_recording() is True


@pytest.mark.unit
def test_start_from_api_while_recording_does_not_restart(harness: Harness) -> None:
    harness.capture.recording = True
    hook_calls: list[str] = []
    harness.controller.add_before_start_hook(lambda: hook_calls.append("hook"))

    assert harness.controller.start("api") is True

    assert harness.capture.calls == []
    assert hook_calls == []
    assert harness.vad_monitor.calls == []


@pytest.mark.unit
def test_start_from_hotkey_discards_stale_stream_then_restarts(harness: Harness) -> None:
    harness.capture.recording = True

    assert harness.controller.start("hotkey") is True

    assert harness.capture.calls == ["stop", "drain", "start"]
    assert harness.vad_monitor.calls == ["stop", "set_threshold", "start"]


@pytest.mark.unit
def test_concurrent_stop_is_serialized_and_submits_once(harness: Harness) -> None:
    harness.controller.start("hotkey")
    entered = threading.Event()
    release = threading.Event()
    original_stop = harness.capture.stop

    def slow_stop() -> None:
        entered.set()
        assert release.wait(timeout=2)
        original_stop()

    harness.capture.stop = slow_stop  # type: ignore[method-assign]
    results: list[bool] = []
    first = threading.Thread(target=lambda: results.append(harness.controller.stop("hotkey")))
    second = threading.Thread(target=lambda: results.append(harness.controller.stop("api")))

    first.start()
    assert entered.wait(timeout=1)
    second.start()
    time.sleep(0.05)
    release.set()
    first.join(timeout=2)
    second.join(timeout=2)

    assert sorted(results) == [False, True]
    assert len(harness.session.submits) == 1
    assert harness.vad_monitor.calls.count("stop") == 1


@pytest.mark.unit
def test_before_start_hooks_run_in_order_and_failures_do_not_block(
    harness: Harness, log_messages: list[str]
) -> None:
    order: list[str] = []

    def failing() -> None:
        order.append("failing")
        raise RuntimeError("hook exploded")

    harness.controller.add_before_start_hook(lambda: order.append("first"))
    harness.controller.add_before_start_hook(failing)
    harness.controller.add_before_start_hook(lambda: order.append("last"))
    harness.controller.add_before_start_hook(
        lambda: order.append(f"capture={harness.capture.calls}")
    )

    assert harness.controller.start("api") is True

    assert order == ["first", "failing", "last", "capture=[]"]
    assert harness.capture.calls == ["start"]
    assert any("Recording hook failed" in m for m in log_messages)


@pytest.mark.unit
def test_constructor_hooks_are_used(harness: Harness) -> None:
    calls: list[str] = []
    controller = DefaultRecordingController(
        capture=harness.capture,
        vad_monitor=None,
        snapshot_store=harness.store,
        session_provider=lambda: None,
        publish=harness.published.append,
        settings=lambda: harness.settings,
        sample_rate=lambda _device, rate: rate,
        vad_threshold=lambda _cfg: 0.5,
        beep=lambda _f, _d: None,
        before_start_hooks=[lambda: calls.append("before")],
        cancel_hooks=[lambda: calls.append("cancel")],
    )

    controller.start("api")
    controller.cancel("api")

    assert calls == ["before", "cancel"]


@pytest.mark.unit
@pytest.mark.parametrize("mode_id", [ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID])
def test_start_captures_context_in_context_modes(harness: Harness, mode_id: str) -> None:
    harness.configure(llm={"active_mode_id": mode_id})

    harness.controller.start("api")

    assert harness.store.take() == CONTEXT
    assert harness.capturer.calls == 1


@pytest.mark.unit
def test_start_clears_pending_context_in_other_modes(harness: Harness) -> None:
    harness.store.capture()

    harness.controller.start("api")

    assert harness.store.take() is None


@pytest.mark.unit
def test_start_passes_device_and_resolved_sample_rate(harness: Harness) -> None:
    harness.configure(audio={"device_id": "7", "sample_rate": 22050, "gain": 2.0})

    harness.controller.start("api")

    assert harness.capture.start_args == {"device_id": "7", "sample_rate": 44100, "gain": 2.0}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("gain", "expected"),
    [(1.5, 1.5 * WHISPER_MODE_GAIN_FACTOR), (5.0, MAX_GAIN)],
)
def test_whisper_mode_boosts_gain_up_to_cap(harness: Harness, gain: float, expected: float) -> None:
    harness.configure(audio={"gain": gain, "whisper_mode": True})

    harness.controller.start("api")

    assert harness.capture.start_args is not None
    assert harness.capture.start_args["gain"] == pytest.approx(expected)
    assert MAX_GAIN == 10.0


@pytest.mark.unit
def test_hotkey_start_and_stop_beep_and_publish_status(harness: Harness) -> None:
    harness.controller.start("hotkey")
    harness.controller.stop("hotkey")

    assert harness.beeps == [(800, 80), (600, 80)]
    assert harness.statuses() == ["recording_started", "recording_stopped"]


@pytest.mark.unit
def test_api_start_and_stop_publish_status_without_beeps(harness: Harness) -> None:
    harness.controller.start("api")
    harness.controller.stop("api")

    assert harness.beeps == []
    assert harness.statuses() == ["recording_started", "recording_stopped"]


@pytest.mark.unit
def test_start_sets_vad_threshold_and_starts_monitor(harness: Harness) -> None:
    harness.configure(speech={"vad_sensitivity": 0.8})

    harness.controller.start("api")

    assert harness.vad_monitor.threshold == pytest.approx(0.4)
    assert harness.vad_monitor.calls == ["set_threshold", "start"]


@pytest.mark.unit
def test_start_and_stop_work_without_vad_monitor(harness: Harness) -> None:
    controller = DefaultRecordingController(
        capture=harness.capture,
        vad_monitor=None,
        snapshot_store=harness.store,
        session_provider=lambda: cast("PipelineSession", harness.session),
        publish=harness.published.append,
        settings=lambda: harness.settings,
        sample_rate=lambda _device, rate: rate,
        vad_threshold=lambda _cfg: 0.5,
        beep=lambda _f, _d: None,
    )

    assert controller.start("hotkey") is True
    assert controller.start("hotkey") is True
    assert controller.stop("api") is True
    harness.capture.recording = True
    assert controller.cancel("api") is True
    assert len(harness.session.submits) == 1


@pytest.mark.unit
def test_capture_start_failure_raises_and_clears_snapshot(harness: Harness) -> None:
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID})
    harness.capture.start_error = OSError("no microphone")

    with pytest.raises(RecordingError, match="no microphone"):
        harness.controller.start("hotkey")

    assert harness.store.take() is None
    assert harness.beeps == []
    assert harness.statuses() == []
    assert harness.vad_monitor.calls == []


# ---------------------------------------------------------------------------
# stop
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_stop_when_idle_returns_false(harness: Harness) -> None:
    assert harness.controller.stop("api") is False

    assert harness.capture.calls == []
    assert harness.session.submits == []


@pytest.mark.unit
def test_stop_from_hotkey_when_idle_still_beeps(harness: Harness) -> None:
    assert harness.controller.stop("hotkey") is False

    assert harness.beeps == [(600, 80)]
    assert harness.statuses() == []


@pytest.mark.unit
def test_stop_submits_drained_audio_with_language(harness: Harness) -> None:
    harness.configure(speech={"language": "de"}, clipboard={"auto_paste": True})
    harness.controller.start("api")

    assert harness.controller.stop("api") is True

    assert harness.vad_monitor.calls[-1] == "stop"
    assert harness.capture.calls == ["start", "stop", "drain"]
    ((audio, kwargs),) = harness.session.submits
    assert audio is harness.capture.audio
    assert kwargs == {
        "language": "de",
        "auto_paste": True,
        "context": None,
        "segment_callback": None,
    }


@pytest.mark.unit
def test_stop_maps_auto_language_to_none(harness: Harness) -> None:
    harness.configure(speech={"language": "auto"})
    harness.controller.start("api")

    harness.controller.stop("api")

    assert harness.session.submits[0][1]["language"] is None


@pytest.mark.unit
def test_stop_hands_captured_context_to_ask_ai(harness: Harness) -> None:
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID}, clipboard={"auto_paste": True})
    harness.controller.start("api")

    harness.controller.stop("api")

    kwargs = harness.session.submits[0][1]
    assert kwargs["context"] == CONTEXT
    assert kwargs["auto_paste"] is True
    assert harness.store.take() is None


@pytest.mark.unit
def test_stop_does_not_take_context_in_normal_mode(harness: Harness) -> None:
    harness.controller.start("api")
    harness.store.capture()

    harness.controller.stop("api")

    assert harness.session.submits[0][1]["context"] is None
    assert harness.store.take() == CONTEXT


@pytest.mark.unit
def test_voice_agent_stop_never_pastes_or_streams(harness: Harness) -> None:
    harness.configure(
        llm={"active_mode_id": VOICE_AGENT_MODE_ID},
        clipboard={"auto_paste": True},
        speech={"streaming_transcription": True},
    )
    harness.controller.start("hotkey")

    harness.controller.stop("hotkey")

    kwargs = harness.session.submits[0][1]
    assert kwargs["auto_paste"] is False
    assert kwargs["segment_callback"] is None
    assert kwargs["context"] == CONTEXT
    assert harness.session.streaming_args == []


@pytest.mark.unit
@pytest.mark.parametrize("auto_paste", [True, False])
def test_streaming_uses_session_callback_in_normal_mode(harness: Harness, auto_paste: bool) -> None:
    harness.configure(
        speech={"streaming_transcription": True},
        clipboard={"auto_paste": auto_paste, "paste_delay_ms": 175},
    )
    harness.controller.start("api")

    harness.controller.stop("api")

    kwargs = harness.session.submits[0][1]
    assert kwargs["segment_callback"] == harness.session.on_segment
    assert harness.session.streaming_args == [{"auto_paste": auto_paste, "paste_delay_ms": 175}]


# ---------------------------------------------------------------------------
# clearing a sent screenshot from the clipboard
# ---------------------------------------------------------------------------

PICTURE = ImageAttachment(mime="image/png", data=b"png", width=1, height=1, source="screenshot")
SCREENSHOT_CONTEXT = CapturedContext(images=(PICTURE,), clipboard_image=True, sequence=11)


def _record_with_context(harness: Harness, context: CapturedContext, mode_id: str) -> None:
    harness.capturer.context = context
    harness.configure(llm={"active_mode_id": mode_id})
    harness.controller.start("api")
    harness.controller.stop("api")


@pytest.mark.unit
@pytest.mark.parametrize("mode_id", [ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID])
def test_clipboard_screenshot_is_left_untouched(harness: Harness, mode_id: str) -> None:
    _record_with_context(harness, SCREENSHOT_CONTEXT, mode_id)

    assert harness.cleared == []
    assert harness.session.submits[0][1]["context"] == SCREENSHOT_CONTEXT


@pytest.mark.unit
def test_screenshot_with_text_is_left_untouched(harness: Harness) -> None:
    context = CapturedContext(text="caption", images=(PICTURE,), clipboard_image=True, sequence=12)

    _record_with_context(harness, context, ASK_AI_MODE_ID)

    assert harness.cleared == []


@pytest.mark.unit
@pytest.mark.parametrize("mode_id", [ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID])
@pytest.mark.parametrize(
    "context",
    [
        CapturedContext(text="copied words", sequence=3),
        CapturedContext(images=(PICTURE,), clipboard_image=False, sequence=4),
        CapturedContext(),
    ],
    ids=["text-only", "copied-file-image", "empty"],
)
def test_other_context_is_left_on_the_clipboard(
    harness: Harness, mode_id: str, context: CapturedContext
) -> None:
    _record_with_context(harness, context, mode_id)

    assert harness.cleared == []
    assert len(harness.session.submits) == 1


@pytest.mark.unit
def test_screenshot_not_cleared_when_nothing_was_captured(harness: Harness) -> None:
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID})
    harness.controller.start("api")
    harness.store.clear()

    harness.controller.stop("api")

    assert harness.cleared == []
    assert harness.session.submits[0][1]["context"] is None


@pytest.mark.unit
def test_screenshot_not_cleared_outside_context_modes(harness: Harness) -> None:
    harness.capturer.context = SCREENSHOT_CONTEXT
    harness.controller.start("api")
    harness.store.capture()

    harness.controller.stop("api")

    assert harness.cleared == []
    assert harness.session.submits[0][1]["context"] is None


@pytest.mark.unit
def test_screenshot_not_cleared_without_session(harness: Harness) -> None:
    harness.state["session"] = None

    _record_with_context(harness, SCREENSHOT_CONTEXT, ASK_AI_MODE_ID)

    assert harness.cleared == []
    assert harness.session.submits == []


@pytest.mark.unit
def test_screenshot_context_is_submitted_without_touching_clipboard(harness: Harness) -> None:
    _record_with_context(harness, SCREENSHOT_CONTEXT, VOICE_AGENT_MODE_ID)

    assert harness.cleared == []
    assert harness.session.submits[0][1]["context"] == SCREENSHOT_CONTEXT


@pytest.mark.unit
def test_default_controller_submits_screenshot_context(harness: Harness) -> None:
    controller = DefaultRecordingController(
        capture=harness.capture,
        vad_monitor=None,
        snapshot_store=harness.store,
        session_provider=lambda: cast("PipelineSession", harness.session),
        publish=harness.published.append,
        settings=lambda: harness.settings,
        sample_rate=lambda _device, rate: rate,
        vad_threshold=lambda _cfg: 0.5,
        beep=lambda _f, _d: None,
    )
    harness.capturer.context = SCREENSHOT_CONTEXT
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID})

    controller.start("api")
    assert controller.stop("api") is True

    assert len(harness.session.submits) == 1
    assert harness.cleared == []


@pytest.mark.unit
def test_stop_without_session_broadcasts_pipeline_skipped(harness: Harness) -> None:
    harness.state["session"] = None
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID})
    harness.controller.start("api")

    assert harness.controller.stop("api") is True

    skipped = [m for m in harness.published if m.type is WebSocketMessageType.PIPELINE_SKIPPED]
    assert [m.payload for m in skipped] == [{"reason": "pipeline_not_initialised"}]
    assert harness.store.take() is None


@pytest.mark.unit
def test_capture_stop_failure_raises_and_clears_snapshot(harness: Harness) -> None:
    harness.configure(llm={"active_mode_id": ASK_AI_MODE_ID})
    harness.controller.start("api")
    harness.capture.stop_error = OSError("device lost")

    with pytest.raises(RecordingError, match="device lost"):
        harness.controller.stop("hotkey")

    assert harness.store.take() is None
    assert harness.session.submits == []
    assert "recording_stopped" not in harness.statuses()


# ---------------------------------------------------------------------------
# cancel
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_cancel_runs_hooks_even_when_idle(harness: Harness, log_messages: list[str]) -> None:
    calls: list[str] = []

    def failing() -> None:
        raise RuntimeError("cancel hook failed")

    harness.controller.add_cancel_hook(failing)
    harness.controller.add_cancel_hook(lambda: calls.append("stop agent"))

    assert harness.controller.cancel("hotkey") is False

    assert calls == ["stop agent"]
    assert harness.capture.calls == []
    assert harness.published == []
    assert any("Recording hook failed" in m for m in log_messages)


@pytest.mark.unit
def test_cancel_discards_stream_and_publishes(harness: Harness) -> None:
    harness.configure(llm={"active_mode_id": VOICE_AGENT_MODE_ID})
    harness.controller.start("api")
    calls: list[str] = []
    harness.controller.add_cancel_hook(lambda: calls.append("hook"))

    assert harness.controller.cancel("hotkey") is True

    assert calls == ["hook"]
    assert harness.capture.calls == ["start", "stop", "drain"]
    assert harness.vad_monitor.calls[-1] == "stop"
    assert harness.store.take() is None
    assert harness.statuses() == ["recording_started", "recording_cancelled"]
    assert harness.session.submits == []
