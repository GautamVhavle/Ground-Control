"""Unit tests for the Silero VAD (faster-whisper ONNX backend)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from groundcontrol.vad._silero import SileroVoiceActivityDetector
from groundcontrol.vad._types import VadError

_BACKEND = "groundcontrol.vad._silero._require_backend"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _silence(n: int = 512) -> np.ndarray:
    return np.zeros(n, dtype=np.float32)


def _ramp(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float32)


def _make_backend(
    probs: np.ndarray | None = None,
    stamps: list[dict[str, int]] | None = None,
) -> SimpleNamespace:
    """Return a fake ``faster_whisper.vad`` module; the model echoes *probs*."""
    model = MagicMock(name="model")
    model.side_effect = lambda audio: (
        probs if probs is not None else np.full((len(audio) // 512, 1), 0.5, dtype=np.float32)
    )
    return SimpleNamespace(
        get_vad_model=MagicMock(return_value=model),
        get_speech_timestamps=MagicMock(return_value=stamps if stamps is not None else []),
        VadOptions=MagicMock(name="VadOptions"),
        model=model,
    )


def _loaded(backend: SimpleNamespace) -> SileroVoiceActivityDetector:
    vad = SileroVoiceActivityDetector()
    with patch(_BACKEND, return_value=backend):
        vad.load()
    return vad


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


class TestSileroLifecycle:
    def test_not_loaded_initially(self) -> None:
        assert SileroVoiceActivityDetector().is_loaded() is False

    def test_load_sets_is_loaded(self) -> None:
        assert _loaded(_make_backend()).is_loaded() is True

    def test_load_is_idempotent(self) -> None:
        backend = _make_backend()
        vad = SileroVoiceActivityDetector()
        with patch(_BACKEND, return_value=backend):
            vad.load()
            vad.load()
        backend.get_vad_model.assert_called_once()

    def test_unload_clears_model(self) -> None:
        vad = _loaded(_make_backend())
        vad.unload()
        assert vad.is_loaded() is False

    def test_load_raises_vad_error_when_package_missing(self) -> None:
        vad = SileroVoiceActivityDetector()
        with patch.dict("sys.modules", {"faster_whisper": None}):
            with pytest.raises(VadError, match="faster-whisper not installed"):
                vad.load()
        assert vad.is_loaded() is False

    def test_load_raises_vad_error_on_model_failure(self) -> None:
        backend = _make_backend()
        backend.get_vad_model.side_effect = RuntimeError("onnxruntime missing")
        vad = SileroVoiceActivityDetector()
        with patch(_BACKEND, return_value=backend):
            with pytest.raises(VadError, match="Failed to load Silero VAD model"):
                vad.load()
        assert vad.is_loaded() is False


# ---------------------------------------------------------------------------
# speech_probabilities()
# ---------------------------------------------------------------------------


class TestSpeechProbabilities:
    def test_pads_to_multiple_of_512(self) -> None:
        backend = _make_backend()
        vad = _loaded(backend)

        result = vad.speech_probabilities(_ramp(600))

        (padded,) = backend.model.call_args.args
        assert len(padded) == 1024
        np.testing.assert_array_equal(padded[:600], _ramp(600))
        np.testing.assert_array_equal(padded[600:], np.zeros(424, dtype=np.float32))
        assert result.shape == (2,)

    def test_exact_multiple_is_not_padded(self) -> None:
        backend = _make_backend()
        vad = _loaded(backend)

        vad.speech_probabilities(_silence(1024))

        (passed,) = backend.model.call_args.args
        assert len(passed) == 1024

    def test_returns_flat_float32_per_window_values(self) -> None:
        raw = np.array([[0.1], [0.9], [0.4]], dtype=np.float32)
        vad = _loaded(_make_backend(probs=raw))

        result = vad.speech_probabilities(_silence(1536))

        assert result.dtype == np.float32
        np.testing.assert_allclose(result, [0.1, 0.9, 0.4])

    def test_empty_input_returns_empty_array_without_inference(self) -> None:
        backend = _make_backend()
        vad = _loaded(backend)

        result = vad.speech_probabilities(np.empty(0, dtype=np.float32))

        assert result.shape == (0,)
        assert result.dtype == np.float32
        backend.model.assert_not_called()

    def test_loads_lazily(self) -> None:
        backend = _make_backend()
        vad = SileroVoiceActivityDetector()
        with patch(_BACKEND, return_value=backend):
            vad.speech_probabilities(_silence(512))
        assert vad.is_loaded() is True

    def test_inference_failure_raises_vad_error(self) -> None:
        backend = _make_backend()
        backend.model.side_effect = RuntimeError("onnx error")
        vad = _loaded(backend)
        with pytest.raises(VadError, match="VAD inference failed"):
            vad.speech_probabilities(_silence(512))


# ---------------------------------------------------------------------------
# detect()
# ---------------------------------------------------------------------------


class TestSileroDetect:
    def test_returns_mean_of_window_probabilities(self) -> None:
        raw = np.array([[0.2], [0.6]], dtype=np.float32)
        backend = _make_backend(probs=raw)
        vad = _loaded(backend)

        result = vad.detect(_silence(600), 16000)

        assert result == pytest.approx(0.4)
        (padded,) = backend.model.call_args.args
        assert len(padded) % 512 == 0

    def test_empty_audio_returns_zero(self) -> None:
        vad = _loaded(_make_backend())
        assert vad.detect(np.empty(0, dtype=np.float32), 16000) == 0.0

    @pytest.mark.parametrize("rate", [8000, 44100])
    def test_unsupported_rate_raises(self, rate: int) -> None:
        vad = _loaded(_make_backend())
        with pytest.raises(VadError, match="Unsupported sample rate"):
            vad.detect(_silence(512), rate)

    def test_loads_model_lazily(self) -> None:
        vad = SileroVoiceActivityDetector()
        with patch(_BACKEND, return_value=_make_backend()):
            vad.detect(_silence(512), 16000)
        assert vad.is_loaded() is True


# ---------------------------------------------------------------------------
# filter_speech()
# ---------------------------------------------------------------------------


class TestSileroFilterSpeech:
    def test_concatenates_stamp_ranges(self) -> None:
        backend = _make_backend(stamps=[{"start": 10, "end": 20}, {"start": 100, "end": 105}])
        vad = _loaded(backend)
        audio = _ramp(200)

        with patch(_BACKEND, return_value=backend):
            result = vad.filter_speech(audio, 16000, threshold=0.5)

        expected = np.concatenate([audio[10:20], audio[100:105]])
        np.testing.assert_array_equal(result, expected)
        assert result.dtype == np.float32

    def test_returns_empty_when_no_stamps(self) -> None:
        backend = _make_backend(stamps=[])
        vad = _loaded(backend)

        with patch(_BACKEND, return_value=backend):
            result = vad.filter_speech(_silence(1024), 16000, threshold=0.5)

        assert result.shape == (0,)
        assert result.dtype == np.float32

    def test_returns_empty_on_empty_audio(self) -> None:
        backend = _make_backend()
        vad = _loaded(backend)

        with patch(_BACKEND, return_value=backend):
            result = vad.filter_speech(np.empty(0, dtype=np.float32), 16000, threshold=0.5)

        assert len(result) == 0
        backend.get_speech_timestamps.assert_not_called()

    def test_threshold_and_constants_passed_to_vad_options(self) -> None:
        from groundcontrol.vad import _silero

        backend = _make_backend(stamps=[])
        vad = _loaded(backend)

        with patch(_BACKEND, return_value=backend):
            vad.filter_speech(_silence(1024), 16000, threshold=0.65)

        backend.VadOptions.assert_called_once_with(
            threshold=0.65,
            min_speech_duration_ms=_silero._MIN_SPEECH_DURATION_MS,
            min_silence_duration_ms=_silero._MIN_SILENCE_DURATION_MS,
            speech_pad_ms=_silero._SPEECH_PAD_MS,
        )
        args, kwargs = backend.get_speech_timestamps.call_args
        assert args[1] is backend.VadOptions.return_value
        assert kwargs == {"sampling_rate": 16000}

    @pytest.mark.parametrize("rate", [8000, 22050])
    def test_unsupported_rate_raises(self, rate: int) -> None:
        vad = _loaded(_make_backend())
        with pytest.raises(VadError, match="Unsupported sample rate"):
            vad.filter_speech(_silence(512), rate, threshold=0.5)

    def test_backend_failure_raises_vad_error(self) -> None:
        backend = _make_backend()
        backend.get_speech_timestamps.side_effect = RuntimeError("inference error")
        vad = _loaded(backend)

        with patch(_BACKEND, return_value=backend):
            with pytest.raises(VadError, match="VAD filter_speech failed"):
                vad.filter_speech(_silence(512), 16000, threshold=0.5)


# ---------------------------------------------------------------------------
# Real model (bundled with faster-whisper; no network)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestRealModel:
    def test_silence_has_low_speech_probability(self) -> None:
        vad = SileroVoiceActivityDetector()
        vad.load()
        assert vad.detect(np.zeros(16000, dtype=np.float32), 16000) < 0.2


# ---------------------------------------------------------------------------
# VAD singleton accessors
# ---------------------------------------------------------------------------


class TestVadSingletons:
    def test_get_vad_returns_silero_instance(self) -> None:
        import groundcontrol.vad as _mod
        from groundcontrol.vad import get_vad

        _mod._vad = None
        assert isinstance(get_vad(), SileroVoiceActivityDetector)

    def test_get_vad_returns_same_instance(self) -> None:
        import groundcontrol.vad as _mod
        from groundcontrol.vad import get_vad

        _mod._vad = None
        assert get_vad() is get_vad()

    def test_set_vad_replaces_singleton(self) -> None:
        import groundcontrol.vad as _mod
        from groundcontrol.vad import get_vad, set_vad

        mock_vad: Any = MagicMock()
        set_vad(mock_vad)
        assert get_vad() is mock_vad
        _mod._vad = None
