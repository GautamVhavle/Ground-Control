"""Unit tests for on-device Local Polish: prompts, runtime, pipeline routing and API."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.config.settings import Settings, override_settings
from groundcontrol.corrections import (
    LocalCorrectionService,
    MlxCorrectionService,
    build_messages,
    fast_default_polish,
    get_correction_runtime,
    resolve_spoken_corrections,
    sanitize_output,
    set_correction_runtime,
)
from groundcontrol.corrections._service import CorrectionRuntime, _model_file, _service_kind
from groundcontrol.models._catalog import DEFAULT_CORRECTION_MODEL_ID, LIGHT_CORRECTION_MODEL_ID
from groundcontrol.models._types import ModelInfo, ModelType


@pytest.fixture(autouse=True)
def _restore_runtime_and_settings() -> Any:
    previous_settings = Settings()
    previous_runtime = get_correction_runtime()
    yield
    override_settings(previous_settings)
    set_correction_runtime(previous_runtime)


class TestPromptAndSanitizer:
    def test_build_messages_uses_custom_mode_prompt_and_system_prompt(self) -> None:
        messages = build_messages(
            "hello there", mode_id="custom", mode_prompt="Make formal: {text}"
        )
        assert messages[0]["role"] == "system"
        assert "Edit dictated text" in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "Make formal: hello there"}

    def test_builtin_modes_ignore_verbose_legacy_prompts(self) -> None:
        messages = build_messages(
            "hello", mode_id="professional", mode_prompt="VERY LONG OLD PROMPT {text}"
        )
        assert "Never add a greeting" in messages[1]["content"]
        assert "VERY LONG OLD PROMPT" not in messages[1]["content"]

    def test_default_mode_strips_leading_fillers_capitalizes_and_punctuates(self) -> None:
        out = sanitize_output(
            "so basically, we should ship on friday",
            "um so basically we should ship on friday",
            "default",
        )
        assert out == "We should ship on friday."

    def test_strips_code_fences_preambles_labels_and_quotes(self) -> None:
        raw = '```text\nHere is the rewritten text:\n"Clean output"\n```'
        assert sanitize_output(raw, "clean output", "professional") == "Clean output"

    def test_rejects_empty_and_runaway_expansions(self) -> None:
        source = "short text"
        assert sanitize_output("   ", source, "default") is None
        assert sanitize_output("x " * 500, source, "default") is None

    def test_rejects_assistant_refusals(self) -> None:
        source = "send me the numbers by end of day"
        assert (
            sanitize_output(
                "I'm sorry, I can't provide the numbers until the end of the day.",
                source,
                "professional",
            )
            is None
        )
        assert (
            sanitize_output(
                "Sure, I'll do my best. Here's the revised version:", source, "friendly"
            )
            is None
        )

    def test_rejects_default_output_that_drops_most_content(self) -> None:
        source = "um we need to we need to ship the new build tomorrow"
        assert sanitize_output("new build tomorrow", source, "default") is None
        assert (
            sanitize_output(
                "I need to call mom tomorrow.", "I need to call mom tomorrow", "default"
            )
            == "I need to call mom tomorrow."
        )

    def test_tone_outputs_keep_their_own_style(self) -> None:
        out = sanitize_output(
            "Hey, great to hear from you!", "hey great to hear from you", "friendly"
        )
        assert out == "Hey, great to hear from you!"

    def test_tone_guard_rejects_invented_email_framing_and_placeholders(self) -> None:
        source = "hey can you send me the report tomorrow"
        assert (
            sanitize_output(
                "Dear [Recipient's Name], Please send me the report tomorrow. Sincerely, [Your Name]",
                source,
                "professional",
            )
            is None
        )

    def test_tone_guard_preserves_numbers_acronyms_and_content(self) -> None:
        source = "the API returned a 500 error because the JWT expired"
        assert (
            sanitize_output(
                "The API returned a 500 error because the JWT expired.", source, "technical"
            )
            == "The API returned a 500 error because the JWT expired."
        )
        assert sanitize_output("The service failed.", source, "technical") is None
        assert sanitize_output("The API returned an error.", source, "technical") is None

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (
                "uh so the meeting is on thursday sorry i mean friday at three pm",
                "The meeting is on Friday at 3 pm.",
            ),
            (
                "Uh. So the meeting is on Thursday, sorry. I mean, Friday at 3 pm.",
                "The meeting is on Friday at 3 pm.",
            ),
            (
                "i think we should maybe ship it tomorrow",
                "I think we should maybe ship it tomorrow.",
            ),
            (
                "hey can you um remind me to call mom at six no wait seven",
                "Hey, can you remind me to call mom at seven?",
            ),
            (
                "Hello. Um let's meet tomorrow.",
                "Hello. Let's meet tomorrow.",
            ),
            (
                "I, um, think this haa works ahh",
                "I think this works.",
            ),
            (
                "uhh, umm, aaah hello there",
                "Hello there.",
            ),
            (
                "we need to make sure the the build is is finished before launch",
                "We need to make sure the build is finished before launch.",
            ),
            (
                "Let's meet today at four o'clock. No, not four o'clock, five o'clock.",
                "Let's meet today at 5 o'clock.",
            ),
            (
                "Let's meet at 4 pm, no sorry 5 pm.",
                "Let's meet at 5 pm.",
            ),
            (
                "Hey, let's meet at four PM, sorry, uh three PM, okay?",
                "Hey, let's meet at 3 pm, okay?",
            ),
            (
                "Let's meet today at 2 pm, sorry, 3 p.m., okay?",
                "Let's meet today at 3 pm, okay?",
            ),
            (
                "Hey, let's meet at 4 pm. Oh sorry, not 4 pm, uh 3 pm. 3 p.m. let's meet, okay?",
                "Hey, let's meet at 3 pm, okay?",
            ),
            (
                "Let's meet at 4 pm, actually 5 pm.",
                "Let's meet at 5 pm.",
            ),
            (
                "Hey, let's meet tomorrow at four pm. Uh sorry, uh three pm, okay?",
                "Hey, let's meet tomorrow at 3 pm, okay?",
            ),
            (
                "The code is blue, sorry, green.",
                "The code is green.",
            ),
            (
                "I just wanted to know what are we going to do.",
                "I just wanted to know what we are going to do.",
            ),
            (
                "Let's do it today around uh 7 p.m. Okay, not 7 p.m. around 8 p.m. okay, 8 pm we I will be ready to do this.",
                "Let's do it today around 8 pm. I will be ready to do this.",
            ),
            (
                "Hey, let's work on it on seven o'clock today. Uh okay, not seven. Actually it yeah, let's work on it on eight o'clock today.",
                "Hey, let's work on it on 8 o'clock today.",
            ),
            ("I had had enough", "I had had enough."),
            ("very very good", "Very very good."),
        ],
    )
    def test_fast_default_polish_is_safe_and_deterministic(self, raw: str, expected: str) -> None:
        assert fast_default_polish(raw) == expected


class TestSpokenCorrectionResolver:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (
                "send the report to john no wait to sarah by friday",
                "send the report to sarah by friday",
            ),
            (
                "um move the launch to tuesday no wait wednesday because the review is on tuesday",
                "um move the launch to wednesday because the review is on tuesday",
            ),
            (
                "let's meet at 3 pm no wait 4 pm in the conference room",
                "let's meet at 4 pm in the conference room",
            ),
            (
                "we should meet on tuesday, no wait, on wednesday because i am away",
                "we should meet on wednesday because i am away",
            ),
            ("call mom no wait dad", "call dad"),
            ("send it to john sorry i mean to sarah", "send it to sarah"),
            ("stop at 5 pm wait no 6 pm on the way home", "stop at 6 pm on the way home"),
        ],
    )
    def test_clear_self_corrections_are_resolved(self, raw: str, expected: str) -> None:
        assert resolve_spoken_corrections(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "call mom no wait call dad tomorrow",
            "this is fine, no wait",
            "no wait",
            "we need to leave soon",
            "meet at seven. Actually we can leave soon.",
        ],
    )
    def test_ambiguous_or_unrelated_text_is_left_untouched(self, raw: str) -> None:
        assert resolve_spoken_corrections(raw) == raw

    def test_only_first_pass_runs_when_later_marker_is_ambiguous(self) -> None:
        raw = "meet at 3 pm no wait 4 pm and call mom no wait call dad"
        result = resolve_spoken_corrections(raw)
        assert result.startswith("meet at 4 pm")
        assert "call dad" in result


class TestDefaultSimpleCorrections:
    """Default mode resolves clear speech repairs without invoking an LLM."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            # Clock values, including the phrasing that previously kept both times.
            ("Let's meet at 4pm, no sorry 5pm.", "Let's meet at 5 pm."),
            (
                "Let's meet at 4 p.m., no, sorry, 5 p.m., okay?",
                "Let's meet at 5 pm, okay?",
            ),
            ("Meet at noon, sorry, one pm.", "Meet at 1 pm."),
            ("Meet at 3:45 p.m., sorry, 4:15 p.m.", "Meet at 4:15 pm."),
            (
                "Let's meet at 4 pm. Sorry, not 4 pm, 5 pm.",
                "Let's meet at 5 pm.",
            ),
            (
                "Let's meet at 4 pm, actually 5 pm, then grab coffee.",
                "Let's meet at 5 pm, then grab coffee.",
            ),
            ("Let's meet at 4 pm, no, 5 pm.", "Let's meet at 5 pm."),
            # Names, places, dates, quantities and identifiers.
            ("Send it to John, sorry, Sarah.", "Send it to Sarah."),
            ("send it to john, sorry, to sarah", "Send it to sarah."),
            (
                "The meeting moved from Monday to Tuesday, sorry, Wednesday.",
                "The meeting moved from Monday to Wednesday.",
            ),
            ("My room is A12, sorry, B12.", "My room is B12."),
            ("I ordered 12 coffees, sorry, 14 coffees.", "I ordered 14 coffees."),
            (
                "I ordered twelve coffees, sorry, fourteen coffees.",
                "I ordered fourteen coffees.",
            ),
            ("Set volume to 40 percent, sorry, 60 percent.", "Set volume to 60 percent."),
            ("I want the small one, sorry, large one.", "I want the large one."),
            # Short word repairs and chained repairs in one dictation.
            ("The code is blue, sorry, green.", "The code is green."),
            ("The code is blue, or rather green.", "The code is green."),
            ("The passcode is alpha, I mean beta.", "The passcode is beta."),
            (
                "Call John, sorry, Sarah, and meet at 4pm, sorry, 5pm.",
                "Call Sarah, and meet at 5 pm.",
            ),
            # Grammar that is safe to normalize without a model.
            (
                "I just wanted to know what are we going to do.",
                "I just wanted to know what we are going to do.",
            ),
            (
                "Do you know what are the risks?",
                "Do you know what the risks are?",
            ),
            ("I asked where is the exit.", "I asked where the exit is."),
            ("I asked where was the station.", "I asked where the station was."),
            ("Do you know what time is it?", "Do you know what time it is?"),
        ],
    )
    def test_simple_self_corrections(self, raw: str, expected: str) -> None:
        assert fast_default_polish(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "I am sorry, I missed the meeting.",
            "She said 4 pm, sorry she was late.",
            "Sorry for the late reply.",
            "It is 4 pm, sorry, 5 pm was yesterday.",
            "I like red, sorry, blue sounds fine too.",
            "I like red, sorry, I prefer blue.",
            "Use the staging server, sorry, production.",
            "We ran for five miles, actually six.",
            "I actually like green.",
            "Where is the exit?",
        ],
    )
    def test_ambiguous_or_unrelated_speech_is_preserved(self, raw: str) -> None:
        result = fast_default_polish(raw)
        assert result.rstrip(".!?") == raw.rstrip(".!?").removeprefix("Uh ").strip()

    def test_not_x_and_confirmation_forms_are_resolved(self) -> None:
        assert (
            resolve_spoken_corrections(
                "Let's meet today at four o'clock. No, not four o'clock, five o'clock."
            )
            == "Let's meet today at five o'clock."
        )
        assert (
            resolve_spoken_corrections(
                "Let's do it today around uh 7 p.m. Okay, not 7 p.m. around 8 p.m. okay, 8 pm we I will be ready."
            )
            == "Let's do it today around uh around 8 pm okay, 8 pm we I will be ready."
        )


