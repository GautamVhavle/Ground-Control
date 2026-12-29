"""Unit tests for the macOS clipboard adapter (NSPasteboard via PyObjC + tool fallback)."""

from __future__ import annotations

import io
import types
from typing import Any

import pytest
from PIL import Image

from groundcontrol.system import _clipboard_macos as mac

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _reset_snapshot_cache() -> Any:
    mac._snapshot_cache = None
    yield
    mac._snapshot_cache = None


class FakePasteboard:
    """Minimal stand-in for ``NSPasteboard`` mirroring the PyObjC selector names."""

    def __init__(self) -> None:
        self.change = 10
        self.cleared = 0
        self.text: str | None = None
        self.data: dict[str, Any] = {}
        self.plist: dict[str, Any] = {}

    def clearContents(self) -> int:  # noqa: N802 - mirrors the PyObjC selector
        self.cleared += 1
        self.change += 1
        self.text = None
        self.data = {}
        return 1

    def setString_forType_(self, text: str, _type: str) -> bool:  # noqa: N802
        self.text = text
        self.change += 1
        return True

    def stringForType_(self, _type: str) -> str | None:  # noqa: N802
        return self.text

    def changeCount(self) -> int:  # noqa: N802
        return self.change

    def dataForType_(self, type_: str) -> Any:  # noqa: N802
        return self.data.get(type_)

    def propertyListForType_(self, type_: str) -> Any:  # noqa: N802
        return self.plist.get(type_)


class FakeAppKit:
    """Stand-in ``AppKit`` module exposing ``NSPasteboard.generalPasteboard``."""

    def __init__(self, pasteboard: FakePasteboard) -> None:
        self.NSPasteboard = types.SimpleNamespace(generalPasteboard=lambda: pasteboard)


@pytest.fixture
def fake_pasteboard(monkeypatch: pytest.MonkeyPatch) -> FakePasteboard:
    pasteboard = FakePasteboard()
    appkit = FakeAppKit(pasteboard)
    monkeypatch.setattr(mac, "_appkit", lambda: appkit)
    return pasteboard


def _completed(returncode: int = 0, stdout: bytes = b"") -> Any:
    return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=b"")


class TestNSPasteboardBackend:
    def test_copy_text_clears_and_sets_utf8_string(self, fake_pasteboard: FakePasteboard) -> None:
        mac.copy_text("hello")
        assert fake_pasteboard.cleared == 1
        assert fake_pasteboard.text == "hello"

    def test_read_text_returns_pasteboard_string(self, fake_pasteboard: FakePasteboard) -> None:
        fake_pasteboard.text = "dictated text"
        assert mac.read_text() == "dictated text"

    def test_read_text_returns_none_when_empty(self, fake_pasteboard: FakePasteboard) -> None:
        assert mac.read_text() is None

    def test_clipboard_sequence_number_uses_change_count(
        self, fake_pasteboard: FakePasteboard
    ) -> None:
        fake_pasteboard.change = 42
        assert mac.clipboard_sequence_number() == 42

    def test_clear_if_unchanged_clears_when_sequence_matches(
        self, fake_pasteboard: FakePasteboard
    ) -> None:
        sequence = fake_pasteboard.changeCount()
        assert mac.clear_clipboard_if_unchanged(sequence) is True
        assert fake_pasteboard.cleared == 1

    def test_clear_if_unchanged_leaves_newer_content(self, fake_pasteboard: FakePasteboard) -> None:
        assert mac.clear_clipboard_if_unchanged(999) is False
        assert fake_pasteboard.cleared == 0

    def test_read_png_bytes_returns_png_data(self, fake_pasteboard: FakePasteboard) -> None:
        fake_pasteboard.data["public.png"] = b"\x89PNG\r\n\x1a\nfake"
        assert mac.read_png_bytes() == b"\x89PNG\r\n\x1a\nfake"

    def test_read_png_bytes_converts_tiff(self, fake_pasteboard: FakePasteboard) -> None:
        buffer = io.BytesIO()
        Image.new("RGBA", (4, 4), (255, 0, 0, 255)).save(buffer, format="TIFF")
        fake_pasteboard.data["public.tiff"] = buffer.getvalue()
        png = mac.read_png_bytes()
        assert png is not None
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    def test_read_png_bytes_none_when_no_image(self, fake_pasteboard: FakePasteboard) -> None:
        assert mac.read_png_bytes() is None

    def test_read_dib_bytes_is_always_none(self) -> None:
        assert mac.read_dib_bytes() is None

    def test_read_file_paths_from_filenames_property_list(
        self, fake_pasteboard: FakePasteboard
    ) -> None:
        fake_pasteboard.plist["NSFilenamesPboardType"] = ["/tmp/a.txt", "/tmp/b.pdf"]
        assert mac.read_file_paths() == ["/tmp/a.txt", "/tmp/b.pdf"]

    def test_read_file_paths_empty_without_files(self, fake_pasteboard: FakePasteboard) -> None:
        assert mac.read_file_paths() == []


