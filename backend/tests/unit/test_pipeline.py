"""Unit tests for the transcription pipeline (Task 4.2)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import numpy as np
import pytest

from groundcontrol.pipeline._types import PipelineError, PipelineResult, PipelineStageLatency

if TYPE_CHECKING:
    from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _silence(n: int = 16000) -> np.ndarray:
    return np.zeros(n, dtype=np.float32)


def _make_audio_buffer(
    data: np.ndarray | None = None,
    sample_rate: int = 16000,
    duration_seconds: float = 1.0,
) -> MagicMock:
    buf = MagicMock()
    # Existing pipeline tests mock STT/VAD. Use audible PCM by default so the production
    # RMS fast-reject does not short-circuit the mocked stages.
    buf.data = data if data is not None else np.full(16000, 0.01, dtype=np.float32)
    buf.sample_rate = sample_rate
    buf.duration_seconds = duration_seconds
    return buf


def _make_vad(filtered: np.ndarray | None = None, is_loaded: bool = True) -> MagicMock:
    vad = MagicMock()
    vad.is_loaded.return_value = is_loaded
    vad.filter_speech.return_value = filtered if filtered is not None else _silence()
    return vad


def _make_speech_engine(
    text: str = "hello world",
    language: str = "en",
    is_loaded: bool = True,
    model_id: str = "phonon-2",
    engine_id: str = "phonon",
) -> MagicMock:
    from groundcontrol.speech._types import ModelMetadata, TranscriptionResult

    engine = MagicMock()
    engine.is_loaded.return_value = is_loaded
    engine.transcribe.return_value = TranscriptionResult(
        text=text,
        language=language,
        duration_seconds=1.0,
        latency_seconds=0.1,
        model_id=model_id,
        engine=engine_id,
    )
    engine.metadata.return_value = ModelMetadata(
        model_size=model_id,
        device="cpu",
        compute_type="int8",
        model_id=model_id,
        engine=engine_id,
        display_name="Phonon-2",
    )
    return engine


def _make_pipeline(
    vad: MagicMock | None = None,
    speech: MagicMock | None = None,
    vad_threshold: float = 0.5,
) -> object:
    from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

    return DefaultTranscriptionPipeline(
        vad=vad or _make_vad(),
        speech_engine=speech or _make_speech_engine(),
        vad_threshold=vad_threshold,
    )


# ---------------------------------------------------------------------------
# DefaultTranscriptionPipeline - VAD stage
# ---------------------------------------------------------------------------


class TestPipelineVadStage:
    def test_disabled_vad_passes_audio_through(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        audio_data = np.full(16000, 0.2, dtype=np.float32)
        vad = _make_vad(is_loaded=False)
        speech = _make_speech_engine()
        pipeline = DefaultTranscriptionPipeline(vad=vad, speech_engine=speech, vad_enabled=False)

        result = pipeline.run(_make_audio_buffer(data=audio_data))

        assert result is not None
        assert result.speech_ratio == 1.0
        assert result.latency.vad_seconds >= 0.0
        vad.load.assert_not_called()
        vad.filter_speech.assert_not_called()
        speech.transcribe.assert_called_once_with(audio_data, 16000, language=None)

    @pytest.mark.parametrize("amplitude", [0.0, 0.00001])
    def test_disabled_vad_skips_silent_audio(self, amplitude: float) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        vad = _make_vad()
        speech = _make_speech_engine()
        pipeline = DefaultTranscriptionPipeline(vad=vad, speech_engine=speech, vad_enabled=False)

        assert pipeline.run(_make_audio_buffer(data=np.full(16000, amplitude))) is None
        vad.filter_speech.assert_not_called()
        speech.transcribe.assert_not_called()

    def test_disabled_vad_skips_empty_audio(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        speech = _make_speech_engine()
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(), speech_engine=speech, vad_enabled=False
        )

        assert pipeline.run(_make_audio_buffer(data=np.empty(0, dtype=np.float32))) is None
        speech.transcribe.assert_not_called()

    @pytest.mark.parametrize("amplitude", [0.0, 0.00001])
    def test_enabled_vad_fast_rejects_silence_without_running_silero(
        self, amplitude: float
    ) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        vad = _make_vad(is_loaded=False)
        speech = _make_speech_engine()
        pipeline = DefaultTranscriptionPipeline(vad=vad, speech_engine=speech, vad_enabled=True)
        assert pipeline.run(_make_audio_buffer(data=np.full(16000, amplitude))) is None
        vad.load.assert_not_called()
        vad.filter_speech.assert_not_called()
        speech.transcribe.assert_not_called()

    def test_returns_none_when_no_speech_detected(self) -> None:
        vad = _make_vad(filtered=np.empty(0, dtype=np.float32))
        pipeline = _make_pipeline(vad=vad)
        result = pipeline.run(
            _make_audio_buffer(data=np.full(32000, 0.01, dtype=np.float32), duration_seconds=2.0)
        )  # type: ignore[union-attr]
        assert result is None

    def test_calls_vad_filter_with_correct_args(self) -> None:
        audio_data = np.full(32000, 0.01, dtype=np.float32)
        buf = _make_audio_buffer(data=audio_data, sample_rate=16000)
        vad = _make_vad()
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)

        pipeline.run(buf)  # type: ignore[union-attr]

        vad.filter_speech.assert_called_once_with(audio_data, 16000, 0.5)

    def test_vad_loaded_lazily_when_not_loaded(self) -> None:
        vad = _make_vad(is_loaded=False)
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)

        pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        vad.load.assert_called_once()

    def test_vad_not_reloaded_when_already_loaded(self) -> None:
        vad = _make_vad(is_loaded=True)
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)

        pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        vad.load.assert_not_called()

    def test_vad_failure_raises_pipeline_error(self) -> None:
        vad = MagicMock()
        vad.is_loaded.return_value = True
        vad.filter_speech.side_effect = RuntimeError("VAD exploded")
        pipeline = _make_pipeline(vad=vad)

        with pytest.raises(PipelineError, match="VAD filtering failed"):
            pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

    def test_speech_ratio_computed_correctly(self) -> None:
        audio_data = np.full(16000, 0.01, dtype=np.float32)
        speech_data = _silence(8000)  # 50% of original
        vad = _make_vad(filtered=speech_data)
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)

        result = pipeline.run(_make_audio_buffer(data=audio_data))  # type: ignore[union-attr]

        assert result is not None
        assert abs(result.speech_ratio - 0.5) < 0.01

    def test_short_audible_clip_is_transcribed_when_vad_returns_empty(self) -> None:
        audio_data = np.full(8000, 0.05, dtype=np.float32)
        vad = _make_vad(filtered=np.empty(0, dtype=np.float32))
        speech = _make_speech_engine(text="yes")
        pipeline = _make_pipeline(vad=vad, speech=speech)

        result = pipeline.run(_make_audio_buffer(data=audio_data, duration_seconds=0.5))  # type: ignore[union-attr]

        assert result is not None
        assert result.text == "yes"
        speech.transcribe.assert_called_once_with(audio_data, 16000, language=None)

    def test_speech_ratio_is_zero_on_empty_audio(self) -> None:
        buf = _make_audio_buffer(data=np.empty(0, dtype=np.float32))
        vad = _make_vad(filtered=np.empty(0, dtype=np.float32))
        pipeline = _make_pipeline(vad=vad)

        result = pipeline.run(buf)  # type: ignore[union-attr]
        assert result is None


# ---------------------------------------------------------------------------
# DefaultTranscriptionPipeline - STT stage
# ---------------------------------------------------------------------------


class TestPipelineSttStage:
    def test_raises_when_speech_engine_not_loaded(self) -> None:
        speech = _make_speech_engine(is_loaded=False)
        pipeline = _make_pipeline(speech=speech)

        with pytest.raises(PipelineError, match="Speech engine is not loaded"):
            pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

    def test_transcribe_called_with_filtered_audio(self) -> None:
        filtered = _silence(8000)
        vad = _make_vad(filtered=filtered)
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)
        buf = _make_audio_buffer(sample_rate=16000)

        pipeline.run(buf)  # type: ignore[union-attr]

        speech.transcribe.assert_called_once_with(filtered, 16000, language=None)

    def test_transcribe_called_with_explicit_language(self) -> None:
        vad = _make_vad()
        speech = _make_speech_engine()
        pipeline = _make_pipeline(vad=vad, speech=speech)

        pipeline.run(_make_audio_buffer(), language="de")  # type: ignore[union-attr]

        speech.transcribe.assert_called_once_with(
            vad.filter_speech.return_value, 16000, language="de"
        )

    def test_returns_none_on_empty_transcription(self) -> None:
        speech = _make_speech_engine(text="")
        pipeline = _make_pipeline(speech=speech)

        result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]
        assert result is None

    def test_transcription_failure_raises_pipeline_error(self) -> None:
        speech = MagicMock()
        speech.is_loaded.return_value = True
        speech.transcribe.side_effect = RuntimeError("CUDA OOM")
        pipeline = _make_pipeline(speech=speech)

        with pytest.raises(PipelineError, match="Transcription failed"):
            pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

    def test_result_text_matches_transcription(self) -> None:
        speech = _make_speech_engine(text="good morning")
        pipeline = _make_pipeline(speech=speech)

        result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]
        assert result is not None
        assert result.text == "good morning"

    def test_result_language_matches_transcription(self) -> None:
        speech = _make_speech_engine(language="fr")
        pipeline = _make_pipeline(speech=speech)

        result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]
        assert result is not None
        assert result.language == "fr"


# ---------------------------------------------------------------------------
# DefaultTranscriptionPipeline - clipboard stage
# ---------------------------------------------------------------------------


class TestPipelineClipboardStage:
    def test_clipboard_copy_called_on_success(self) -> None:
        import unittest.mock as _mock

        copy_mock = _mock.MagicMock()
        paste_mock = _mock.MagicMock()

        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="hello"),
        )

        with _mock.patch("groundcontrol.system.clipboard.copy_text", copy_mock):
            with _mock.patch("groundcontrol.system.clipboard.paste_text", paste_mock):
                result = pipeline.run(_make_audio_buffer(), auto_paste=False)

        assert result is not None
        assert result.copied_to_clipboard is True
        assert result.pasted is False
        copy_mock.assert_called_once_with("hello")

    def test_clipboard_failure_is_non_fatal(self) -> None:
        import unittest.mock as _mock

        pipeline = _make_pipeline()

        with _mock.patch(
            "groundcontrol.system.clipboard.copy_text",
            side_effect=RuntimeError("clipboard error"),
        ):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert result.copied_to_clipboard is False
        assert result.text == "hello world"

    def test_auto_paste_true_calls_paste(self) -> None:
        import unittest.mock as _mock

        pipeline = _make_pipeline()

        copy_mock = _mock.MagicMock()
        paste_mock = _mock.MagicMock()

        with _mock.patch("groundcontrol.system.clipboard.copy_text", copy_mock):
            with _mock.patch("groundcontrol.system.clipboard.paste_text", paste_mock):
                result = pipeline.run(_make_audio_buffer(), auto_paste=True)  # type: ignore[union-attr]

        assert result is not None
        assert result.pasted is True
        assert copy_mock.call_args.args[0] == "hello world "
        assert result.text == "hello world"
        paste_mock.assert_called_once_with(delay_seconds=0.05)

    def test_paste_spacing_normalizes_to_exactly_one_trailing_space(self) -> None:
        from groundcontrol.system.clipboard import with_trailing_paste_space

        assert with_trailing_paste_space("hello") == "hello "
        assert with_trailing_paste_space("hello.   ") == "hello. "
        assert with_trailing_paste_space("hello.\n") == "hello. "
        assert with_trailing_paste_space("   ") == ""

    def test_auto_paste_uses_configured_delay(self) -> None:
        """The pipeline forwards its configured delay in seconds."""
        from unittest.mock import patch

        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(), speech_engine=_make_speech_engine(), paste_delay_ms=180
        )
        with (
            patch("groundcontrol.system.clipboard.copy_text"),
            patch("groundcontrol.system.clipboard.paste_text") as paste_mock,
        ):
            result = pipeline.run(_make_audio_buffer(), auto_paste=True)

        assert result is not None
        assert result.pasted is True
        paste_mock.assert_called_once_with(delay_seconds=0.18)

    def test_auto_paste_false_does_not_call_paste(self) -> None:
        import unittest.mock as _mock

        pipeline = _make_pipeline()
        paste_mock = _mock.MagicMock()

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            with _mock.patch("groundcontrol.system.clipboard.paste_text", paste_mock):
                result = pipeline.run(_make_audio_buffer(), auto_paste=False)  # type: ignore[union-attr]

        paste_mock.assert_not_called()
        assert result is not None
        assert result.pasted is False

    def test_macos_shell_defers_paste_to_the_app_process(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sys as _sys
        import unittest.mock as _mock

        monkeypatch.setattr(_sys, "platform", "darwin")
        monkeypatch.setenv("GROUNDCONTROL_NATIVE_PASTE", "1")
        pipeline = _make_pipeline()
        paste_mock = _mock.MagicMock()

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            with _mock.patch("groundcontrol.system.clipboard.paste_text", paste_mock):
                result = pipeline.run(_make_audio_buffer(), auto_paste=True)  # type: ignore[union-attr]

        assert result is not None
        assert result.copied_to_clipboard is True
        assert result.pasted is False
        assert result.paste_deferred is True
        paste_mock.assert_not_called()

    def test_deferred_paste_waits_for_native_restore_acknowledgement(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sys as _sys
        import unittest.mock as _mock

        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        monkeypatch.setattr(_sys, "platform", "darwin")
        monkeypatch.setenv("GROUNDCONTROL_NATIVE_PASTE", "1")
        snapshot = ("pasteboard", [{"public.utf8-plain-text": b"old"}])
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="hello"),
            restore_clipboard=True,
        )
        with (
            _mock.patch("groundcontrol.system.clipboard.snapshot_clipboard", return_value=snapshot),
            _mock.patch("groundcontrol.system.clipboard.copy_text"),
            _mock.patch("groundcontrol.system.clipboard.paste_text") as paste_mock,
            _mock.patch("groundcontrol.system.clipboard.defer_clipboard_restore") as deferred,
            _mock.patch("groundcontrol.pipeline._runner.threading.Timer") as timer,
        ):
            result = pipeline.run(_make_audio_buffer(), auto_paste=True)  # type: ignore[union-attr]

        assert result is not None and result.paste_deferred is True
        paste_mock.assert_not_called()
        timer.assert_not_called()
        deferred.assert_called_once_with(snapshot, "hello ")

    def test_auto_paste_restores_previous_clipboard_when_enabled(self) -> None:
        from unittest.mock import MagicMock, patch

        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        snapshot = ("pasteboard", [{"public.utf8-plain-text": b"my copied text"}])
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="hello"),
            restore_clipboard=True,
        )
        timer = MagicMock()
        with (
            patch(
                "groundcontrol.system.clipboard.snapshot_clipboard", return_value=snapshot
            ) as snap,
            patch("groundcontrol.system.clipboard.copy_text"),
            patch("groundcontrol.system.clipboard.paste_text") as paste_mock,
            patch(
                "groundcontrol.pipeline._runner.threading.Timer", return_value=timer
            ) as timer_cls,
        ):
            result = pipeline.run(_make_audio_buffer(), auto_paste=True)

        assert result is not None and result.pasted
        snap.assert_called_once()
        paste_mock.assert_called_once()
        timer_cls.assert_called_once()
        args = timer_cls.call_args.args
        assert args[0] == 0.18
        assert args[1].__name__ == "_restore_clipboard_snapshot"
        assert timer_cls.call_args.kwargs["args"] == (snapshot, "hello ")
        assert timer.daemon is True
        timer.start.assert_called_once()

    def test_auto_paste_does_not_touch_clipboard_snapshot_by_default(self) -> None:
        from unittest.mock import patch

        pipeline = _make_pipeline()
        with (
            patch("groundcontrol.system.clipboard.snapshot_clipboard") as snap,
            patch("groundcontrol.system.clipboard.copy_text"),
            patch("groundcontrol.system.clipboard.paste_text"),
        ):
            result = pipeline.run(_make_audio_buffer(), auto_paste=True)  # type: ignore[union-attr]
        assert result is not None and result.pasted
        snap.assert_not_called()


# ---------------------------------------------------------------------------
# DefaultTranscriptionPipeline - result structure
# ---------------------------------------------------------------------------


class TestPipelineResult:
    def test_result_has_all_fields(self) -> None:
        pipeline = _make_pipeline()

        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer(duration_seconds=2.5))  # type: ignore[union-attr]

        assert result is not None
        assert isinstance(result, PipelineResult)
        assert result.audio_duration_seconds == 2.5
        assert isinstance(result.latency, PipelineStageLatency)

    def test_latency_fields_are_non_negative(self) -> None:
        pipeline = _make_pipeline()

        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert result.latency.vad_seconds >= 0.0
        assert result.latency.transcription_seconds >= 0.0
        assert result.latency.clipboard_seconds >= 0.0
        assert result.latency.total_seconds >= 0.0

    def test_total_latency_is_at_least_sum_of_stages(self) -> None:
        pipeline = _make_pipeline()

        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        stage_sum = (
            result.latency.vad_seconds
            + result.latency.transcription_seconds
            + result.latency.clipboard_seconds
        )
        assert result.latency.total_seconds >= stage_sum - 1e-6  # float tolerance


class TestPipelineAttribution:
    def test_result_carries_model_fields_from_transcription(self) -> None:
        import unittest.mock as _mock

        pipeline = _make_pipeline(speech=_make_speech_engine())

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert result.model_id == "phonon-2"
        assert result.engine == "phonon"
        assert result.model_name == "Phonon-2"

    def test_whisper_attribution_is_preserved(self) -> None:
        import unittest.mock as _mock

        speech = _make_speech_engine(model_id="whisper-small", engine_id="whisper")
        pipeline = _make_pipeline(speech=speech)

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert (result.model_id, result.engine) == ("whisper-small", "whisper")

    def test_model_name_falls_back_to_id_when_metadata_unavailable(self) -> None:
        import unittest.mock as _mock

        from groundcontrol.speech._types import SpeechError

        speech = _make_speech_engine()
        speech.metadata.side_effect = SpeechError("not loaded")
        pipeline = _make_pipeline(speech=speech)

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert result.model_name == "phonon-2"

    def test_model_name_ignores_metadata_of_a_different_model(self) -> None:
        import unittest.mock as _mock

        speech = _make_speech_engine()
        speech.transcribe.return_value.model_id = "whisper-tiny"
        pipeline = _make_pipeline(speech=speech)

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

        assert result is not None
        assert result.model_name == "whisper-tiny"

    def test_log_lines_follow_contract_without_transcript_text(self) -> None:
        import unittest.mock as _mock

        from loguru import logger

        records: list[Any] = []
        sink_id = logger.add(lambda m: records.append(m.record), level="INFO")
        pipeline = _make_pipeline(speech=_make_speech_engine(text="confidential dictation words"))
        try:
            with _mock.patch("groundcontrol.system.clipboard.copy_text"):
                pipeline.run(_make_audio_buffer(duration_seconds=1.0))  # type: ignore[union-attr]
        finally:
            logger.remove(sink_id)

        by_prefix = {str(r["message"]).split(" |")[0]: r for r in records}
        transcription = str(by_prefix["Transcription complete"]["message"])
        complete = str(by_prefix["Pipeline complete"]["message"])
        assert transcription.startswith(
            "Transcription complete | model=phonon-2 engine=phonon device=cpu audio="
        )
        assert " stt=" in transcription
        assert " rtf=" in transcription
        assert transcription.endswith(" words=3")
        assert complete.startswith("Pipeline complete | model=phonon-2 total=")
        for part in (" vad=", " stt=", " llm=", " clipboard="):
            assert part in complete
        assert transcription.isascii()
        assert complete.isascii()
        extra = by_prefix["Transcription complete"]["extra"]
        assert (extra["model"], extra["engine"], extra["words"]) == ("phonon-2", "phonon", 3)
        for record in records:
            assert "confidential" not in str(record["message"])
            assert "confidential" not in str(record["extra"])


# ---------------------------------------------------------------------------
# Pipeline module singletons
# ---------------------------------------------------------------------------


class TestPipelineSingletons:
    def test_get_pipeline_uses_paste_delay_setting(self) -> None:
        """The composition root wires clipboard timing from settings."""
        from groundcontrol.config.settings import ClipboardSettings, Settings, override_settings
        from groundcontrol.pipeline import get_pipeline, set_pipeline
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        override_settings(Settings(clipboard=ClipboardSettings(paste_delay_ms=180)))
        set_pipeline(None)

        pipeline = get_pipeline()

        assert isinstance(pipeline, DefaultTranscriptionPipeline)
        assert pipeline._paste_delay_ms == 180

    @pytest.mark.parametrize(("whisper_mode", "expected_threshold"), [(False, 0.72), (True, 0.15)])
    def test_get_pipeline_uses_vad_settings(
        self, whisper_mode: bool, expected_threshold: float
    ) -> None:
        from groundcontrol.config.settings import (
            AudioSettings,
            Settings,
            SpeechSettings,
            override_settings,
        )
        from groundcontrol.pipeline import get_pipeline, set_pipeline
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        cfg = Settings(
            speech=SpeechSettings(vad_enabled=False, vad_sensitivity=0.72),
            audio=AudioSettings(whisper_mode=whisper_mode),
        )
        override_settings(cfg)
        set_pipeline(None)

        pipeline = get_pipeline()

        assert isinstance(pipeline, DefaultTranscriptionPipeline)
        assert pipeline._vad_enabled is False
        assert pipeline._vad_threshold == expected_threshold

    def test_get_pipeline_returns_default_pipeline(self) -> None:
        import groundcontrol.pipeline as _mod
        from groundcontrol.pipeline import get_pipeline
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        _mod._pipeline = None
        pipeline = get_pipeline()
        assert isinstance(pipeline, DefaultTranscriptionPipeline)

    def test_get_pipeline_returns_same_instance(self) -> None:
        import groundcontrol.pipeline as _mod
        from groundcontrol.pipeline import get_pipeline

        _mod._pipeline = None
        a = get_pipeline()
        b = get_pipeline()
        assert a is b

    def test_set_pipeline_replaces_singleton(self) -> None:
        import groundcontrol.pipeline as _mod
        from groundcontrol.pipeline import get_pipeline, set_pipeline

        mock_pipeline = MagicMock()
        set_pipeline(mock_pipeline)
        assert get_pipeline() is mock_pipeline
        _mod._pipeline = None

    def test_set_pipeline_none_triggers_lazy_init(self) -> None:
        import groundcontrol.pipeline as _mod
        from groundcontrol.pipeline import get_pipeline, set_pipeline
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        set_pipeline(None)
        assert _mod._pipeline is None
        pipeline = get_pipeline()
        assert isinstance(pipeline, DefaultTranscriptionPipeline)


# ---------------------------------------------------------------------------
# DefaultTranscriptionPipeline - LLM translation stage
# ---------------------------------------------------------------------------


def _make_llm_provider(result: str = "translated text") -> MagicMock:
    """Return a mock LLM provider that returns *result* from generate()."""
    provider = MagicMock()
    provider.generate.return_value = result
    return provider


def _make_translation_pipeline(
    *,
    llm_provider: MagicMock | None = None,
    llm_enabled: bool = False,
    translation_enabled: bool = True,
    translation_language: str = "en",
    prompt_template: str = "Fix: {text}",
    active_mode_id: str = "default",
) -> DefaultTranscriptionPipeline:
    """Return a pipeline wired for the translation stage tests."""
    from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

    return DefaultTranscriptionPipeline(
        vad=_make_vad(),
        speech_engine=_make_speech_engine(text="bonjour"),
        llm_provider=llm_provider or _make_llm_provider(),
        llm_enabled=llm_enabled,
        translation_enabled=translation_enabled,
        translation_language=translation_language,
        prompt_template=prompt_template,
        active_mode_id=active_mode_id,
    )


@pytest.mark.unit
class TestPipelineTranslationStage:
    """Tests for the translation branch in stage 2.5 of the pipeline.

    Covers all four (llm_enabled, translation_enabled) mode combinations.
    """

    def _run(self, pipeline: DefaultTranscriptionPipeline) -> PipelineResult | None:
        """Run *pipeline* on a silent buffer (speech mocked to return text)."""
        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            return pipeline.run(_make_audio_buffer())  # type: ignore[union-attr]

    # --- Mode: (False, True) - translate only ---

    def test_translate_only_uses_translation_prompt(self) -> None:
        provider = _make_llm_provider("bonjour translated")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=True,
            translation_language="de",
        )
        self._run(pipeline)

        call_args = provider.generate.call_args
        prompt: str = call_args[0][0]
        assert "de" in prompt
        assert "bonjour" in prompt
        assert "Translate" in prompt

    def test_translate_only_result_is_llm_output(self) -> None:
        provider = _make_llm_provider("Guten Morgen")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=True,
            translation_language="de",
        )
        result = self._run(pipeline)

        assert result is not None
        assert result.text == "Guten Morgen"  # type: ignore[union-attr]

    def test_translate_only_prompt_contains_target_language(self) -> None:
        provider = _make_llm_provider("hola")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=True,
            translation_language="es",
        )
        self._run(pipeline)

        prompt: str = provider.generate.call_args[0][0]
        assert "es" in prompt

    # --- Mode: (True, True) - transform + translate ---

    def test_transform_and_translate_uses_combined_prompt(self) -> None:
        provider = _make_llm_provider("transformed and translated")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=True,
            translation_language="fr",
            prompt_template="Improve: {text}",
        )
        self._run(pipeline)

        prompt: str = provider.generate.call_args[0][0]
        assert "Improve:" in prompt
        assert "fr" in prompt
        assert "translate" in prompt.lower()

    def test_transform_and_translate_single_llm_call(self) -> None:
        provider = _make_llm_provider("result")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=True,
        )
        self._run(pipeline)

        assert provider.generate.call_count == 1

    def test_transform_and_translate_result_is_llm_output(self) -> None:
        provider = _make_llm_provider("Bonjour le monde")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=True,
        )
        result = self._run(pipeline)

        assert result is not None
        assert result.text == "Bonjour le monde"  # type: ignore[union-attr]

    # --- Mode: (True, False) - transform only ---

    def test_transform_only_does_not_include_translation_instruction(self) -> None:
        provider = _make_llm_provider("transformed")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=False,
            prompt_template="Clean up: {text}",
        )
        self._run(pipeline)

        prompt: str = provider.generate.call_args[0][0]
        assert "Clean up:" in prompt
        assert "translate" not in prompt.lower()

    def test_transform_only_result_is_llm_output(self) -> None:
        provider = _make_llm_provider("cleaned up text")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=False,
        )
        result = self._run(pipeline)

        assert result is not None
        assert result.text == "cleaned up text"  # type: ignore[union-attr]

    # --- Mode: (False, False) - no LLM ---

    def test_no_llm_skips_provider_entirely(self) -> None:
        provider = _make_llm_provider()
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=False,
        )
        self._run(pipeline)

        provider.generate.assert_not_called()

    def test_no_llm_result_is_raw_transcription(self) -> None:
        provider = _make_llm_provider()
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=False,
        )
        result = self._run(pipeline)

        assert result is not None
        assert result.text == "bonjour"  # type: ignore[union-attr]

    # --- No provider ---

    def test_translation_enabled_without_provider_falls_back_to_raw(self) -> None:
        import unittest.mock as _mock

        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="hello"),
            llm_provider=None,
            translation_enabled=True,
            translation_language="de",
        )
        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())

        assert result is not None
        assert result.text == "hello"

    # --- LLM failure is non-fatal ---

    def test_translation_failure_falls_back_to_raw_text(self) -> None:
        provider = MagicMock()
        provider.generate.side_effect = RuntimeError("provider down")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=False,
            translation_enabled=True,
            translation_language="de",
        )
        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())

        assert result is not None
        # falls back to raw transcription text
        assert result.text == "bonjour"  # type: ignore[union-attr]

    # --- Ask AI mode skips translation ---

    def test_ask_ai_mode_skips_translation(self) -> None:
        provider = _make_llm_provider("AI answer")
        pipeline = _make_translation_pipeline(
            llm_provider=provider,
            llm_enabled=True,
            translation_enabled=True,
            active_mode_id="ask_ai",
            prompt_template="Answer using context={text} and question={instruction}",
        )
        import unittest.mock as _mock

        with _mock.patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer())

        prompt: str = provider.generate.call_args[0][0]
        # translation suffix must NOT be in Ask AI prompt
        assert "translate" not in prompt.lower()
        assert result is not None
        assert result.text == "AI answer"  # type: ignore[union-attr]