class TestLocalCorrectionService:
    def test_correct_calls_llama_for_custom_mode_and_sanitizes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        model_file = tmp_path / "model.gguf"
        model_file.write_bytes(b"GGUF" + b"0" * 32)
        calls: list[dict[str, Any]] = []

        class FakeLlama:
            def __init__(self, **kwargs: Any) -> None:
                self.kwargs = kwargs

            def create_chat_completion(self, **kwargs: Any) -> dict[str, Any]:
                calls.append(kwargs)
                return {"choices": [{"message": {"content": "Send it Friday."}}]}

        fake_module = types.SimpleNamespace(Llama=FakeLlama)
        monkeypatch.setitem(sys.modules, "llama_cpp", fake_module)
        service = LocalCorrectionService(model_file, n_threads=2)
        result = service.correct(
            "um so basically send it friday",
            mode_id="custom",
            mode_prompt="Clean: {text}",
            max_tokens=128,
        )
        assert result == "Send it Friday."
        assert len(calls) == 1
        assert calls[0]["temperature"] == 0.0
        assert calls[0]["max_tokens"] <= 128
        assert calls[0]["messages"][1]["content"] == "Clean: um so basically send it friday"
        assert service.is_ready

    def test_default_mode_uses_the_model_for_real_corrections(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        model_file = tmp_path / "model.gguf"
        model_file.write_bytes(b"GGUF")

        class FakeLlama:
            def __init__(self, **_kwargs: Any) -> None:
                pass

            def create_chat_completion(self, **_kwargs: Any) -> dict[str, Any]:
                return {"choices": [{"message": {"content": "Send the report tomorrow."}}]}

        monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=FakeLlama))
        service = LocalCorrectionService(model_file)
        assert (
            service.correct("um send the report tomorrow", mode_id="default")
            == "Send the report tomorrow."
        )
        assert service.is_ready

    def test_missing_model_returns_none(self, tmp_path: Path) -> None:
        service = LocalCorrectionService(tmp_path / "missing.gguf")
        assert service.correct("hello") is None


