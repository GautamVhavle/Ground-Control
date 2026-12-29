"""Types for context captured from the clipboard when a recording starts."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from groundcontrol.llm import ImageAttachment


class ContextError(GroundControlError):
    """Raised when clipboard content cannot be turned into usable context."""


@dataclass(frozen=True)
class DocumentAttachment:
    """Text extracted from a copied document.

    Attributes:
        name: File name shown to the user and the model.
        text: Extracted plain text (possibly truncated).
        truncated: ``True`` when the text was cut to respect the size limits.
        pages: Page count for paged formats (PDF), else ``None``.
    """

    name: str
    text: str = field(repr=False)
    truncated: bool = False
    pages: int | None = None


@dataclass(frozen=True)
class CapturedContext:
    """Everything usable that was on the clipboard when the recording started.

    Attributes:
        text: Copied text, if any.
        images: Screenshots, copied images and copied image files (preprocessed).
        documents: Text of copied documents.
        skipped: Names of copied files that could not be used.
        clipboard_image: ``True`` when an image came from the clipboard itself (a screenshot),
            not from a copied file; such an image is cleared from the clipboard once sent.
        sequence: Clipboard sequence number at capture time; changes with every copy.
        captured_at: Monotonic capture time in seconds.
    """

    text: str | None = field(default=None, repr=False)
    images: tuple[ImageAttachment, ...] = ()
    documents: tuple[DocumentAttachment, ...] = ()
    skipped: tuple[str, ...] = ()
    clipboard_image: bool = False
    sequence: int = 0
    captured_at: float = field(default_factory=time.monotonic)

    @property
    def is_empty(self) -> bool:
        """``True`` when nothing usable was captured."""
        return not (self.text or self.images or self.documents)

    def summary(self) -> str | None:
        """Short UI label such as ``"screenshot"``, ``"report.pdf"`` or ``"2 images"``."""
        parts: list[str] = []
        if self.images:
            if len(self.images) == 1:
                parts.append(self.images[0].source)
            else:
                parts.append(f"{len(self.images)} images")
        if self.documents:
            first = self.documents[0].name
            extra = len(self.documents) - 1
            parts.append(first if extra == 0 else f"{first} +{extra} more")
        if self.text and not self.documents:
            parts.append("copied text")
        return " · ".join(parts) if parts else None


class ClipboardReader(Protocol):
    """Raw clipboard access (Win32 in production, fakes in tests)."""

    def sequence_number(self) -> int:
        """Return the clipboard sequence number."""
        ...

    def read_text(self) -> str | None:
        """Return clipboard text, if any."""
        ...

    def read_png(self) -> bytes | None:
        """Return PNG image bytes, if any."""
        ...

    def read_dib(self) -> bytes | None:
        """Return device-independent-bitmap bytes, if any."""
        ...

    def read_file_paths(self) -> list[str]:
        """Return copied file paths, if any."""
        ...


class ContextCapturer(Protocol):
    """Takes a snapshot of the clipboard as context for Ask AI and the Voice Agent."""

    def snapshot(self) -> CapturedContext:
        """Capture the current clipboard; never raises."""
        ...
