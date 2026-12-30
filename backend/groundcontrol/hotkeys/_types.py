"""Types and Protocol interfaces for the hotkey subsystem.

Exported symbols
----------------
HotkeyError
    Exception raised when a hotkey operation fails.
KeyCombination
    Immutable value type representing a modifier+key combination.
HotkeyAction
    Enum of all actions that can be bound to a hotkey.
HotkeyManager
    Protocol implemented by concrete hotkey managers.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from collections.abc import Callable


class HotkeyError(GroundControlError):
    """Raised when a hotkey registration or dispatch operation fails."""


class HotkeyAction(StrEnum):
    """Actions that may be bound to a global hotkey."""

    RECORD = "record"
    VOICE_AGENT = "voice_agent"
    CANCEL = "cancel"


class KeyCombination:
    """Immutable representation of a global hotkey combination.

    A combination consists of zero or more modifier keys plus exactly one
    primary key.  The canonical string form is lowercase with ``+`` separating
    tokens, modifiers alphabetically ordered before the primary key.

    Example::

        KeyCombination.parse("ctrl+shift+space")
        # KeyCombination(modifiers=frozenset({"ctrl", "shift"}), key="space")

    Attributes:
        modifiers: Frozenset of normalised modifier names (``"ctrl"``,
            ``"shift"``, ``"alt"``, ``"win"``; ``"cmd"`` is accepted as an alias for ``"win"``).
        key: Normalised name of the primary (non-modifier) key.
    """

    _VALID_MODIFIERS: frozenset[str] = frozenset({"ctrl", "shift", "alt", "win"})
    # "cmd" (macOS Command) is an alias for the canonical Meta token "win" so settings
    # written either way match the same pynput key events.
    _MODIFIER_ALIASES: ClassVar[dict[str, str]] = {"cmd": "win"}

    def __init__(self, modifiers: frozenset[str], key: str) -> None:
        """Create a key combination directly from parts.

        Prefer :meth:`parse` for constructing from a string representation.
        """
        self.modifiers: frozenset[str] = frozenset(m.lower() for m in modifiers)
        self.key: str = key.lower()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def parse(cls, combo: str) -> KeyCombination:
        """Parse a ``"+"``-separated combination string.

        Args:
            combo: String such as ``"ctrl+shift+space"`` or ``"alt+f4"``.

        Returns:
            The parsed :class:`KeyCombination`.

        Raises:
            HotkeyError: If the string is empty or contains no non-modifier key.
        """
        parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
        if not parts:
            raise HotkeyError(f"Empty key combination: {combo!r}")

        modifiers: list[str] = []
        primary: str | None = None
        for part in parts:
            token = cls._MODIFIER_ALIASES.get(part, part)
            if token in cls._VALID_MODIFIERS:
                modifiers.append(token)
            else:
                # Last non-modifier token wins as the primary key.
                primary = token

        if primary is None:
            raise HotkeyError(f"Key combination {combo!r} has no primary (non-modifier) key")

        if not modifiers:
            raise HotkeyError(
                f"Key combination {combo!r} requires at least one modifier"
                f" ({', '.join(sorted(cls._VALID_MODIFIERS))})"
            )

        return cls(frozenset(modifiers), primary)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_string(self) -> str:
        """Return the canonical ``"+"``-separated string representation."""
        parts = [*sorted(self.modifiers), self.key]
        return "+".join(parts)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, KeyCombination):
            return NotImplemented
        return self.modifiers == other.modifiers and self.key == other.key

    def __hash__(self) -> int:
        return hash((self.modifiers, self.key))

    def __repr__(self) -> str:
        return f"KeyCombination({self.to_string()!r})"

    # ------------------------------------------------------------------
    # Conflict detection
    # ------------------------------------------------------------------

    def conflicts_with(self, other: KeyCombination) -> bool:
        """Return ``True`` if *other* is identical to this combination.

        Two combinations conflict when they share the same modifiers and key,
        regardless of which action they are bound to.
        """
        return self == other


@runtime_checkable
class HotkeyManager(Protocol):
    """Manages global hotkey registration and event dispatching."""

    def register(
        self,
        action: HotkeyAction,
        combination: KeyCombination,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        """Register a global hotkey.

        Args:
            action: Logical action the hotkey triggers.
            combination: Key combination to listen for.
            on_press: Callback invoked when the combination is first depressed.
            on_release: Callback invoked when the combination is released.

        Raises:
            HotkeyError: If the combination conflicts with an existing registration.
        """
        ...

    def unregister(self, action: HotkeyAction) -> None:
        """Remove the hotkey bound to *action*, if any."""
        ...

    def list_registrations(self) -> dict[HotkeyAction, KeyCombination]:
        """Return a snapshot of all current action → combination mappings."""
        ...

    @property
    def listener_active(self) -> bool:
        """Whether the listener thread is running."""
        ...

    def reload(self) -> None:
        """Restart the listener while keeping registered bindings."""
        ...

    def start(self) -> None:
        """Begin listening for global key events in a background thread."""
        ...

    def stop(self) -> None:
        """Stop the background listener and release all resources."""
        ...
