"""Clipboard utilities for Windows and macOS.

On Windows, :func:`copy_text` and :func:`paste_text` use the Win32 API directly via
:mod:`ctypes` - no third-party dependencies required. On macOS they delegate to
:mod:`groundcontrol.system._clipboard_macos` (NSPasteboard via PyObjC with pbcopy/pbpaste
fallback). Unsupported platforms report empty reads and raise :class:`ClipboardError`
when a write is attempted.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import threading
import time
from typing import Any

from loguru import logger

from groundcontrol.exceptions import GroundControlError

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_INPUT_KEYBOARD = 1
_VK_CONTROL = 0x11
_VK_SHIFT = 0x10
_VK_MENU = 0x12
_VK_LWIN = 0x5B
_VK_RWIN = 0x5C
_VK_V = 0x56
_KEYEVENTF_KEYUP = 0x0002

# ULONG_PTR is pointer-sized (64-bit on x64, 32-bit on x86).
_ULONG_PTR = ctypes.POINTER(ctypes.c_ulong)

_user32: Any = None
_kernel32: Any = None
_shell32: Any = None

if sys.platform == "win32":
    _user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    _kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    _shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]

    # -----------------------------------------------------------------------
    # Win32 function prototypes - required on 64-bit Python so ctypes does not
    # truncate pointer-sized return values to 32-bit ``c_int``.
    # -----------------------------------------------------------------------

    _kernel32.GlobalAlloc.restype = ctypes.c_void_p
    _kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]

    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalLock.argtypes = [ctypes.c_void_p]

    _kernel32.GlobalUnlock.restype = ctypes.wintypes.BOOL
    _kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]

    _kernel32.GlobalFree.restype = ctypes.c_void_p
    _kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

    _user32.OpenClipboard.restype = ctypes.wintypes.BOOL
    _user32.OpenClipboard.argtypes = [ctypes.wintypes.HWND]

    _user32.CloseClipboard.restype = ctypes.wintypes.BOOL
    _user32.CloseClipboard.argtypes = []

    _user32.EmptyClipboard.restype = ctypes.wintypes.BOOL
    _user32.EmptyClipboard.argtypes = []

    _user32.SetClipboardData.restype = ctypes.c_void_p
    _user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    _user32.GetClipboardData.restype = ctypes.c_void_p
    _user32.GetClipboardData.argtypes = [ctypes.c_uint]

    _user32.IsClipboardFormatAvailable.restype = ctypes.wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [ctypes.c_uint]

    _kernel32.GlobalSize.restype = ctypes.c_size_t
    _kernel32.GlobalSize.argtypes = [ctypes.c_void_p]

    _user32.SendInput.restype = ctypes.c_uint
    _user32.SendInput.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_int]

    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]


def _is_windows() -> bool:
    """Return ``True`` on Windows (the Win32 clipboard backend applies)."""
    return sys.platform == "win32"


def _is_macos() -> bool:
    """Return ``True`` on macOS (the AppKit/pbcopy backend applies)."""
    return sys.platform == "darwin"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class ClipboardError(GroundControlError):
    """Raised when a clipboard read or write operation fails."""


# ---------------------------------------------------------------------------
# Internal Win32 structures for SendInput
# ---------------------------------------------------------------------------


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.wintypes.WORD),
        ("wScan", ctypes.wintypes.WORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


# Win32 INPUT union also contains MOUSEINPUT (32 bytes) and HARDWAREINPUT
# (8 bytes).  The union must be at least as large as the largest member so
# that ctypes.sizeof(_INPUT) matches the OS-expected 40 bytes on 64-bit
# Windows.  We pad with a raw byte array sized to MOUSEINPUT.
class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.wintypes.DWORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [
        ("ki", _KEYBDINPUT),
        ("mi", _MOUSEINPUT),
    ]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("_u",)
    _fields_ = [
        ("type", ctypes.wintypes.DWORD),
        ("_u", _INPUTUNION),
    ]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def copy_text(text: str) -> None:
    """Copy *text* to the system clipboard (CF_UNICODETEXT on Windows, NSPasteboard on macOS).

    Args:
        text: The string to place on the clipboard.

    Raises:
        ClipboardError: If the clipboard cannot be opened or written, or the platform
            has no clipboard implementation.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        try:
            _clipboard_macos.copy_text(text)
        except OSError as exc:
            raise ClipboardError(str(exc)) from exc
        return
    if not _is_windows():
        raise ClipboardError("Clipboard access is only supported on Windows and macOS")

    if not _user32.OpenClipboard(None):
        raise ClipboardError("Failed to open clipboard")

    try:
        _user32.EmptyClipboard()

        encoded = text.encode("utf-16-le") + b"\x00\x00"
        h_mem = _kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(encoded))
        if not h_mem:
            raise ClipboardError("Failed to allocate global memory for clipboard")

        ptr = _kernel32.GlobalLock(h_mem)
        if not ptr:
            _kernel32.GlobalFree(h_mem)
            raise ClipboardError("Failed to lock global memory")

        ctypes.memmove(ptr, encoded, len(encoded))
        _kernel32.GlobalUnlock(h_mem)

        if not _user32.SetClipboardData(_CF_UNICODETEXT, h_mem):
            _kernel32.GlobalFree(h_mem)
            raise ClipboardError("Failed to set clipboard data")

        logger.debug("Text copied to clipboard", length=len(text))
    finally:
        _user32.CloseClipboard()


