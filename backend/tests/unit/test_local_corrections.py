"""Unit tests for on-device Local Polish: prompts, runtime, pipeline routing and API."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, call, patch

import pytest

from groundcontrol.config.settings import Settings, override_settings
from groundcontrol.corrections import (
    LocalCorrectionService,
    MlxCorrectionService,
    build_cloud_messages,
    build_messages,
    build_translation_prompt,
    cloud_output_budget,
    cloud_timeout_budget,
    get_correction_runtime,
    sanitize_output,
    sanitize_output_with_reason,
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
        assert "dictation cleanup model" in messages[0]["content"]
        assert "never as a question, command, request" in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "Make formal: hello there"}

    def test_builtin_modes_ignore_verbose_legacy_prompts(self) -> None:
        messages = build_messages(
            "hello", mode_id="professional", mode_prompt="VERY LONG OLD PROMPT {text}"
        )
        assert "Do not add a greeting" in messages[1]["content"]
        assert "VERY LONG OLD PROMPT" not in messages[1]["content"]

    def test_builtin_polish_prompts_define_clear_model_tasks(self) -> None:
        expected = {
            "default": (
                "spoken self-correction",
                "smallest edits",
                "obvious filler words",
                "Do not rewrite, paraphrase",
                "day after tomorrow",
            ),
            "professional": ("concise", "Do not add a greeting", "deadline"),
            "friendly": ("warm", "Do not invent enthusiasm", "request"),
            "casual": ("casual", "contractions", "Do not add slang"),
            "technical": ("technical", "code identifiers", "Do not simplify"),
        }
        for mode_id, fragments in expected.items():
            messages = build_messages("raw words", mode_id=mode_id)
            prompt = messages[1]["content"]
            assert "Input: raw words\nOutput:" in prompt
            for fragment in fragments:
                assert fragment in prompt, (mode_id, fragment)
            assert "{text}" not in prompt

    def test_cloud_prompts_are_compact_and_have_no_local_examples(self) -> None:
        local = build_messages("raw words", mode_id="default")
        cloud = build_cloud_messages("raw words", mode_id="default")
        local_size = sum(len(message["content"]) for message in local)
        cloud_text = "\n".join(message["content"] for message in cloud)
        assert sum(len(message["content"]) for message in cloud) < local_size * 0.55
        assert "Let's meet at" not in cloud_text
        assert "Input: raw words\nOutput:" in cloud_text
        assert "smallest necessary edit" in cloud_text
        assert "verbatim copy editor" in cloud[0]["content"]
        assert cloud[0]["role"] == "system"

    def test_cloud_prompts_cover_each_builtin_mode(self) -> None:
        for mode_id, expected in {
            "default": "return the input unchanged",
            "professional": "professional tone",
            "friendly": "warm",
            "casual": "relaxed",
            "technical": "identifiers",
        }.items():
            messages = build_cloud_messages("raw words", mode_id=mode_id)
            assert expected in messages[1]["content"].lower()

    def test_custom_cloud_prompt_is_not_wrapped_in_local_examples(self) -> None:
        messages = build_cloud_messages(
            "hello", mode_id="custom", mode_prompt="Make this concise: {text}"
        )
        assert messages == [{"role": "user", "content": "Make this concise: hello"}]

    def test_cloud_output_budget_scales_with_source_length(self) -> None:
        assert cloud_output_budget("one two", 1024) == 48
        assert cloud_output_budget("word " * 240, 1024) == 384
        assert cloud_output_budget("word " * 1000, 512) == 512
        assert cloud_output_budget("word " * 1000, 8192) == 1524

    def test_cloud_timeout_budget_scales_only_for_long_text(self) -> None:
        assert cloud_timeout_budget("word " * 48, 4.0, 60.0) == 4.0
        assert cloud_timeout_budget("word " * 120, 4.0, 60.0) == pytest.approx(6.88)
        assert cloud_timeout_budget("word " * 500, 4.0, 60.0) == pytest.approx(22.08)
        assert cloud_timeout_budget("word " * 2000, 4.0, 60.0) == 60.0

    def test_sanitize_output_reports_meaning_rewrite_reason(self) -> None:
        source = "we should send the detailed quarterly forecast to finance tomorrow morning"
        output = "send the forecast to finance"
        assert sanitize_output_with_reason(output, source, "default") == (
            None,
            "meaning_rewrite",
        )
        assert sanitize_output_with_reason("", source, "default") == (None, "empty")

    def test_ask_ai_prompt_is_grounded_and_plain_text_first(self) -> None:
        mode = next(mode for mode in Settings().llm.modes if mode.id == "ask_ai")
        prompt = mode.prompt_template.format(text="context", instruction="question")
        assert "Ground Control Ask AI" in prompt
        assert "Never claim to have read context" in prompt
        assert "Respond in plain text by default" in prompt

    def test_translation_prompt_preserves_meaning_and_handles_repairs(self) -> None:
        prompt = build_translation_prompt("meet at four sorry five", "French")
        assert "into French" in prompt
        assert "spoken self-correction" in prompt
        assert "Preserve every fact, name, number" in prompt
        assert "Return only the translation" in prompt

    def test_default_model_output_is_not_rewritten_or_repunctuated(self) -> None:
        out = sanitize_output(
            "We should ship on friday.",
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

    def test_accepts_correct_short_result_after_long_spoken_correction(self) -> None:
        source = (
            "Can we have a meeting day after tomorrow? "
            "Sorry, uh tomorrow is fine. Tomorrow is fine."
        )
        corrected = "Can we have a meeting tomorrow?"
        assert sanitize_output(corrected, source, "default") == corrected
        assert sanitize_output("Meeting.", source, "default") is None

    def test_self_correction_cannot_justify_dropping_half_a_long_dictation(self) -> None:
        source = " ".join(
            ["Please check the deployment plan.", "Sorry, use the new one."]
            + [f"Item {index} stays in the final list." for index in range(30)]
        )
        truncated = "Please check the deployment plan. Item 0 stays in the final list."
        assert sanitize_output(truncated, source, "default") is None

    def test_temporal_correction_examples_allow_both_final_intentions(self) -> None:
        moved_later = "Uh can we have a meeting tomorrow, sorry, day after tomorrow please?"
        later_output = "Can we have a meeting the day after tomorrow, please?"
        assert sanitize_output(later_output, moved_later, "default") == later_output

        moved_sooner = (
            "Can we have a meeting day after tomorrow? "
            "Sorry, uh tomorrow is fine. Tomorrow is fine."
        )
        sooner_output = "Can we have a meeting tomorrow?"
        assert sanitize_output(sooner_output, moved_sooner, "default") == sooner_output

    def test_accepts_model_resolved_correction_and_rejects_unresolved_marker(self) -> None:
        source = "The code is blue, sorry, green."
        assert sanitize_output("The code is green.", source, "default") == "The code is green."
        assert sanitize_output(source, source, "default") is None

        clock_source = "Let's meet at 4 pm, no sorry 5 pm."
        assert (
            sanitize_output("Let's meet at 5 pm.", clock_source, "default") == "Let's meet at 5 pm."
        )
        assert (
            sanitize_output("Let's meet at 5 pm, no sorry 4 pm.", clock_source, "default") is None
        )

    def test_accepts_punctuation_cleanup_when_cloud_keeps_self_correction(self) -> None:
        source = "um can we have a meeting day after tomorrow? sorry, uh tomorrow is fine"
        cleaned = "Can we have a meeting day after tomorrow? Sorry, tomorrow is fine."
        assert sanitize_output(cleaned, source, "default") == cleaned

    def test_accepts_resolved_time_name_and_quantity_corrections(self) -> None:
        cases = [
            (
                "Hey, let's meet at four PM, sorry, uh three PM, okay?",
                "Hey, let's meet at 3 pm, okay?",
            ),
            (
                "I ordered twelve coffees, sorry, fourteen coffees.",
                "I ordered fourteen coffees.",
            ),
            ("Call John, sorry, Sarah.", "Call Sarah."),
        ]
        for source, output in cases:
            assert sanitize_output(output, source, "default") == output

    def test_rejects_invented_numbers_and_lost_uncorrected_numbers(self) -> None:
        assert (
            sanitize_output(
                "The API returned 503 errors.", "the api returned 500 errors", "technical"
            )
            is None
        )
        assert (
            sanitize_output("The API returned errors.", "the api returned 500 errors", "technical")
            is None
        )

    def test_transformation_output_preserves_facts_and_style(self) -> None:
        source = "hey can you send me the report tomorrow sorry by friday"
        assert (
            sanitize_output("Please send me the report by Friday.", source, "professional")
            == "Please send me the report by Friday."
        )
        assert (
            sanitize_output(
                "Please send me the report tomorrow, sorry by friday.", source, "professional"
            )
            is None
        )

    def test_default_rejects_answering_or_rewriting_the_transcript(self) -> None:
        assert (
            sanitize_output(
                "It is working as expected.",
                "What do you think it is working as expected?",
                "default",
            )
            is None
        )
        assert (
            sanitize_output(
                "What do you think? Is rocking as a token?",
                "What do you think? Is rocking as acceptor?",
                "default",
            )
            is None
        )
        assert (
            sanitize_output(
                "Sure, I can send the report tomorrow.",
                "Can you send the report tomorrow?",
                "default",
            )
            is None
        )

    def test_default_accepts_preserved_questions_and_commands(self) -> None:
        assert (
            sanitize_output(
                "What do you think? Is it working as expected?",
                "What do you think? Is it working as expected?",
                "default",
            )
            == "What do you think? Is it working as expected?"
        )
        assert (
            sanitize_output(
                "Please send the report tomorrow.", "please send the report tomorrow", "default"
            )
            == "Please send the report tomorrow."
        )

    def test_default_accepts_small_spelling_and_inflection_repairs(self) -> None:
        assert (
            sanitize_output(
                "Please receive the report.",
                "please recieve the report",
                "default",
            )
            == "Please receive the report."
        )
        assert (
            sanitize_output(
                "We have sent the report.",
                "we have send the report",
                "default",
            )
            == "We have sent the report."
        )

    def test_default_rejects_meaning_changing_rewrites(self) -> None:
        cases = [
            ("The server is not ready.", "The server is ready."),
            ("The dog bit the man.", "The man bit the dog."),
            ("Please send the report tomorrow.", "Please send the report today."),
            ("Send the invoice to Alice.", "Send the invoice to Bob."),
            ("Deploy the stable build.", "Deploy the stable release."),
        ]
        for source, output in cases:
            assert sanitize_output(output, source, "default") is None, (source, output)

    def test_default_accepts_contraction_normalisation_without_meaning_change(self) -> None:
        assert (
            sanitize_output("We cannot ship it.", "we can't ship it", "default")
            == "We cannot ship it."
        )
        assert (
            sanitize_output(
                "We can't ship it on Friday because the server is not ready.",
                "we cant ship it on friday because the server is not ready",
                "default",
            )
            == "We can't ship it on Friday because the server is not ready."
        )
        assert (
            sanitize_output("Let us meet tomorrow.", "let's meet tomorrow", "default")
            == "Let us meet tomorrow."
        )

    def test_explicit_correction_can_change_negation(self) -> None:
        source = "The server is not ready, sorry, it is ready."
        assert sanitize_output("The server is ready.", source, "default") == "The server is ready."

    def test_tone_modes_cannot_drop_negation_without_a_correction(self) -> None:
        assert (
            sanitize_output(
                "Deploy the build to production.",
                "Do not deploy the build to production.",
                "professional",
            )
            is None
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
                self.last_messages: list[dict[str, str]] = []

            def create_chat_completion(self, **kwargs: Any) -> dict[str, Any]:
                self.last_messages = kwargs["messages"]
                return {"choices": [{"message": {"content": "Send the report tomorrow."}}]}

        monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=FakeLlama))
        service = LocalCorrectionService(model_file)
        assert (
            service.correct("um send the report tomorrow", mode_id="default")
            == "Send the report tomorrow."
        )
        assert (
            "Input: um send the report tomorrow\nOutput:"
            in service._model.last_messages[1]["content"]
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
        messages = fake_engine.polish.call_args.args[0]
        assert "Input: um hello there\nOutput:" in messages[1]["content"]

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
            assert runtime.correct("hello") is None

    def test_catalog_directory_resolves_to_its_gguf_file(self, tmp_path: Path) -> None:
        model_dir = tmp_path / DEFAULT_CORRECTION_MODEL_ID
        model_dir.mkdir()
        gguf = model_dir / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
        gguf.write_bytes(b"GGUF")
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_dir))
        assert _model_file(info) == gguf

    def test_dictation_path_keeps_raw_text_when_model_is_cold(self, tmp_path: Path) -> None:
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
            assert runtime.correct("um hello", mode_id="professional") is None
            fake_service.correct.assert_not_called()
            warm.assert_called_once()

    def test_rejected_transformation_keeps_valid_model_cleanup(self, tmp_path: Path) -> None:
        model_file = tmp_path / "m.gguf"
        model_file.write_bytes(b"GGUF")
        runtime = CorrectionRuntime()
        info = self._installed(DEFAULT_CORRECTION_MODEL_ID, str(model_file))
        fake_service = MagicMock()
        fake_service.is_ready = True
        fake_service.correct.side_effect = ["Send the report tomorrow.", None]
        with (
            patch.object(runtime, "resolve_model", return_value=info),
            patch.object(runtime, "_ensure_service", return_value=fake_service),
        ):
            assert runtime.correct("um send the report tomorrow", mode_id="professional") == (
                "Send the report tomorrow."
            )
        assert [call.kwargs["mode_id"] for call in fake_service.correct.call_args_list] == [
            "default",
            "professional",
        ]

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
        assert fake_service.correct.call_args_list == [
            call(
                "raw",
                mode_id="default",
                mode_prompt=None,
                temperature=0.1,
                max_tokens=64,
            ),
            call(
                "Cleaned.",
                mode_id="friendly",
                mode_prompt="P: {text}",
                temperature=0.1,
                max_tokens=64,
            ),
        ]

    def test_apple_timeout_uses_local_model_on_unchanged_raw_text(self, tmp_path: Path) -> None:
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
        fallback.correct.return_value = "Hello. Let's meet tomorrow."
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
            result = runtime.correct("Hello. Um let's meet tomorrow.", mode_id="default")

        assert result == "Hello. Let's meet tomorrow."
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
            result = runtime.correct("I haa think this is ahh corect", allow_load=True)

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

    def test_pipeline_reports_transcribing_polishing_and_delivering_stages(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_audio_buffer, _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = "clean text"
        correction.uses_general_llm = False
        stages: list[str] = []
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="raw text"),
            correction_provider=correction,
        )
        with patch("groundcontrol.system.clipboard.copy_text"):
            result = pipeline.run(_make_audio_buffer(), stage_callback=stages.append)
        assert result is not None
        assert stages == ["transcribing", "polishing", "delivering"]

    def test_rejected_cloud_correction_does_not_trigger_a_second_llm_call(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = None
        correction.uses_general_llm = True
        llm = MagicMock()
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="raw transcript"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=True,
            prompt_template="Clean: {text}",
        )
        result = self._run(pipeline)
        assert result is not None
        assert result.text == "raw transcript"
        assert result.corrected_text is None
        llm.generate.assert_not_called()

    def test_empty_llm_response_never_replaces_raw_transcript(self) -> None:
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from tests.unit.test_pipeline import _make_speech_engine, _make_vad

        correction = MagicMock()
        correction.correct.return_value = None
        correction.uses_general_llm = False
        llm = MagicMock()
        llm.generate.return_value = "   "
        pipeline = DefaultTranscriptionPipeline(
            vad=_make_vad(),
            speech_engine=_make_speech_engine(text="keep this raw transcript"),
            correction_provider=correction,
            llm_provider=llm,
            llm_enabled=True,
            prompt_template="Clean: {text}",
        )
        result = self._run(pipeline)
        assert result is not None
        assert result.text == "keep this raw transcript"
        assert result.corrected_text is None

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

    def test_reset_clears_runtime(self) -> None:
        runtime = CorrectionRuntime()
        set_correction_runtime(runtime)
        runtime.reset()
        assert runtime.is_ready() is False

    def test_local_polish_reports_standby_during_voice_agent(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"active_mode_id": "voice_agent"})
        override_settings(settings.model_copy(update={"llm": llm}))
        runtime = CorrectionRuntime()
        assert runtime.status_state() == "standby"
        assert runtime.is_ready() is False

    def test_cloud_polish_is_one_model_pass_with_the_selected_tone(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(
            update={"enabled": True, "provider": "opencode_go", "api_model_name": "gpt-5"}
        )
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        provider = MagicMock()
        provider.metadata.return_value.is_local = False
        provider.generate_messages.return_value = "Please send me the report by Friday."

        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            result = CorrectionRuntime().correct(
                "hey can you send me the report tomorrow sorry by friday",
                mode_id="professional",
                allow_load=True,
            )

        assert result == "Please send me the report by Friday."
        provider.generate_messages.assert_called_once()
        messages = provider.generate_messages.call_args.args[0]
        assert messages[0]["role"] == "system"
        assert "professional tone" in messages[1]["content"]
        assert "dictation cleanup model" not in messages[1]["content"]
        assert provider.generate_messages.call_args.kwargs["timeout"] == 4.0
        assert provider.generate_messages.call_args.kwargs["max_tokens"] == 48
        assert provider.generate_messages.call_args.kwargs["reasoning_effort"] == "none"

    def test_cloud_polish_timeout_keeps_raw_text(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        provider = MagicMock()
        provider.metadata.return_value.is_local = False
        provider.generate_messages.side_effect = TimeoutError("slow provider")

        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            assert CorrectionRuntime().correct("hello world", mode_id="default") is None

    def test_cloud_polish_scales_deadline_and_budget_for_long_dictation(self) -> None:
        source = " ".join(f"word{index}" for index in range(150)) + "."
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        provider = MagicMock()
        provider.metadata.return_value.is_local = False
        provider.generate_messages.return_value = source

        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            result = CorrectionRuntime().correct(source, mode_id="default")

        assert result == source
        kwargs = provider.generate_messages.call_args.kwargs
        assert kwargs["timeout"] == pytest.approx(8.08)
        assert kwargs["max_tokens"] > 48

    def test_cloud_polish_flattens_messages_for_generate_only_provider(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))

        class PromptOnlyProvider:
            def metadata(self) -> Any:
                return types.SimpleNamespace(is_local=False)

            def generate(self, prompt: str, **kwargs: Any) -> str:
                assert "verbatim copy editor" in prompt
                assert kwargs["reasoning_effort"] == "none"
                return "Please send the report tomorrow."

        with patch("groundcontrol.llm.get_llm_provider", return_value=PromptOnlyProvider()):
            result = CorrectionRuntime().correct(
                "please send the report tomorrow", mode_id="default"
            )
        assert result == "Please send the report tomorrow."

    def test_cloud_warmup_opens_provider_connection(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))

        class WarmProvider:
            warmed = 0

            def warm_up(self) -> None:
                self.warmed += 1

        provider = WarmProvider()
        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            CorrectionRuntime().warm_up()
        assert provider.warmed == 1

    def test_cloud_polish_keeps_raw_text_when_llm_is_disabled(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": False})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        provider = MagicMock()

        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            assert CorrectionRuntime().correct("hello", mode_id="default") is None
        provider.generate.assert_not_called()

    def test_cloud_polish_rejects_a_local_provider(self) -> None:
        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        provider = MagicMock()
        provider.metadata.return_value.is_local = True

        with patch("groundcontrol.llm.get_llm_provider", return_value=provider):
            assert CorrectionRuntime().correct("hello", mode_id="default") is None
        provider.generate.assert_not_called()

    def test_cloud_status_and_process_do_not_require_a_local_model(self) -> None:
        from groundcontrol.api.routes import corrections as routes

        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": True, "provider": "opencode_go"})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        runtime = MagicMock()
        runtime.resolve_model.return_value = None
        runtime.status_state.return_value = "ready"
        runtime.correct.return_value = "Cleaned."
        set_correction_runtime(runtime)

        status = asyncio.run(routes.correction_status())
        assert status.provider == "cloud"
        assert status.installed is True
        assert status.ready is True

        response = asyncio.run(
            routes.process_text(routes.CorrectionProcessRequest(text="um hello", mode_id="default"))
        )
        assert response.text == "Cleaned."

    def test_cloud_process_requires_the_general_llm(self) -> None:
        from fastapi import HTTPException

        from groundcontrol.api.routes import corrections as routes

        settings = Settings()
        llm = settings.llm.model_copy(update={"enabled": False})
        corrections = settings.corrections.model_copy(update={"provider": "cloud"})
        override_settings(settings.model_copy(update={"llm": llm, "corrections": corrections}))
        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                routes.process_text(
                    routes.CorrectionProcessRequest(text="hello", mode_id="default")
                )
            )
        assert exc.value.status_code == 409
