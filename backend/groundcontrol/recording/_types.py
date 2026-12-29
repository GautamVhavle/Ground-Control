"""Types for the recording controller."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

RecordingSource = Literal["hotkey", "api"]


class RecordingError(GroundControlError):
    """Raised when the audio stream cannot be started or stopped."""


@runtime_checkable
class RecordingController(Protocol):
    """Single implementation of start/stop/cancel used by the hotkeys and the REST API."""

    def is_recording(self) -> bool:
        """``True`` while audio is being captured."""
        ...

    def start(self, source: RecordingSource) -> bool:
        """Start capturing; return ``True`` when recording."""
        ...

    def stop(self, source: RecordingSource) -> bool:
        """Stop capturing and submit the audio; ``False`` when nothing was recording."""
        ...

    def cancel(self, source: RecordingSource) -> bool:
        """Discard the current recording; ``False`` when nothing was recording."""
        ...