def read_text() -> str | None:
    """Read text from the system clipboard.

    Returns:
        The clipboard text if available, or ``None`` when the clipboard is empty,
        does not contain text, or the platform has no clipboard implementation.

    Raises:
        ClipboardError: If the clipboard cannot be opened.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.read_text()
    if not _is_windows():
        return None

    if not _user32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
        return None

    if not _user32.OpenClipboard(None):
        raise ClipboardError("Failed to open clipboard for reading")

    try:
        h_data = _user32.GetClipboardData(_CF_UNICODETEXT)
        if not h_data:
            return None

        ptr = _kernel32.GlobalLock(h_data)
        if not ptr:
            return None

        try:
            size = _kernel32.GlobalSize(h_data)
            raw = ctypes.string_at(ptr, size)
            text = raw.decode("utf-16-le").rstrip("\x00")
            logger.debug("Text read from clipboard", length=len(text))
            return text if text else None
        finally:
            _kernel32.GlobalUnlock(h_data)
    finally:
        _user32.CloseClipboard()


_CF_DIB = 8
_CF_HDROP = 15
_CF_DIBV5 = 17
_PNG_FORMAT_NAME = "PNG"
_OPEN_RETRIES = 3
_OPEN_RETRY_DELAY_S = 0.02
_MAX_PATH_CHARS = 32_768

if sys.platform == "win32":
    _user32.GetClipboardSequenceNumber.restype = ctypes.wintypes.DWORD
    _user32.GetClipboardSequenceNumber.argtypes = []

    _user32.RegisterClipboardFormatW.restype = ctypes.c_uint
    _user32.RegisterClipboardFormatW.argtypes = [ctypes.wintypes.LPCWSTR]

    _shell32.DragQueryFileW.restype = ctypes.c_uint
    _shell32.DragQueryFileW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.wintypes.LPWSTR,
        ctypes.c_uint,
    ]


def clear_clipboard_if_unchanged(sequence: int) -> bool:
    """Empty the clipboard unless it changed since *sequence* was read.

    The guard keeps something the user copied in the meantime. Returns ``True`` when the
    clipboard was emptied.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.clear_clipboard_if_unchanged(sequence)
    if not _is_windows():
        return False
    if clipboard_sequence_number() != sequence or not _open_clipboard():
        return False
    try:
        return bool(_user32.EmptyClipboard())
    finally:
        _user32.CloseClipboard()


def snapshot_clipboard() -> object | None:
    """Capture the clipboard before an auto-paste so it can be restored afterward."""
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.snapshot_clipboard()
    if _is_windows():
        try:
            return ("text", read_text() or "")
        except Exception as exc:
            logger.debug("Windows clipboard snapshot failed", error=str(exc))
            return None
    return None


def with_trailing_paste_space(text: str) -> str:
    """Return text with exactly one trailing ASCII space for auto-paste flows."""
    stripped = text.rstrip()
    return f"{stripped} " if stripped else ""