class TestMlxCorrectionService:
    def _mlx_dir(self, tmp_path: Path) -> Path:
        model_dir = tmp_path / DEFAULT_CORRECTION_MODEL_ID
        model_dir.mkdir()
        (model_dir / "config.json").write_text("{}")
        (model_dir / "model.safetensors").write_bytes(b"weights")
        return model_dir

    def test_service_kind_detects_mlx_directory(self, tmp_path: Path) -> None:
        model_dir = self._mlx_dir(tmp_path)
        info = ModelInfo(
            id=DEFAULT_CORRECTION_MODEL_ID,
            name="Qwen2.5 1.5B Instruct",
            model_type=ModelType.CORRECTION,
            path=str(model_dir),
            is_installed=True,
        )
        assert _service_kind(info) == "mlx"

    def test_correct_uses_speech_engine_polish_and_sanitizes(self, tmp_path: Path) -> None:
        model_dir = self._mlx_dir(tmp_path)
        fake_engine = MagicMock()
        fake_engine.is_loaded.return_value = True
        fake_engine.polish.return_value = "so basically, we should ship friday"
        service = MlxCorrectionService(model_dir)
        with patch("groundcontrol.speech.get_speech_engine", return_value=fake_engine):
            result = service.correct(
                "um raw",
                mode_id="custom",
                mode_prompt="Rewrite clearly: {text}",
                max_tokens=1024,
            )
        assert result == "so basically, we should ship friday"
        fake_engine.polish.assert_called_once()
        args, kwargs = fake_engine.polish.call_args
        assert args[0][0]["role"] == "system"
        assert args[0][1] == {"role": "user", "content": "Rewrite clearly: um raw"}
        assert kwargs["model_dir"] == str(model_dir)
        assert kwargs["temperature"] == 0.0
        assert 32 <= kwargs["max_tokens"] <= 1024
        assert service.is_ready

    def test_default_mode_uses_the_mlx_model_for_real_corrections(self, tmp_path: Path) -> None:
        model_dir = self._mlx_dir(tmp_path)
        fake_engine = MagicMock()
        fake_engine.polish.return_value = "Hello there."
        service = MlxCorrectionService(model_dir)
        with patch("groundcontrol.speech.get_speech_engine", return_value=fake_engine):
            assert service.correct("um hello there", mode_id="default") == "Hello there."
        fake_engine.polish.assert_called_once()

    def test_correct_returns_none_when_no_engine_loaded(self, tmp_path: Path) -> None:
        model_dir = self._mlx_dir(tmp_path)
        fake_engine = MagicMock()
        fake_engine.is_loaded.return_value = False
        service = MlxCorrectionService(model_dir)
        with patch("groundcontrol.speech.get_speech_engine", return_value=fake_engine):
            assert service.correct("raw", mode_id="custom") is None

    def test_runtime_builds_mlx_service_for_mlx_directory(self, tmp_path: Path) -> None:
        model_dir = self._mlx_dir(tmp_path)
        info = ModelInfo(
            id=DEFAULT_CORRECTION_MODEL_ID,
            name="Qwen2.5 1.5B Instruct",
            model_type=ModelType.CORRECTION,
            path=str(model_dir),
            is_installed=True,
        )
        runtime = CorrectionRuntime()
        service = runtime._ensure_service(info, "mlx")
        assert isinstance(service, MlxCorrectionService)


