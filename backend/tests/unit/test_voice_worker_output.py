"""Unit tests for the voice worker output stream factories (no real sound device)."""

from __future__ import annotations

import sys
import threading
import types
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest

from groundcontrol_voice_worker.output import (
    DeviceError,
    NullOutputStream,
    _device_arg,
    null_stream_factory,
    sounddevice_stream_factory,
)
from groundcontrol_voice_worker.player import BLOCK_FRAMES
from groundcontrol_voice_worker.protocol import SAMPLE_RATE

if TYPE_CHECKING:
    from numpy.typing import NDArray

pytestmark = pytest.mark.unit


class _PortAudioError(Exception):
    pass


class _WasapiSettings:
    def __init__(self, *, auto_convert: bool) -> None:
        self.auto_convert = auto_convert


class _FakeOutputStream:
    def __init__(self, sd: _FakeSoundDevice, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.started = False
        sd.created.append(self)
        if sd.failures:
            raise sd.failures.pop(0)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        pass

    def close(self) -> None:
        pass


class _FakeSoundDevice(types.ModuleType):
    """Stand-in for the ``sounddevice`` module."""

    def __init__(
        self, *, hostapi: str = "MME", default_rate: int = 48_000, failures: list[Exception]
    ) -> None:
        super().__init__("sounddevice")
        self.hostapi = hostapi
        self.default_rate = default_rate
        self.failures = failures
        self.created: list[_FakeOutputStream] = []
        self.queried: list[tuple[object, ...]] = []
        self.PortAudioError = _PortAudioError
        self.WasapiSettings = _WasapiSettings

    def query_devices(self, *args: object, kind: str) -> dict[str, object]:
        self.queried.append((*args, kind))
        return {"hostapi": 1, "default_samplerate": float(self.default_rate)}

    def query_hostapis(self, index: int) -> dict[str, object]:
        assert index == 1
        return {"name": self.hostapi}

    def OutputStream(self, **kwargs: Any) -> _FakeOutputStream:  # noqa: N802
        return _FakeOutputStream(self, **kwargs)


def _install(monkeypatch: pytest.MonkeyPatch, sd: _FakeSoundDevice) -> None:
    monkeypatch.setitem(sys.modules, "sounddevice", sd)


def _noop_render(_out: NDArray[np.float32], _frames: int) -> None:
    pass


@pytest.mark.parametrize(
    ("device", "expected"),
    [(None, None), ("3", 3), ("Speakers (Realtek)", "Speakers (Realtek)"), ("", "")],
)
def test_device_arg(device: str | None, expected: int | str | None) -> None:
    assert _device_arg(device) == expected


def test_sounddevice_opens_at_native_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    sd = _FakeSoundDevice(failures=[])
    _install(monkeypatch, sd)
    rendered: list[int] = []

    def render(_out: NDArray[np.float32], frames: int) -> None:
        rendered.append(frames)

    stream, rate = sounddevice_stream_factory("4", render)
    assert rate == SAMPLE_RATE
    assert stream is sd.created[0]
    assert sd.created[0].started
    assert sd.queried == [(4, "output")]
    kwargs = sd.created[0].kwargs
    assert kwargs["device"] == 4
    assert kwargs["samplerate"] == SAMPLE_RATE
    assert kwargs["blocksize"] == BLOCK_FRAMES
    assert kwargs["extra_settings"] is None

    callback = kwargs["callback"]
    out = np.zeros((BLOCK_FRAMES, 1), dtype=np.float32)
    callback(out, BLOCK_FRAMES, None, "output underflow")
    callback(out, BLOCK_FRAMES, None, None)
    assert rendered == [BLOCK_FRAMES, BLOCK_FRAMES]


def test_sounddevice_default_device_query(monkeypatch: pytest.MonkeyPatch) -> None:
    sd = _FakeSoundDevice(failures=[])
    _install(monkeypatch, sd)
    sounddevice_stream_factory(None, _noop_render)
    assert sd.queried == [("output",)]
    assert sd.created[0].kwargs["device"] is None


def test_sounddevice_falls_back_to_wasapi_auto_convert(monkeypatch: pytest.MonkeyPatch) -> None:
    sd = _FakeSoundDevice(hostapi="Windows WASAPI", failures=[_PortAudioError("bad rate")])
    _install(monkeypatch, sd)
    stream, rate = sounddevice_stream_factory(None, _noop_render)
    assert rate == SAMPLE_RATE
    assert stream is sd.created[1]
    extra = sd.created[1].kwargs["extra_settings"]
    assert isinstance(extra, _WasapiSettings)
    assert extra.auto_convert is True


def test_sounddevice_falls_back_to_default_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    sd = _FakeSoundDevice(default_rate=44_100, failures=[ValueError("bad rate")])
    _install(monkeypatch, sd)
    stream, rate = sounddevice_stream_factory("Speakers", _noop_render)
    assert rate == 44_100
    assert stream is sd.created[1]
    assert sd.created[1].kwargs["blocksize"] == BLOCK_FRAMES * 44_100 // SAMPLE_RATE
    assert sd.created[1].kwargs["device"] == "Speakers"


def test_sounddevice_all_attempts_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    sd = _FakeSoundDevice(
        hostapi="Windows WASAPI",
        failures=[_PortAudioError("a"), _PortAudioError("b"), _PortAudioError("last")],
    )
    _install(monkeypatch, sd)
    with pytest.raises(DeviceError, match=r"default.*last"):
        sounddevice_stream_factory(None, _noop_render)
    assert len(sd.created) == 3


def test_null_stream_renders_in_real_time_until_stopped() -> None:
    calls: list[int] = []
    shapes: list[tuple[int, ...]] = []
    enough = threading.Event()

    def render(out: NDArray[np.float32], frames: int) -> None:
        calls.append(frames)
        shapes.append(out.shape)
        if len(calls) >= 3:
            enough.set()

    stream, rate = null_stream_factory("ignored", render)
    assert rate == SAMPLE_RATE
    assert isinstance(stream, NullOutputStream)
    assert enough.wait(timeout=2.0)
    stream.stop()
    count = len(calls)
    assert stream._thread is not None
    assert not stream._thread.is_alive()
    assert set(calls) == {BLOCK_FRAMES}
    assert set(shapes) == {(BLOCK_FRAMES, 1)}
    assert len(calls) == count
    stream.close()


def test_null_stream_stop_before_start_is_safe() -> None:
    stream = NullOutputStream(_noop_render)
    stream.stop()
    stream.close()
