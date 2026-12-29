"""Unit tests for audio device manager (Task 3.1)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.audio._types import AudioDevice, AudioError

if TYPE_CHECKING:
    from collections.abc import Callable

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_audio_device(
    id_: str = "0",
    name: str = "Test Mic",
    host_api: str = "Windows WASAPI",
    is_default: bool = False,
    max_input_channels: int = 2,
    default_sample_rate: float = 44100.0,
) -> AudioDevice:
    return AudioDevice(
        id=id_,
        name=name,
        host_api=host_api,
        is_default=is_default,
        max_input_channels=max_input_channels,
        default_sample_rate=default_sample_rate,
    )


def _make_sd_device_info(
    name: str = "Test Mic",
    max_input_channels: int = 2,
    default_samplerate: float = 44100.0,
    hostapi: int = 0,
) -> dict[str, object]:
    return {
        "name": name,
        "max_input_channels": max_input_channels,
        "default_samplerate": default_samplerate,
        "hostapi": hostapi,
    }


# ---------------------------------------------------------------------------
# _require_sounddevice helper
# ---------------------------------------------------------------------------


class TestRequireSounddevice:
    def test_returns_module_when_installed(self) -> None:
        from groundcontrol.audio._devices import _require_sounddevice

        sd_mock = MagicMock()
        with patch.dict("sys.modules", {"sounddevice": sd_mock}):
            result = _require_sounddevice()
        assert result is sd_mock

    def test_raises_audio_error_when_missing(self) -> None:
        from groundcontrol.audio._devices import _require_sounddevice

        with patch.dict("sys.modules", {"sounddevice": None}):
            with pytest.raises(AudioError, match="sounddevice not installed"):
                _require_sounddevice()


# ---------------------------------------------------------------------------
# _query_input_devices
# ---------------------------------------------------------------------------


class TestQueryInputDevices:
    def _make_sd_mock(
        self,
        all_devices: list[dict[str, object]],
        default_name: str = "",
        default_hostapi: int = 0,
    ) -> MagicMock:
        sd = MagicMock()

        def query_devices(kind: str | None = None) -> object:
            if kind == "input":
                return {"name": default_name, "hostapi": default_hostapi}
            return all_devices

        sd.query_devices.side_effect = query_devices
        sd.query_hostapis.return_value = [{"name": "Windows WASAPI"}]
        return sd

    def test_filters_out_output_only_devices(self) -> None:
        from groundcontrol.audio._devices import _query_input_devices

        all_devs = [
            _make_sd_device_info("Mic", max_input_channels=2),
            _make_sd_device_info("Speaker", max_input_channels=0),
        ]
        sd = self._make_sd_mock(all_devs, default_name="Mic")

        with patch.dict("sys.modules", {"sounddevice": sd}):
            devices = _query_input_devices()

        assert len(devices) == 1
        assert devices[0].name == "Mic"

    def test_returns_audio_device_objects(self) -> None:
        from groundcontrol.audio._devices import _query_input_devices

        all_devs = [
            _make_sd_device_info("My Mic", max_input_channels=1, default_samplerate=48000.0)
        ]
        sd = self._make_sd_mock(all_devs, default_name="My Mic")

        with patch.dict("sys.modules", {"sounddevice": sd}):
            devices = _query_input_devices()

        assert len(devices) == 1
        d = devices[0]
        assert isinstance(d, AudioDevice)
        assert d.id == "0"
        assert d.name == "My Mic"
        assert d.default_sample_rate == 48000.0
        assert d.max_input_channels == 1

    def test_marks_default_device(self) -> None:
        from groundcontrol.audio._devices import _query_input_devices

        all_devs = [
            _make_sd_device_info("Mic A"),
            _make_sd_device_info("Mic B"),
        ]
        sd = self._make_sd_mock(all_devs, default_name="Mic B")

        with patch.dict("sys.modules", {"sounddevice": sd}):
            devices = _query_input_devices()

        defaults = [d for d in devices if d.is_default]
        assert len(defaults) == 1
        assert defaults[0].name == "Mic B"

    def test_raises_audio_error_on_query_failure(self) -> None:
        from groundcontrol.audio._devices import _query_input_devices

        sd = MagicMock()
        sd.query_devices.side_effect = RuntimeError("PortAudio error")

        with patch.dict("sys.modules", {"sounddevice": sd}):
            with pytest.raises(AudioError, match="Failed to query audio devices"):
                _query_input_devices()

    def test_returns_empty_list_when_no_input_devices(self) -> None:
        from groundcontrol.audio._devices import _query_input_devices

        sd = self._make_sd_mock([], default_name="")

        with patch.dict("sys.modules", {"sounddevice": sd}):
            devices = _query_input_devices()

        assert devices == []


# ---------------------------------------------------------------------------
# SounddeviceDeviceManager.list_devices
# ---------------------------------------------------------------------------


class TestDeviceManagerListDevices:
    def test_busy_query_does_not_rescan_and_cached_snapshot_is_reused(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        clock = MagicMock(return_value=0.0)
        busy = MagicMock(return_value=False)
        first = [_make_audio_device("0")]
        second = [_make_audio_device("1")]
        with patch(
            "groundcontrol.audio._devices._query_input_devices", side_effect=[first, second]
        ) as query:
            manager = SounddeviceDeviceManager(is_audio_busy=busy, clock=clock)
            assert manager.list_devices() == first
            assert manager.get_default_device() == first[0]
            clock.return_value = 3.0
            busy.return_value = True
            assert manager.list_devices() == first
            query.assert_called_once_with(rescan=True)
            busy.return_value = False
            assert manager.list_devices() == second
            assert query.call_count == 2
            query.assert_called_with(rescan=True)

    def test_initial_query_while_busy_skips_rescan(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=[]) as query:
            manager = SounddeviceDeviceManager(is_audio_busy=lambda: True)
            assert manager.list_devices() == []
            query.assert_called_once_with(rescan=False)

    def test_output_devices_skip_rescan_while_busy_and_refresh_after_ttl(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        clock = MagicMock(return_value=0.0)
        busy = MagicMock(return_value=False)
        with patch(
            "groundcontrol.audio._devices._query_output_devices", side_effect=[[], []]
        ) as query:
            manager = SounddeviceDeviceManager(is_audio_busy=busy, clock=clock)
            assert manager.list_output_devices() == []
            clock.return_value = 3.0
            busy.return_value = True
            assert manager.list_output_devices() == []
            query.assert_called_once_with(rescan=True)
            busy.return_value = False
            assert manager.list_output_devices() == []
            assert query.call_count == 2

    def test_input_and_output_share_one_rescan_window(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with (
            patch("groundcontrol.audio._devices._query_input_devices", return_value=[]) as inputs,
            patch("groundcontrol.audio._devices._query_output_devices", return_value=[]) as outputs,
        ):
            manager = SounddeviceDeviceManager(clock=lambda: 0.0)
            manager.list_devices()
            manager.list_output_devices()
            inputs.assert_called_once_with(rescan=True)
            outputs.assert_called_once_with(rescan=False)

    def test_initial_output_query_while_busy_skips_rescan(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with patch("groundcontrol.audio._devices._query_output_devices", return_value=[]) as query:
            manager = SounddeviceDeviceManager(is_audio_busy=lambda: True)
            assert manager.list_output_devices() == []
            query.assert_called_once_with(rescan=False)

    def test_poll_skips_query_while_audio_busy(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        first = [_make_audio_device("0")]
        changed = [_make_audio_device("1")]
        with patch(
            "groundcontrol.audio._devices._query_input_devices", side_effect=[first, changed]
        ) as query:
            manager = SounddeviceDeviceManager(is_audio_busy=lambda: True)
            callback = MagicMock()
            manager._callbacks.append(callback)
            manager._stop_event.wait = MagicMock(side_effect=[False, True])
            manager._poll_loop()
            query.assert_called_once_with(rescan=False)
            callback.assert_not_called()

    def test_delegates_to_query_input_devices(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        expected = [_make_audio_device()]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=expected):
            manager = SounddeviceDeviceManager()
            devices = manager.list_devices()

        assert devices == expected

    def test_raises_audio_error_on_failure(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with patch(
            "groundcontrol.audio._devices._query_input_devices",
            side_effect=AudioError("no devices"),
        ):
            manager = SounddeviceDeviceManager()
            with pytest.raises(AudioError):
                manager.list_devices()


# ---------------------------------------------------------------------------
# SounddeviceDeviceManager.get_default_device
# ---------------------------------------------------------------------------


class TestDeviceManagerGetDefaultDevice:
    def test_returns_device_marked_as_default(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [
            _make_audio_device("0", "Mic A", is_default=False),
            _make_audio_device("1", "Mic B", is_default=True),
        ]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            result = manager.get_default_device()

        assert result is not None
        assert result.name == "Mic B"

    def test_returns_first_device_when_none_marked_default(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [
            _make_audio_device("0", "Mic A", is_default=False),
            _make_audio_device("1", "Mic B", is_default=False),
        ]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            result = manager.get_default_device()

        assert result is not None
        assert result.name == "Mic A"

    def test_returns_none_when_no_devices(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=[]):
            manager = SounddeviceDeviceManager()
            result = manager.get_default_device()

        assert result is None


# ---------------------------------------------------------------------------
# SounddeviceDeviceManager.get_device_by_id
# ---------------------------------------------------------------------------


class TestDeviceManagerGetDeviceById:
    def test_returns_device_with_matching_id(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [
            _make_audio_device("0", "Mic A"),
            _make_audio_device("1", "Mic B"),
        ]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            result = manager.get_device_by_id("1")

        assert result is not None
        assert result.name == "Mic B"

    def test_returns_none_when_id_not_found(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=[]):
            manager = SounddeviceDeviceManager()
            result = manager.get_device_by_id("99")

        assert result is None


# ---------------------------------------------------------------------------
# SounddeviceDeviceManager.start_monitoring / stop_monitoring
# ---------------------------------------------------------------------------


class TestDeviceManagerMonitoring:
    def test_start_monitoring_registers_callback(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device()]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            cb: Callable[[list[AudioDevice]], None] = MagicMock()
            manager.start_monitoring(cb)
            manager.stop_monitoring()

        assert True  # No exception

    def test_stop_monitoring_is_idempotent(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        manager = SounddeviceDeviceManager()
        manager.stop_monitoring()  # called before start - must not raise
        manager.stop_monitoring()

    def test_same_callback_registered_only_once(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device()]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            cb: Callable[[list[AudioDevice]], None] = MagicMock()
            manager.start_monitoring(cb)
            manager.start_monitoring(cb)  # second call - must not duplicate
            manager.stop_monitoring()

        assert manager._callbacks == []  # type: ignore[attr-defined]  # cleared by stop

    def test_stop_clears_callbacks(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device()]

        with patch("groundcontrol.audio._devices._query_input_devices", return_value=devices):
            manager = SounddeviceDeviceManager()
            cb: Callable[[list[AudioDevice]], None] = MagicMock()
            manager.start_monitoring(cb)
            manager.stop_monitoring()

        assert manager._callbacks == []  # type: ignore[attr-defined]

    def test_callback_invoked_on_device_change(self) -> None:
        """Verify the polling thread fires the callback when device set changes."""
        import threading

        from groundcontrol.audio._devices import SounddeviceDeviceManager

        initial_devices = [_make_audio_device("0", "Mic A")]
        changed_devices = [_make_audio_device("0", "Mic A"), _make_audio_device("1", "Mic B")]
        call_count = [0]

        query_calls = [0]

        def _fake_query(rescan: bool = True) -> list[AudioDevice]:
            n = query_calls[0]
            query_calls[0] += 1
            # First call (initial snapshot in _poll_loop), subsequent calls return changed
            if n == 0:
                return initial_devices
            return changed_devices

        callback_event = threading.Event()

        def cb(devices: list[AudioDevice]) -> None:
            call_count[0] += 1
            callback_event.set()

        with patch("groundcontrol.audio._devices._query_input_devices", side_effect=_fake_query):
            manager = SounddeviceDeviceManager()
            manager.start_monitoring(cb)
            fired = callback_event.wait(timeout=10.0)
            manager.stop_monitoring()

        assert fired, "Callback was not called within timeout"
        assert call_count[0] >= 1


class _FakeQuery:
    """Fake ``_query_input_devices`` that records calls and signals after N of them."""

    def __init__(self, snapshots: list[list[AudioDevice]], signal_after: int) -> None:
        import threading

        self._snapshots = snapshots
        self._signal_after = signal_after
        self.rescan_args: list[bool] = []
        self.reached = threading.Event()

    def __call__(self, *, rescan: bool = True) -> list[AudioDevice]:
        n = len(self.rescan_args)
        self.rescan_args.append(rescan)
        if len(self.rescan_args) >= self._signal_after:
            self.reached.set()
        return self._snapshots[min(n, len(self._snapshots) - 1)]


class _TickingClock:
    """Clock that advances 10 s per read so the cache TTL is always expired."""

    def __init__(self) -> None:
        import itertools

        self._ticks = itertools.count()

    def __call__(self) -> float:
        return next(self._ticks) * 10.0


class TestDeviceHotPlugPolling:
    def test_callback_fires_exactly_once_per_change(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        before = [_make_audio_device("0", "Mic A", is_default=True)]
        after = [*before, _make_audio_device("1", "Mic B")]
        query = _FakeQuery([before, after], signal_after=6)
        cb = MagicMock()

        with patch("groundcontrol.audio._devices._query_input_devices", query):
            manager = SounddeviceDeviceManager(clock=_TickingClock(), poll_interval=0.01)
            manager.start_monitoring(cb)
            assert query.reached.wait(timeout=5.0)
            manager.stop_monitoring()

        cb.assert_called_once_with(after)
        assert all(query.rescan_args[1:])

    def test_callback_not_fired_when_device_set_unchanged(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device("0", "Mic A", is_default=True)]
        query = _FakeQuery([devices], signal_after=5)
        cb = MagicMock()

        with patch("groundcontrol.audio._devices._query_input_devices", query):
            manager = SounddeviceDeviceManager(clock=_TickingClock(), poll_interval=0.01)
            manager.start_monitoring(cb)
            assert query.reached.wait(timeout=5.0)
            manager.stop_monitoring()

        cb.assert_not_called()

    def test_no_rescan_while_audio_busy(self) -> None:
        import threading

        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device("0", "Mic A", is_default=True)]
        query = _FakeQuery([devices], signal_after=10_000)
        busy_checks = 0
        polled = threading.Event()

        def busy() -> bool:
            nonlocal busy_checks
            busy_checks += 1
            if busy_checks >= 8:
                polled.set()
            return True

        cb = MagicMock()
        with patch("groundcontrol.audio._devices._query_input_devices", query):
            manager = SounddeviceDeviceManager(
                is_audio_busy=busy, clock=_TickingClock(), poll_interval=0.01
            )
            manager.start_monitoring(cb)
            assert polled.wait(timeout=5.0)
            manager.stop_monitoring()

        assert query.rescan_args == [False]  # initial snapshot only, never a rescan
        cb.assert_not_called()

    def test_stop_monitoring_ends_thread_and_stops_polling(self) -> None:
        import time

        from groundcontrol.audio._devices import SounddeviceDeviceManager

        devices = [_make_audio_device("0", "Mic A", is_default=True)]
        query = _FakeQuery([devices], signal_after=3)

        with patch("groundcontrol.audio._devices._query_input_devices", query):
            manager = SounddeviceDeviceManager(clock=_TickingClock(), poll_interval=0.01)
            manager.start_monitoring(MagicMock())
            thread = manager._monitor_thread  # type: ignore[attr-defined]
            assert thread is not None
            assert query.reached.wait(timeout=5.0)
            manager.stop_monitoring()

            assert not thread.is_alive()
            calls_after_stop = len(query.rescan_args)
            time.sleep(0.05)
            assert len(query.rescan_args) == calls_after_stop

    def test_callback_error_does_not_kill_monitor(self) -> None:
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        before = [_make_audio_device("0", "Mic A", is_default=True)]
        after = [*before, _make_audio_device("1", "Mic B")]
        query = _FakeQuery([before, after], signal_after=6)
        cb = MagicMock(side_effect=RuntimeError("boom"))

        with patch("groundcontrol.audio._devices._query_input_devices", query):
            manager = SounddeviceDeviceManager(clock=_TickingClock(), poll_interval=0.01)
            manager.start_monitoring(cb)
            assert query.reached.wait(timeout=5.0)
            thread = manager._monitor_thread  # type: ignore[attr-defined]
            assert thread is not None
            assert thread.is_alive()
            manager.stop_monitoring()

        cb.assert_called_once()


# ---------------------------------------------------------------------------
# Module-level singleton accessors
# ---------------------------------------------------------------------------


class TestAudioSingletons:
    def test_get_device_manager_returns_instance(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_device_manager
        from groundcontrol.audio._devices import SounddeviceDeviceManager

        _mod._device_manager = None
        mgr = get_device_manager()
        assert isinstance(mgr, SounddeviceDeviceManager)

    def test_get_device_manager_returns_same_instance(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_device_manager

        _mod._device_manager = None
        a = get_device_manager()
        b = get_device_manager()
        assert a is b

    def test_set_device_manager_replaces_singleton(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_device_manager, set_device_manager

        mock_mgr = MagicMock()
        set_device_manager(mock_mgr)
        assert get_device_manager() is mock_mgr
        _mod._device_manager = None

    def test_get_capture_engine_returns_instance(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_capture_engine
        from groundcontrol.audio._capture import SounddeviceCaptureEngine

        _mod._capture_engine = None
        engine = get_capture_engine()
        assert isinstance(engine, SounddeviceCaptureEngine)

    def test_get_capture_engine_returns_same_instance(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_capture_engine

        _mod._capture_engine = None
        a = get_capture_engine()
        b = get_capture_engine()
        assert a is b

    def test_set_capture_engine_replaces_singleton(self) -> None:
        import groundcontrol.audio as _mod
        from groundcontrol.audio import get_capture_engine, set_capture_engine

        mock_engine = MagicMock()
        set_capture_engine(mock_engine)
        assert get_capture_engine() is mock_engine
        _mod._capture_engine = None