class TestCorrectionRuntime:
    def _installed(self, model_id: str, path: str) -> ModelInfo:
        return ModelInfo(
            id=model_id,
            name="Test Polish",
            model_type=ModelType.CORRECTION,
            path=path,
            size_bytes=10,
            is_installed=True,
            is_default=model_id == DEFAULT_CORRECTION_MODEL_ID,
        )

    def test_disabled_returns_none_without_touching_model(self) -> None:
        settings = Settings()
        settings.corrections.enabled = False
        override_settings(settings)
        runtime = CorrectionRuntime()
        with patch.object(runtime, "resolve_model") as resolve:
            assert runtime.correct("hello") is None
            resolve.assert_not_called()

    def test_missing_model_returns_none(self) -> None:
        runtime = CorrectionRuntime()
        with patch.object(runtime, "resolve_model", return_value=None):
            assert runtime.correct("hello", mode_id="professional") is None

    def test_default_mode_is_deterministic_and_never_wakes_a_model(self) -> None:
        runtime = CorrectionRuntime()
        with (
            patch.object(runtime, "_ensure_apple_service") as apple,
            patch.object(runtime, "resolve_model") as resolve,
            patch.object(runtime, "_ensure_service") as fallback,
            patch.object(runtime, "_start_background_warm") as warm,
        ):
            assert (
                runtime.correct("Hey, let's meet at four PM, sorry, uh three PM, okay?")
                == "Hey, let's meet at 3 pm, okay?"
            )
        apple.assert_not_called()
        resolve.assert_not_called()
        fallback.assert_not_called()
        warm.assert_not_called()

    def test_catalog_directory_resolves_to_its_gguf_file(self, tmp_path: Path) -> None:
        model_dir = tmp_path / DEFAULT_CORRECTION_MODEL_ID
        model_dir.mkdir()
        gguf = model_dir / "qwen2.5-0.5b-instruct-q4_k_m.gguf"
        gguf.write_bytes(b"GGUF")
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_dir))
        assert _model_file(info) == gguf

    def test_dictation_path_does_not_block_on_a_cold_model(self, tmp_path: Path) -> None:
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        runtime = CorrectionRuntime()
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        fake_service = MagicMock()
        fake_service.is_ready = False
        with (
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fake_service),
            patch.object(runtime, "_start_background_warm") as warm,
        ):
            assert runtime.correct("um hello", mode_id="professional") == "Hello."
            fake_service.correct.assert_not_called()
            warm.assert_called_once()

    def test_rejected_tone_output_falls_back_to_deterministic_cleanup(self, tmp_path: Path) -> None:
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        runtime = CorrectionRuntime()
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        fake_service = MagicMock()
        fake_service.is_ready = True
        fake_service.correct.return_value = None
        with (
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fake_service),
        ):
            assert runtime.correct("um send the report tomorrow", mode_id="professional") == (
                "Send the report tomorrow."
            )

    def test_correct_delegates_to_service_with_settings(self, tmp_path: Path) -> None:
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        settings = Settings()
        settings.corrections.temperature = 0.1
        settings.corrections.max_tokens = 64
        override_settings(settings)
        runtime = CorrectionRuntime()
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        fake_service = MagicMock()
        fake_service.correct.return_value = "Cleaned."
        with (
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fake_service),
        ):
            assert runtime.correct("raw", mode_id="friendly", mode_prompt="P: {text}") == "Cleaned."
        fake_service.correct.assert_called_once_with(
            "raw",
            mode_id="friendly",
            mode_prompt="P: {text}",
            temperature=0.1,
            max_tokens=64,
        )

    def test_tone_mode_falls_back_to_fast_engine_after_apple_timeout(self, tmp_path: Path) -> None:
        settings = Settings()
        settings.corrections.provider = "apple"
        override_settings(settings)
        runtime = CorrectionRuntime()
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        apple = MagicMock()
        apple.is_ready = True
        apple.correct.side_effect = TimeoutError("Apple Foundation Models timed out")
        fallback = MagicMock()
        fallback.is_ready = True
        fallback.correct.return_value = "Let's meet tomorrow."
        with (
            patch.object(
                runtime,
                "apple_status",
                return_value=types.SimpleNamespace(available=True),
            ),
            patch.object(runtime, "_ensure_apple_service", return_value=apple),
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fallback),
        ):
            result = runtime.correct("Hello. Um let's meet tomorrow.", mode_id="professional")

        assert result == "Let's meet tomorrow."
        assert fallback.correct.call_args.args[0] == "Hello. Um let's meet tomorrow."

    def test_cooling_apple_selection_uses_ready_fast_fallback(self, tmp_path: Path) -> None:
        settings = Settings()
        settings.corrections.provider = "apple"
        override_settings(settings)
        runtime = CorrectionRuntime()
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        apple = MagicMock()
        apple.is_ready = False
        fallback = MagicMock()
        fallback.is_ready = True
        fallback.correct.return_value = "I think this is correct."
        with (
            patch.object(
                runtime,
                "apple_status",
                return_value=types.SimpleNamespace(available=True),
            ),
            patch.object(runtime, "_ensure_apple_service", return_value=apple),
            patch.object(runtime, "_start_background_warm"),
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fallback),
        ):
            result = runtime.correct(
                "I haa think this is ahh corect", mode_id="professional", allow_load=True
            )

        assert result == "I think this is correct."
        apple.warm_up.assert_not_called()
        fallback.correct.assert_called_once()

    def test_status_state_reports_apple_fallback_and_ready(self) -> None:
        settings = Settings()
        settings.corrections.provider = "apple"
        override_settings(settings)
        runtime = CorrectionRuntime()
        runtime._apple_status = types.SimpleNamespace(available=True)
        runtime._apple_service = MagicMock(is_ready=False)
        runtime._service = MagicMock(is_ready=True)
        assert runtime.status_state() == "fallback"
        assert runtime.is_ready() is True

        runtime._apple_service.is_ready = True
        assert runtime.status_state() == "ready"