class TestToolFallback:
    def test_copy_text_falls_back_to_pbcopy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[tuple[list[str], bytes | None]] = []

        def fake_run(argv: list[str], *, input_bytes: bytes | None = None) -> Any:
            calls.append((list(argv), input_bytes))
            return _completed()

        monkeypatch.setattr(mac, "_appkit", lambda: None)
        monkeypatch.setattr(mac, "_run_tool", fake_run)

        mac.copy_text("fallback")

        assert calls == [(["/usr/bin/pbcopy"], b"fallback")]

    def test_copy_text_raises_when_pbcopy_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mac, "_appkit", lambda: None)
        monkeypatch.setattr(mac, "_run_tool", lambda *_a, **_k: _completed(returncode=1))
        with pytest.raises(OSError, match="pbcopy"):
            mac.copy_text("x")

    def test_read_text_falls_back_to_pbpaste(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mac, "_appkit", lambda: None)
        monkeypatch.setattr(mac, "_run_tool", lambda *_a, **_k: _completed(stdout=b"pasted"))
        assert mac.read_text() == "pasted"

    def test_sequence_number_falls_back_to_text_hash(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mac, "_appkit", lambda: None)
        monkeypatch.setattr(mac, "_run_tool", lambda *_a, **_k: _completed(stdout=b"same text"))
        first = mac.clipboard_sequence_number()
        second = mac.clipboard_sequence_number()
        assert first == second


