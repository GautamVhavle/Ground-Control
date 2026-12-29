"""Types and Protocol interfaces for the download manager subsystem.

Exported symbols
----------------
DownloadError
    Exception raised when a download operation fails.
DownloadState
    Enum of possible states a download job can be in.
DownloadJob
    Dataclass capturing all metadata for a single download operation.
DownloadManager
    Protocol implemented by concrete download managers.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError


class DownloadError(GroundControlError):
    """Raised when a download fails unrecoverably."""


class DownloadState(StrEnum):
    """Lifecycle states for a :class:`DownloadJob`."""

    PENDING = "pending"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class DownloadJob:
    """All metadata describing a single model download operation.

    Attributes:
        id: Unique identifier for this download (UUID string).
        url: Remote URL of the file to download.
        destination: Absolute local path where the file will be saved.
        filename: Human-readable filename (basename of *destination*).
        total_bytes: Total expected file size in bytes, or ``0`` if unknown.
        downloaded_bytes: Number of bytes successfully written so far.
        state: Current lifecycle state.
        error_message: Human-readable error description if state is FAILED.
        checksum_sha256: Expected SHA-256 hex digest for verification, or ``None``
            to skip verification.
        model_id: Optional model identifier to register after download completes.
    """

    id: str
    url: str
    destination: str
    filename: str
    total_bytes: int = 0
    downloaded_bytes: int = 0
    state: DownloadState = DownloadState.PENDING
    error_message: str | None = None
    checksum_sha256: str | None = None
    model_id: str | None = None

    @property
    def progress(self) -> float:
        """Fraction of file downloaded (0.0-1.0).  Returns 0.0 if size unknown."""
        if self.total_bytes <= 0:
            return 0.0
        return min(self.downloaded_bytes / self.total_bytes, 1.0)


ProgressCallback = Callable[[DownloadJob], None]


@runtime_checkable
class DownloadManager(Protocol):
    """Manages model downloads with pause, resume, and cancellation support."""

    def enqueue(
        self,
        url: str,
        destination: str,
        *,
        filename: str | None = None,
        checksum_sha256: str | None = None,
        model_id: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DownloadJob:
        """Create and enqueue a new download job.

        Args:
            url: Remote URL to download from.
            destination: Absolute local path to save the file.
            filename: Display name (defaults to basename of *destination*).
            checksum_sha256: Expected SHA-256 hex digest; ``None`` skips verification.
            model_id: Optional model ID to associate with this download.
            on_progress: Called after each chunk is written with the updated job.

        Returns:
            The newly created :class:`DownloadJob`.
        """
        ...

    def pause(self, job_id: str) -> None:
        """Pause an active download, preserving the partial file for resumption.

        Args:
            job_id: ID of the job to pause.

        Raises:
            DownloadError: If the job does not exist or cannot be paused.
        """
        ...

    def resume(self, job_id: str) -> None:
        """Resume a paused download from where it left off.

        Args:
            job_id: ID of the job to resume.

        Raises:
            DownloadError: If the job does not exist or is not in the PAUSED state.
        """
        ...

    def cancel(self, job_id: str) -> None:
        """Cancel a download and delete the partial file.

        Args:
            job_id: ID of the job to cancel.

        Raises:
            DownloadError: If the job does not exist.
        """
        ...

    def get_job(self, job_id: str) -> DownloadJob | None:
        """Return the job with *job_id*, or ``None`` if not found."""
        ...

    def list_jobs(self) -> list[DownloadJob]:
        """Return a snapshot of all known download jobs."""
        ...

    def register_job(self, job: DownloadJob) -> None:
        """Register an externally-managed job so it appears in :meth:`list_jobs`.

        Use this to surface background downloads (e.g. HuggingFace snapshot
        downloads) that are not driven by the manager's own download thread.

        Args:
            job: The job to register.  Its ``state`` is managed by the caller.
        """
        ...
