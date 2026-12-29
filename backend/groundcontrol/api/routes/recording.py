"""Recording API routes.

Provides HTTP endpoints to start, stop and query recording state. They delegate to the same
:class:`~groundcontrol.recording.RecordingController` as the global hotkeys, so the UI and the
hotkeys always behave identically.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from groundcontrol.recording import RecordingController, RecordingError

router = APIRouter(prefix="/recording", tags=["recording"])

_UNAVAILABLE = "Audio capture not available - audio dependencies may not be installed"


class RecordingStatusResponse(BaseModel):
    """Current recording state."""

    is_recording: bool


def _controller(request: Request) -> RecordingController:
    controller: RecordingController | None = getattr(
        request.app.state, "recording_controller", None
    )
    if controller is None:
        raise HTTPException(status_code=503, detail=_UNAVAILABLE)
    return controller


@router.get(
    "/status",
    response_model=RecordingStatusResponse,
    summary="Recording status",
    description="Returns whether audio recording is currently active.",
)
async def get_recording_status(request: Request) -> RecordingStatusResponse:
    """Return whether the capture engine is actively recording."""
    controller: RecordingController | None = getattr(
        request.app.state, "recording_controller", None
    )
    return RecordingStatusResponse(
        is_recording=controller is not None and controller.is_recording()
    )


@router.post(
    "/start",
    response_model=RecordingStatusResponse,
    summary="Start recording",
    description="Begin audio capture using the configured device and settings.",
)
def start_recording(request: Request) -> RecordingStatusResponse:
    """Start audio capture."""
    try:
        recording = _controller(request).start("api")
    except RecordingError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return RecordingStatusResponse(is_recording=recording)


@router.post(
    "/stop",
    response_model=RecordingStatusResponse,
    summary="Stop recording",
    description="Stop audio capture and trigger the transcription pipeline.",
)
def stop_recording(request: Request) -> RecordingStatusResponse:
    """Stop audio capture and run the transcription pipeline."""
    try:
        _controller(request).stop("api")
    except RecordingError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return RecordingStatusResponse(is_recording=False)


@router.post("/cancel", response_model=RecordingStatusResponse)
def cancel_recording(request: Request) -> RecordingStatusResponse:
    """Discard the current recording when the native cancel shortcut is pressed."""
    _controller(request).cancel("hotkey")
    return RecordingStatusResponse(is_recording=False)
