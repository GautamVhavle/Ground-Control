"""Prompt construction for Ask AI, shared by the pipeline runner."""

from __future__ import annotations

from typing import TYPE_CHECKING

from groundcontrol.context import render_context_block
from groundcontrol.llm import ChatMessage

if TYPE_CHECKING:
    from groundcontrol.context import CapturedContext


def ask_ai_context_text(context: CapturedContext | None) -> str:
    """Return the ``{text}`` value for the Ask AI template.

    Plain copied text is passed through unchanged (the behaviour before documents and images
    were supported); documents and skipped files are rendered as delimited sections.
    """
    if context is None:
        return ""
    if not context.documents and not context.skipped:
        return context.text or ""
    return render_context_block(context)


def build_ask_ai_prompt(template: str, question: str, context: CapturedContext | None) -> str:
    """Fill the Ask AI template with the captured context and the spoken question."""
    return template.format(text=ask_ai_context_text(context), instruction=question)


def build_ask_ai_messages(
    template: str, question: str, context: CapturedContext | None, *, with_images: bool
) -> list[ChatMessage]:
    """Return a single user message carrying the Ask AI prompt and, optionally, the images."""
    images = context.images if context is not None and with_images else ()
    return [ChatMessage("user", build_ask_ai_prompt(template, question, context), images)]
