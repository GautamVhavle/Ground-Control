"""Context for Ask AI and the Voice Agent: clipboard text, screenshots, images and documents.

Exported symbols
----------------
ContextCapturer
    Protocol: snapshot the clipboard as :class:`CapturedContext`.
CapturedContext, DocumentAttachment
    Captured context and extracted document text.
ClipboardReader
    Protocol over raw clipboard reads.
ClipboardContextCapturer, Win32ClipboardReader
    Production implementations.
ContextSnapshotStore
    Captures in the background at recording start and hands the result over at stop.
ContextError
    Raised when clipboard content cannot be used.
render_context_block
    Format captured text and documents as a prompt section.
"""

from __future__ import annotations

from groundcontrol.context._capturer import (
    ClipboardContextCapturer,
    ContextSnapshotStore,
    Win32ClipboardReader,
)
from groundcontrol.context._prompt import render_context_block
from groundcontrol.context._types import (
    CapturedContext,
    ClipboardReader,
    ContextCapturer,
    ContextError,
    DocumentAttachment,
)

__all__ = [
    "CapturedContext",
    "ClipboardContextCapturer",
    "ClipboardReader",
    "ContextCapturer",
    "ContextError",
    "ContextSnapshotStore",
    "DocumentAttachment",
    "Win32ClipboardReader",
    "render_context_block",
]
