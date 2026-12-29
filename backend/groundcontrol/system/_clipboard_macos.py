"""macOS clipboard adapter using AppKit NSPasteboard (PyObjC) with pbcopy fallback.

PyObjC (``pyobjc-framework-Cocoa``) is the preferred backend because it exposes the
pasteboard change counter, text, PNG/TIFF images and copied file URLs without spawning
processes. When PyObjC is not installed (for example in a minimal test environment),
``pbcopy``/``pbpaste`` provide a best-effort text-only fallback.

Paste injection sends Command+V through ``pynput`` (or ``osascript`` as a fallback) and
requires the app to have Accessibility permission in System Settings.
"""

from __future__ import annotations

import hashlib
import io
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Sequence

_PBCOPY: Final = "/usr/bin/pbcopy"
_PBPASTE: Final = "/usr/bin/pbpaste"
_OSASCRIPT: Final = "/usr/bin/osascript"
_TOOL_TIMEOUT_S: Final = 2.0
_MODIFIER_WAIT_TIMEOUT_S: Final = 0.3
_MODIFIER_POLL_S: Final = 0.005
_SNAPSHOT_CACHE_MAX_BYTES: Final = 4 * 1024 * 1024

_NS_STRING: Final = "public.utf8-plain-text"
_NS_PNG: Final = "public.png"
_NS_TIFF: Final = "public.tiff"
_NS_FILENAMES: Final = "NSFilenamesPboardType"

# macOS virtual key codes for Command, Shift, Option, Control, Caps Lock and Fn.
_MODIFIER_KEYCODES: Final = (54, 55, 56, 57, 58, 59, 60, 61, 62, 63)
_PASTE_OSASCRIPT: Final = 'tell application "System Events" to keystroke "v" using command down'
_FILE_ALIAS_OSASCRIPT: Final = "POSIX path of (the clipboard as alias)"

# After an auto-paste restores the user's pasteboard, retain that immutable snapshot.
# The change counter makes reuse safe: any external copy increments it and forces a
# fresh capture. Large image/file clipboards then avoid repeated eager copies during
# successive dictations.
_snapshot_cache_lock = threading.Lock()
_snapshot_cache: tuple[int, tuple[str, object]] | None = None


def _appkit() -> Any | None:
    """Import and return ``AppKit`` when PyObjC is available, else ``None``."""
    try:
        import AppKit  # type: ignore[import-not-found]
    except ImportError:
        return None
    return AppKit


def _pasteboard(appkit: Any) -> Any:
    """Return the general ``NSPasteboard``."""
    return appkit.NSPasteboard.generalPasteboard()


def warm_up() -> None:
    """Import AppKit/Quartz and touch pasteboard state off the first hot path.

    Python extension imports and framework loading can otherwise add close to a second
    to the first auto-paste after launch. Running this in a background thread keeps the
    first dictation as fast as every later one without delaying window or API startup.
    """
    try:
        appkit = _appkit()
        if appkit is not None:
            _pasteboard(appkit).changeCount()
    except Exception as exc:  # pragma: no cover - defensive warm-up
        logger.debug("AppKit clipboard warm-up failed", error=str(exc))
    try:
        import Quartz  # type: ignore[import-not-found]

        quartz: Any = Quartz
        quartz.CGPreflightPostEventAccess()
    except Exception as exc:  # pragma: no cover - optional PyObjC module
        logger.debug("Quartz input warm-up failed", error=str(exc))


