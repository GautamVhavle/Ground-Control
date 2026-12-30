"""Unit tests for :func:`groundcontrol.system.clipboard.clear_clipboard_if_unchanged`."""

from __future__ import annotations

import sys

import pytest

from groundcontrol.system import clipboard

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _force_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the Win32 clipboard branch; force it on macOS/Linux hosts."""
    monkeypatch.setattr(sys, "platform", "win32")


class FakeUser32:
    """Records the Win32 clipboard calls made by the code under test."""

    def __init__(self, *, empty_result: int = 1, empty_error: Exception | None = None) -> None:
        self.calls: list[str] = []
        self._empty_result = empty_result
        self._empty_error = empty_error

    def EmptyClipboard(self) -> int:  # noqa: N802 - mirrors the Win32 name
        self.calls.append("EmptyClipboard")
        if self._empty_error is not None:
            raise self._empty_error
        return self._empty_result

    def CloseClipboard(self) -> int:  # noqa: N802 - mirrors the Win32 name
        self.calls.append("CloseClipboard")
        return 1


@pytest.fixture
def user32(monkeypatch: pytest.MonkeyPatch) -> FakeUser32:
    fake = FakeUser32()
    monkeypatch.setattr(clipboard, "_user32", fake)
    monkeypatch.setattr(clipboard, "clipboard_sequence_number", lambda: 5)
    monkeypatch.setattr(clipboard, "_open_clipboard", lambda: True)
    return fake


class TestClearClipboardIfUnchanged:
    def test_changed_sequence_leaves_clipboard_alone(
        self, user32: FakeUser32, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        opened: list[bool] = []
        monkeypatch.setattr(clipboard, "_open_clipboard", lambda: opened.append(True) or True)

        assert clipboard.clear_clipboard_if_unchanged(4) is False

        assert opened == []
        assert user32.calls == []

    def test_open_failure_returns_false(
        self, user32: FakeUser32, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(clipboard, "_open_clipboard", lambda: False)

        assert clipboard.clear_clipboard_if_unchanged(5) is False

        assert user32.calls == []

    def test_unchanged_sequence_empties_and_closes(self, user32: FakeUser32) -> None:
        assert clipboard.clear_clipboard_if_unchanged(5) is True

        assert user32.calls == ["EmptyClipboard", "CloseClipboard"]

    def test_empty_failure_returns_false_and_still_closes(
        self, monkeypatch: pytest.MonkeyPatch, user32: FakeUser32
    ) -> None:
        failing = FakeUser32(empty_result=0)
        monkeypatch.setattr(clipboard, "_user32", failing)

        assert clipboard.clear_clipboard_if_unchanged(5) is False

        assert failing.calls == ["EmptyClipboard", "CloseClipboard"]
        assert user32.calls == []

    def test_close_called_even_when_empty_raises(
        self, monkeypatch: pytest.MonkeyPatch, user32: FakeUser32
    ) -> None:
        raising = FakeUser32(empty_error=OSError("clipboard gone"))
        monkeypatch.setattr(clipboard, "_user32", raising)

        with pytest.raises(OSError, match="clipboard gone"):
            clipboard.clear_clipboard_if_unchanged(5)

        assert raising.calls == ["EmptyClipboard", "CloseClipboard"]
        assert user32.calls == []


class TestDeferredClipboardRestore:
    def test_native_paste_ack_restores_exactly_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[tuple[object, str | None]] = []

        def restore(snapshot: object, *, expected_text: str | None = None) -> bool:
            calls.append((snapshot, expected_text))
            return True

        monkeypatch.setattr(clipboard, "restore_clipboard", restore)
        clipboard._deferred_restore = None
        sequence = clipboard.defer_clipboard_restore(("snapshot",), "hello", fallback_seconds=5)

        assert clipboard.restore_deferred_clipboard(sequence=sequence + 1) is False
        assert calls == []
        assert clipboard.restore_deferred_clipboard(sequence=sequence) is True
        assert clipboard.restore_deferred_clipboard(sequence=sequence) is False
        assert calls == [(("snapshot",), "hello")]

    def test_new_dictation_supersedes_an_older_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import time

        calls: list[object] = []
        monkeypatch.setattr(
            clipboard,
            "restore_clipboard",
            lambda snapshot, *, expected_text=None: calls.append(snapshot) or True,
        )
        clipboard._deferred_restore = None
        clipboard.defer_clipboard_restore("old", "old text", fallback_seconds=0.01)
        sequence = clipboard.defer_clipboard_restore("new", "new text", fallback_seconds=5)
        time.sleep(0.05)

        assert calls == []
        assert clipboard.restore_deferred_clipboard(sequence=sequence) is True
        assert calls == ["new"]
