"""Default download manager implementation.

Downloads model files using ``httpx`` with byte-range support for pause/resume.
Up to ``max_concurrent`` downloads run simultaneously (default 2), enforced via
a ``threading.Semaphore``.

Architecture
------------
- :meth:`enqueue` spawns a daemon thread per job, gated by the semaphore.
- Each thread writes the file in chunks, calling the progress callback after each.
- Pause is implemented by setting a per-job event that the write loop checks.
- Cancel sets the cancelled flag, which causes the write loop to exit and delete
  the partial file.
- Resume re-spawns the download thread with a ``Range: bytes=N-`` header.
"""

from __future__ import annotations

import contextlib
import hashlib
import ssl
import threading
import uuid
from pathlib import Path

from loguru import logger

from groundcontrol.downloads._types import (
    DownloadError,
    DownloadJob,
    DownloadManager,
    DownloadState,
    ProgressCallback,
)

_CHUNK_SIZE: int = 1024 * 256  # 256 KiB per read


class _JobContext:
    """Internal runtime state for a managed download job."""

    def __init__(self, job: DownloadJob, on_progress: ProgressCallback | None) -> None:
        self.job = job
        self.on_progress = on_progress
        self.pause_event = threading.Event()
        self.cancelled = False
        self.lock = threading.Lock()