def restore_clipboard(snapshot: object | None, *, expected_text: str | None = None) -> bool:
    """Restore a snapshot from snapshot_clipboard if the transcript is still there."""
    if snapshot is None:
        return False
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        try:
            return _clipboard_macos.restore_clipboard(snapshot, expected_text=expected_text)
        except Exception as exc:
            logger.debug("macOS clipboard restore failed", error=str(exc))
            return False
    if _is_windows():
        if not isinstance(snapshot, tuple) or len(snapshot) != 2 or snapshot[0] != "text":
            return False
        if expected_text is not None:
            try:
                current = read_text() or ""
            except Exception:
                return False
            if current != expected_text:
                return False
        try:
            copy_text(str(snapshot[1] or ""))
            return True
        except Exception as exc:
            logger.debug("Windows clipboard restore failed", error=str(exc))
            return False
    return False


# ---------------------------------------------------------------------------
# Deferred macOS restore
# ---------------------------------------------------------------------------

_DEFERRED_RESTORE_LOCK = threading.Lock()
_deferred_restore: tuple[int, object, str] | None = None
_deferred_restore_sequence = 0
_DEFERRED_RESTORE_FALLBACK_S = 3.0


def defer_clipboard_restore(
    snapshot: object,
    expected_text: str,
    *,
    fallback_seconds: float = _DEFERRED_RESTORE_FALLBACK_S,
) -> int:
    """Restore a clipboard snapshot after native paste acknowledges it.

    The Tauri app calls ``POST /api/clipboard/restore`` immediately after posting
    Command+V. The delayed fallback handles a closed app or a lost acknowledgement.
    """
    global _deferred_restore, _deferred_restore_sequence
    with _DEFERRED_RESTORE_LOCK:
        _deferred_restore_sequence += 1
        sequence = _deferred_restore_sequence
        _deferred_restore = (sequence, snapshot, expected_text)

    def fallback() -> None:
        time.sleep(max(0.0, fallback_seconds))
        restore_deferred_clipboard(sequence=sequence)

    threading.Thread(
        target=fallback,
        name="clipboard-restore-fallback",
        daemon=True,
    ).start()
    return sequence


def restore_deferred_clipboard(*, sequence: int | None = None) -> bool:
    """Claim and restore the pending deferred snapshot exactly once."""
    global _deferred_restore
    with _DEFERRED_RESTORE_LOCK:
        pending = _deferred_restore
        if pending is None:
            return False
        stored_sequence, snapshot, expected_text = pending
        if sequence is not None and sequence != stored_sequence:
            return False
        _deferred_restore = None
    try:
        return restore_clipboard(snapshot, expected_text=expected_text)
    except Exception as exc:
        logger.debug("Deferred clipboard restore failed", error=str(exc))
        return False


def clipboard_sequence_number() -> int:
    """Return the clipboard sequence number; it changes whenever the clipboard content changes.

    Windows uses ``GetClipboardSequenceNumber``; macOS uses ``NSPasteboard.changeCount`` (or a
    text hash fallback). Unsupported platforms return ``0``.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.clipboard_sequence_number()
    if not _is_windows():
        return 0
    return int(_user32.GetClipboardSequenceNumber())


def _open_clipboard() -> bool:
    """Open the clipboard, retrying briefly because other apps often hold it for a moment."""
    for attempt in range(_OPEN_RETRIES):
        if _user32.OpenClipboard(None):
            return True
        if attempt < _OPEN_RETRIES - 1:
            time.sleep(_OPEN_RETRY_DELAY_S)
    logger.debug("Clipboard is locked by another application")
    return False


def _read_format_bytes(fmt: int) -> bytes | None:
    """Return the raw bytes of clipboard format *fmt*, or ``None`` when unavailable."""
    if not fmt or not _user32.IsClipboardFormatAvailable(fmt) or not _open_clipboard():
        return None
    try:
        h_data = _user32.GetClipboardData(fmt)
        if not h_data:
            return None
        ptr = _kernel32.GlobalLock(h_data)
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr, _kernel32.GlobalSize(h_data))
        finally:
            _kernel32.GlobalUnlock(h_data)
    finally:
        _user32.CloseClipboard()


def read_png_bytes() -> bytes | None:
    """Return clipboard image data as PNG bytes, or ``None`` when no image is available.

    Windows reads the registered ``PNG`` clipboard format; macOS reads ``public.png`` or
    converts ``public.tiff``.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.read_png_bytes()
    if not _is_windows():
        return None
    return _read_format_bytes(_user32.RegisterClipboardFormatW(_PNG_FORMAT_NAME))


