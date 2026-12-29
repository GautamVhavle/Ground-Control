"""pynput-based global hotkey manager.

Uses pynput's ``keyboard.Listener`` to detect press and release events for
registered key combinations.  Key state tracking runs on the pynput hook
thread, but registered callbacks are dispatched to a single ``hotkey-worker``
thread so slow callbacks never stall the OS low-level keyboard hook.  The
worker preserves press → release ordering; callers must ensure thread safety.

On macOS, pynput's Quartz event tap requires the app to be granted Accessibility
permission (System Settings → Privacy & Security → Accessibility). Without it the
listener starts but receives no events; the status panel surfaces this to the user.

Press-and-hold semantics
------------------------
- ``on_press`` fires once when all modifier keys and the primary key are held.
- ``on_release`` fires when any constituent key is released while the
  combination was considered active.

Modifier key normalisation
--------------------------
pynput distinguishes left/right variants (``Key.ctrl_l``, ``Key.ctrl_r``).
Both are mapped to the canonical ``"ctrl"`` token so registrations work
regardless of which physical modifier key the user presses.
"""

from __future__ import annotations

import functools
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol.hotkeys._types import (
    HotkeyAction,
    HotkeyError,
    HotkeyManager,
    KeyCombination,
)

if TYPE_CHECKING:
    from collections.abc import Callable

# ---------------------------------------------------------------------------
# pynput key normalisation helpers
# ---------------------------------------------------------------------------


_token_failure_logged: bool = False


@functools.cache
def _modifier_map() -> tuple[Any, dict[Any, str]]:
    """Return ``(Key, modifier_map)`` built once from pynput's ``Key`` enum.

    The import is lazy so the module loads without pynput installed. Failures
    raise and are therefore not cached.
    """
    from pynput.keyboard import Key

    return Key, {
        Key.ctrl: "ctrl",
        Key.ctrl_l: "ctrl",
        Key.ctrl_r: "ctrl",
        Key.shift: "shift",
        Key.shift_l: "shift",
        Key.shift_r: "shift",
        Key.alt: "alt",
        Key.alt_l: "alt",
        Key.alt_r: "alt",
        Key.alt_gr: "alt",
        Key.cmd: "win",
        Key.cmd_l: "win",
        Key.cmd_r: "win",
    }


def _pynput_key_to_token(key: Any) -> str | None:
    """Convert a pynput key object to a normalised token string.

    Returns ``None`` if pynput is unavailable or the key cannot be mapped
    (e.g. unknown special key without a character representation).
    """
    global _token_failure_logged
    try:
        key_cls, modifier_map = _modifier_map()

        token = modifier_map.get(key)
        if token is not None:
            return token

        # Named special keys (space, enter, f1, etc.)
        if isinstance(key, key_cls):
            return key.name

        # Character keys
        if hasattr(key, "char") and key.char is not None:
            return key.char.lower()

    except Exception:
        # Logged once only: this runs on every keystroke.
        if not _token_failure_logged:
            _token_failure_logged = True
            logger.opt(exception=True).debug("Could not map pynput key to token")
    return None


_MODIFIER_TOKENS: frozenset[str] = frozenset({"ctrl", "shift", "alt", "win"})

_WORKER_THREAD_PREFIX: Final = "hotkey-worker"


