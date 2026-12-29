"""Download manager API routes.

Provides endpoints to start, pause, resume, cancel, and inspect model downloads.
Progress updates are broadcast to connected WebSocket clients.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException, Request
from loguru import logger

from groundcontrol.api.models import (
    DownloadJobResponse,
    StartDownloadRequest,
    WebSocketMessage,
    WebSocketMessageType,
)
from groundcontrol.downloads import DownloadError, DownloadJob, DownloadState, get_download_manager

if TYPE_CHECKING:
    from collections.abc import Callable

router = APIRouter(prefix="/downloads", tags=["downloads"])


def _job_to_response(job: DownloadJob) -> DownloadJobResponse:
    """Convert a :class:`DownloadJob` to its API response model."""
    return DownloadJobResponse(
        id=job.id,
        url=job.url,
        filename=job.filename,
        state=job.state,
        total_bytes=job.total_bytes,
        downloaded_bytes=job.downloaded_bytes,
        progress=job.progress,
        error_message=job.error_message,
        model_id=job.model_id,
    )


def make_progress_callback(request: Request, job_id: str) -> Callable[[DownloadJob], None]:
    """Return a progress callback that broadcasts download events over WebSocket.

    Shared by the downloads routes and the on-demand model installer so every
    download surfaces the same ``download_progress`` / ``download_complete`` /
    ``download_error`` events.
    """

    def _callback(job: DownloadJob) -> None:
        connection_manager = getattr(request.app.state, "connection_manager", None)
        if connection_manager is None:
            return

        if job.state == DownloadState.COMPLETED:
            msg_type = WebSocketMessageType.DOWNLOAD_COMPLETE
        elif job.state == DownloadState.FAILED:
            msg_type = WebSocketMessageType.DOWNLOAD_ERROR
        else:
            msg_type = WebSocketMessageType.DOWNLOAD_PROGRESS

        try:
            loop = getattr(request.app.state, "event_loop", None)
            if loop is not None:
                msg = WebSocketMessage(
                    type=msg_type,
                    payload=_job_to_response(job).model_dump(),
                )
                connection_manager.broadcast_from_thread(msg, loop)
        except Exception as exc:
            logger.warning("Download progress broadcast failed", job_id=job_id, error=str(exc))

    return _callback


@router.post(
    "/start",
    response_model=DownloadJobResponse,
    summary="Start a model download",
    description="Enqueue a new file download. Returns immediately with the job details.",
    status_code=202,
)
async def start_download(request: Request, body: StartDownloadRequest) -> DownloadJobResponse:
    """Start downloading *body.url* to *body.destination*."""
    on_progress = make_progress_callback(request, "new")
    job = get_download_manager().enqueue(
        url=body.url,
        destination=body.destination,
        filename=body.filename,
        checksum_sha256=body.checksum_sha256,
        model_id=body.model_id,
        on_progress=on_progress,
    )
    return _job_to_response(job)


@router.get(
    "",
    response_model=list[DownloadJobResponse],
    summary="List all downloads",
    description="Return all known download jobs.",
)
async def list_downloads() -> list[DownloadJobResponse]:
    """Return all tracked download jobs."""
    return [_job_to_response(job) for job in get_download_manager().list_jobs()]


@router.get(
    "/{job_id}",
    response_model=DownloadJobResponse,
    summary="Get download job",
    description="Return the details of a specific download job.",
)
async def get_download(job_id: str) -> DownloadJobResponse:
    """Return the job with *job_id*."""
    job = get_download_manager().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Download job {job_id!r} not found")
    return _job_to_response(job)


@router.post(
    "/{job_id}/pause",
    response_model=DownloadJobResponse,
    summary="Pause a download",
    description="Signal a running download to pause after its current chunk.",
)
async def pause_download(job_id: str) -> DownloadJobResponse:
    """Pause the download with *job_id*."""
    try:
        get_download_manager().pause(job_id)
    except DownloadError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    job = get_download_manager().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Download job {job_id!r} not found")
    return _job_to_response(job)


@router.post(
    "/{job_id}/resume",
    response_model=DownloadJobResponse,
    summary="Resume a paused download",
    description="Resume a download from its current byte offset.",
)
async def resume_download(job_id: str) -> DownloadJobResponse:
    """Resume the paused download with *job_id*."""
    try:
        get_download_manager().resume(job_id)
    except DownloadError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    job = get_download_manager().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Download job {job_id!r} not found")
    return _job_to_response(job)


@router.delete(
    "/{job_id}",
    response_model=DownloadJobResponse,
    summary="Cancel a download",
    description="Cancel and clean up a download job, deleting any partial file.",
)
async def cancel_download(job_id: str) -> DownloadJobResponse:
    """Cancel the download with *job_id*."""
    job = get_download_manager().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Download job {job_id!r} not found")

    try:
        get_download_manager().cancel(job_id)
    except DownloadError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    job = get_download_manager().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Download job {job_id!r} not found")
    return _job_to_response(job)
