"""macOS privacy permission probes (Accessibility, Input Monitoring and Screen Recording).

The probes call the system frameworks directly through :mod:`ctypes` so the sidecar does
not need extra PyObjC framework packages. Every probe returns ``None`` when it cannot be
determined (non-macOS host, missing framework or symbol) instead of raising.
"""

from __future__ import annotations

import ctypes
import functools
import sys
from typing import Final

_APPLICATION_SERVICES: Final = (
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
)
_CORE_GRAPHICS: Final = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"


@functools.lru_cache(maxsize=2)
def _framework(path: str) -> ctypes.CDLL:
    return ctypes.CDLL(path)


def _call_bool_function(framework_path: str, symbol: str) -> bool | None:
    """Load *framework_path* and call ``symbol() -> bool``; ``None`` when unavailable."""
    try:
        library = _framework(framework_path)
        function = getattr(library, symbol)
        function.restype = ctypes.c_bool
        function.argtypes = []
        return bool(function())
    except (OSError, AttributeError):
        return None


def accessibility_trusted() -> bool | None:
    """Return whether this process is trusted for Accessibility (global hotkeys, paste)."""
    if sys.platform != "darwin":
        return None
    return _call_bool_function(_APPLICATION_SERVICES, "AXIsProcessTrusted")


def screen_recording_allowed() -> bool | None:
    """Return whether this process currently holds Screen Recording permission."""
    if sys.platform != "darwin":
        return None
    return _call_bool_function(_CORE_GRAPHICS, "CGPreflightScreenCaptureAccess")


def input_monitoring_allowed() -> bool | None:
    """Check whether the sidecar may listen to keyboard events without prompting."""
    if sys.platform != "darwin":
        return None
    return _call_bool_function(_CORE_GRAPHICS, "CGPreflightListenEventAccess")


def post_events_allowed() -> bool | None:
    """Check the exact CoreGraphics permission needed to send Command+V."""
    if sys.platform != "darwin":
        return None
    return _call_bool_function(_CORE_GRAPHICS, "CGPreflightPostEventAccess")
