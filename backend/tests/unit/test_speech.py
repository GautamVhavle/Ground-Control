"""Unit tests for the speech engine (Task 4.1)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from groundcontrol.models._types import ENGINE_WHISPER, ModelInfo, ModelType
from groundcontrol.speech._types import ModelMetadata, SpeechError, TranscriptionResult

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _silence(n: int = 512) -> np.ndarray:
    return np.zeros(n, dtype=np.float32)


def _make_segment(text: str, words: list[object] | None = None) -> MagicMock:
    seg = MagicMock()
    seg.text = text
    seg.words = words or []
    return seg


def _make_info(language: str = "en") -> MagicMock:
    info = MagicMock()
    info.language = language
    return info


def _make_faster_whisper_model(segments: list[MagicMock], info: MagicMock) -> MagicMock:
    model = MagicMock()
    model.transcribe.return_value = (iter(segments), info)
    return model


def _make_ctranslate2(cuda_count: int = 0) -> MagicMock:
    ct2 = MagicMock()
    ct2.get_cuda_device_count.return_value = cuda_count
    return ct2


def _make_faster_whisper_module(model: MagicMock) -> MagicMock:
    fw = MagicMock()
    fw.WhisperModel.return_value = model
    return fw


# ---------------------------------------------------------------------------
# WhisperEngine - lifecycle
# ---------------------------------------------------------------------------


class TestWhisperEngineLifecycle:
    def test_not_loaded_initially(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        assert engine.is_loaded() is False

    def test_load_raises_when_faster_whisper_missing(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        with patch.dict("sys.modules", {"ctranslate2": None, "faster_whisper": None}):
            engine = WhisperEngine()
            with pytest.raises(SpeechError, match="faster-whisper is not installed"):
                engine.load()

    def test_load_sets_is_loaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2()
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load()

        assert engine.is_loaded() is True

    def test_load_defaults_to_cpu_when_no_cuda(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2(cuda_count=0)
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._device == "cpu"
        assert engine._compute_type == "int8"

    def test_load_uses_cuda_when_available(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2(cuda_count=1)
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        # Patch sys.platform to bypass the Windows-only DLL availability check so
        # the test can exercise the CUDA path without requiring actual CUDA DLLs.
        with (
            patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}),
            patch("sys.platform", "linux"),
            patch("groundcontrol.speech._whisper.read_stored_weight_dtype", return_value="float16"),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._device == "cuda"
        assert engine._compute_type == "float16"

    def test_load_uses_int8_float16_on_cuda_for_int8_weights(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(cuda_count=1), "faster_whisper": fw},
            ),
            patch("sys.platform", "linux"),
            patch("groundcontrol.speech._whisper.read_stored_weight_dtype", return_value="int8"),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._compute_type == "int8_float16"
        assert fw.WhisperModel.call_args.kwargs["compute_type"] == "int8_float16"

    def test_int8_float16_unsupported_falls_back_to_float16(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        good_model = _make_faster_whisper_model([], _make_info())
        fw = MagicMock()
        fw.WhisperModel.side_effect = [ValueError("int8_float16 not supported"), good_model]

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(cuda_count=1), "faster_whisper": fw},
            ),
            patch("sys.platform", "linux"),
            patch("groundcontrol.speech._whisper.read_stored_weight_dtype", return_value="int8"),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine.is_loaded() is True
        assert engine._device == "cuda"
        assert engine._compute_type == "float16"
        compute_types = [c.kwargs["compute_type"] for c in fw.WhisperModel.call_args_list]
        assert compute_types == ["int8_float16", "float16"]

    def test_unrelated_value_error_is_not_swallowed(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = MagicMock()
        fw.WhisperModel.side_effect = ValueError("bad model")

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(cuda_count=0), "faster_whisper": fw},
            ),
            patch("groundcontrol.speech._whisper.read_stored_weight_dtype", return_value="int8"),
        ):
            engine = WhisperEngine()
            with pytest.raises(SpeechError, match="bad model"):
                engine.load(device="cpu")

        assert fw.WhisperModel.call_count == 1

    def test_frozen_load_finds_nvidia_bins_and_uses_cuda(self) -> None:
        from pathlib import Path

        from groundcontrol.speech._whisper import WhisperEngine
        from groundcontrol.system import _cuda_dll

        bin_dir = Path("C:/bundle/_internal/nvidia/cublas/bin")
        model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(model)

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(1), "faster_whisper": fw},
            ),
            patch("sys.platform", "win32"),
            patch("sys.frozen", True, create=True),
            patch("sys._MEIPASS", "C:/bundle/_internal", create=True),
            patch.object(_cuda_dll, "cuda_bin_dirs", return_value=[bin_dir]),
            patch("pathlib.Path.is_dir", return_value=False),
            patch("pathlib.Path.exists", return_value=True),
            patch("os.add_dll_directory", create=True),
            patch("ctypes.windll", create=True) as loader,
            patch("groundcontrol.speech._whisper.read_stored_weight_dtype", return_value="float16"),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine.metadata().device == "cuda"
        assert engine.metadata().compute_type == "float16"
        loader.LoadLibrary.assert_any_call(str(bin_dir / "cublas64_12.dll"))
        loader.LoadLibrary.assert_any_call(str(bin_dir / "cublasLt64_12.dll"))

    def test_frozen_load_missing_cuda_dlls_uses_cpu(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine
        from groundcontrol.system import _cuda_dll

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))
        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(1), "faster_whisper": fw},
            ),
            patch("sys.platform", "win32"),
            patch("sys.frozen", True, create=True),
            patch("sys._MEIPASS", "C:/bundle/_internal", create=True),
            patch.object(_cuda_dll, "cuda_bin_dirs", return_value=[]),
            patch("pathlib.Path.is_dir", return_value=False),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine.metadata().device == "cpu"
        assert engine.metadata().compute_type == "int8"

    def test_load_explicit_cpu(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2(cuda_count=1)
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load(device="cpu")

        assert engine._device == "cpu"

    def test_cpu_threads_and_single_worker_reach_whisper_model(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": _make_ctranslate2(), "faster_whisper": fw}):
            WhisperEngine(cpu_threads=6).load(device="cpu")

        kwargs = fw.WhisperModel.call_args.kwargs
        assert kwargs["cpu_threads"] == 6
        assert kwargs["num_workers"] == 1

    def test_cpu_threads_default_lets_ctranslate2_choose(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))

        with patch.dict("sys.modules", {"ctranslate2": _make_ctranslate2(), "faster_whisper": fw}):
            WhisperEngine().load(device="cpu")

        assert fw.WhisperModel.call_args.kwargs["cpu_threads"] == 0

    def test_gpu_disabled_forces_cpu_when_cuda_available(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(cuda_count=1), "faster_whisper": fw},
            ),
            patch("sys.platform", "linux"),
        ):
            engine = WhisperEngine(gpu_enabled=False)
            engine.load(device="auto")

        assert engine._device == "cpu"
        assert engine._compute_type == "int8"
        assert fw.WhisperModel.call_args.kwargs["device"] == "cpu"

    def test_gpu_disabled_overrides_explicit_cuda_device(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))

        with patch.dict(
            "sys.modules", {"ctranslate2": _make_ctranslate2(cuda_count=1), "faster_whisper": fw}
        ):
            engine = WhisperEngine(gpu_enabled=False)
            engine.load(device="cuda")

        assert engine._device == "cpu"

    def test_configure_applies_on_next_load(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))

        with (
            patch.dict(
                "sys.modules",
                {"ctranslate2": _make_ctranslate2(cuda_count=1), "faster_whisper": fw},
            ),
            patch("sys.platform", "linux"),
        ):
            engine = WhisperEngine()
            engine.configure(cpu_threads=2, beam_size=None, gpu_enabled=False)
            engine.load(device="auto")

        assert engine._device == "cpu"
        assert fw.WhisperModel.call_args.kwargs["cpu_threads"] == 2

    def test_load_raises_on_model_failure(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2()
        fw = MagicMock()
        fw.WhisperModel.side_effect = RuntimeError("disk full")

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            with pytest.raises(SpeechError, match="Failed to load Whisper model"):
                engine.load()

    def test_load_falls_back_to_cpu_when_cuda_query_raises(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = MagicMock()
        ct2.get_cuda_device_count.side_effect = RuntimeError("no CUDA")
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._device == "cpu"

    def test_unload_clears_model(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2()
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load()
            engine.unload()

        assert engine.is_loaded() is False

    def test_unload_when_not_loaded_is_noop(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        engine.unload()  # must not raise
        assert engine.is_loaded() is False


# ---------------------------------------------------------------------------
# WhisperEngine - warm-up inference
# ---------------------------------------------------------------------------


class TestWhisperEngineWarmUp:
    @staticmethod
    def _modules(model: MagicMock, cuda_count: int = 0) -> dict[str, MagicMock]:
        return {
            "ctranslate2": _make_ctranslate2(cuda_count),
            "faster_whisper": _make_faster_whisper_module(model),
        }

    def test_warm_up_runs_once_after_cpu_load(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        model = _make_faster_whisper_model([_make_segment(" x")], _make_info())

        with patch.dict("sys.modules", self._modules(model)):
            WhisperEngine().load(device="cpu")

        assert model.transcribe.call_count == 1
        audio = model.transcribe.call_args[0][0]
        assert audio.shape == (16000,)
        assert audio.dtype == np.float32
        assert not audio.any()
        assert model.transcribe.call_args.kwargs == {
            "language": "en",
            "beam_size": 1,
            "without_timestamps": True,
        }

    def test_warm_up_exhausts_segment_generator(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        consumed: list[int] = []

        def _gen() -> object:
            consumed.append(1)
            yield _make_segment(" x")

        model = MagicMock()
        model.transcribe.return_value = (_gen(), _make_info())

        with patch.dict("sys.modules", self._modules(model)):
            WhisperEngine().load(device="cpu")

        assert consumed == [1]

    def test_warm_up_runs_for_cuda(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        model = _make_faster_whisper_model([], _make_info())

        with (
            patch.dict("sys.modules", self._modules(model, cuda_count=1)),
            patch("sys.platform", "linux"),
        ):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._device == "cuda"
        assert model.transcribe.call_count == 1

    def test_cpu_warm_up_failure_does_not_fail_load_and_warns(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        model = MagicMock()
        model.transcribe.side_effect = RuntimeError("boom")
        warnings: list[str] = []
        from loguru import logger

        sink_id = logger.add(lambda m: warnings.append(str(m)), level="WARNING")
        try:
            with patch.dict("sys.modules", self._modules(model)):
                engine = WhisperEngine()
                engine.load(device="cpu")
        finally:
            logger.remove(sink_id)

        assert engine.is_loaded() is True
        assert engine._model is model
        assert any("warm-up" in w and "boom" in w for w in warnings)

    def test_cuda_cublas_failure_falls_back_to_cpu(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        cuda_model = MagicMock()
        cuda_model.transcribe.side_effect = RuntimeError("Library cublas64_12.dll is not found")
        cpu_model = _make_faster_whisper_model([_make_segment(" ok")], _make_info())
        fw = MagicMock()
        fw.WhisperModel.side_effect = [cuda_model, cpu_model]
        modules = {"ctranslate2": _make_ctranslate2(1), "faster_whisper": fw}

        with patch.dict("sys.modules", modules), patch("sys.platform", "linux"):
            engine = WhisperEngine()
            engine.load(device="auto")

        assert engine._device == "cpu"
        assert engine._compute_type == "int8"
        assert engine._model is cpu_model
        assert cpu_model.transcribe.call_count == 1  # fallback model is warmed too
        cpu_model.transcribe.return_value = (iter([_make_segment(" hi")]), _make_info())
        assert engine.transcribe(_silence(16000), 16000).text == "hi"

    def test_cuda_non_cublas_runtime_error_raises_speech_error(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        model = MagicMock()
        model.transcribe.side_effect = RuntimeError("CUDA out of memory")

        with (
            patch.dict("sys.modules", self._modules(model, cuda_count=1)),
            patch("sys.platform", "linux"),
        ):
            engine = WhisperEngine()
            with pytest.raises(SpeechError, match="Failed to load Whisper model"):
                engine.load(device="auto")

        assert engine.is_loaded() is False

    def test_model_usable_after_warm_up(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hello")])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.text == "hello"

    def test_load_while_loading_does_not_warm_up(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        model = _make_faster_whisper_model([], _make_info())

        with patch.dict("sys.modules", self._modules(model)):
            engine = WhisperEngine()
            engine._loading = True
            with pytest.raises(SpeechError, match="already in progress"):
                engine.load(device="cpu")

        assert model.transcribe.call_count == 0


# ---------------------------------------------------------------------------
# WhisperEngine - languages()
# ---------------------------------------------------------------------------


class TestWhisperEngineLanguages:
    def test_languages_returns_list(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        langs = engine.languages()
        assert isinstance(langs, list)
        assert len(langs) > 0

    def test_languages_contains_common_codes(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        langs = engine.languages()
        for code in ("en", "de", "fr", "es", "zh", "ja"):
            assert code in langs

    def test_languages_returns_copy(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        a = engine.languages()
        b = engine.languages()
        a.clear()
        assert len(b) > 0


# ---------------------------------------------------------------------------
# WhisperEngine - transcribe()
# ---------------------------------------------------------------------------


def _make_loaded_engine(
    segments: list[MagicMock] | None = None,
    info_language: str = "en",
) -> object:
    """Return a WhisperEngine with a mock model already loaded."""
    from groundcontrol.speech._whisper import WhisperEngine

    if segments is None:
        segments = [_make_segment(" hello world")]

    info = _make_info(info_language)
    fw_model = _make_faster_whisper_model(segments, info)
    fw = _make_faster_whisper_module(fw_model)
    ct2 = _make_ctranslate2()

    with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
        engine = WhisperEngine()
        engine.load()

    # Patch internal _model with fresh mock so transcribe() calls work
    fw_model.transcribe.reset_mock()
    fw_model.transcribe.return_value = (iter(segments), info)
    engine._model = fw_model  # type: ignore[attr-defined]
    return engine


class TestWhisperEngineTranscribe:
    def test_transcribe_raises_if_not_loaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        with pytest.raises(SpeechError, match="not loaded"):
            engine.transcribe(_silence(), 16000)

    def test_transcribe_returns_result(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hello world")])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert isinstance(result, TranscriptionResult)
        assert result.text == "hello world"
        assert result.language == "en"

    def test_transcribe_strips_whitespace(self) -> None:
        engine = _make_loaded_engine([_make_segment("  spaces  ")])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.text == "spaces"

    def test_transcribe_sets_duration(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        audio = _silence(32000)
        result = engine.transcribe(audio, 16000)  # type: ignore[union-attr]
        assert abs(result.duration_seconds - 2.0) < 0.01

    def test_transcribe_sets_latency_positive(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.latency_seconds >= 0.0

    def test_transcribe_returns_no_word_timestamps(self) -> None:
        word = MagicMock()
        word.word = " hello"
        seg = _make_segment(" hello", words=[word])

        engine = _make_loaded_engine([seg])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.word_timestamps == []

    def test_transcribe_passes_fast_decode_options(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine.transcribe(_silence(16000), 16000, "de")  # type: ignore[union-attr]

        assert engine._model.transcribe.call_args.kwargs == {  # type: ignore[union-attr]
            "language": "de",
            "beam_size": 1,
            "word_timestamps": False,
            "without_timestamps": True,
            "condition_on_previous_text": False,
            "vad_filter": False,
        }

    def test_transcribe_uses_beam_5_on_cuda(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine._device = "cuda"  # type: ignore[attr-defined]
        engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]

        assert engine._model.transcribe.call_args.kwargs["beam_size"] == 5  # type: ignore[union-attr]

    def test_transcribe_honours_beam_size_override(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine.configure(cpu_threads=4, beam_size=3, gpu_enabled=True)  # type: ignore[attr-defined]
        engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]

        assert engine._model.transcribe.call_args.kwargs["beam_size"] == 3  # type: ignore[union-attr]

    def test_beam_override_applies_to_next_call_without_reload(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        model = engine._model  # type: ignore[attr-defined]
        engine.transcribe(_silence(16000), 16000)  # type: ignore[attr-defined]
        assert model.transcribe.call_args.kwargs["beam_size"] == 1

        model.transcribe.return_value = (iter([_make_segment(" hi")]), _make_info())
        engine.configure(cpu_threads=4, beam_size=7, gpu_enabled=True)  # type: ignore[attr-defined]
        engine.transcribe(_silence(16000), 16000)  # type: ignore[attr-defined]

        assert engine._model is model  # type: ignore[attr-defined]
        assert model.transcribe.call_args.kwargs["beam_size"] == 7

    def test_transcribe_resamples_non_16k_audio(self) -> None:
        """Audio at 8 kHz must be resampled to 16 kHz before transcription."""

        engine = _make_loaded_engine([_make_segment(" test")])
        # Capture what was passed to the mock model
        audio_8k = _silence(8000)
        engine.transcribe(audio_8k, 8000)  # type: ignore[union-attr]

        call_audio = engine._model.transcribe.call_args[0][0]  # type: ignore[union-attr]
        # After resampling 8000 samples @ 8kHz → ~16000 samples @ 16kHz
        assert len(call_audio) == 16000

    def test_transcribe_passes_16k_audio_through_unchanged(self) -> None:
        engine = _make_loaded_engine([_make_segment(" test")])
        audio_16k = _silence(16000)
        engine.transcribe(audio_16k, 16000)  # type: ignore[union-attr]

        assert engine._model.transcribe.call_args[0][0] is audio_16k  # type: ignore[union-attr]

    def test_transcribe_streaming_resamples_non_16k_audio(self) -> None:
        engine = _make_loaded_engine([_make_segment(" test")])
        engine.transcribe_streaming(  # type: ignore[union-attr]
            _silence(48000), 48000, on_segment=lambda _text: None
        )

        call_audio = engine._model.transcribe.call_args[0][0]  # type: ignore[union-attr]
        assert len(call_audio) == 16000

    def test_transcribe_raises_speech_error_on_inference_failure(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2()
        fw = MagicMock()
        fw_model = MagicMock()
        fw_model.transcribe.side_effect = RuntimeError("GPU OOM")
        fw.WhisperModel.return_value = fw_model

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load()

        with pytest.raises(SpeechError, match="Transcription failed"):
            engine.transcribe(_silence(16000), 16000)

    def test_transcribe_concatenates_multiple_segments(self) -> None:
        segments = [_make_segment(" hello"), _make_segment(" world")]
        engine = _make_loaded_engine(segments)
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.text == "hello world"

    def test_transcribe_streaming_calls_on_segment_per_segment(self) -> None:
        segments = [_make_segment(" hello"), _make_segment(" world")]
        engine = _make_loaded_engine(segments)
        received: list[str] = []

        result = engine.transcribe_streaming(  # type: ignore[union-attr]
            _silence(16000), 16000, on_segment=received.append
        )

        assert received == ["hello", "world"]
        assert result.text == "hello world"
        assert result.word_timestamps == []
        kwargs = engine._model.transcribe.call_args.kwargs  # type: ignore[union-attr]
        assert kwargs["word_timestamps"] is False
        assert kwargs["beam_size"] == 1

    def test_transcribe_streaming_ignores_callback_errors(self) -> None:
        engine = _make_loaded_engine([_make_segment(" a"), _make_segment(" b")])

        def _boom(_text: str) -> None:
            raise ValueError("ui gone")

        result = engine.transcribe_streaming(  # type: ignore[union-attr]
            _silence(16000), 16000, on_segment=_boom
        )
        assert result.text == "a b"

    def test_transcribe_streaming_raises_speech_error_on_failure(self) -> None:
        engine = _make_loaded_engine([_make_segment(" a")])
        engine._model.transcribe.side_effect = RuntimeError("GPU OOM")  # type: ignore[union-attr]

        with pytest.raises(SpeechError, match="Streaming transcription failed"):
            engine.transcribe_streaming(  # type: ignore[union-attr]
                _silence(16000), 16000, on_segment=lambda _t: None
            )

    def test_transcribe_streaming_raises_if_not_loaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        with pytest.raises(SpeechError, match="not loaded"):
            WhisperEngine().transcribe_streaming(_silence(), 16000, on_segment=lambda _t: None)

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [(10.0, True), (29.5, True), (30.0, False), (30.5, False), (31.0, False), (75.0, False)],
    )
    def test_transcribe_skips_timestamps_only_for_single_window_audio(
        self, seconds: float, expected: bool
    ) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine.transcribe(_silence(int(seconds * 16000)), 16000)  # type: ignore[union-attr]

        kwargs = engine._model.transcribe.call_args.kwargs  # type: ignore[union-attr]
        assert kwargs["without_timestamps"] is expected

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [(10.0, True), (29.5, True), (30.0, False), (30.5, False), (31.0, False), (75.0, False)],
    )
    def test_transcribe_streaming_skips_timestamps_only_for_single_window_audio(
        self, seconds: float, expected: bool
    ) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine.transcribe_streaming(  # type: ignore[union-attr]
            _silence(int(seconds * 16000)), 16000, on_segment=lambda _t: None
        )

        kwargs = engine._model.transcribe.call_args.kwargs  # type: ignore[union-attr]
        assert kwargs["without_timestamps"] is expected

    def test_transcribe_window_check_uses_resampled_duration(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        engine.transcribe(_silence(31 * 8000), 8000)  # type: ignore[union-attr]

        kwargs = engine._model.transcribe.call_args.kwargs  # type: ignore[union-attr]
        assert kwargs["without_timestamps"] is False


# ---------------------------------------------------------------------------
# WhisperEngine - metadata()
# ---------------------------------------------------------------------------


class TestWhisperEngineMetadata:
    def test_metadata_raises_if_not_loaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        with pytest.raises(SpeechError, match="not loaded"):
            engine.metadata()

    def test_metadata_returns_correct_values(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        ct2 = _make_ctranslate2()
        fw_model = _make_faster_whisper_model([], _make_info())
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load(model_id="whisper-small", device="cpu")

        meta = engine.metadata()
        assert isinstance(meta, ModelMetadata)
        assert meta.model_size == "small"
        assert meta.device == "cpu"
        assert meta.compute_type == "int8"
        assert len(meta.supported_languages) > 0

    def test_metadata_carries_engine_identity(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))
        registry = MagicMock()
        registry.get_model.return_value = ModelInfo(
            id="whisper-small",
            name="Whisper Small",
            model_type=ModelType.WHISPER,
            path="",
            size_bytes=1,
            is_installed=False,
        )

        with (
            patch.dict("sys.modules", {"ctranslate2": _make_ctranslate2(), "faster_whisper": fw}),
            patch("groundcontrol.models.get_model_registry", return_value=registry),
        ):
            engine = WhisperEngine()
            engine.load(model_id="whisper-small", device="cpu")

        meta = engine.metadata()
        assert meta.model_id == "whisper-small"
        assert meta.engine == ENGINE_WHISPER
        assert meta.display_name == "Whisper Small"
        registry.get_model.assert_called_once_with("whisper-small")

    def test_metadata_display_name_falls_back_without_registry_entry(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))
        registry = MagicMock()
        registry.get_model.return_value = None

        with (
            patch.dict("sys.modules", {"ctranslate2": _make_ctranslate2(), "faster_whisper": fw}),
            patch("groundcontrol.models.get_model_registry", return_value=registry),
        ):
            engine = WhisperEngine()
            engine.load(model_id="whisper-large-v2", device="cpu")

        meta = engine.metadata()
        assert meta.model_id == "whisper-large-v2"
        assert meta.display_name == "Whisper large-v2"


# ---------------------------------------------------------------------------
# WhisperEngine - model id handling
# ---------------------------------------------------------------------------


class TestWhisperModelId:
    @pytest.mark.parametrize(
        ("model_id", "size"),
        [
            ("whisper-small", "small"),
            ("small", "small"),
            ("whisper-large-v3", "large-v3"),
            ("large-v2", "large-v2"),
        ],
    )
    def test_whisper_size_accepts_registry_ids_and_legacy_sizes(
        self, model_id: str, size: str
    ) -> None:
        from groundcontrol.speech._whisper import _whisper_size

        assert _whisper_size(model_id) == size

    @pytest.mark.parametrize("model_id", ["phonon-2", "whisper-"])
    def test_whisper_size_rejects_other_models(self, model_id: str) -> None:
        from groundcontrol.speech._whisper import _whisper_size

        with pytest.raises(SpeechError, match="cannot load model"):
            _whisper_size(model_id)

    @pytest.mark.parametrize("model_id", ["whisper-small", "small"])
    def test_load_accepts_registry_id_and_legacy_size(self, model_id: str) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        fw = _make_faster_whisper_module(_make_faster_whisper_model([], _make_info()))
        registry = MagicMock()
        registry.get_model.return_value = None

        with (
            patch.dict("sys.modules", {"ctranslate2": _make_ctranslate2(), "faster_whisper": fw}),
            patch("groundcontrol.models.get_model_registry", return_value=registry),
        ):
            engine = WhisperEngine()
            engine.load(model_id, device="cpu")

        assert engine.is_loaded() is True
        assert engine.metadata().model_id == "whisper-small"
        registry.get_model.assert_called_once_with("whisper-small")

    def test_load_rejects_non_whisper_model_and_stays_unloaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        with pytest.raises(SpeechError, match="cannot load model"):
            engine.load("phonon-2")

        assert engine.is_loaded() is False
        assert engine.is_loading is False

    def test_transcribe_result_carries_model_and_engine(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        result = engine.transcribe(_silence(16000), 16000)  # type: ignore[union-attr]
        assert result.model_id == "whisper-base"
        assert result.engine == ENGINE_WHISPER

    def test_streaming_result_carries_model_and_engine(self) -> None:
        engine = _make_loaded_engine([_make_segment(" hi")])
        result = engine.transcribe_streaming(  # type: ignore[union-attr]
            _silence(16000), 16000, on_segment=lambda _t: None
        )
        assert result.model_id == "whisper-base"
        assert result.engine == ENGINE_WHISPER


# ---------------------------------------------------------------------------
# WhisperEngine - benchmark()
# ---------------------------------------------------------------------------


class TestWhisperEngineBenchmark:
    def test_benchmark_raises_if_not_loaded(self) -> None:
        from groundcontrol.speech._whisper import WhisperEngine

        engine = WhisperEngine()
        with pytest.raises(SpeechError, match="not loaded"):
            engine.benchmark(_silence(16000), 16000)

    def test_benchmark_returns_mean_latency(self) -> None:
        from groundcontrol.speech._whisper import _BENCHMARK_RUNS, WhisperEngine

        info = _make_info()

        call_count = 0
        latencies = [0.1, 0.2, 0.3]

        def _transcribe(audio: object, **kwargs: object) -> tuple[object, object]:
            nonlocal call_count
            idx = min(call_count, len(latencies) - 1)
            call_count += 1
            return iter([_make_segment(f" run{idx}")]), info

        ct2 = _make_ctranslate2()
        fw_model = MagicMock()
        fw_model.transcribe.side_effect = _transcribe
        fw = _make_faster_whisper_module(fw_model)

        with patch.dict("sys.modules", {"ctranslate2": ct2, "faster_whisper": fw}):
            engine = WhisperEngine()
            engine.load()

        call_count = 0  # discard the warm-up call made by load()
        mean = engine.benchmark(_silence(16000), 16000)
        assert call_count == _BENCHMARK_RUNS
        assert isinstance(mean, float)
        assert mean >= 0.0


# ---------------------------------------------------------------------------
# Speech module singletons
# ---------------------------------------------------------------------------


class TestSpeechSingletons:
    def test_get_speech_engine_returns_routing_engine(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import RoutingSpeechEngine, get_speech_engine

        _mod._speech_engine = None
        engine = get_speech_engine()
        assert isinstance(engine, RoutingSpeechEngine)
        _mod._speech_engine = None

    def test_get_speech_engine_composes_whisper_and_phonon(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import get_speech_engine
        from groundcontrol.speech._phonon import PhononEngine
        from groundcontrol.speech._whisper import WhisperEngine

        _mod._speech_engine = None
        engines = get_speech_engine()._engines  # type: ignore[attr-defined]
        assert isinstance(engines["whisper"], WhisperEngine)
        assert isinstance(engines["phonon"], PhononEngine)
        _mod._speech_engine = None

    def test_routing_engine_routes_ids_by_registry_and_reports_a_missing_worker(
        self, tmp_path: Path
    ) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import get_speech_engine
        from groundcontrol.speech._types import PhononUnavailableError

        registry = MagicMock()
        registry.get_model.side_effect = lambda model_id: {
            "phonon-2": ModelInfo(
                id="phonon-2",
                name="Phonon-2",
                model_type=ModelType.PHONON,
                path=str(tmp_path),
                is_installed=True,
                engine="phonon",
            )
        }.get(model_id)

        _mod._speech_engine = None
        try:
            with (
                patch("groundcontrol.models.get_model_registry", return_value=registry),
                patch(
                    "groundcontrol.system.paths.resolve_phonon_worker_command", return_value=None
                ),
            ):
                engine = get_speech_engine()
                with pytest.raises(PhononUnavailableError):
                    engine.load("phonon-2")
                with pytest.raises(SpeechError, match="Unknown speech model"):
                    engine.load("mystery-9")
        finally:
            _mod._speech_engine = None

    def test_get_speech_engine_returns_same_instance(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import get_speech_engine

        _mod._speech_engine = None
        a = get_speech_engine()
        b = get_speech_engine()
        assert a is b

    def test_get_speech_engine_reads_settings(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.config.settings import (
            AdvancedSettings,
            Settings,
            SpeechSettings,
            get_settings,
            override_settings,
        )
        from groundcontrol.speech import get_speech_engine

        previous = get_settings()
        override_settings(
            Settings(
                speech=SpeechSettings(beam_size=2),
                advanced=AdvancedSettings(cpu_threads=3, gpu_enabled=False),
            )
        )
        try:
            _mod._speech_engine = None
            engine = get_speech_engine()._engines["whisper"]  # type: ignore[attr-defined]
            assert engine._cpu_threads == 3  # type: ignore[attr-defined]
            assert engine._beam_size == 2  # type: ignore[attr-defined]
            assert engine._gpu_enabled is False  # type: ignore[attr-defined]
        finally:
            override_settings(previous)
            _mod._speech_engine = None

    def test_configure_speech_engine_updates_singleton(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import configure_speech_engine, get_speech_engine

        _mod._speech_engine = None
        configure_speech_engine(cpu_threads=5, beam_size=6, gpu_enabled=False)
        engine = get_speech_engine()._engines["whisper"]  # type: ignore[attr-defined]
        assert engine._cpu_threads == 5  # type: ignore[attr-defined]
        assert engine._beam_size == 6  # type: ignore[attr-defined]
        assert engine._gpu_enabled is False  # type: ignore[attr-defined]
        _mod._speech_engine = None

    def test_configure_speech_engine_ignores_engines_without_configure(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import configure_speech_engine, set_speech_engine

        set_speech_engine(object())  # type: ignore[arg-type]
        try:
            configure_speech_engine(cpu_threads=1, beam_size=None, gpu_enabled=True)
        finally:
            _mod._speech_engine = None

    def test_set_speech_engine_replaces_singleton(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import get_speech_engine, set_speech_engine

        mock_engine = MagicMock()
        set_speech_engine(mock_engine)
        assert get_speech_engine() is mock_engine
        _mod._speech_engine = None

    def test_set_speech_engine_none_triggers_lazy_init(self) -> None:
        import groundcontrol.speech as _mod
        from groundcontrol.speech import RoutingSpeechEngine, get_speech_engine, set_speech_engine

        set_speech_engine(None)
        assert _mod._speech_engine is None
        engine = get_speech_engine()
        assert isinstance(engine, RoutingSpeechEngine)
        _mod._speech_engine = None