class TestPaste:
    @pytest.fixture(autouse=True)
    def _allow_post_events(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Unit tests inject the keyboard controller, so no real TCC grant should be needed."""
        from groundcontrol.system import _permissions_macos

        monkeypatch.setattr(_permissions_macos, "post_events_allowed", lambda: True)
        monkeypatch.setattr(mac, "_paste_with_quartz", lambda: False)

    def test_paste_text_prefers_quartz_when_available(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mac, "_paste_with_quartz", lambda: True)
        monkeypatch.setattr(mac, "_wait_for_modifiers_released", lambda *_a, **_k: None)
        calls: list[object] = []
        monkeypatch.setattr(mac, "_run_tool", lambda *a, **_k: calls.append(a) or _completed())

        mac.paste_text(delay_seconds=0)

        assert calls == []

    def test_paste_text_sends_command_v_via_pynput(self, monkeypatch: pytest.MonkeyPatch) -> None:
        events: list[str] = []

        class FakeController:
            def pressed(self, key: Any) -> Any:
                events.append(f"down:{key}")
                return _PressedContext(events, key)

            def press(self, key: Any) -> None:
                events.append(f"press:{key}")

            def release(self, key: Any) -> None:
                events.append(f"release:{key}")

        class _PressedContext:
            def __init__(self, log: list[str], key: Any) -> None:
                self._log = log
                self._key = key

            def __enter__(self) -> None:
                return None

            def __exit__(self, *_exc: object) -> None:
                self._log.append(f"up:{self._key}")

        fake_keyboard = types.SimpleNamespace(
            Controller=FakeController, Key=types.SimpleNamespace(cmd="CMD")
        )
        monkeypatch.setitem(
            __import__("sys").modules, "pynput", types.SimpleNamespace(keyboard=fake_keyboard)
        )
        monkeypatch.setitem(__import__("sys").modules, "pynput.keyboard", fake_keyboard)
        monkeypatch.setattr(mac, "_wait_for_modifiers_released", lambda *_a, **_k: None)

        mac.paste_text(delay_seconds=0)
        assert "down:CMD" in events
        assert "press:v" in events
        assert "release:v" in events

    def test_paste_text_falls_back_to_osascript(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import sys as _sys

        def broken_controller() -> Any:
            raise RuntimeError("no accessibility permission")

        fake_keyboard = types.SimpleNamespace(
            Controller=lambda: broken_controller(), Key=types.SimpleNamespace(cmd="CMD")
        )
        monkeypatch.setitem(_sys.modules, "pynput", types.SimpleNamespace(keyboard=fake_keyboard))
        monkeypatch.setitem(_sys.modules, "pynput.keyboard", fake_keyboard)
        monkeypatch.setattr(mac, "_wait_for_modifiers_released", lambda *_a, **_k: None)

        calls: list[list[str]] = []
        monkeypatch.setattr(
            mac,
            "_run_tool",
            lambda argv, **_k: calls.append(list(argv)) or _completed(),
        )

        mac.paste_text(delay_seconds=0)
        assert calls
        assert calls[0][0] == "/usr/bin/osascript"
        assert "System Events" in calls[0][2]

    def test_paste_text_raises_when_osascript_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import sys as _sys

        fake_keyboard = types.SimpleNamespace(
            Controller=lambda: (_ for _ in ()).throw(RuntimeError("no access")),
            Key=types.SimpleNamespace(cmd="CMD"),
        )
        monkeypatch.setitem(_sys.modules, "pynput", types.SimpleNamespace(keyboard=fake_keyboard))
        monkeypatch.setitem(_sys.modules, "pynput.keyboard", fake_keyboard)
        monkeypatch.setattr(mac, "_wait_for_modifiers_released", lambda *_a, **_k: None)
        monkeypatch.setattr(mac, "_run_tool", lambda *_a, **_k: _completed(returncode=1))

        with pytest.raises(OSError, match="macOS paste failed"):
            mac.paste_text(delay_seconds=0)


class TestHelpers:
    def test_nsdata_to_bytes_none(self) -> None:
        assert mac._nsdata_to_bytes(None) is None

    def test_tiff_to_png_returns_none_for_invalid_data(self) -> None:
        assert mac._tiff_to_png(b"not a tiff") is None


class _FakeItem:
    def __init__(self, data: dict[str, bytes] | None = None) -> None:
        self._data: dict[str, bytes] = dict(data or {})

    def types(self) -> list[str]:
        return list(self._data)

    def dataForType_(self, type_: str) -> bytes | None:  # noqa: N802
        return self._data.get(type_)

    def setData_forType_(self, data: bytes, type_: str) -> None:  # noqa: N802
        self._data[type_] = data


class _FakePasteboardWithItems(FakePasteboard):
    def __init__(self) -> None:
        super().__init__()
        self.text = "original"
        self.item_reads = 0
        self.items = [_FakeItem({"public.utf8-plain-text": b"original", "public.rtf": b"rtf-data"})]

    def pasteboardItems(self) -> list[_FakeItem]:  # noqa: N802
        self.item_reads += 1
        return self.items

    def writeObjects_(self, items: list[_FakeItem]) -> bool:  # noqa: N802
        self.items = items
        for item in items:
            raw = item._data.get("public.utf8-plain-text")
            if raw is not None:
                self.text = raw.decode("utf-8")
        self.change += 1
        return True


def test_snapshot_and_restore_preserve_all_pasteboard_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasteboard = _FakePasteboardWithItems()
    item_factory = types.SimpleNamespace(
        alloc=lambda: types.SimpleNamespace(init=lambda: _FakeItem())
    )
    ns_data = types.SimpleNamespace(dataWithBytes_length_=lambda data, _length: bytes(data))
    appkit = types.SimpleNamespace(
        NSPasteboard=types.SimpleNamespace(generalPasteboard=lambda: pasteboard),
        NSPasteboardItem=item_factory,
        NSData=ns_data,
    )
    monkeypatch.setattr(mac, "_appkit", lambda: appkit)

    snapshot = mac.snapshot_clipboard()
    pasteboard.clearContents()
    pasteboard.writeObjects_([_FakeItem({"public.utf8-plain-text": b"transcript"})])

    assert mac.restore_clipboard(snapshot, expected_text="transcript") is True
    assert pasteboard.text == "original"
    assert pasteboard.items[0]._data["public.rtf"] == b"rtf-data"

    pasteboard.text = "something the user copied"
    assert mac.restore_clipboard(snapshot, expected_text="transcript") is False
    assert pasteboard.text == "something the user copied"


def test_snapshot_falls_back_to_plain_text_without_appkit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mac, "_appkit", lambda: None)
    monkeypatch.setattr(
        mac, "_run_tool", lambda *_args, **_kwargs: _completed(stdout=b"plain clipboard")
    )
    assert mac.snapshot_clipboard() == ("text", "plain clipboard")


def test_restored_snapshot_is_reused_until_clipboard_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasteboard = _FakePasteboardWithItems()
    item_factory = types.SimpleNamespace(
        alloc=lambda: types.SimpleNamespace(init=lambda: _FakeItem())
    )
    ns_data = types.SimpleNamespace(dataWithBytes_length_=lambda data, _length: bytes(data))
    appkit = types.SimpleNamespace(
        NSPasteboard=types.SimpleNamespace(generalPasteboard=lambda: pasteboard),
        NSPasteboardItem=item_factory,
        NSData=ns_data,
    )
    monkeypatch.setattr(mac, "_appkit", lambda: appkit)

    first = mac.snapshot_clipboard()
    pasteboard.clearContents()
    pasteboard.writeObjects_([_FakeItem({"public.utf8-plain-text": b"transcript"})])
    assert mac.restore_clipboard(first, expected_text="transcript") is True
    reads_after_restore = pasteboard.item_reads

    second = mac.snapshot_clipboard()
    assert second is first
    assert pasteboard.item_reads == reads_after_restore

    pasteboard.writeObjects_([_FakeItem({"public.utf8-plain-text": b"new copy"})])
    third = mac.snapshot_clipboard()
    assert third is not first
    assert pasteboard.item_reads == reads_after_restore + 1


def test_large_snapshot_is_not_retained_after_restore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasteboard = _FakePasteboardWithItems()
    pasteboard.items = [_FakeItem({"public.tiff": b"x" * (5 * 1024 * 1024)})]
    item_factory = types.SimpleNamespace(
        alloc=lambda: types.SimpleNamespace(init=lambda: _FakeItem())
    )
    ns_data = types.SimpleNamespace(dataWithBytes_length_=lambda data, _length: bytes(data))
    appkit = types.SimpleNamespace(
        NSPasteboard=types.SimpleNamespace(generalPasteboard=lambda: pasteboard),
        NSPasteboardItem=item_factory,
        NSData=ns_data,
    )
    monkeypatch.setattr(mac, "_appkit", lambda: appkit)

    snapshot = mac.snapshot_clipboard()
    pasteboard.clearContents()
    pasteboard.writeObjects_([_FakeItem({"public.utf8-plain-text": b"transcript"})])
    assert mac.restore_clipboard(snapshot, expected_text="transcript") is True
    assert mac._snapshot_cache is None
