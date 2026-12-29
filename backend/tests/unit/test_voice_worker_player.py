"""Unit tests for the voice worker streaming player (no real audio device)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from groundcontrol_voice_worker.player import StreamingPlayer, resample_linear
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

pytestmark = pytest.mark.unit

BLOCK = 480


class FakeStream:
    """Records lifecycle calls; optionally fails on stop."""

    def __init__(self, *, fail_stop: bool = False) -> None:
        self.fail_stop = fail_stop
        self.stopped = 0
        self.closed = 0

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self.stopped += 1
        if self.fail_stop:
            raise RuntimeError("device vanished")

    def close(self) -> None:
        self.closed += 1


class FakeFactory:
    """Stream factory returning fake streams at a fixed rate."""

    def __init__(self, rate: int = SAMPLE_RATE, *, fail_stop: bool = False) -> None:
        self.rate = rate
        self.fail_stop = fail_stop
        self.calls: list[str | None] = []
        self.streams: list[FakeStream] = []
        self.renders: list[Callable[[NDArray[np.float32], int], None]] = []

    def __call__(
        self, device: str | None, render: Callable[[NDArray[np.float32], int], None]
    ) -> tuple[FakeStream, int]:
        stream = FakeStream(fail_stop=self.fail_stop)
        self.calls.append(device)
        self.streams.append(stream)
        self.renders.append(render)
        return stream, self.rate


class FakeClock:
    """Manually advanced monotonic clock."""

    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _make(
    *,
    rate: int = SAMPLE_RATE,
    clock: FakeClock | None = None,
    replay_cap_seconds: int = 120,
) -> tuple[StreamingPlayer, list[dict[str, object]], FakeFactory]:
    events: list[dict[str, object]] = []
    factory = FakeFactory(rate)
    player = StreamingPlayer(
        factory,
        events.append,
        clock=clock or FakeClock(),
        replay_cap_seconds=replay_cap_seconds,
    )
    player.open(None)
    return player, events, factory


def _render(player: StreamingPlayer, frames: int = BLOCK) -> NDArray[np.float32]:
    out = np.full((frames, 1), 9.0, dtype=np.float32)
    player.render(out, frames)
    return out[:, 0].copy()


def _tone(frames: int, value: float = 0.5) -> NDArray[np.float32]:
    return np.full(frames, value, dtype=np.float32)


def _names(events: list[dict[str, object]]) -> list[object]:
    return [event["event"] for event in events]


def test_resample_linear_identity_and_empty() -> None:
    samples = _tone(10)
    assert resample_linear(samples, 24_000, 24_000) is samples
    empty = np.zeros(0, dtype=np.float32)
    assert resample_linear(empty, 24_000, 48_000) is empty


def test_resample_linear_changes_length_and_dtype() -> None:
    up = resample_linear(_tone(240), 24_000, 48_000)
    down = resample_linear(_tone(240), 24_000, 16_000)
    tiny = resample_linear(_tone(1), 24_000, 8_000)
    assert up.size == 480
    assert down.size == 160
    assert tiny.size == 1
    assert up.dtype == np.float32
    assert np.allclose(up, 0.5)


def test_render_without_audio_outputs_silence() -> None:
    player, events, _ = _make()
    assert not np.any(_render(player))
    assert events == []
    assert player.underruns == 0


def test_lifecycle_events_for_two_chunks() -> None:
    player, events, _ = _make()
    player.enqueue("u1", 0, _tone(600), final=False)
    player.enqueue("u1", 1, _tone(400, 0.25), final=True)
    assert player.has_utterance("u1")

    first = _render(player)
    assert np.allclose(first, 0.5)
    assert events == [
        {"event": EVENT_UTTERANCE_STARTED, "utterance_id": "u1"},
        {"event": EVENT_CHUNK_STARTED, "utterance_id": "u1", "seq": 0},
    ]

    second = _render(player)
    assert np.allclose(second[:120], 0.5)
    assert np.allclose(second[120:], 0.25)
    assert events[2:] == [{"event": EVENT_CHUNK_STARTED, "utterance_id": "u1", "seq": 1}]

    third = _render(player)
    assert np.allclose(third[:40], 0.25)
    assert not np.any(third[40:])
    assert events[3:] == [
        {
            "event": EVENT_UTTERANCE_FINISHED,
            "utterance_id": "u1",
            "interrupted": False,
            "played_ms": round(1000 * 1000 / SAMPLE_RATE),
        }
    ]
    assert _names(events).count(EVENT_UTTERANCE_STARTED) == 1
    assert not player.has_utterance("u1")
    _render(player)
    assert player.underruns == 0
    assert len(events) == 4


def test_volume_scales_and_clamps() -> None:
    player, _, _ = _make()
    player.set_volume(0.5)
    player.enqueue("u1", 0, _tone(BLOCK * 3, 0.8), final=True)
    assert np.allclose(_render(player), 0.4)
    player.set_volume(2.0)
    assert np.allclose(_render(player), 0.8)
    player.set_volume(-1.0)
    assert not np.any(_render(player))


def test_level_events_are_throttled_and_only_while_active() -> None:
    clock = FakeClock(10.0)
    player, events, _ = _make(clock=clock)
    _render(player)
    assert EVENT_LEVEL not in _names(events)

    player.enqueue("u1", 0, _tone(BLOCK * 10, 0.1), final=True)
    _render(player)
    levels = [e for e in events if e["event"] == EVENT_LEVEL]
    assert levels == [{"event": EVENT_LEVEL, "utterance_id": "u1", "rms": 0.4}]

    clock.now += 0.01
    _render(player)
    assert sum(e["event"] == EVENT_LEVEL for e in events) == 1

    clock.now += 0.05
    _render(player)
    assert sum(e["event"] == EVENT_LEVEL for e in events) == 2

    player.stop(None)
    clock.now += 1.0
    _render(player)
    assert sum(e["event"] == EVENT_LEVEL for e in events) == 2


def test_level_rms_is_capped_at_one() -> None:
    player, events, _ = _make(clock=FakeClock(5.0))
    player.enqueue("u1", 0, _tone(BLOCK, 0.9), final=False)
    _render(player)
    assert [e["rms"] for e in events if e["event"] == EVENT_LEVEL] == [1.0]


def test_level_reports_starved_utterance() -> None:
    clock = FakeClock(5.0)
    player, events, _ = _make(clock=clock)
    player.enqueue("u1", 0, _tone(10), final=False)
    _render(player)
    clock.now += 1.0
    _render(player)
    levels = [e for e in events if e["event"] == EVENT_LEVEL]
    assert levels[-1] == {"event": EVENT_LEVEL, "utterance_id": "u1", "rms": 0.0}


def test_underrun_counted_once_per_gap() -> None:
    player, _, _ = _make()
    player.enqueue("u1", 0, _tone(100), final=False)
    _render(player)
    assert player.underruns == 1
    _render(player)
    _render(player)
    assert player.underruns == 1

    player.enqueue("u1", 1, _tone(600), final=False)
    _render(player)
    assert player.underruns == 1
    _render(player)
    assert player.underruns == 2

    player.enqueue("u1", 2, _tone(BLOCK), final=True)
    _render(player)
    _render(player)
    assert player.underruns == 2


def test_stop_all_returns_ids_and_emits_interrupted() -> None:
    player, events, _ = _make()
    player.enqueue("u1", 0, _tone(BLOCK), final=False)
    player.enqueue("u2", 0, _tone(BLOCK), final=True)
    assert player.stop(None) == {"u1", "u2"}
    finished = [e for e in events if e["event"] == EVENT_UTTERANCE_FINISHED]
    assert {e["utterance_id"] for e in finished} == {"u1", "u2"}
    assert all(e["interrupted"] is True and e["played_ms"] == 0 for e in finished)
    assert not player.has_utterance("u1")
    assert not np.any(_render(player))
    assert player.stop(None) == set()


def test_stop_selected_utterance_keeps_others() -> None:
    player, events, _ = _make()
    player.enqueue("u1", 0, _tone(BLOCK, 0.5), final=True)
    player.enqueue("u2", 0, _tone(BLOCK, 0.25), final=True)
    assert player.stop({"u1", "missing"}) == {"u1"}
    assert player.stop({"missing"}) == set()
    assert player.has_utterance("u2")
    assert np.allclose(_render(player), 0.25)
    started = [e["utterance_id"] for e in events if e["event"] == EVENT_UTTERANCE_STARTED]
    assert started == ["u2"]


def test_stop_while_playing_renders_fade_tail() -> None:
    player, events, _ = _make()
    player.enqueue("u1", 0, _tone(BLOCK * 10, 1.0), final=True)
    _render(player)
    assert player.stop({"u1"}) == {"u1"}
    assert events[-1] == {
        "event": EVENT_UTTERANCE_FINISHED,
        "utterance_id": "u1",
        "interrupted": True,
        "played_ms": round(BLOCK * 1000 / SAMPLE_RATE),
    }
    count = len(events)

    fade_len = SAMPLE_RATE * 15 // 1000
    first = _render(player, 200)
    second = _render(player, BLOCK)
    tail = np.concatenate([first, second[: fade_len - 200]])
    assert tail[0] == pytest.approx(1.0)
    assert tail[-1] == pytest.approx(0.0)
    assert np.all(np.diff(tail) <= 0)
    assert np.any(tail > 0.5)
    assert not np.any(second[fade_len - 200 :])
    assert not np.any(_render(player))
    assert len(events) == count


def test_stop_before_playback_has_no_fade() -> None:
    player, _, _ = _make()
    player.enqueue("u1", 0, _tone(BLOCK, 1.0), final=True)
    player.stop(None)
    assert not np.any(_render(player))


def test_empty_final_segment_finishes_without_start() -> None:
    player, events, _ = _make()
    player.enqueue("u1", 0, np.zeros(0, dtype=np.float32), final=True)
    assert not np.any(_render(player))
    assert events == [
        {
            "event": EVENT_UTTERANCE_FINISHED,
            "utterance_id": "u1",
            "interrupted": False,
            "played_ms": 0,
        }
    ]
    assert player.replay("u1") is False


def test_replay_last_finished_utterance() -> None:
    player, events, _ = _make()
    audio = np.linspace(0.1, 0.9, 700, dtype=np.float32)
    player.enqueue("u1", 0, audio, final=True)
    first = np.concatenate([_render(player), _render(player)])[:700]
    assert np.allclose(first, audio)
    assert player.replay("other") is False

    events.clear()
    assert player.replay("u1") is True
    assert player.has_utterance("u1")
    replayed = np.concatenate([_render(player), _render(player)])[:700]
    assert np.allclose(replayed, audio)
    assert _names(events) == [
        EVENT_UTTERANCE_STARTED,
        EVENT_CHUNK_STARTED,
        EVENT_UTTERANCE_FINISHED,
    ]
    assert events[-1]["interrupted"] is False


def test_interrupted_utterance_is_not_cached_for_replay() -> None:
    player, _, _ = _make()
    player.enqueue("u1", 0, _tone(BLOCK * 4), final=True)
    _render(player)
    player.stop(None)
    assert player.replay("u1") is False


def test_replay_cache_is_capped() -> None:
    player, _, _ = _make(replay_cap_seconds=1)
    block = 4_800
    player.enqueue("u1", 0, _tone(SAMPLE_RATE * 2), final=True)
    for _ in range(SAMPLE_RATE * 2 // block):
        _render(player, block)
    assert not player.has_utterance("u1")
    assert player.replay("u1") is True
    cached = player._replay
    assert cached is not None
    assert cached[1].size == SAMPLE_RATE


def test_open_close_and_reopen() -> None:
    events: list[dict[str, object]] = []
    factory = FakeFactory(48_000)
    player = StreamingPlayer(factory, events.append)
    assert not player.is_open
    player.close()

    player.open("2")
    assert player.is_open
    assert player.sample_rate == 48_000
    assert factory.calls == ["2"]
    assert factory.renders[0] == player.render

    player.open(None)
    assert factory.calls == ["2", None]
    assert factory.streams[0].stopped == 1
    assert factory.streams[0].closed == 1

    player.close()
    assert not player.is_open
    assert factory.streams[1].closed == 1
    player.close()
    assert factory.streams[1].closed == 1


def test_close_errors_are_logged_not_raised() -> None:
    factory = FakeFactory(fail_stop=True)
    player = StreamingPlayer(factory, lambda _event: None)
    player.open(None)
    player.close()
    assert not player.is_open
    assert factory.streams[0].stopped == 1


def test_enqueue_resamples_to_stream_rate() -> None:
    player, events, _ = _make(rate=48_000)
    player.enqueue("u1", 0, _tone(240), final=True)
    out = _render(player)
    assert np.allclose(out, 0.5)
    assert events[-1]["played_ms"] == 10
