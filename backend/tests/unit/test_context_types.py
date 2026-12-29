"""Unit tests for captured-context types and prompt rendering."""

from __future__ import annotations

import pytest

from groundcontrol.context import CapturedContext, DocumentAttachment, render_context_block
from groundcontrol.llm import ImageAttachment

pytestmark = pytest.mark.unit


def _image(source: str = "screenshot") -> ImageAttachment:
    return ImageAttachment("image/png", b"png", 1, 1, source)


def _doc(
    name: str = "report.pdf", text: str = "body", *, truncated: bool = False
) -> DocumentAttachment:
    return DocumentAttachment(name, text, truncated=truncated)


class TestCapturedContext:
    def test_empty(self) -> None:
        context = CapturedContext()
        assert context.is_empty
        assert context.summary() is None

    def test_skipped_only_is_empty(self) -> None:
        context = CapturedContext(skipped=("a.exe",))
        assert context.is_empty
        assert context.summary() is None

    @pytest.mark.parametrize(
        "context",
        [
            CapturedContext(text="t"),
            CapturedContext(images=(_image(),)),
            CapturedContext(documents=(_doc(),)),
        ],
    )
    def test_not_empty(self, context: CapturedContext) -> None:
        assert not context.is_empty

    def test_single_image_uses_source(self) -> None:
        assert CapturedContext(images=(_image("photo.png"),)).summary() == "photo.png"

    def test_several_images(self) -> None:
        context = CapturedContext(images=(_image(), _image("b.png"), _image("c.png")))
        assert context.summary() == "3 images"

    def test_single_document(self) -> None:
        assert CapturedContext(documents=(_doc("notes.txt"),)).summary() == "notes.txt"

    def test_several_documents(self) -> None:
        context = CapturedContext(documents=(_doc("a.pdf"), _doc("b.txt"), _doc("c.docx")))
        assert context.summary() == "a.pdf +2 more"

    def test_text_only(self) -> None:
        assert CapturedContext(text="hello").summary() == "copied text"

    def test_text_with_documents_shows_documents_only(self) -> None:
        assert CapturedContext(text="x", documents=(_doc("a.pdf"),)).summary() == "a.pdf"

    def test_combination_joined(self) -> None:
        context = CapturedContext(images=(_image(), _image()), documents=(_doc("a.pdf"),))
        assert context.summary() == "2 images · a.pdf"
        with_text = CapturedContext(text="x", images=(_image(),))
        assert with_text.summary() == "screenshot · copied text"

    def test_repr_hides_text(self) -> None:
        assert "secret" not in repr(CapturedContext(text="secret"))
        assert "secret" not in repr(_doc(text="secret"))

    def test_captured_at_defaults_to_monotonic(self) -> None:
        first = CapturedContext()
        second = CapturedContext()
        assert second.captured_at >= first.captured_at > 0


class TestRenderContextBlock:
    def test_none(self) -> None:
        assert render_context_block(None) == ""

    def test_empty_context(self) -> None:
        assert render_context_block(CapturedContext()) == ""

    def test_text_section(self) -> None:
        assert render_context_block(CapturedContext(text="abc")) == "Copied text:\n<<<\nabc\n>>>"

    def test_include_text_false(self) -> None:
        assert render_context_block(CapturedContext(text="abc"), include_text=False) == ""

    def test_documents_and_skipped(self) -> None:
        context = CapturedContext(
            text="t",
            documents=(_doc("a.txt", "A"), _doc("b.pdf", "B", truncated=True)),
            skipped=("x.exe", "y.zip"),
        )
        assert render_context_block(context) == (
            "Copied text:\n<<<\nt\n>>>\n\n"
            'Document "a.txt":\n<<<\nA\n>>>\n\n'
            'Document "b.pdf" (truncated):\n<<<\nB\n>>>\n\n'
            "Files that could not be read: x.exe, y.zip"
        )

    def test_images_not_rendered(self) -> None:
        assert render_context_block(CapturedContext(images=(_image(),))) == ""
