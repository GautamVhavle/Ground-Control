"""Protocol types for on-device transcript corrections."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class CorrectionProvider(Protocol):
    """Turns a raw transcript into cleaned or rewritten text, or ``None`` to skip."""

    def correct(
        self,
        text: str,
        *,
        mode_id: str = "default",
        mode_prompt: str | None = None,
    ) -> str | None:
        """Return the corrected text, or ``None`` when corrections are unavailable."""
        ...
