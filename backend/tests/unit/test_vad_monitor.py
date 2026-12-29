"""Unit tests for VadMonitor."""

from __future__ import annotations

import contextlib
import threading
import time
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import numpy as np
import pytest

from groundcontrol.vad._types import VadError

if TYPE_CHECKING:
    from collections.abc import Callable

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_WINDOW_SAMPLES = 512 * 8


def _make_vad(prob: float = 0.7, is_loaded: bool = True) -> MagicMock:
    vad = MagicMock()
    vad.is_loaded.return_value = is_loaded
    vad.speech_probabilities.return_value = np.array([prob], dtype=np.float32)
    return vad


def _make_capture() -> MagicMock:
    capture = MagicMock()
    capture._callbacks: list[Callable[[np.ndarray, int], None]] = []  # type: ignore[misc]

    def register(cb: Callable[[np.ndarray, int], None]) -> None:
        capture._callbacks.append(cb)

    def unregister(cb: Callable[[np.ndarray, int], None]) -> None:
        with contextlib.suppress(ValueError):
            capture._callbacks.remove(cb)

    capture.register_chunk_callback.side_effect = register
    capture.unregister_chunk_callback.side_effect = unregister
    return capture


def _deliver(capture: MagicMock, data: np.ndarray, sample_rate: int = 16000) -> None:
    for cb in list(capture._callbacks):
        cb(data, sample_rate)


def _silence(n: int) -> np.ndarray:
    return np.zeros(n, dtype=np.float32)


