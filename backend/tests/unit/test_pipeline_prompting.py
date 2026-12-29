"""Unit tests for the Ask AI prompt helpers in :mod:`groundcontrol.pipeline._prompting`."""

from __future__ import annotations

import pytest

from groundcontrol.context import CapturedContext, DocumentAttachment
from groundcontrol.llm import ChatMessage, ImageAttachment
from groundcontrol.pipeline._prompting import (
    ask_ai_context_text,
    build_ask_ai_messages,
    build_ask_ai_prompt,
)

_TEMPLATE = "Context:\n{text}\n\nQuestion:\n{instruction}"
_IMAGE = ImageAttachment(mime="image/jpeg", data=b"jpg", width=2, height=2, source="photo.jpg")
_DOC = DocumentAttachment(name="notes.docx", text="Line one", truncated=True)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("context", "expected"),
    [
        (None, ""),
        (CapturedContext(), ""),
        (CapturedContext(text="plain copied text"), "plain copied text"),
        (CapturedContext(text="  keep\nexact  "), "  keep\nexact  "),
        (CapturedContext(images=(_IMAGE,)), ""),
    ],
)
def test_context_text_passes_plain_text_through(
    context: CapturedContext | None, expected: str
) -> None:
    assert ask_ai_context_text(context) == expected


@pytest.mark.unit
def test_context_text_renders_documents_and_text_as_sections() -> None:
    context = CapturedContext(text="intro", documents=(_DOC,))

    assert ask_ai_context_text(context) == (
        'Copied text:\n<<<\nintro\n>>>\n\nDocument "notes.docx" (truncated):\n<<<\nLine one\n>>>'
    )


@pytest.mark.unit
def test_context_text_lists_skipped_files() -> None:
    context = CapturedContext(skipped=("a.exe", "b.zip"))

    assert ask_ai_context_text(context) == "Files that could not be read: a.exe, b.zip"


@pytest.mark.unit
def test_prompt_is_byte_identical_to_legacy_template_for_text() -> None:
    context = CapturedContext(text="def add(a, b): return a + b")

    assert build_ask_ai_prompt(_TEMPLATE, "what does it do", context) == _TEMPLATE.format(
        text="def add(a, b): return a + b", instruction="what does it do"
    )


@pytest.mark.unit
def test_prompt_without_context_uses_empty_text() -> None:
    assert build_ask_ai_prompt(_TEMPLATE, "hi", None) == "Context:\n\n\nQuestion:\nhi"


@pytest.mark.unit
@pytest.mark.parametrize(("with_images", "expected"), [(True, (_IMAGE,)), (False, ())])
def test_messages_attach_images_only_when_requested(
    with_images: bool, expected: tuple[ImageAttachment, ...]
) -> None:
    context = CapturedContext(text="t", images=(_IMAGE,))

    messages = build_ask_ai_messages(_TEMPLATE, "q", context, with_images=with_images)

    assert messages == [ChatMessage("user", _TEMPLATE.format(text="t", instruction="q"), expected)]


@pytest.mark.unit
def test_messages_without_context_have_no_images() -> None:
    messages = build_ask_ai_messages(_TEMPLATE, "q", None, with_images=True)

    assert messages == [ChatMessage("user", "Context:\n\n\nQuestion:\nq")]
