"""Global hotkey capture and management.

Exported symbols
----------------
HotkeyError
    Exception raised when a hotkey operation fails.
HotkeyAction
    Enum of bindable actions (``record``, ``cancel``).
KeyCombination
    Immutable value type representing a modifier+key combination.
HotkeyManager
    Protocol implemented by concrete hotkey managers.
get_hotkey_manager
    Return (or lazily create) the process-wide HotkeyManager singleton.
set_hotkey_manager
    Replace the singleton - used in tests and bootstrap.
"""

from __future__ import annotations

from groundcontrol.hotkeys._types import (
    HotkeyAction,
    HotkeyError,
    HotkeyManager,
    KeyCombination,
)

__all__ = [
    "HotkeyAction",
    "HotkeyError",
    "HotkeyManager",
    "KeyCombination",
    "get_hotkey_manager",
    "set_hotkey_manager",
]

_hotkey_manager: HotkeyManager | None = None


def get_hotkey_manager() -> HotkeyManager:
    """Return the singleton HotkeyManager, creating a PynputHotkeyManager on first call."""
    global _hotkey_manager
    if _hotkey_manager is None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        _hotkey_manager = PynputHotkeyManager()
    return _hotkey_manager


def set_hotkey_manager(manager: HotkeyManager | None) -> None:
    """Replace the process-wide HotkeyManager singleton.

    Pass ``None`` to reset the singleton so the next call to
    :func:`get_hotkey_manager` creates a fresh instance.
    """
    global _hotkey_manager
    _hotkey_manager = manager
