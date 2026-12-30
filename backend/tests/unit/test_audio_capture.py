"""Unit tests for audio capture engine (Task 3.2)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from groundcontrol.audio._types import AudioDevice, AudioError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_engine() -> object:
    from groundcontrol.audio._capture import SounddeviceCaptureEngine

    return SounddeviceCaptureEngine()


def _make_mock_stream() -> MagicMock:
    stream = MagicMock()
    stream.start.return_value = None
    stream.stop.return_value = None
    stream.close.return_value = None
    return stream


def _inject_chunk(engine: object, data: np.ndarray, sample_rate: int = 16000) -> None:
    """Simulate the PortAudio callback delivering a chunk of audio."""
    indata = data.reshape(-1, 1)
    engine._audio_callback(indata, len(data), None, None)  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# SounddeviceCaptureEngine - initial state
# ---------------------------------------------------------------------------


class TestCaptureEngineInitialState:
    def test_not_recording_initially(self) -> None:
        engine = _make_engine()
        assert engine.is_recording() is False  # type: ignore[attr-defined]

    def test_device_id_is_none_initially(self) -> None:
        engine = _make_engine()
        assert engine.device_id is None  # type: ignore[attr-defined]

    def test_default_sample_rate(self) -> None:
        engine = _make_engine()
        assert engine.sample_rate == 16000  # type: ignore[attr-defined]

    def test_drain_returns_empty_buffer_initially(self) -> None:
        engine = _make_engine()
        buf = engine.drain()  # type: ignore[attr-defined]
        assert len(buf.data) == 0
        assert buf.sample_rate == 16000
        assert buf.duration_seconds == 0.0


# ---------------------------------------------------------------------------
# start()
# ---------------------------------------------------------------------------


class TestCaptureEngineStart:
    def test_start_opens_stream(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        mock_stream = _make_mock_stream()
        sd_mock.InputStream.return_value = mock_stream

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()

        sd_mock.InputStream.assert_called_once()
        mock_stream.start.assert_called_once()

    def test_start_sets_is_recording(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            assert engine.is_recording() is True

    def test_start_stores_device_id(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id="2")
            assert engine.device_id == "2"

    def test_start_stores_sample_rate(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(sample_rate=48000)
            assert engine.sample_rate == 48000

    def test_start_passes_device_index_to_input_stream(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id="3")

        _, kwargs = sd_mock.InputStream.call_args
        assert kwargs["device"] == 3

    def test_start_with_none_device_passes_none_to_input_stream(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id=None)

        _, kwargs = sd_mock.InputStream.call_args
        assert kwargs["device"] is None

    def test_start_clears_existing_buffer(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            # Pre-load the buffer
            chunk = np.ones(512, dtype=np.float32)
            engine._buffer.append(chunk)  # type: ignore[attr-defined]
            engine.start()
            buf = engine.drain()

        assert len(buf.data) == 0

    def test_start_raises_audio_error_on_invalid_device_id(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            with pytest.raises(AudioError, match="Invalid device_id"):
                engine.start(device_id="not-a-number")

    def test_start_raises_audio_error_when_stream_fails(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.side_effect = RuntimeError("device unavailable")

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            with pytest.raises(AudioError, match="Failed to open audio stream"):
                engine.start()

    def test_start_while_already_recording_is_noop(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.start()  # second call - should not open another stream

        assert sd_mock.InputStream.call_count == 1

    def test_start_raises_audio_error_when_sounddevice_missing(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        with patch.dict("sys.modules", {"sounddevice": None}):
            engine = SounddeviceCaptureEngine()
            with pytest.raises(AudioError):
                engine.start()


# ---------------------------------------------------------------------------
# stop()
# ---------------------------------------------------------------------------


class TestCaptureEngineStop:
    def test_stop_closes_stream(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        mock_stream = _make_mock_stream()
        sd_mock.InputStream.return_value = mock_stream

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.stop()

        mock_stream.stop.assert_called_once()
        mock_stream.close.assert_called_once()

    def test_stop_sets_is_recording_false(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.stop()
            assert engine.is_recording() is False

    def test_stop_when_not_recording_is_noop(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        engine.stop()  # must not raise

    def test_stop_twice_is_safe(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.stop()
            engine.stop()

    def test_consecutive_holds_open_fresh_streams(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        first = _make_mock_stream()
        second = _make_mock_stream()
        sd_mock.InputStream.side_effect = [first, second]
        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.stop()
            engine.start()
            assert sd_mock.InputStream.call_count == 2
            assert first.start.call_count == 1
            assert second.start.call_count == 1
            assert engine.is_recording() is True
            engine.close()

    def test_default_device_race_is_retried(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from groundcontrol.audio import _capture
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        stream = _make_mock_stream()
        sd_mock.InputStream.side_effect = [
            RuntimeError("Error querying device -1"),
            stream,
        ]
        monkeypatch.setattr(_capture, "_PORTAUDIO_RETRY_DELAY_S", 0.0)
        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            assert sd_mock.InputStream.call_count == 2
            assert engine.is_recording() is True
            engine.close()

    def test_stop_aborts_when_portaudio_stop_hangs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import threading
        import time

        from groundcontrol.audio import _capture
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        release = threading.Event()
        sd_mock = MagicMock()
        stream = _make_mock_stream()
        stream.stop.side_effect = lambda: release.wait(timeout=2)
        stream.abort.side_effect = release.set
        sd_mock.InputStream.return_value = stream
        monkeypatch.setattr(_capture, "_STREAM_CLOSE_TIMEOUT_S", 0.02)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            started = time.perf_counter()
            engine.stop()

        # The blocked native call waits two seconds. Leave room for shared-runner
        # scheduling jitter while still proving stop did not wait for it.
        assert time.perf_counter() - started < 1.0
        stream.abort.assert_called_once()
        assert engine.is_recording() is False

    def test_stop_returns_when_stop_and_abort_both_hang(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import threading
        import time

        from groundcontrol.audio import _capture
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        release = threading.Event()
        abort_entered = threading.Event()
        sd_mock = MagicMock()
        stream = _make_mock_stream()
        stream.stop.side_effect = lambda: release.wait(timeout=1)

        def blocking_abort() -> None:
            abort_entered.set()
            release.wait(timeout=1)

        stream.abort.side_effect = blocking_abort
        sd_mock.InputStream.return_value = stream
        monkeypatch.setattr(_capture, "_STREAM_CLOSE_TIMEOUT_S", 0.02)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            started = time.perf_counter()
            engine.stop()
            elapsed = time.perf_counter() - started
            assert abort_entered.wait(timeout=0.2)
            assert engine.is_recording() is False
            release.set()

        # Both mocked native calls wait one second. A detached stop can take
        # longer under CI load, but it must return well before the blocked calls.
        assert elapsed < 0.8
        stream.abort.assert_called_once()


# ---------------------------------------------------------------------------
# drain()
# ---------------------------------------------------------------------------


class TestCaptureEngineDrain:
    def test_drain_returns_accumulated_audio(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            chunk = np.ones(512, dtype=np.float32)
            _inject_chunk(engine, chunk)
            buf = engine.drain()

        assert len(buf.data) == 512
        np.testing.assert_array_almost_equal(buf.data, np.ones(512, dtype=np.float32))

    def test_drain_clears_buffer(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            chunk = np.ones(256, dtype=np.float32)
            _inject_chunk(engine, chunk)
            engine.drain()
            buf2 = engine.drain()

        assert len(buf2.data) == 0

    def test_drain_concatenates_multiple_chunks(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            _inject_chunk(engine, np.zeros(100, dtype=np.float32))
            _inject_chunk(engine, np.ones(200, dtype=np.float32))
            buf = engine.drain()

        assert len(buf.data) == 300

    def test_drain_computes_duration(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(sample_rate=16000)
            _inject_chunk(engine, np.zeros(16000, dtype=np.float32))
            buf = engine.drain()

        assert pytest.approx(buf.duration_seconds, abs=1e-6) == 1.0

    def test_drain_returns_correct_sample_rate(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(sample_rate=44100)
            buf = engine.drain()

        assert buf.sample_rate == 44100


# ---------------------------------------------------------------------------
# Gain
# ---------------------------------------------------------------------------


class TestCaptureEngineGain:
    def test_gain_applied_to_captured_audio(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(gain=2.0)
            chunk = np.ones(512, dtype=np.float32)
            _inject_chunk(engine, chunk)
            buf = engine.drain()

        np.testing.assert_array_almost_equal(buf.data, np.full(512, 2.0, dtype=np.float32))

    def test_zero_gain_produces_silence(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(gain=0.0)
            chunk = np.ones(512, dtype=np.float32)
            _inject_chunk(engine, chunk)
            buf = engine.drain()

        np.testing.assert_array_equal(buf.data, np.zeros(512, dtype=np.float32))

    @pytest.mark.parametrize("gain", [1.0, 0.5, 2.0])
    def test_chunk_is_float32(self, gain: float) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        engine._gain = gain
        _inject_chunk(engine, np.ones(256, dtype=np.float32))

        assert engine.drain().data.dtype == np.float32

    def test_unity_gain_chunk_is_independent_of_indata(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        indata = np.ones((256, 1), dtype=np.float32)
        engine._audio_callback(indata, 256, None, None)
        indata[:] = 7.0  # PortAudio reuses its buffer

        np.testing.assert_array_equal(engine.drain().data, np.ones(256, dtype=np.float32))

    def test_gain_chunk_is_independent_of_indata(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        engine._gain = 2.0
        indata = np.ones((256, 1), dtype=np.float32)
        engine._audio_callback(indata, 256, None, None)
        indata[:] = 7.0

        np.testing.assert_array_equal(engine.drain().data, np.full(256, 2.0, dtype=np.float32))

    def test_callback_and_buffer_receive_same_values(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        received: list[np.ndarray] = []
        engine = SounddeviceCaptureEngine()
        engine._gain = 1.5
        engine.register_chunk_callback(lambda chunk, sr: received.append(chunk))
        _inject_chunk(engine, np.ones(64, dtype=np.float32))

        assert received[0].dtype == np.float32
        np.testing.assert_array_equal(received[0], engine.drain().data)


# ---------------------------------------------------------------------------
# Status log rate limiting
# ---------------------------------------------------------------------------


class _FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class TestStatusLogRateLimit:
    @staticmethod
    def _collect() -> tuple[list[dict[str, object]], int]:
        from loguru import logger

        records: list[dict[str, object]] = []

        def sink(message: object) -> None:
            record = message.record  # type: ignore[attr-defined]
            if record["message"] == "sounddevice status":
                records.append(dict(record["extra"]))

        return records, logger.add(sink, level="DEBUG")

    def test_first_status_logged_then_suppressed_within_interval(self) -> None:
        from loguru import logger

        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        clock = _FakeClock()
        engine = SounddeviceCaptureEngine(clock=clock)
        records, sink_id = self._collect()
        try:
            for _ in range(50):
                engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "input overflow")
                clock.now += 0.01
        finally:
            logger.remove(sink_id)

        assert len(records) == 1
        assert records[0]["suppressed"] == 0

    def test_logs_again_after_interval_with_suppressed_count(self) -> None:
        from loguru import logger

        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        clock = _FakeClock()
        engine = SounddeviceCaptureEngine(clock=clock)
        records, sink_id = self._collect()
        try:
            engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "input overflow")
            for _ in range(3):
                clock.now += 0.2
                engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "input overflow")
            clock.now += 1.0
            engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "input overflow")
            engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "input overflow")
        finally:
            logger.remove(sink_id)

        assert [r["suppressed"] for r in records] == [0, 3]

    def test_no_log_when_status_is_clear(self) -> None:
        from loguru import logger

        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine(clock=_FakeClock())
        records, sink_id = self._collect()
        try:
            _inject_chunk(engine, np.zeros(64, dtype=np.float32))
        finally:
            logger.remove(sink_id)

        assert records == []

    def test_start_resets_rate_limit_state(self) -> None:
        from loguru import logger

        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()
        clock = _FakeClock()
        engine = SounddeviceCaptureEngine(clock=clock)
        records, sink_id = self._collect()
        try:
            with patch.dict("sys.modules", {"sounddevice": sd_mock}):
                engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "overflow")
                engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "overflow")
                engine.start()
                engine._audio_callback(np.zeros((64, 1), np.float32), 64, None, "overflow")
        finally:
            logger.remove(sink_id)

        assert [r["suppressed"] for r in records] == [0, 0]


# ---------------------------------------------------------------------------
# Chunk callbacks
# ---------------------------------------------------------------------------


class TestChunkCallbacks:
    def test_registered_callback_receives_chunks(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        received: list[tuple[np.ndarray, int]] = []

        def cb(chunk: np.ndarray, sr: int) -> None:
            received.append((chunk.copy(), sr))

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(sample_rate=16000)
            engine.register_chunk_callback(cb)
            data = np.ones(256, dtype=np.float32)
            _inject_chunk(engine, data)

        assert len(received) == 1
        assert received[0][1] == 16000

    def test_multiple_callbacks_all_called(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        calls_a: list[int] = []
        calls_b: list[int] = []

        def cb_a(chunk: np.ndarray, sr: int) -> None:
            calls_a.append(sr)

        def cb_b(chunk: np.ndarray, sr: int) -> None:
            calls_b.append(sr)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.register_chunk_callback(cb_a)
            engine.register_chunk_callback(cb_b)
            _inject_chunk(engine, np.zeros(128, dtype=np.float32))

        assert len(calls_a) == 1
        assert len(calls_b) == 1

    def test_unregistered_callback_not_called(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        calls: list[int] = []

        def cb(chunk: np.ndarray, sr: int) -> None:
            calls.append(sr)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.register_chunk_callback(cb)
            engine.unregister_chunk_callback(cb)
            _inject_chunk(engine, np.zeros(128, dtype=np.float32))

        assert calls == []

    def test_registering_same_callback_twice_calls_it_once(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        calls: list[int] = []

        def cb(chunk: np.ndarray, sr: int) -> None:
            calls.append(sr)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.register_chunk_callback(cb)
            engine.register_chunk_callback(cb)  # duplicate - must be ignored
            _inject_chunk(engine, np.zeros(128, dtype=np.float32))

        assert len(calls) == 1

    def test_unregister_nonexistent_callback_is_safe(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        engine.unregister_chunk_callback(lambda c, sr: None)  # must not raise

    def test_callback_exception_does_not_stop_other_callbacks(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        calls_b: list[int] = []

        def bad_cb(chunk: np.ndarray, sr: int) -> None:
            raise RuntimeError("oops")

        def good_cb(chunk: np.ndarray, sr: int) -> None:
            calls_b.append(sr)

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.register_chunk_callback(bad_cb)
            engine.register_chunk_callback(good_cb)
            _inject_chunk(engine, np.zeros(128, dtype=np.float32))

        assert len(calls_b) == 1


# ---------------------------------------------------------------------------
# handle_device_change
# ---------------------------------------------------------------------------


class TestHandleDeviceChange:
    def _make_device(self, id_: str, name: str = "Mic") -> AudioDevice:
        return AudioDevice(
            id=id_,
            name=name,
            host_api="Windows WASAPI",
            is_default=False,
            max_input_channels=1,
            default_sample_rate=44100.0,
        )

    def test_no_action_when_not_recording(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        engine = SounddeviceCaptureEngine()
        engine.handle_device_change([self._make_device("0")])  # must not raise

    def test_no_action_when_device_id_is_none(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id=None)
            engine.handle_device_change([])  # no active device_id - should not stop

        assert engine.is_recording() is True
        engine.stop()

    def test_device_change_then_next_hold_opens_a_fresh_stream(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        stream = _make_mock_stream()
        sd_mock.InputStream.return_value = stream
        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start()
            engine.stop()
            engine.handle_device_change([self._make_device("0")])
            engine.start()
            assert sd_mock.InputStream.call_count == 2
            engine.close()

    def test_stops_and_restarts_when_device_removed(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id="5")
            # Device "5" is no longer in available_devices
            engine.handle_device_change([self._make_device("0"), self._make_device("1")])
            assert engine.is_recording() is True  # restarted on default
            assert engine.device_id is None  # switched to default
            engine.stop()

    def test_no_restart_when_device_still_present(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        sd_mock.InputStream.return_value = _make_mock_stream()

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id="2")
            engine.handle_device_change([self._make_device("2")])

        assert sd_mock.InputStream.call_count == 1  # only the initial start
        engine.stop()

    def test_graceful_when_restart_fails(self) -> None:
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        sd_mock = MagicMock()
        first_stream = _make_mock_stream()
        sd_mock.InputStream.side_effect = [first_stream, RuntimeError("device gone")]

        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            engine = SounddeviceCaptureEngine()
            engine.start(device_id="9")
            # Device removed AND restart fails - should not raise
            engine.handle_device_change([self._make_device("0")])

        assert engine.is_recording() is False