def _run_tool(
    argv: Sequence[str], *, input_bytes: bytes | None = None
) -> subprocess.CompletedProcess[bytes] | None:
    """Run a fixed macOS system tool, returning ``None`` when it is unavailable or fails."""
    try:
        return subprocess.run(  # noqa: S603 - fixed system tool paths, no user input
            list(argv),
            input=input_bytes,
            capture_output=True,
            timeout=_TOOL_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("macOS clipboard tool failed", tool=argv[0], error=str(exc))
        return None


def _pbpaste_text() -> str | None:
    """Read clipboard text through ``pbpaste``."""
    proc = _run_tool([_PBPASTE])
    if proc is None or proc.returncode != 0:
        return None
    text = proc.stdout.decode("utf-8", errors="replace")
    return text if text else None


def _nsdata_to_bytes(data: Any) -> bytes | None:
    """Convert an ``NSData`` object to ``bytes``, or return ``None``."""
    if data is None:
        return None
    try:
        return bytes(data)
    except (TypeError, ValueError):
        return None


def _tiff_to_png(tiff_bytes: bytes) -> bytes | None:
    """Convert clipboard TIFF data into PNG bytes using Pillow when available."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(tiff_bytes)) as image:
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            return buffer.getvalue()
    except Exception as exc:  # Pillow raises several decode errors
        logger.debug("macOS clipboard TIFF conversion failed", error=str(exc))
        return None


def _text_hash_sequence(text: str | None) -> int:
    """Return a stable integer fingerprint for *text* used when changeCount is unavailable."""
    digest = hashlib.blake2b((text or "").encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def copy_text(text: str) -> None:
    """Copy *text* to the macOS pasteboard.

    Raises:
        OSError: If the pasteboard cannot be written.
    """
    appkit = _appkit()
    if appkit is not None:
        pasteboard = _pasteboard(appkit)
        pasteboard.clearContents()
        if not pasteboard.setString_forType_(text, _NS_STRING):
            raise OSError("NSPasteboard refused the clipboard text")
        logger.debug("Text copied to clipboard (NSPasteboard)", length=len(text))
        return

    proc = _run_tool([_PBCOPY], input_bytes=text.encode("utf-8"))
    if proc is None or proc.returncode != 0:
        raise OSError("pbcopy failed to write the clipboard")
    logger.debug("Text copied to clipboard (pbcopy)", length=len(text))


def read_text() -> str | None:
    """Return clipboard text from the macOS pasteboard, or ``None`` when unavailable."""
    appkit = _appkit()
    if appkit is not None:
        value = _pasteboard(appkit).stringForType_(_NS_STRING)
        return str(value) if value else None
    return _pbpaste_text()


def snapshot_clipboard() -> tuple[str, object]:
    """Capture the current pasteboard so it can be restored after an auto-paste.

    On macOS this preserves every pasteboard item and UTI (text, RTF, HTML, images,
    files, custom app data). When PyObjC is unavailable it falls back to plain text.
    """
    appkit = _appkit()
    if appkit is None:
        return ("text", _pbpaste_text() or "")
    pasteboard = _pasteboard(appkit)
    change_count = int(pasteboard.changeCount())
    with _snapshot_cache_lock:
        cached = _snapshot_cache
        if cached is not None and cached[0] == change_count:
            return cached[1]
    items = pasteboard.pasteboardItems()
    snapshot: list[dict[str, bytes]] = []
    if items is not None:
        for item in items:
            entry: dict[str, bytes] = {}
            for uti in item.types():
                data = item.dataForType_(uti)
                if data is not None:
                    entry[str(uti)] = bytes(data)
            if entry:
                snapshot.append(entry)
    return ("pasteboard", snapshot)


def restore_clipboard(snapshot: object, *, expected_text: str | None = None) -> bool:
    """Restore a snapshot from snapshot_clipboard.

    When expected_text is given, restoration is skipped if the clipboard no longer
    holds that text (for example the user copied something new during the paste).
    """
    if not isinstance(snapshot, tuple) or len(snapshot) != 2:
        return False
    kind, payload = snapshot
    appkit = _appkit()
    if kind == "text" or appkit is None:
        if kind != "text":
            return False
        if expected_text is not None and (_pbpaste_text() or "") != expected_text:
            return False
        proc = _run_tool([_PBCOPY], input_bytes=str(payload or "").encode("utf-8"))
        return proc is not None and proc.returncode == 0
    if kind != "pasteboard" or not isinstance(payload, list):
        return False
    pasteboard = _pasteboard(appkit)
    if expected_text is not None:
        current = pasteboard.stringForType_(_NS_STRING)
        if str(current or "") != expected_text:
            return False
    pasteboard.clearContents()
    if not payload:
        _remember_restored_snapshot(pasteboard, snapshot)
        return True
    items = []
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        item = appkit.NSPasteboardItem.alloc().init()
        for uti, data in entry.items():
            if not isinstance(data, (bytes, bytearray)):
                continue
            nsdata = appkit.NSData.dataWithBytes_length_(bytes(data), len(data))
            item.setData_forType_(nsdata, str(uti))
        items.append(item)
    restored = bool(pasteboard.writeObjects_(items))
    if restored:
        _remember_restored_snapshot(pasteboard, snapshot)
    return restored


def _remember_restored_snapshot(pasteboard: Any, snapshot: object) -> None:
    """Cache a successfully restored immutable snapshot at the pasteboard's new count."""
    global _snapshot_cache
    if not isinstance(snapshot, tuple) or len(snapshot) != 2:
        return
    try:
        count = int(pasteboard.changeCount())
    except Exception:
        return
    kind, payload = snapshot
    total_bytes = 0
    if kind == "pasteboard" and isinstance(payload, list):
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            total_bytes += sum(len(data) for data in entry.values() if isinstance(data, bytes))
    elif kind == "text":
        total_bytes = len(str(payload).encode("utf-8"))
    if total_bytes > _SNAPSHOT_CACHE_MAX_BYTES:
        with _snapshot_cache_lock:
            _snapshot_cache = None
        return
    with _snapshot_cache_lock:
        _snapshot_cache = (count, snapshot)  # type: ignore[assignment]


def clipboard_sequence_number() -> int:
    """Return a value that changes whenever the clipboard content changes.

    With PyObjC this is ``NSPasteboard.changeCount()``; without it, a hash of the text.
    """
    appkit = _appkit()
    if appkit is not None:
        return int(_pasteboard(appkit).changeCount())
    return _text_hash_sequence(_pbpaste_text())


def clear_clipboard_if_unchanged(sequence: int) -> bool:
    """Empty the clipboard only when its sequence still equals *sequence*."""
    if clipboard_sequence_number() != sequence:
        return False

    appkit = _appkit()
    if appkit is not None:
        pasteboard = _pasteboard(appkit)
        if int(pasteboard.changeCount()) != sequence:
            return False
        pasteboard.clearContents()
        return True

    proc = _run_tool([_PBCOPY], input_bytes=b"")
    return proc is not None and proc.returncode == 0


def read_png_bytes() -> bytes | None:
    """Return clipboard image data as PNG bytes, or ``None`` when none is present."""
    appkit = _appkit()
    if appkit is None:
        return None
    pasteboard = _pasteboard(appkit)
    png = _nsdata_to_bytes(pasteboard.dataForType_(_NS_PNG))
    if png:
        return png
    tiff = _nsdata_to_bytes(pasteboard.dataForType_(_NS_TIFF))
    if tiff:
        return _tiff_to_png(tiff)
    return None


def read_dib_bytes() -> bytes | None:
    """Windows CF_DIB is not a macOS pasteboard format; always ``None``."""
    return None


def _paths_from_pasteboard(appkit: Any, pasteboard: Any) -> list[str]:
    """Read copied file paths from ``NSFilenamesPboardType`` or file URL objects."""
    filenames = pasteboard.propertyListForType_(_NS_FILENAMES)
    if filenames:
        return [str(path) for path in filenames]

    key = getattr(appkit, "NSPasteboardURLReadingFileURLsOnlyKey", None)
    nsurl = getattr(appkit, "NSURL", None)
    if key is None or nsurl is None:
        return []
    try:
        urls = pasteboard.readObjectsForClasses_options_([nsurl], {key: True})
    except Exception as exc:
        logger.debug("macOS pasteboard file URL read failed", error=str(exc))
        return []
    paths: list[str] = []
    for url in urls or []:
        path = url.path()
        if path:
            paths.append(str(path))
    return paths


def _osascript_file_paths() -> list[str]:
    """Best-effort single-file read for the pbcopy fallback path."""
    proc = _run_tool([_OSASCRIPT, "-e", _FILE_ALIAS_OSASCRIPT])
    if proc is None or proc.returncode != 0:
        return []
    value = proc.stdout.decode("utf-8", errors="replace").strip()
    return [value] if value else []


def read_file_paths() -> list[str]:
    """Return files copied in Finder, or an empty list when none are on the pasteboard."""
    appkit = _appkit()
    if appkit is not None:
        return _paths_from_pasteboard(appkit, _pasteboard(appkit))
    return _osascript_file_paths()


def _wait_for_modifiers_released(timeout_s: float = _MODIFIER_WAIT_TIMEOUT_S) -> None:
    """Wait briefly for physical hotkey modifiers to be released (Quartz key state)."""
    try:
        import Quartz  # type: ignore[import-not-found]
    except ImportError:
        return
    key_state = getattr(Quartz, "CGEventSourceKeyState", None)
    if key_state is None:
        return
    state_id = getattr(Quartz, "kCGEventSourceStateHIDSystemState", 0)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            pressed = any(key_state(state_id, code) for code in _MODIFIER_KEYCODES)
        except Exception:  # pragma: no cover - defensive against PyObjC edge cases
            return
        if not pressed:
            return
        time.sleep(_MODIFIER_POLL_S)


def _paste_with_quartz() -> bool:
    """Send Command+V directly through Quartz without importing pynput on the hot path."""
    try:
        import Quartz  # type: ignore[import-not-found]
    except ImportError:
        return False
    try:
        quartz: Any = Quartz
        source = quartz.CGEventSourceCreate(quartz.kCGEventSourceStateHIDSystemState)
        if source is None:
            return False
        key_down = quartz.CGEventCreateKeyboardEvent(source, 0x09, True)
        key_up = quartz.CGEventCreateKeyboardEvent(source, 0x09, False)
        if key_down is None or key_up is None:
            return False
        quartz.CGEventSetFlags(key_down, quartz.kCGEventFlagMaskCommand)
        quartz.CGEventSetFlags(key_up, quartz.kCGEventFlagMaskCommand)
        quartz.CGEventPost(quartz.kCGHIDEventTap, key_down)
        time.sleep(0.006)
        quartz.CGEventPost(quartz.kCGHIDEventTap, key_up)
        return True
    except Exception as exc:
        logger.debug("Quartz paste failed; trying pynput", error=str(exc))
        return False


def paste_text(*, delay_seconds: float = 0.05) -> None:
    """Send Command+V to the focused app after hotkey modifiers are released.

    Raises:
        OSError: If both the pynput and osascript paste paths fail.
    """
    _wait_for_modifiers_released()
    if delay_seconds > 0:
        time.sleep(delay_seconds)

    try:
        from groundcontrol.system._permissions_macos import post_events_allowed

        if post_events_allowed() is False:
            raise OSError("macOS has not authorized Ground Control to send paste keystrokes")
        if _paste_with_quartz():
            logger.debug("Paste keystroke sequence sent via Quartz (Command+V)")
            return
        from pynput.keyboard import Controller, Key

        keyboard = Controller()
        with keyboard.pressed(Key.cmd):
            keyboard.press("v")
            keyboard.release("v")
        logger.debug("Paste keystroke sequence sent via pynput (Command+V)")
        return
    except Exception as exc:  # pynput can fail without Accessibility permission
        logger.warning("pynput paste failed on macOS, falling back to osascript", error=str(exc))

    proc = _run_tool([_OSASCRIPT, "-e", _PASTE_OSASCRIPT])
    if proc is None or proc.returncode != 0:
        detail = (
            proc.stderr.decode("utf-8", errors="replace").strip()
            if proc is not None
            else "osascript unavailable"
        )
        raise OSError(f"macOS paste failed: {detail or 'osascript error'}")
    logger.debug("Paste keystroke sequence sent via osascript (Command+V)")


def is_macos() -> bool:
    """Return ``True`` when running on macOS."""
    return sys.platform == "darwin"
