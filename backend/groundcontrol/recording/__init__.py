"""Recording control: start, stop and cancel shared by hotkeys and the REST API.

Exported symbols
----------------
RecordingController
    Protocol for starting, stopping and cancelling recordings.
DefaultRecordingController
    Implementation that captures context, runs barge-in hooks and submits to the pipeline.
RecordingError
    Raised when the audio stream cannot be started or stopped.
RecordingSource
    ``"hotkey"`` or ``"api"``.
"""

from __future__ import annotations

from groundcontrol.recording._controller import DefaultRecordingController
from groundcontrol.recording._types import RecordingController, RecordingError, RecordingSource

__all__ = [
    "DefaultRecordingController",
    "RecordingController",
    "RecordingError",
    "RecordingSource",
]
