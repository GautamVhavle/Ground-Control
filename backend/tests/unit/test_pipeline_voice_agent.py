"""Unit tests for Voice Agent and context-aware Ask AI behaviour of the pipeline runner."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from groundcontrol.audio._types import AudioBuffer
from groundcontrol.config.settings import ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID
from groundcontrol.context import CapturedContext, DocumentAttachment
from groundcontrol.llm import ChatMessage, ImageAttachment, LLMProviderMetadata
from groundcontrol.llm._types import LLMVisionUnsupportedError
from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
from groundcontrol.speech._types import TranscriptionResult

if TYPE_CHECKING:
    import threading
    from collections.abc import Iterator, Sequence

_TEMPLATE = "Context:\n{text}\n\nQuestion:\n{instruction}"
_QUESTION = "what is on my screen"
_IMAGE = ImageAttachment(mime="image/png", data=b"png", width=4, height=3, source="screenshot")


class FakeChatProvider:
    """LLM provider with streaming chat; records every request."""

    def __init__(self, *, vision: bool = True, reject_images: bool = False) -> None:
        self.vision = vision
        self.reject_images = reject_images
        self.prompts: list[str] = []
        self.chats: list[list[ChatMessage]] = []

    def initialize(self) -> None:
        """No resources to acquire."""

    def generate(self, prompt: str, *, temperature: float = 0.3, max_tokens: int = 1024) -> str:
        self.prompts.append(prompt)
        return "generated answer"

    def shutdown(self) -> None:
        """No resources to release."""

    def validate(self) -> bool:
        return True

    def metadata(self) -> LLMProviderMetadata:
        return LLMProviderMetadata(provider_id="fake", display_name="Fake", is_local=True)

    def supports_vision(self) -> bool:
        return self.vision

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        del reasoning_effort
        self.chats.append(list(messages))
        if self.reject_images and any(m.images for m in messages):
            raise LLMVisionUnsupportedError("model cannot see")
        yield " streamed"
        yield " answer "


def _audio() -> AudioBuffer:
    return AudioBuffer(
        data=np.full(16000, 0.1, dtype=np.float32), sample_rate=16000, duration_seconds=1.0
    )


def _speech(text: str = _QUESTION) -> MagicMock:
    speech = MagicMock()
    speech.is_loaded.return_value = True
    speech.transcribe.return_value = TranscriptionResult(
        text=text,
        language="en",
        duration_seconds=1.0,
        latency_seconds=0.1,
        model_id="whisper-small",
        engine="whisper",
    )
    return speech


def _vad() -> MagicMock:
    vad = MagicMock()
    vad.is_loaded.return_value = True
    vad.filter_speech.side_effect = lambda audio, _rate, _threshold: audio
    return vad


def _pipeline(
    mode_id: str,
    provider: object | None,
    *,
    speech: MagicMock | None = None,
    translation: bool = False,
) -> DefaultTranscriptionPipeline:
    return DefaultTranscriptionPipeline(
        vad=_vad(),
        speech_engine=speech or _speech(),
        llm_provider=provider,  # type: ignore[arg-type]
        llm_enabled=True,
        prompt_template=_TEMPLATE,
        active_mode_id=mode_id,
        translation_enabled=translation,
    )


@pytest.fixture
def clipboard() -> Iterator[tuple[MagicMock, MagicMock]]:
    with (
        patch("groundcontrol.system.clipboard.copy_text") as copy_text,
        patch("groundcontrol.system.clipboard.paste_text") as paste_text,
    ):
        yield copy_text, paste_text


# ---------------------------------------------------------------------------
# Voice Agent mode
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_voice_agent_runs_stt_only_and_never_touches_clipboard_or_llm(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    copy_text, paste_text = clipboard
    provider = MagicMock()
    pipeline = _pipeline(VOICE_AGENT_MODE_ID, provider, translation=True)
    context = CapturedContext(text="notes", images=(_IMAGE,))

    result = pipeline.run(_audio(), auto_paste=True, context=context)

    assert result is not None
    assert result.handled_by == VOICE_AGENT_MODE_ID
    assert result.text == _QUESTION
    assert result.raw_text == _QUESTION
    assert result.corrected_text is None
    assert result.copied_to_clipboard is False
    assert result.pasted is False
    assert result.context_summary == "screenshot · copied text"
    assert result.model_id == "whisper-small"
    assert result.latency.llm_seconds == 0.0
    assert result.latency.total_seconds > 0.0
    provider.generate.assert_not_called()
    provider.stream_chat.assert_not_called()
    copy_text.assert_not_called()
    paste_text.assert_not_called()


@pytest.mark.unit
def test_voice_agent_returns_none_when_no_speech(clipboard: tuple[MagicMock, MagicMock]) -> None:
    pipeline = _pipeline(VOICE_AGENT_MODE_ID, None, speech=_speech(text=""))

    assert pipeline.run(_audio(), context=None) is None
    clipboard[0].assert_not_called()


@pytest.mark.unit
def test_normal_run_is_handled_by_clipboard(clipboard: tuple[MagicMock, MagicMock]) -> None:
    pipeline = DefaultTranscriptionPipeline(vad=_vad(), speech_engine=_speech())

    result = pipeline.run(_audio(), context=None)

    assert result is not None
    assert result.handled_by == "clipboard"
    assert result.context_summary is None
    clipboard[0].assert_called_once_with(_QUESTION)


# ---------------------------------------------------------------------------
# Ask AI
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_ask_ai_text_only_prompt_is_unchanged(clipboard: tuple[MagicMock, MagicMock]) -> None:
    provider = FakeChatProvider()
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)

    result = pipeline.run(_audio(), context=CapturedContext(text="def add(a, b): ..."))

    assert provider.prompts == [_TEMPLATE.format(text="def add(a, b): ...", instruction=_QUESTION)]
    assert provider.chats == []
    assert result is not None
    assert result.text == "generated answer"
    assert result.context_summary == "copied text"
    clipboard[0].assert_called_once_with("generated answer")


@pytest.mark.unit
def test_ask_ai_with_images_streams_chat_with_images(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    provider = FakeChatProvider(vision=True)
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)
    context = CapturedContext(text="caption", images=(_IMAGE,))

    result = pipeline.run(_audio(), context=context)

    assert provider.prompts == []
    assert provider.chats == [
        [
            ChatMessage(
                "user",
                _TEMPLATE.format(text="caption", instruction=_QUESTION),
                (_IMAGE,),
            )
        ]
    ]
    assert result is not None
    assert result.text == "streamed answer"
    assert result.corrected_text == "streamed answer"
    assert result.context_summary == "screenshot · copied text"


@pytest.mark.unit
def test_ask_ai_without_vision_support_sends_text_only(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    provider = FakeChatProvider(vision=False)
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)

    pipeline.run(_audio(), context=CapturedContext(images=(_IMAGE,)))

    ((message,),) = provider.chats
    assert message.images == ()


@pytest.mark.unit
def test_ask_ai_retries_without_images_when_model_rejects_them(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    provider = FakeChatProvider(vision=True, reject_images=True)
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)

    result = pipeline.run(_audio(), context=CapturedContext(images=(_IMAGE,)))

    assert [[m.images for m in chat] for chat in provider.chats] == [[(_IMAGE,)], [()]]
    assert result is not None
    assert result.text == "streamed answer"


@pytest.mark.unit
def test_ask_ai_with_documents_renders_context_block(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    provider = FakeChatProvider()
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)
    context = CapturedContext(
        documents=(DocumentAttachment(name="report.pdf", text="Quarterly numbers", pages=2),),
        skipped=("movie.mp4",),
    )

    result = pipeline.run(_audio(), context=context)

    (prompt,) = provider.prompts
    assert 'Document "report.pdf":\n<<<\nQuarterly numbers\n>>>' in prompt
    assert "Files that could not be read: movie.mp4" in prompt
    assert prompt.endswith(f"Question:\n{_QUESTION}")
    assert result is not None
    assert result.context_summary == "report.pdf"


@pytest.mark.unit
def test_ask_ai_llm_failure_falls_back_to_question(
    clipboard: tuple[MagicMock, MagicMock],
) -> None:
    provider = MagicMock()
    provider.generate.side_effect = RuntimeError("llm down")
    pipeline = _pipeline(ASK_AI_MODE_ID, provider)

    result = pipeline.run(_audio(), context=None)

    assert result is not None
    assert result.text == _QUESTION
    assert result.corrected_text is None