class TestPipelineCorrectionRouting:
    def _run(self, pipeline: Any) -> Any:
        from tests.unit.test_pipeline import _make_audio_buffer

        with patch("groundcontrol.system.clipboard.copy_text"):
            return pipeline.run(_make_audio_buffer())

    def test_local_correction_runs_for_default_mode_without_general_llm(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = "Cleaned text."
        llm = MagicMock()
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="um cleaned text"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=False,
            prompt_template="Clean: {text}",
        )
        result = self._run(pipeline)
        assert result is not None
        assert result.text == "Cleaned text."
        correction.correct.assert_called_once_with(
            "um cleaned text", mode_id="default", mode_prompt="Clean: {text}"
        )
        llm.generate.assert_not_called()

    def test_general_llm_used_when_local_returns_none(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = None
        llm = MagicMock()
        llm.generate.return_value = "LLM text."
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="um raw"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=True,
            prompt_template="Clean: {text}",
        )
        result = self._run(pipeline)
        assert result is not None
        assert result.text == "LLM text."
        llm.generate.assert_called_once()

    def test_local_correction_preferred_over_general_llm_for_text_modes(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = "Local text."
        llm = MagicMock()
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="raw"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=True,
            active_mode_id="professional",
            prompt_template="Formal: {text}",
        )
        result = self._run(pipeline)
        assert result is not None and result.text == "Local text."
        llm.generate.assert_not_called()

    def test_ask_ai_bypasses_local_correction(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        llm = MagicMock()
        llm.generate.return_value = "AI answer"
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="what is 2+2"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=True,
            active_mode_id="ask_ai",
            prompt_template="{text}",
        )
        result = self._run(pipeline)
        assert result is not None and result.text == "AI answer"
        correction.correct.assert_not_called()

    def test_translation_bypasses_local_correction(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        llm = MagicMock()
        llm.generate.return_value = "Bonjour"
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="hello"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=False,
            translation_enabled=True,
            translation_language="fr",
        )
        result = self._run(pipeline)
        assert result is not None and result.text == "Bonjour"
        correction.correct.assert_not_called()
        llm.generate.assert_called_once()


