"""On-demand installer for catalog models.

Choosing a model downloads only that model: its pinned files are fetched one by
one through the download manager (with pause, resume and checksum verification),
or its pinned archive is downloaded and unpacked (Phonon-2). The registry is
refreshed as soon as the last file lands so the model shows as installed.

Exported symbols
----------------
DefaultModelInstaller
    ModelInstaller backed by the process-wide download manager.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.downloads._types import DownloadJob, DownloadState
from groundcontrol.models._catalog import CatalogEntry, get_catalog_entry
from groundcontrol.models._phonon_archive import unpack_phonon_archive
from groundcontrol.models._registry import is_catalog_entry_installed
from groundcontrol.models._types import ModelError

if TYPE_CHECKING:
    from groundcontrol.downloads._types import DownloadManager, ProgressCallback
    from groundcontrol.models._types import ModelRegistry

ArchiveUnpacker = Callable[[Path, Path], int]

_ACTIVE_STATES = (DownloadState.PENDING, DownloadState.DOWNLOADING, DownloadState.PAUSED)


def _sha256_file(path: Path) -> str:
    """Return the lower-case SHA-256 hex digest of *path*."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def _verify_unpacked(entry: CatalogEntry, target_dir: Path) -> None:
    """Verify unpacked files against the catalog digests and sizes.

    Raises:
        ModelError: If a file is missing, has the wrong size or the wrong digest.
    """
    for name, expected in entry.file_sha256:
        path = target_dir / name
        if not path.is_file():
            raise ModelError(f"{entry.name} is missing {name!r} after unpacking")
        if _sha256_file(path) != expected.lower():
            raise ModelError(f"{entry.name} file {name!r} failed checksum verification")
    if not is_catalog_entry_installed(entry, target_dir):
        raise ModelError(f"{entry.name} was not completely unpacked")


class DefaultModelInstaller:
    """Download catalog models on demand into the managed models directory.

    Args:
        registry: Model registry whose ``model_dir`` receives the files.
        download_manager: Download manager used to fetch files.
        archive_dir: Directory for temporary model archives; defaults to a
            ``downloads`` directory beside the models root.
        unpack_archive: Unpacker for archived models; defaults to the Phonon-2
            archive unpacker.
    """

    def __init__(
        self,
        registry: ModelRegistry,
        download_manager: DownloadManager,
        *,
        archive_dir: Path | None = None,
        unpack_archive: ArchiveUnpacker | None = None,
    ) -> None:
        """Create an installer bound to *registry* and *download_manager*."""
        self._registry = registry
        self._downloads = download_manager
        self._archive_dir = archive_dir
        self._unpack = unpack_archive or unpack_phonon_archive

    def install(
        self,
        model_id: str,
        *,
        on_progress: ProgressCallback | None = None,
    ) -> list[DownloadJob]:
        """Start downloading only *model_id*.

        Args:
            model_id: Registry id of the catalog model to install.
            on_progress: Called after each chunk and on completion/failure.

        Returns:
            The download jobs that were started (one per file, or one for an archive).

        Raises:
            ModelError: If the model is unknown, already installed, already
                downloading, or has no download source.
        """
        entry = get_catalog_entry(model_id)
        if entry is None:
            raise ModelError(f"Model {model_id!r} is not a catalog model")
        info = self._registry.get_model(model_id)
        if info is not None and info.is_installed:
            raise ModelError(f"Model {model_id!r} is already installed")
        if any(
            job.model_id == model_id and job.state in _ACTIVE_STATES
            for job in self._downloads.list_jobs()
        ):
            raise ModelError(f"Model {model_id!r} is already downloading")

        target_dir = Path(self._registry.model_dir) / (entry.dir_name or entry.id)
        if entry.files:
            return self._install_files(entry, target_dir, on_progress)
        if entry.archive is not None:
            return [self._install_archive(entry, target_dir, on_progress)]
        raise ModelError(f"Model {model_id!r} has no download source")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _install_files(
        self,
        entry: CatalogEntry,
        target_dir: Path,
        on_progress: ProgressCallback | None,
    ) -> list[DownloadJob]:
        """Enqueue one job per pinned file of *entry*."""
        target_dir.mkdir(parents=True, exist_ok=True)

        def _after(job: DownloadJob) -> None:
            if job.state == DownloadState.COMPLETED and is_catalog_entry_installed(
                entry, target_dir
            ):
                self._refresh_registry(entry.id)
            if on_progress is not None:
                on_progress(job)

        jobs: list[DownloadJob] = []
        for file in entry.files:
            job = self._downloads.enqueue(
                url=file.url,
                destination=str(target_dir / file.name),
                filename=f"{entry.name}: {file.name}",
                checksum_sha256=file.sha256,
                model_id=entry.id,
                on_progress=_after,
            )
            jobs.append(job)
        logger.info("Model download started", model_id=entry.id, files=len(jobs))
        return jobs

    def _install_archive(
        self,
        entry: CatalogEntry,
        target_dir: Path,
        on_progress: ProgressCallback | None,
    ) -> DownloadJob:
        """Enqueue the archive download and unpack it once verified."""
        archive = entry.archive
        if archive is None:  # pragma: no cover - guarded by the caller
            raise ModelError(f"Model {entry.id!r} has no download source")
        archive_dir = self._archive_dir or (Path(self._registry.model_dir).parent / "downloads")
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archive_dir / archive.name
        target_dir.parent.mkdir(parents=True, exist_ok=True)

        def _after(job: DownloadJob) -> None:
            if job.state == DownloadState.COMPLETED and not is_catalog_entry_installed(
                entry, target_dir
            ):
                try:
                    self._unpack(archive_path, target_dir)
                    _verify_unpacked(entry, target_dir)
                    archive_path.unlink(missing_ok=True)
                    self._refresh_registry(entry.id)
                    logger.info(
                        "Model installed from archive",
                        model_id=entry.id,
                        path=str(target_dir),
                    )
                except Exception as exc:
                    logger.exception(
                        "Could not unpack model archive", model_id=entry.id, error=str(exc)
                    )
                    job.state = DownloadState.FAILED
                    job.error_message = str(exc)
            if on_progress is not None:
                on_progress(job)

        job = self._downloads.enqueue(
            url=archive.url,
            destination=str(archive_path),
            filename=entry.name,
            checksum_sha256=archive.sha256,
            model_id=entry.id,
            on_progress=_after,
        )
        logger.info("Model archive download started", model_id=entry.id, url=archive.url)
        return job

    def _refresh_registry(self, model_id: str) -> None:
        """Refresh the registry after *model_id* finished installing."""
        try:
            self._registry.refresh()
            entry = get_catalog_entry(model_id)
            if entry is not None and entry.model_type.value == "correction":
                from groundcontrol.corrections import get_correction_runtime

                runtime = get_correction_runtime()
                if runtime.resolve_model() is not None:
                    import threading

                    threading.Thread(
                        target=runtime.warm_up,
                        daemon=True,
                        name="correction-download-warm",
                    ).start()
        except Exception as exc:  # pragma: no cover - refresh is defensive
            logger.warning(
                "Could not refresh registry after install", model_id=model_id, error=str(exc)
            )