class _Registration:
    """Internal holder for a single registered hotkey."""

    def __init__(
        self,
        combination: KeyCombination,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        self.combination = combination
        self.on_press = on_press
        self.on_release = on_release
        self.active: bool = False


class PynputHotkeyManager:
    """HotkeyManager implementation backed by pynput.

    This class is safe to construct without pynput installed - the import
    only occurs inside :meth:`start`.

    Args:
        suppress: When ``True`` pass ``suppress=True`` to the pynput listener,
            which prevents hotkey keys from reaching other applications.
            Default is ``False`` to avoid interfering with normal typing.
    """

    def __init__(self, suppress: bool = False) -> None:
        """Initialise without starting the listener."""
        self._suppress = suppress
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.RLock()
        self._registrations: dict[HotkeyAction, _Registration] = {}
        self._pressed_tokens: set[str] = set()
        self._listener: Any = None
        self._executor: ThreadPoolExecutor | None = None

    # ------------------------------------------------------------------
    # HotkeyManager Protocol implementation
    # ------------------------------------------------------------------

    def register(
        self,
        action: HotkeyAction,
        combination: KeyCombination,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        """Register *combination* for *action*, checking for conflicts first."""
        with self._lock:
            for existing_action, reg in self._registrations.items():
                if reg.combination.conflicts_with(combination) and existing_action != action:
                    raise HotkeyError(
                        f"Key combination {combination.to_string()!r} conflicts with "
                        f"the existing registration for action {existing_action!r}"
                    )
            previous = self._registrations.get(action)
            if previous is not None and previous.active:
                raise HotkeyError("Release the shortcut before changing it.")
            self._registrations[action] = _Registration(combination, on_press, on_release)
            logger.info(
                "Hotkey registered",
                action=action,
                combination=combination.to_string(),
            )

    def unregister(self, action: HotkeyAction) -> None:
        """Remove the registration for *action*, if any."""
        with self._lock:
            removed = self._registrations.pop(action, None)
        if removed is not None:
            if removed.active:
                self._dispatch(removed.on_release)
            logger.info("Hotkey unregistered", action=action)

    def list_registrations(self) -> dict[HotkeyAction, KeyCombination]:
        """Return a snapshot of current action → combination mappings."""
        with self._lock:
            return {action: reg.combination for action, reg in self._registrations.items()}

    @property
    def listener_active(self) -> bool:
        """A failed Quartz event tap exits its listener thread."""
        listener = self._listener
        return listener is not None and listener.is_alive()

    def reload(self) -> None:
        """Serialize reloads and preserve the release callback of a held shortcut."""
        with self._lifecycle_lock:
            with self._lock:
                if any(reg.active for reg in self._registrations.values()):
                    raise HotkeyError("Release the shortcut before reloading hotkeys.")
            self.stop()
            self.start()

    def start(self) -> None:
        """Start the background pynput listener thread."""
        with self._lifecycle_lock:
            self._start()

    def _start(self) -> None:
        try:
            from pynput.keyboard import Listener
        except ImportError as exc:
            raise HotkeyError(
                "pynput is not installed. Install with: pip install groundcontrol[hotkeys]"
            ) from exc

        if self._listener is not None:
            logger.warning("Hotkey listener is already running")
            return

        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=_WORKER_THREAD_PREFIX)
        self._listener = Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
            suppress=self._suppress,
        )
        self._listener.daemon = True
        self._listener.start()
        logger.info("Hotkey listener started")

    def stop(self) -> None:
        """Stop the background listener and release resources."""
        with self._lifecycle_lock:
            self._stop()

    def _stop(self) -> None:
        if self._listener is None:
            return
        try:
            self._listener.stop()
        except Exception as exc:
            logger.warning("Error stopping hotkey listener", error=str(exc))
        finally:
            self._listener = None
            executor, self._executor = self._executor, None
            if executor is not None:
                # Never join: stop() may be called from a callback on the worker itself.
                executor.shutdown(wait=False, cancel_futures=True)
            with self._lock:
                self._pressed_tokens.clear()
                for reg in self._registrations.values():
                    reg.active = False
        logger.info("Hotkey listener stopped")

    # ------------------------------------------------------------------
    # Internal event handlers (called on pynput thread)
    # ------------------------------------------------------------------

    def _on_key_press(self, key: Any) -> None:
        token = _pynput_key_to_token(key)
        if token is None:
            return

        # Only fire on_press for the primary key, not for modifier keys alone,
        # to avoid spurious activations while the user is still building the combo.
        if token in _MODIFIER_TOKENS:
            with self._lock:
                self._pressed_tokens.add(token)
            return

        to_fire: list[Callable[[], None]] = []
        with self._lock:
            self._pressed_tokens.add(token)
            for reg in self._registrations.values():
                if not reg.active and self._combination_active(reg.combination):
                    reg.active = True
                    to_fire.append(reg.on_press)

        for callback in to_fire:
            self._dispatch(callback)

    def _on_key_release(self, key: Any) -> None:
        token = _pynput_key_to_token(key)
        if token is None:
            return

        to_fire: list[Callable[[], None]] = []
        with self._lock:
            for reg in self._registrations.values():
                if reg.active and token in (reg.combination.modifiers | {reg.combination.key}):
                    reg.active = False
                    to_fire.append(reg.on_release)
            self._pressed_tokens.discard(token)

        for callback in to_fire:
            self._dispatch(callback)

    def _dispatch(self, callback: Callable[[], None]) -> None:
        """Queue *callback* on the single hotkey worker (inline when not started)."""
        executor = self._executor
        if executor is None:
            self._safe_call(callback)
            return
        try:
            executor.submit(self._safe_call, callback)
        except RuntimeError:
            # Executor was shut down by a concurrent stop(); drop the event.
            logger.debug("Hotkey callback dropped: worker is shut down")

    @staticmethod
    def _safe_call(callback: Callable[[], None]) -> None:
        """Run *callback*, logging any exception so it never kills the worker."""
        try:
            callback()
        except Exception:
            logger.exception("Hotkey callback raised")

    def _combination_active(self, combination: KeyCombination) -> bool:
        """Return True when all keys in *combination* are currently pressed."""
        return (
            combination.modifiers <= self._pressed_tokens
            and combination.key in self._pressed_tokens
        )


# Satisfy Protocol at import time so mypy/pyright know this class complies.
def _check_protocol() -> None:
    _: HotkeyManager = PynputHotkeyManager()  # type: ignore[assignment]