class TestCorrectionRoutes:
    def test_status_and_process(self) -> None:
        from groundcontrol.api.routes import corrections as routes

        runtime = MagicMock()
        runtime.resolve_model.return_value = ModelInfo(
            id=LIGHT_CORRECTION_MODEL_ID,
            name="Qwen2.5 0.5B Instruct",
            model_type=ModelType.CORRECTION,
            path="/tmp/model.gguf",
            size_bytes=123,
            is_installed=True,
        )
        runtime.is_ready.return_value = True
        runtime.status_state.return_value = "ready"
        runtime.correct.return_value = "Cleaned."
        set_correction_runtime(runtime)
        settings = Settings()
        override_settings(settings)

        status = asyncio.run(routes.correction_status())
        assert status.enabled is True
        assert status.installed is True
        assert status.ready is True
        assert status.state == "ready"
        assert status.fallback_ready is False
        assert status.model_id == LIGHT_CORRECTION_MODEL_ID

        response = asyncio.run(
            routes.process_text(routes.CorrectionProcessRequest(text="um hello", mode_id="default"))
        )
        assert response.text == "Cleaned."
        assert response.mode_id == "default"
        runtime.correct.assert_called_once()

    def test_process_rejects_disabled_and_general_modes(self) -> None:
        from fastapi import HTTPException

        from groundcontrol.api.routes import corrections as routes

        settings = Settings()
        override_settings(settings)
        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                routes.process_text(routes.CorrectionProcessRequest(text="hi", mode_id="ask_ai"))
            )
        assert exc.value.status_code == 422

        settings.corrections.enabled = False
        override_settings(settings)
        with pytest.raises(HTTPException) as exc2:
            asyncio.run(
                routes.process_text(routes.CorrectionProcessRequest(text="hi", mode_id="default"))
            )
        assert exc2.value.status_code == 409

    def test_default_process_works_without_downloading_an_llm(self) -> None:
        from groundcontrol.api.routes import corrections as routes

        runtime = CorrectionRuntime()
        runtime._apple_status = types.SimpleNamespace(available=False)
        set_correction_runtime(runtime)
        override_settings(Settings())
        with patch.object(runtime, "resolve_model", return_value=None):
            response = asyncio.run(
                routes.process_text(
                    routes.CorrectionProcessRequest(
                        text="Let's meet at 4 pm, no sorry 5 pm.", mode_id="default"
                    )
                )
            )
        assert response.text == "Let's meet at 5 pm."

    def test_reset_clears_runtime(self) -> None:
        runtime = CorrectionRuntime()
        set_correction_runtime(runtime)
        runtime.reset()
        assert runtime.is_ready() is False
