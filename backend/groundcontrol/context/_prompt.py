"""Render captured context as a prompt section shared by Ask AI and the Voice Agent."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from groundcontrol.context._types import CapturedContext


def render_context_block(context: CapturedContext | None, *, include_text: bool = True) -> str:
    """Return copied text and document contents as clearly delimited sections.

    Returns an empty string when there is nothing to include. Images are not rendered here;
    they travel as message attachments.
    """
    if context is None:
        return ""
    sections: list[str] = []
    if include_text and context.text:
        sections.append(f"Copied text:\n<<<\n{context.text}\n>>>")
    for document in context.documents:
        note = " (truncated)" if document.truncated else ""
        sections.append(f'Document "{document.name}"{note}:\n<<<\n{document.text}\n>>>')
    if context.skipped:
        sections.append("Files that could not be read: " + ", ".join(context.skipped))
    return "\n\n".join(sections)