class _FakeClock:
    """A controllable monotonic clock for deterministic throttling tests."""

    def __init__(self, start: float = 0.0) -> None:
        self._now = start

    def __call__(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


def _make_monitor(
    vad: MagicMock,
    capture: MagicMock,
    result_callback: Callable[[float], None],
    **kwargs: object,
) -> object:
    from groundcontrol.vad._monitor import VadMonitor

    return VadMonitor(vad=vad, capture=capture, result_callback=result_callback, **kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# VadMonitor - start / stop lifecycle
# ---------------------------------------------------------------------------


class TestVadMonitorLifecycle:
    def test_start_registers_chunk_callback(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # type: ignore[attr-defined]
        try:
            capture.register_chunk_callback.assert_called_once()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_stop_unregisters_chunk_callback(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # type: ignore[attr-defined]
        monitor.stop()  # type: ignore[attr-defined]
        capture.unregister_chunk_callback.assert_called_once()

    def test_start_loads_vad_if_not_loaded(self) -> None:
        vad = _make_vad(is_loaded=False)
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # type: ignore[attr-defined]
        try:
            vad.load.assert_called_once()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_start_skips_load_when_already_loaded(self) -> None:
        vad = _make_vad(is_loaded=True)
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # type: ignore[attr-defined]
        try:
            vad.load.assert_not_called()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_start_does_not_register_callback_if_load_fails(self) -> None:
        vad = _make_vad(is_loaded=False)
        vad.load.side_effect = VadError("model unavailable")
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # must not raise  # type: ignore[attr-defined]
        capture.register_chunk_callback.assert_not_called()

    def test_start_is_idempotent(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.start()  # type: ignore[attr-defined]
        try:
            monitor.start()  # type: ignore[attr-defined]
            assert capture.register_chunk_callback.call_count == 1
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_stop_before_start_is_safe(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.stop()  # must not raise  # type: ignore[attr-defined]

    def test_stop_joins_worker_thread(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock(), tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        thread = monitor._thread  # type: ignore[attr-defined]
        assert thread is not None
        assert thread.is_alive()
        monitor.stop()  # type: ignore[attr-defined]
        assert not thread.is_alive()

    def test_start_waits_for_worker_blocked_past_stop_timeout(self) -> None:
        entered = threading.Event()
        release = threading.Event()
        vad = _make_vad()

        def blocking_inference(_: np.ndarray) -> np.ndarray:
            entered.set()
            assert release.wait(timeout=5), "inference was not released"
            return np.array([0.7], dtype=np.float32)

        vad.speech_probabilities.side_effect = blocking_inference
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock(), tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        thread = monitor._thread  # type: ignore[attr-defined]
        assert thread is not None
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            assert entered.wait(timeout=5), "worker did not enter inference"
            monitor.stop()  # type: ignore[attr-defined]
            assert thread.is_alive()
            assert monitor._thread is thread  # type: ignore[attr-defined]

            monitor.start()  # type: ignore[attr-defined]
            assert monitor._thread is thread  # type: ignore[attr-defined]
            assert capture.register_chunk_callback.call_count == 1
        finally:
            release.set()
            thread.join(timeout=5)
            monitor.stop()  # type: ignore[attr-defined]
        assert not thread.is_alive()

    def test_stop_clears_buffered_audio(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)
        monitor.start()  # type: ignore[attr-defined]
        _deliver(capture, _silence(100))
        monitor.stop()  # type: ignore[attr-defined]
        assert len(monitor._queue) == 0  # type: ignore[attr-defined]
        assert monitor._buffer is None  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# VadMonitor - _on_chunk only enqueues, never runs inference synchronously
# ---------------------------------------------------------------------------


class TestVadMonitorOnChunk:
    def test_on_chunk_does_not_call_vad_synchronously(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            vad.speech_probabilities.assert_not_called()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_on_chunk_enqueues_a_copy(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)
        monitor.start()  # type: ignore[attr-defined]
        try:
            data = _silence(256)
            monitor._on_chunk(data, 16000)  # type: ignore[attr-defined]
            assert len(monitor._queue) == 1  # type: ignore[attr-defined]
            queued_chunk, queued_rate = monitor._queue[0]  # type: ignore[attr-defined]
            assert queued_rate == 16000
            assert queued_chunk is not data
            np.testing.assert_array_equal(queued_chunk, data)
        finally:
            monitor.stop()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# VadMonitor - _tick draining, windowing and result emission (fake clock)
# ---------------------------------------------------------------------------


class TestVadMonitorTick:
    def test_tick_emits_result_after_enough_audio(self) -> None:
        vad = _make_vad(prob=0.6)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.6)]

    def test_tick_does_nothing_without_new_audio(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == []
        vad.speech_probabilities.assert_not_called()

    def test_tick_does_not_rerun_inference_without_new_chunks(self) -> None:
        vad = _make_vad(prob=0.6)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        clock.advance(1.0)
        monitor._tick(clock())  # type: ignore[attr-defined]

        # No new chunk arrived between ticks -> no second inference.
        assert vad.speech_probabilities.call_count == 1

    def test_tick_passes_16khz_window_to_vad(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        (window,) = vad.speech_probabilities.call_args.args
        assert len(window) <= _WINDOW_SAMPLES

    def test_tick_uses_max_of_trailing_probabilities(self) -> None:
        vad = _make_vad()
        vad.speech_probabilities.return_value = np.array(
            [0.1, 0.2, 0.9, 0.3, 0.4], dtype=np.float32
        )
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        # max over the last 4 windows: [0.2, 0.9, 0.3, 0.4] -> 0.9
        assert results == [pytest.approx(0.9)]

    def test_tick_does_nothing_when_probabilities_empty(self) -> None:
        vad = _make_vad()
        vad.speech_probabilities.return_value = np.array([], dtype=np.float32)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == []

    def test_tick_skips_windows_shorter_than_one_vad_chunk(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(vad, capture, results.append, clock=clock)

        monitor._on_chunk(_silence(100), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == []
        vad.speech_probabilities.assert_not_called()


# ---------------------------------------------------------------------------
# VadMonitor - throttling: min_delta and heartbeat
# ---------------------------------------------------------------------------


class TestVadMonitorThrottling:
    def test_min_delta_suppresses_small_changes(self) -> None:
        vad = _make_vad(prob=0.50)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(
            vad, capture, results.append, clock=clock, min_delta=0.02, heartbeat_interval_s=10.0
        )

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        assert results == [pytest.approx(0.50)]

        # Second window with a change smaller than min_delta must not emit.
        vad.speech_probabilities.return_value = np.array([0.505], dtype=np.float32)
        clock.advance(0.1)
        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.50)]

    def test_change_above_min_delta_emits(self) -> None:
        vad = _make_vad(prob=0.50)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(
            vad, capture, results.append, clock=clock, min_delta=0.02, heartbeat_interval_s=10.0
        )

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        assert results == [pytest.approx(0.50)]

        vad.speech_probabilities.return_value = np.array([0.80], dtype=np.float32)
        clock.advance(0.1)
        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.50), pytest.approx(0.80)]

    def test_heartbeat_fires_without_probability_delta(self) -> None:
        vad = _make_vad(prob=0.50)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(
            vad, capture, results.append, clock=clock, min_delta=0.02, heartbeat_interval_s=0.5
        )

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        assert results == [pytest.approx(0.50)]

        # Same probability, but the heartbeat interval elapsed -> emits again.
        clock.advance(0.6)
        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.50), pytest.approx(0.50)]

    def test_no_heartbeat_before_interval_elapses(self) -> None:
        vad = _make_vad(prob=0.50)
        capture = _make_capture()
        clock = _FakeClock()
        results: list[float] = []
        monitor = _make_monitor(
            vad, capture, results.append, clock=clock, min_delta=0.02, heartbeat_interval_s=0.5
        )

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        assert results == [pytest.approx(0.50)]

        clock.advance(0.1)
        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.50)]


# ---------------------------------------------------------------------------
# VadMonitor - error handling in the worker
# ---------------------------------------------------------------------------


class TestVadMonitorErrors:
    def test_vad_error_in_worker_thread_keeps_thread_alive(self) -> None:
        vad = _make_vad()
        vad.speech_probabilities.side_effect = VadError("inference failed")
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock(), tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            thread = monitor._thread  # type: ignore[attr-defined]
            assert thread is not None
            # Give the worker a few ticks to hit (and survive) the error.
            thread.join(timeout=0.2)
            assert thread.is_alive()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_unexpected_exception_in_worker_thread_keeps_thread_alive(self) -> None:
        vad = _make_vad()
        vad.speech_probabilities.side_effect = RuntimeError("unexpected")
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock(), tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            thread = monitor._thread  # type: ignore[attr-defined]
            assert thread is not None
            thread.join(timeout=0.2)
            assert thread.is_alive()
        finally:
            monitor.stop()  # type: ignore[attr-defined]

    def test_result_callback_exception_does_not_crash_worker(self) -> None:
        vad = _make_vad(prob=0.6)
        capture = _make_capture()

        def bad_callback(_: float) -> None:
            raise RuntimeError("boom")

        monitor = _make_monitor(vad, capture, bad_callback, tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            thread = monitor._thread  # type: ignore[attr-defined]
            assert thread is not None
            thread.join(timeout=0.2)
            assert thread.is_alive()
        finally:
            monitor.stop()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# VadMonitor - real worker thread lifecycle (throughput / throttling)
# ---------------------------------------------------------------------------


class TestVadMonitorWorkerThread:
    def test_worker_emits_results_from_queued_audio(self) -> None:
        vad = _make_vad(prob=0.6)
        capture = _make_capture()
        results: list[float] = []
        done = threading.Event()

        def on_result(prob: float) -> None:
            results.append(prob)
            done.set()

        monitor = _make_monitor(vad, capture, on_result, tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            assert done.wait(timeout=5), "worker did not emit expected results in time"
        finally:
            monitor.stop()  # type: ignore[attr-defined]

        assert results == [pytest.approx(0.6)]

    def test_worker_thread_ticks_and_stop_joins_it(self) -> None:
        vad = _make_vad(prob=0.6)
        capture = _make_capture()
        results: list[float] = []
        done = threading.Event()

        def on_result(prob: float) -> None:
            results.append(prob)
            done.set()

        monitor = _make_monitor(vad, capture, on_result, tick_interval_s=0.01)
        monitor.start()  # type: ignore[attr-defined]
        thread = monitor._thread  # type: ignore[attr-defined]
        assert thread is not None
        assert thread.name == "vad-monitor"
        assert thread.daemon is True

        _deliver(capture, _silence(_WINDOW_SAMPLES))
        assert done.wait(timeout=5), "worker did not process the queued chunk in time"

        monitor.stop()  # type: ignore[attr-defined]
        assert not thread.is_alive()

    def test_worker_emits_at_most_about_ten_results_per_second(self) -> None:
        vad = _make_vad()
        inference_count = 0

        def changing_inference(_: np.ndarray) -> np.ndarray:
            nonlocal inference_count
            inference_count += 1
            return np.array([float(inference_count % 2)], dtype=np.float32)

        vad.speech_probabilities.side_effect = changing_inference
        capture = _make_capture()
        timestamps: list[float] = []
        enough_results = threading.Event()

        def on_result(_: float) -> None:
            timestamps.append(time.monotonic())
            if len(timestamps) == 5:
                enough_results.set()
            _deliver(capture, _silence(_WINDOW_SAMPLES))

        monitor = _make_monitor(vad, capture, on_result)
        monitor.start()  # type: ignore[attr-defined]
        try:
            _deliver(capture, _silence(_WINDOW_SAMPLES))
            assert enough_results.wait(timeout=5), "worker did not emit five results"
        finally:
            monitor.stop()  # type: ignore[attr-defined]

        assert len(timestamps) == 5
        assert timestamps[-1] - timestamps[0] >= 0.35


# ---------------------------------------------------------------------------
# VadMonitor - sample rate changes mid-stream
# ---------------------------------------------------------------------------


class TestVadMonitorSampleRateChange:
    def test_sample_rate_change_resets_buffer(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)

        monitor._on_chunk(_silence(1000), 16000)  # type: ignore[attr-defined]
        monitor._drain()  # type: ignore[attr-defined]
        assert monitor._buffer_rate == 16000  # type: ignore[attr-defined]
        first_buffer = monitor._buffer  # type: ignore[attr-defined]
        assert first_buffer is not None

        monitor._on_chunk(_silence(1000), 48000)  # type: ignore[attr-defined]
        monitor._drain()  # type: ignore[attr-defined]

        assert monitor._buffer_rate == 48000  # type: ignore[attr-defined]
        # The buffer no longer contains the 16 kHz samples mixed with 48 kHz ones.
        assert len(monitor._buffer) <= 1000  # type: ignore[attr-defined]

    def test_tick_uses_new_rate_after_change(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)

        monitor._on_chunk(_silence(_WINDOW_SAMPLES), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]
        vad.speech_probabilities.reset_mock()

        monitor._on_chunk(_silence(_WINDOW_SAMPLES * 3), 48000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        vad.speech_probabilities.assert_called_once()


# ---------------------------------------------------------------------------
# VadMonitor - lead-in / edge-sample math
# ---------------------------------------------------------------------------


class TestVadMonitorSourceSamplesNeeded:
    def test_source_samples_needed_matches_rate(self) -> None:
        from groundcontrol.vad._monitor import VadMonitor

        at_target_rate = VadMonitor._source_samples_needed(16000)
        upsampled_rate = VadMonitor._source_samples_needed(48000)

        # At the target rate, only a small lead-in pads the exact window size.
        assert at_target_rate > _WINDOW_SAMPLES
        assert at_target_rate < _WINDOW_SAMPLES + 200

        # A higher source rate needs proportionally more source samples.
        assert upsampled_rate > at_target_rate

    def test_window_length_reflects_lead_in_trim(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        clock = _FakeClock()
        monitor = _make_monitor(vad, capture, MagicMock(), clock=clock)

        # Feed far more than one window's worth so the retained buffer is
        # exactly `_source_samples_needed` long, then confirm the resampled
        # window handed to the VAD is at most `_WINDOW_SAMPLES` (the lead-in
        # got trimmed off, not appended).
        monitor._on_chunk(_silence(_WINDOW_SAMPLES * 4), 16000)  # type: ignore[attr-defined]
        monitor._tick(clock())  # type: ignore[attr-defined]

        (window,) = vad.speech_probabilities.call_args.args
        assert len(window) == _WINDOW_SAMPLES


# ---------------------------------------------------------------------------
# VadMonitor - threshold
# ---------------------------------------------------------------------------


class TestVadMonitorThreshold:
    def test_default_threshold_is_0_5(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        assert monitor._threshold == 0.5  # type: ignore[attr-defined]

    def test_custom_threshold_stored(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock(), threshold=0.8)
        assert monitor._threshold == 0.8  # type: ignore[attr-defined]

    def test_set_threshold_updates_value(self) -> None:
        vad = _make_vad()
        capture = _make_capture()
        monitor = _make_monitor(vad, capture, MagicMock())
        monitor.set_threshold(0.9)  # type: ignore[attr-defined]
        assert monitor._threshold == 0.9  # type: ignore[attr-defined]