def read_dib_bytes() -> bytes | None:
    """Return clipboard image data as a device-independent bitmap (Windows only).

    macOS has no DIB clipboard format; the macOS PNG/TIFF path is :func:`read_png_bytes`.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.read_dib_bytes()
    if not _is_windows():
        return None
    return _read_format_bytes(_CF_DIBV5) or _read_format_bytes(_CF_DIB)


def read_file_paths() -> list[str]:
    """Return the paths of files copied in File Explorer (Windows) or Finder (macOS)."""
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        return _clipboard_macos.read_file_paths()
    if not _is_windows():
        return []
    if not _user32.IsClipboardFormatAvailable(_CF_HDROP) or not _open_clipboard():
        return []
    try:
        h_drop = _user32.GetClipboardData(_CF_HDROP)
        if not h_drop:
            return []
        count = _shell32.DragQueryFileW(h_drop, 0xFFFFFFFF, None, 0)
        paths: list[str] = []
        for index in range(count):
            length = _shell32.DragQueryFileW(h_drop, index, None, 0)
            if not 0 < length < _MAX_PATH_CHARS:
                continue
            buffer = ctypes.create_unicode_buffer(length + 1)
            _shell32.DragQueryFileW(h_drop, index, buffer, length + 1)
            paths.append(buffer.value)
        return paths
    finally:
        _user32.CloseClipboard()


def _paste_via_send_input() -> None:
    """Send Ctrl+V via raw Win32 SendInput as a last-resort fallback."""

    def _make_key(vk: int, flags: int = 0) -> _INPUT:
        inp = _INPUT()
        inp.type = _INPUT_KEYBOARD
        inp.ki.wVk = vk
        inp.ki.dwFlags = flags
        return inp

    inputs = [
        _make_key(_VK_CONTROL),
        _make_key(_VK_V),
        _make_key(_VK_V, _KEYEVENTF_KEYUP),
        _make_key(_VK_CONTROL, _KEYEVENTF_KEYUP),
    ]
    count = len(inputs)
    arr = (_INPUT * count)(*inputs)
    sent = _user32.SendInput(count, arr, ctypes.sizeof(_INPUT))
    if sent != count:
        logger.warning("SendInput paste sent only {} of {} inputs", sent, count)
    else:
        logger.debug("SendInput paste keystroke sequence sent")


def _wait_for_modifiers_released(timeout_s: float = 0.3) -> None:
    """Wait briefly for physically held hotkey modifiers to be released."""
    deadline = time.monotonic() + timeout_s
    modifiers = (_VK_CONTROL, _VK_SHIFT, _VK_MENU, _VK_LWIN, _VK_RWIN)
    while any(_user32.GetAsyncKeyState(key) & 0x8000 for key in modifiers):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(0.005, remaining))


def paste_text(*, delay_seconds: float = 0.05) -> None:
    """Simulate Ctrl+V to paste clipboard content into the foreground window.

    Uses pynput's keyboard controller which operates via the global input hook
    and is not subject to UIPI (User Interface Privilege Isolation) blocking
    that affects raw ``SendInput`` calls from background processes.

    Waits for hotkey modifiers to be released, then applies the configured
    delay so the clipboard write settles and the target window regains focus.

    On macOS this sends Command+V (via pynput, or ``osascript`` as a fallback); both
    paths require Accessibility permission.

    Args:
        delay_seconds: Sleep duration before sending the keystroke sequence.

    Raises:
        ClipboardError: If the platform has no paste implementation or the macOS paste fails.
    """
    if _is_macos():
        from groundcontrol.system import _clipboard_macos

        try:
            _clipboard_macos.paste_text(delay_seconds=delay_seconds)
        except OSError as exc:
            raise ClipboardError(str(exc)) from exc
        return
    if not _is_windows():
        raise ClipboardError("Paste is only supported on Windows and macOS")

    _wait_for_modifiers_released()
    if delay_seconds > 0:
        time.sleep(delay_seconds)

    try:
        from pynput.keyboard import Controller, Key

        kb = Controller()
        with kb.pressed(Key.ctrl):
            kb.press("v")
            kb.release("v")
        logger.debug("Paste keystroke sequence sent via pynput")
    except Exception as exc:
        # Fallback to raw SendInput if pynput is unavailable.
        logger.warning("pynput paste failed, falling back to SendInput", error=str(exc))
        _paste_via_send_input()
