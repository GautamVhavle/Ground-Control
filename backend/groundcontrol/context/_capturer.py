"""Clipboard capturer and the per-recording snapshot store."""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
from typing import TYPE_CHECKING, Final

from loguru import logger

from groundcontrol.context._documents import (
    DOCUMENT_EXTENSIONS,
    IMAGE_EXTENSIONS,
    MAX_DOCUMENT_CHARS,
    extract_document,
)
from groundcontrol.context._images import MAX_IMAGES, prepare_image
from groundcontrol.context._types import (
    CapturedContext,
    ClipboardReader,
    ContextCapturer,
    ContextError,
    DocumentAttachment,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from groundcontrol.llm import ImageAttachment

SCREENSHOT_SOURCE: Final = "screenshot"
TAKE_TIMEOUT_S: Final = 5.0


class Win32ClipboardReader:
    """:class:`ClipboardReader` over the Win32 clipboard functions."""

    def sequence_number(self) -> int:
        """Return the clipboard sequence number."""
        from groundcontrol.system.clipboard import clipboard_sequence_number

        return clipboard_sequence_number()

    def read_text(self) -> str | None:
        """Return clipboard text, if any."""
        from groundcontrol.system.clipboard import read_text

        return read_text()

    def read_png(self) -> bytes | None:
        """Return PNG image bytes, if any."""
        from groundcontrol.system.clipboard import read_png_bytes

        return read_png_bytes()

    def read_dib(self) -> bytes | None:
        """Return bitmap bytes, if any."""
        from groundcontrol.system.clipboard import read_dib_bytes

        return read_dib_bytes()

    def read_file_paths(self) -> list[str]:
        """Return copied file paths, if any."""
        from groundcontrol.system.clipboard import read_file_paths

        return read_file_paths()


class ClipboardContextCapturer:
    """Turns clipboard text, images and copied files into a :class:`CapturedContext`."""

    def __init__(self, reader: ClipboardReader) -> None:
        """Create a capturer reading through *reader*."""
        self._reader = reader

    def snapshot(self) -> CapturedContext:
        """Capture the clipboard. Never raises: unusable parts are logged and skipped."""
        started = time.perf_counter()
        sequence = self._safe(self._reader.sequence_number, 0)
        text = self._safe(self._reader.read_text, None)
        images: list[ImageAttachment] = []
        documents: list[DocumentAttachment] = []
        skipped: list[str] = []
        clipboard_image = False

        paths = self._safe(self._reader.read_file_paths, [])
        if paths:
            self._read_files(paths, images, documents, skipped)
            # Explorer also puts the file names on the clipboard as text; they add nothing.
            text = None
        else:
            image = self._clipboard_image()
            if image is not None:
                images.append(image)
                clipboard_image = True

        context = CapturedContext(
            text=text.strip() if text and text.strip() else None,
            images=tuple(images),
            documents=tuple(documents),
            skipped=tuple(skipped),
            clipboard_image=clipboard_image,
            sequence=sequence,
        )
        logger.debug(
            "Clipboard context captured",
            text_chars=len(context.text or ""),
            images=len(context.images),
            documents=len(context.documents),
            skipped=len(context.skipped),
            elapsed_ms=round((time.perf_counter() - started) * 1000),
        )
        return context

    def _clipboard_image(self) -> ImageAttachment | None:
        png = self._safe(self._reader.read_png, None)
        dib = None if png else self._safe(self._reader.read_dib, None)
        raw, is_dib = (png, False) if png else (dib, True)
        if not raw:
            return None
        try:
            return prepare_image(raw, SCREENSHOT_SOURCE, is_dib=is_dib)
        except ContextError as exc:
            logger.info("Clipboard image ignored", reason=str(exc))
            return None

    @staticmethod
    def _read_files(
        paths: list[str],
        images: list[ImageAttachment],
        documents: list[DocumentAttachment],
        skipped: list[str],
    ) -> None:
        budget = MAX_DOCUMENT_CHARS
        for raw_path in paths:
            path = Path(raw_path)
            suffix = path.suffix.lower()
            try:
                if suffix in IMAGE_EXTENSIONS:
                    if len(images) >= MAX_IMAGES:
                        skipped.append(path.name)
                        continue
                    images.append(prepare_image(path.read_bytes(), path.name))
                elif suffix in DOCUMENT_EXTENSIONS and budget > 0:
                    document = extract_document(path, budget)
                    budget -= len(document.text)
                    documents.append(document)
                else:
                    skipped.append(path.name)
            except (ContextError, OSError) as exc:
                logger.info("Copied file ignored", suffix=suffix, reason=str(exc))
                skipped.append(path.name)

    @staticmethod
    def _safe[T](read: Callable[[], T | None], default: T) -> T:
        """Call *read*; any failure is logged and *default* returned (capture never raises)."""
        try:
            value = read()
        except Exception:
            logger.exception("Clipboard read failed")
            return default
        return default if value is None else value


class ContextSnapshotStore:
    """Captures context in the background when recording starts and hands it over at stop.

    Capturing can take a moment (PDF extraction, image downscaling), so it runs while the user
    speaks instead of blocking the hotkey thread.
    """

    def __init__(
        self, capturer: ContextCapturer, *, take_timeout_s: float = TAKE_TIMEOUT_S
    ) -> None:
        """Create the store with a single background worker."""
        self._capturer = capturer
        self._take_timeout_s = take_timeout_s
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="context-capture")
        self._lock = threading.Lock()
        self._pending: Future[CapturedContext] | None = None

    def capture(self) -> None:
        """Start capturing the clipboard in the background, replacing any pending capture."""
        with self._lock:
            if self._pending is not None:
                self._pending.cancel()
            self._pending = self._executor.submit(self._capturer.snapshot)

    def take(self) -> CapturedContext | None:
        """Return the pending capture (waiting briefly if needed) and clear it."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None:
            return None
        try:
            return pending.result(timeout=self._take_timeout_s)
        except FutureTimeout:
            logger.warning("Context capture took too long; continuing without it")
            pending.cancel()
            return None
        except Exception:
            logger.exception("Context capture failed")
            return None

    def clear(self) -> None:
        """Discard any pending capture."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is not None:
            pending.cancel()

    def shutdown(self) -> None:
        """Stop the background worker."""
        self.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)
