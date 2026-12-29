"""Unit tests for KokoroSynth with fake onnxruntime and kokoro_onnx modules."""

from __future__ import annotations

import sys
import types
from typing import Any

import numpy as np
import pytest

from groundcontrol_voice_worker.engine import KokoroSynth, SynthError, SynthLoadError

pytestmark = pytest.mark.unit


class _SessionOptions:
    def __init__(self) -> None:
        self.graph_optimization_level: object = None
        self.intra_op_num_threads: int | None = None


class _Level:
    ORT_ENABLE_BASIC = "basic-level"
    ORT_ENABLE_ALL = "all-level"


class _VoicesPack:
    def __init__(self, files: list[str]) -> None:
        self.files = files


class _FakeKokoro:
    def __init__(self, voices: list[str], create_error: Exception | None = None) -> None:
        self.voices = _VoicesPack(voices)
        self.create_error = create_error
        self.created: list[tuple[str, str, float, str]] = []
        self.output: Any = [0.25, -0.5, 0.75]

    def create(self, text: str, *, voice: str, speed: float, lang: str) -> tuple[Any, int]:
        self.created.append((text, voice, speed, lang))
        if self.create_error is not None:
            raise self.create_error
        return self.output, 24_000


class _Env:
    """Installs fake ``onnxruntime`` and ``kokoro_onnx`` modules and records their use."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        voices: list[str],
        session_error: Exception | None = None,
    ) -> None:
        self.sessions: list[tuple[str, _SessionOptions, list[str]]] = []
        self.kokoro = _FakeKokoro(voices)
        self.voices_paths: list[str] = []
        env = self

        ort = types.ModuleType("onnxruntime")

        def inference_session(
            path: str, options: _SessionOptions, *, providers: list[str]
        ) -> object:
            if session_error is not None:
                raise session_error
            env.sessions.append((path, options, providers))
            return object()

        ort.SessionOptions = _SessionOptions  # type: ignore[attr-defined]
        ort.GraphOptimizationLevel = _Level  # type: ignore[attr-defined]
        ort.InferenceSession = inference_session  # type: ignore[attr-defined]

        class Kokoro:
            @staticmethod
            def from_session(_session: object, voices_path: str) -> _FakeKokoro:
                env.voices_paths.append(voices_path)
                return env.kokoro

        kokoro_onnx = types.ModuleType("kokoro_onnx")
        kokoro_onnx.Kokoro = Kokoro  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "onnxruntime", ort)
        monkeypatch.setitem(sys.modules, "kokoro_onnx", kokoro_onnx)


def test_synth_before_load_raises() -> None:
    with pytest.raises(SynthError, match="not loaded"):
        KokoroSynth().synth("hi", "af_heart", 1.0, "en-us")


def test_load_basic_graph_with_default_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    env = _Env(monkeypatch, voices=["bf_emma", "af_heart", "am_adam"])
    voices = KokoroSynth().load("m.onnx", "v.bin", 0, "basic")
    assert voices == ["af_heart", "am_adam", "bf_emma"]
    path, options, providers = env.sessions[0]
    assert path == "m.onnx"
    assert providers == ["CPUExecutionProvider"]
    assert options.graph_optimization_level == _Level.ORT_ENABLE_BASIC
    assert options.intra_op_num_threads is None
    assert env.voices_paths == ["v.bin"]
    assert env.kokoro.created == [("Hi.", "af_heart", 1.0, "en-us")]


def test_load_all_graph_with_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    env = _Env(monkeypatch, voices=["zm_x", "bf_emma"])
    voices = KokoroSynth().load("m.onnx", "v.bin", 3, "all")
    assert voices == ["bf_emma", "zm_x"]
    options = env.sessions[0][1]
    assert options.graph_optimization_level == _Level.ORT_ENABLE_ALL
    assert options.intra_op_num_threads == 3
    assert env.kokoro.created[0][1] == "bf_emma"


def test_load_empty_voices_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    _Env(monkeypatch, voices=[])
    synth = KokoroSynth()
    with pytest.raises(SynthLoadError, match="no voices"):
        synth.load("m.onnx", "v.bin", 0, "basic")
    with pytest.raises(SynthError):
        synth.synth("hi", "af_heart", 1.0, "en-us")


@pytest.mark.parametrize("error", [OSError("missing"), RuntimeError("ort crash"), ValueError("x")])
def test_load_session_failure(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    _Env(monkeypatch, voices=["af_heart"], session_error=error)
    with pytest.raises(SynthLoadError, match=type(error).__name__) as info:
        KokoroSynth().load("m.onnx", "v.bin", 0, "basic")
    assert info.value.__cause__ is error


def test_load_missing_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    _Env(monkeypatch, voices=["af_heart"])
    monkeypatch.setitem(sys.modules, "kokoro_onnx", None)
    with pytest.raises(SynthLoadError, match="kokoro_onnx"):
        KokoroSynth().load("m.onnx", "v.bin", 0, "basic")


def test_synth_after_load_returns_flat_float32(monkeypatch: pytest.MonkeyPatch) -> None:
    env = _Env(monkeypatch, voices=["af_heart"])
    synth = KokoroSynth()
    synth.load("m.onnx", "v.bin", 0, "basic")
    env.kokoro.output = np.array([[0.5], [-0.25]], dtype=np.float64)
    samples = synth.synth("Hello", "af_heart", 1.25, "en-gb")
    assert samples.dtype == np.float32
    assert samples.ndim == 1
    assert np.allclose(samples, [0.5, -0.25])
    assert env.kokoro.created[-1] == ("Hello", "af_heart", 1.25, "en-gb")


@pytest.mark.parametrize("error", [ValueError("bad voice"), RuntimeError("x"), KeyError("k")])
def test_synth_maps_errors(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    env = _Env(monkeypatch, voices=["af_heart"])
    synth = KokoroSynth()
    synth.load("m.onnx", "v.bin", 0, "basic")
    env.kokoro.create_error = error
    with pytest.raises(SynthError, match=type(error).__name__):
        synth.synth("Hello", "af_heart", 1.0, "en-us")