class DefaultDownloadManager:
    """DownloadManager backed by httpx with byte-range pause/resume.

    Args:
        max_concurrent: Maximum number of simultaneous active downloads.
    """

    def __init__(self, max_concurrent: int = 2) -> None:
        """Initialise without starting any downloads."""
        self._semaphore = threading.Semaphore(max_concurrent)
        self._jobs: dict[str, _JobContext] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # DownloadManager Protocol implementation
    # ------------------------------------------------------------------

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
        """Create and immediately start a download job."""
        job = DownloadJob(
            id=str(uuid.uuid4()),
            url=url,
            destination=destination,
            filename=filename or Path(destination).name,
            checksum_sha256=checksum_sha256,
            model_id=model_id,
        )
        ctx = _JobContext(job, on_progress)

        with self._lock:
            self._jobs[job.id] = ctx

        self._start_thread(ctx)
        logger.info("Download enqueued", job_id=job.id, url=url, destination=destination)
        return job

    def pause(self, job_id: str) -> None:
        """Signal the download thread to pause after the current chunk."""
        ctx = self._get_ctx(job_id)
        with ctx.lock:
            if ctx.job.state != DownloadState.DOWNLOADING:
                raise DownloadError(f"Cannot pause job {job_id!r} in state {ctx.job.state!r}")
            ctx.pause_event.set()
            ctx.job.state = DownloadState.PAUSED
        logger.info("Download paused", job_id=job_id)

    def resume(self, job_id: str) -> None:
        """Resume a paused download from the current byte offset."""
        ctx = self._get_ctx(job_id)
        with ctx.lock:
            if ctx.job.state != DownloadState.PAUSED:
                raise DownloadError(f"Cannot resume job {job_id!r} in state {ctx.job.state!r}")
            ctx.pause_event.clear()
            ctx.job.state = DownloadState.DOWNLOADING

        self._start_thread(ctx)
        logger.info("Download resumed", job_id=job_id)

    def cancel(self, job_id: str) -> None:
        """Cancel a download and delete the partial file."""
        ctx = self._get_ctx(job_id)
        with ctx.lock:
            if ctx.job.state in (DownloadState.COMPLETED, DownloadState.CANCELLED):
                return
            ctx.cancelled = True
            ctx.pause_event.set()
            ctx.job.state = DownloadState.CANCELLED

        partial = Path(ctx.job.destination)
        if partial.exists():
            try:
                partial.unlink()
            except OSError as exc:
                logger.warning("Could not delete partial file", path=str(partial), error=str(exc))

        logger.info("Download cancelled", job_id=job_id)

    def get_job(self, job_id: str) -> DownloadJob | None:
        """Return the job snapshot, or ``None`` if unknown."""
        with self._lock:
            ctx = self._jobs.get(job_id)
        return ctx.job if ctx is not None else None

    def list_jobs(self) -> list[DownloadJob]:
        """Return snapshots of all tracked download jobs."""
        with self._lock:
            return [ctx.job for ctx in self._jobs.values()]

    def register_job(self, job: DownloadJob) -> None:
        """Register an externally-managed job so it appears in :meth:`list_jobs`.

        The job's state transitions are the caller's responsibility.
        """
        ctx = _JobContext(job, None)
        with self._lock:
            self._jobs[job.id] = ctx
        logger.debug("External job registered", job_id=job.id, model_id=job.model_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_ctx(self, job_id: str) -> _JobContext:
        with self._lock:
            ctx = self._jobs.get(job_id)
        if ctx is None:
            raise DownloadError(f"Unknown download job: {job_id!r}")
        return ctx

    def _start_thread(self, ctx: _JobContext) -> None:
        t = threading.Thread(
            target=self._run,
            args=(ctx,),
            daemon=True,
            name=f"download-{ctx.job.id[:8]}",
        )
        t.start()

    def _run(self, ctx: _JobContext) -> None:
        """Download thread body - runs inside the concurrency semaphore."""
        self._semaphore.acquire()
        try:
            self._do_download(ctx)
        finally:
            self._semaphore.release()

    def _do_download(self, ctx: _JobContext) -> None:
        """Execute the HTTP download, handling pause/cancel signals."""
        try:
            import httpx
        except ImportError:
            self._fail(ctx, "httpx not installed - cannot download models")
            return

        job = ctx.job
        dest = Path(job.destination)

        with ctx.lock:
            if ctx.cancelled:
                return
            job.state = DownloadState.DOWNLOADING

        byte_offset = dest.stat().st_size if dest.exists() else 0

        headers: dict[str, str] = {}
        if byte_offset > 0:
            headers["Range"] = f"bytes={byte_offset}-"
            logger.info("Resuming download", job_id=job.id, offset=byte_offset)

        ssl_context = ssl.create_default_context()
        try:
            with httpx.stream(
                "GET",
                job.url,
                headers=headers,
                follow_redirects=True,
                timeout=30.0,
                verify=ssl_context,
            ) as response:
                if response.status_code == 416:
                    # Range not satisfiable - file already complete.
                    pass
                elif response.status_code not in (200, 206):
                    self._fail(ctx, f"HTTP {response.status_code} from {job.url}")
                    return

                if job.total_bytes == 0:
                    content_length = response.headers.get("content-length")
                    if content_length:
                        with ctx.lock:
                            job.total_bytes = int(content_length) + byte_offset

                mode = "ab" if byte_offset > 0 else "wb"
                dest.parent.mkdir(parents=True, exist_ok=True)

                with dest.open(mode) as fh:
                    for chunk in response.iter_bytes(chunk_size=_CHUNK_SIZE):
                        if ctx.cancelled:
                            return
                        if ctx.pause_event.is_set():
                            with ctx.lock:
                                if not ctx.cancelled:
                                    job.state = DownloadState.PAUSED
                            return

                        fh.write(chunk)
                        with ctx.lock:
                            job.downloaded_bytes += len(chunk)

                        if ctx.on_progress is not None:
                            try:
                                ctx.on_progress(job)
                            except Exception as exc:
                                logger.warning("Progress callback raised", error=str(exc))

        except httpx.HTTPError as exc:
            if not ctx.cancelled:
                self._fail(ctx, str(exc))
            return
        except Exception as exc:
            if not ctx.cancelled:
                self._fail(ctx, f"Unexpected error: {exc}")
            return

        if ctx.cancelled:
            return

        # ------------------------------------------------------------------
        # Size verification
        # ------------------------------------------------------------------
        actual_size = dest.stat().st_size if dest.exists() else 0
        if job.total_bytes > 0 and actual_size != job.total_bytes:
            self._fail(
                ctx,
                f"Downloaded size mismatch - expected {job.total_bytes} bytes, got {actual_size}",
            )
            with contextlib.suppress(OSError):
                dest.unlink(missing_ok=True)
            return

        # ------------------------------------------------------------------
        # Checksum verification
        # ------------------------------------------------------------------
        if job.checksum_sha256 and not self._verify_checksum(dest, job.checksum_sha256):
            self._fail(ctx, "SHA-256 checksum mismatch - file may be corrupted")
            with contextlib.suppress(OSError):
                dest.unlink(missing_ok=True)
            return

        with ctx.lock:
            job.state = DownloadState.COMPLETED
            job.downloaded_bytes = job.total_bytes if job.total_bytes > 0 else job.downloaded_bytes

        if ctx.on_progress is not None:
            try:
                ctx.on_progress(job)
            except Exception as exc:
                logger.warning("Progress callback raised on completion", error=str(exc))

        logger.info("Download completed", job_id=job.id, destination=str(dest))

    def _fail(self, ctx: _JobContext, message: str) -> None:
        with ctx.lock:
            ctx.job.state = DownloadState.FAILED
            ctx.job.error_message = message
        logger.error("Download failed", job_id=ctx.job.id, reason=message)

    @staticmethod
    def _verify_checksum(path: Path, expected_sha256: str) -> bool:
        sha256 = hashlib.sha256()
        try:
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    sha256.update(chunk)
        except OSError:
            return False
        return sha256.hexdigest().lower() == expected_sha256.lower()


# Satisfy Protocol at import time.
def _check_protocol() -> None:
    _: DownloadManager = DefaultDownloadManager()  # type: ignore[assignment]
