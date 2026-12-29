"""Unit tests for the clipboard context capturer and the snapshot store."""

from __future__ import annotations

import io
import struct
import threading
from typing import TYPE_CHECKING

import pytest
from PIL import Image

from groundcontrol.context import (
    CapturedContext,
    ClipboardContextCapturer,
    ContextSnapshotStore,
    Win32ClipboardReader,
    _capturer,
)
from groundcontrol.context._capturer import SCREENSHOT_SOURCE
from groundcontrol.context._images import MAX_IMAGES

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit


def _png(size: tuple[int, int] = (10, 10), color: tuple[int, int, int] = (255, 0, 0)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _dib(size: tuple[int, int] = (7, 5)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (0, 0, 255)).save(buffer, format="BMP")
    return buffer.getvalue()[14:]


class FakeClipboardReader:
    """In-memory :class:`ClipboardReader` with optional failing methods."""

    def __init__(
        self,
        *,
        sequence: int = 1,
        text: str | None = None,
        png: bytes | None = None,
        dib: bytes | None = None,
        paths: list[str] | None = None,
        failing: frozenset[str] = frozenset(),
    ) -> None:
        self._sequence = sequence
        self._text = text
        self._png = png
        self._dib = dib
        self._paths = paths or []
        self._failing = failing
        self.calls: list[str] = []

    def _record(self, name: str) -> None:
        self.calls.append(name)
        if name in self._failing:
            raise OSError(f"{name} failed")

    def sequence_number(self) -> int:
        self._record("sequence_number")
        return self._sequence

    def read_text(self) -> str | None:
        self._record("read_text")
        return self._text

    def read_png(self) -> bytes | None:
        self._record("read_png")
        return self._png

    def read_dib(self) -> bytes | None:
        self._record("read_dib")
        return self._dib

    def read_file_paths(self) -> list[str]:
        self._record("read_file_paths")
        return self._paths


class TestClipboardContextCapturer:
    def test_text_only(self) -> None:
        context = ClipboardContextCapturer(
            FakeClipboardReader(sequence=42, text="  hi  ")
        ).snapshot()
        assert context.text == "hi"
        assert context.images == ()
        assert context.documents == ()
        assert context.sequence == 42
        assert context.summary() == "copied text"

    def test_whitespace_text_dropped(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(text=" \n ")).snapshot()
        assert context.text is None
        assert context.is_empty

    def test_empty_clipboard(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader()).snapshot()
        assert context.is_empty

    def test_png_preferred_over_dib(self) -> None:
        reader = FakeClipboardReader(png=_png((12, 8)), dib=_dib())
        context = ClipboardContextCapturer(reader).snapshot()
        assert len(context.images) == 1
        image = context.images[0]
        assert (image.width, image.height) == (12, 8)
        assert image.source == SCREENSHOT_SOURCE
        assert "read_dib" not in reader.calls

    def test_dib_used_without_png(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(dib=_dib((7, 5)))).snapshot()
        assert [(i.width, i.height) for i in context.images] == [(7, 5)]

    def test_clipboard_png_marked_as_clipboard_image(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(png=_png())).snapshot()
        assert len(context.images) == 1
        assert context.clipboard_image is True

    def test_clipboard_dib_marked_as_clipboard_image(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(dib=_dib())).snapshot()
        assert len(context.images) == 1
        assert context.clipboard_image is True

    def test_clipboard_image_with_text_still_marked(self) -> None:
        context = ClipboardContextCapturer(
            FakeClipboardReader(text="caption", png=_png())
        ).snapshot()
        assert context.text == "caption"
        assert context.clipboard_image is True

    def test_copied_image_files_not_marked_as_clipboard_image(self, tmp_path: Path) -> None:
        image_path = tmp_path / "pic.png"
        image_path.write_bytes(_png((20, 10)))
        reader = FakeClipboardReader(png=_png(), dib=_dib(), paths=[str(image_path)])
        context = ClipboardContextCapturer(reader).snapshot()
        assert [i.source for i in context.images] == ["pic.png"]
        assert context.clipboard_image is False

    def test_text_only_not_marked_as_clipboard_image(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(text="hi")).snapshot()
        assert context.clipboard_image is False

    def test_undecodable_clipboard_image_not_marked(self) -> None:
        context = ClipboardContextCapturer(FakeClipboardReader(png=b"garbage")).snapshot()
        assert context.images == ()
        assert context.clipboard_image is False

    def test_empty_clipboard_not_marked(self) -> None:
        assert ClipboardContextCapturer(FakeClipboardReader()).snapshot().clipboard_image is False

    def test_decompression_bomb_dib_keeps_text(self) -> None:
        bomb = struct.pack("<IiiHHIIiiII", 40, 20000, 20000, 1, 24, 0, 0, 0, 0, 0, 0) + bytes(64)
        context = ClipboardContextCapturer(
            FakeClipboardReader(sequence=3, text="copied words", dib=bomb)
        ).snapshot()
        assert context.images == ()
        assert context.text == "copied words"
        assert context.sequence == 3

    def test_decompression_bomb_file_skipped(self, tmp_path: Path) -> None:
        bomb = tmp_path / "huge.bmp"
        bomb.write_bytes(
            struct.pack("<2sIHHI", b"BM", 14 + 40 + 64, 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, 20000, 20000, 1, 24, 0, 0, 0, 0, 0, 0)
            + bytes(64)
        )
        context = ClipboardContextCapturer(FakeClipboardReader(paths=[str(bomb)])).snapshot()
        assert context.images == ()
        assert context.skipped == ("huge.bmp",)

    def test_undecodable_clipboard_image_ignored(self) -> None:
        context = ClipboardContextCapturer(
            FakeClipboardReader(text="caption", png=b"garbage")
        ).snapshot()
        assert context.images == ()
        assert context.text == "caption"

    def test_files_classified_and_text_dropped(self, tmp_path: Path) -> None:
        image_path = tmp_path / "pic.png"
        image_path.write_bytes(_png((20, 10)))
        doc_path = tmp_path / "notes.txt"
        doc_path.write_text("document body", encoding="utf-8")
        other_path = tmp_path / "tool.exe"
        other_path.write_bytes(b"MZ")
        reader = FakeClipboardReader(
            text="pic.png\nnotes.txt",
            png=_png(),
            paths=[str(image_path), str(doc_path), str(other_path)],
        )
        context = ClipboardContextCapturer(reader).snapshot()
        assert context.text is None
        assert [i.source for i in context.images] == ["pic.png"]
        assert [d.name for d in context.documents] == ["notes.txt"]
        assert context.documents[0].text == "document body"
        assert context.skipped == ("tool.exe",)
        assert "read_png" not in reader.calls

    def test_image_cap(self, tmp_path: Path) -> None:
        paths: list[str] = []
        for index in range(MAX_IMAGES + 2):
            path = tmp_path / f"img{index}.png"
            path.write_bytes(_png())
            paths.append(str(path))
        context = ClipboardContextCapturer(FakeClipboardReader(paths=paths)).snapshot()
        assert len(context.images) == MAX_IMAGES
        assert context.skipped == (f"img{MAX_IMAGES}.png", f"img{MAX_IMAGES + 1}.png")

    def test_document_budget_shared(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_capturer, "MAX_DOCUMENT_CHARS", 10)
        first = tmp_path / "a.txt"
        first.write_text("1234567", encoding="utf-8")
        second = tmp_path / "b.txt"
        second.write_text("abcdefgh", encoding="utf-8")
        third = tmp_path / "c.txt"
        third.write_text("never read", encoding="utf-8")
        reader = FakeClipboardReader(paths=[str(first), str(second), str(third)])
        context = ClipboardContextCapturer(reader).snapshot()
        assert [(d.name, d.text, d.truncated) for d in context.documents] == [
            ("a.txt", "1234567", False),
            ("b.txt", "abc", True),
        ]
        assert context.skipped == ("c.txt",)

    def test_unreadable_files_skipped(self, tmp_path: Path) -> None:
        broken_image = tmp_path / "broken.png"
        broken_image.write_bytes(b"not an image")
        empty_doc = tmp_path / "empty.txt"
        empty_doc.write_text("", encoding="utf-8")
        missing = tmp_path / "missing.jpg"
        reader = FakeClipboardReader(paths=[str(broken_image), str(empty_doc), str(missing)])
        context = ClipboardContextCapturer(reader).snapshot()
        assert context.is_empty
        assert context.skipped == ("broken.png", "empty.txt", "missing.jpg")

    def test_reader_failures_never_raise(self) -> None:
        reader = FakeClipboardReader(
            sequence=9,
            text="kept",
            png=_png(),
            dib=_dib(),
            failing=frozenset({"sequence_number", "read_file_paths", "read_png"}),
        )
        context = ClipboardContextCapturer(reader).snapshot()
        assert context.sequence == 0
        assert context.text == "kept"
        assert len(context.images) == 1
        assert "read_dib" in reader.calls

    def test_all_reader_methods_failing(self) -> None:
        failing = frozenset(
            {"sequence_number", "read_text", "read_png", "read_dib", "read_file_paths"}
        )
        context = ClipboardContextCapturer(FakeClipboardReader(failing=failing)).snapshot()
        assert context.is_empty
        assert context.sequence == 0


class _BlockingCapturer:
    """Capturer that waits for *release* before returning a context."""

    def __init__(self, release: threading.Event, context: CapturedContext) -> None:
        self._release = release
        self._context = context
        self.started = threading.Event()

    def snapshot(self) -> CapturedContext:
        self.started.set()
        self._release.wait(timeout=5)
        return self._context


class _CountingCapturer:
    """Capturer returning contexts with increasing sequence numbers."""

    def __init__(self) -> None:
        self.count = 0

    def snapshot(self) -> CapturedContext:
        self.count += 1
        return CapturedContext(text=f"capture {self.count}", sequence=self.count)


class _FailingCapturer:
    def snapshot(self) -> CapturedContext:
        raise RuntimeError("capture exploded")


class TestContextSnapshotStore:
    def test_capture_then_take(self) -> None:
        store = ContextSnapshotStore(_CountingCapturer())
        try:
            store.capture()
            context = store.take()
            assert context is not None
            assert context.text == "capture 1"
            assert store.take() is None
        finally:
            store.shutdown()

    def test_take_without_capture(self) -> None:
        store = ContextSnapshotStore(_CountingCapturer())
        try:
            assert store.take() is None
        finally:
            store.shutdown()

    def test_latest_capture_wins(self) -> None:
        store = ContextSnapshotStore(_CountingCapturer())
        try:
            store.capture()
            store.capture()
            context = store.take()
            assert context is not None
            assert context.sequence == 2
        finally:
            store.shutdown()

    def test_take_timeout(self) -> None:
        release = threading.Event()
        capturer = _BlockingCapturer(release, CapturedContext(text="late"))
        store = ContextSnapshotStore(capturer, take_timeout_s=0.05)
        try:
            store.capture()
            assert capturer.started.wait(timeout=5)
            assert store.take() is None
        finally:
            release.set()
            store.shutdown()

    def test_capturer_failure_returns_none(self) -> None:
        store = ContextSnapshotStore(_FailingCapturer())
        try:
            store.capture()
            assert store.take() is None
        finally:
            store.shutdown()

    def test_clear_discards_pending(self) -> None:
        store = ContextSnapshotStore(_CountingCapturer())
        try:
            store.capture()
            store.clear()
            assert store.take() is None
            store.clear()
        finally:
            store.shutdown()

    def test_queued_capture_cancelled_by_replacement(self) -> None:
        release = threading.Event()
        blocker = _BlockingCapturer(release, CapturedContext(text="first"))
        store = ContextSnapshotStore(blocker)
        try:
            store.capture()
            assert blocker.started.wait(timeout=5)
            store.capture()
            store.capture()
            release.set()
            context = store.take()
            assert context is not None
            assert context.text == "first"
        finally:
            store.shutdown()

    def test_shutdown_discards_pending(self) -> None:
        release = threading.Event()
        capturer = _BlockingCapturer(release, CapturedContext(text="x"))
        store = ContextSnapshotStore(capturer)
        store.capture()
        store.shutdown()
        release.set()
        assert store.take() is None


class TestWin32ClipboardReader:
    def test_delegates_to_system_clipboard(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from groundcontrol.system import clipboard

        monkeypatch.setattr(clipboard, "clipboard_sequence_number", lambda: 77)
        monkeypatch.setattr(clipboard, "read_text", lambda: "clip")
        monkeypatch.setattr(clipboard, "read_png_bytes", lambda: b"png")
        monkeypatch.setattr(clipboard, "read_dib_bytes", lambda: b"dib")
        monkeypatch.setattr(clipboard, "read_file_paths", lambda: ["C:\\a.txt"])
        reader = Win32ClipboardReader()
        assert reader.sequence_number() == 77
        assert reader.read_text() == "clip"
        assert reader.read_png() == b"png"
        assert reader.read_dib() == b"dib"
        assert reader.read_file_paths() == ["C:\\a.txt"]
