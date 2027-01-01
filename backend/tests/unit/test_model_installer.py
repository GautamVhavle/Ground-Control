"""Unit tests for the on-demand catalog model installer."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.downloads._types import DownloadJob, DownloadState
from groundcontrol.models._catalog import (
    PHONON_MODEL_ID,
    CatalogEntry,
    get_catalog_entry,
)
from groundcontrol.models._installer import DefaultModelInstaller
from groundcontrol.models._types import ModelError, ModelInfo, ModelType


class FakeDownloadManager:
    """In-memory DownloadManager double that records callbacks."""

    def __init__(self) -> None:
        self.jobs: dict[str, DownloadJob] = {}
        self.callbacks: dict[str, Any] = {}
        self.enqueue_calls: list[dict[str, Any]] = []
        self._next_id = 0

    def list_jobs(self) -> list[DownloadJob]:
        return list(self.jobs.values())

    def enqueue(self, url: str, destination: str, **kwargs: Any) -> DownloadJob:
        self._next_id += 1
        job = DownloadJob(
            id=f"job-{self._next_id}",
            url=url,
            destination=destination,
            filename=kwargs.get("filename") or Path(destination).name,
            checksum_sha256=kwargs.get("checksum_sha256"),
            model_id=kwargs.get("model_id"),
            state=DownloadState.DOWNLOADING,
        )
        self.jobs[job.id] = job
        self.callbacks[job.id] = kwargs.get("on_progress")
        self.enqueue_calls.append({"url": url, "destination": destination, **kwargs})
        return job

    def finish(self, job_id: str, state: DownloadState = DownloadState.COMPLETED) -> DownloadJob:
        job = self.jobs[job_id]
        job.state = state
        if state == DownloadState.COMPLETED:
            destination = Path(job.destination)
            if destination.exists() and destination.is_file():
                job.downloaded_bytes = destination.stat().st_size
        callback = self.callbacks.get(job_id)
        if callback is not None:
            callback(job)
        return job


def _make_registry(model_dir: Path, installed: set[str] | None = None) -> MagicMock:
    registry = MagicMock()
    type(registry).model_dir = property(lambda self: str(model_dir))
    installed = installed or set()
    registry.get_model.side_effect = lambda model_id: ModelInfo(
        id=model_id,
        name=model_id,
        model_type=ModelType.WHISPER,
        path=str(model_dir / model_id),
        is_installed=model_id in installed,
    )
    return registry


def _write_sized(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.truncate(size)


def _write_entry_files(entry: CatalogEntry, target_dir: Path) -> None:
    sizes = dict(entry.file_sizes)
    for file in entry.files:
        sizes[file.name] = file.size_bytes
    for name in entry.required_files:
        _write_sized(target_dir / name, sizes[name])


def _make_entry(
    *,
    files: tuple[Any, ...] = (),
    archive: Any = None,
    required_files: tuple[str, ...] = (),
    file_sha256: tuple[tuple[str, str], ...] = (),
    file_sizes: tuple[tuple[str, int], ...] = (),
    dir_name: str = "synthetic",
) -> CatalogEntry:
    return CatalogEntry(
        id="synthetic-model",
        name="Synthetic Model",
        model_type=ModelType.PHONON,
        engine="phonon",
        size_bytes=sum(size for _, size in file_sizes) or 10,
        description="test",
        tags=("test",),
        dir_name=dir_name,
        required_files=required_files,
        files=files,
        archive=archive,
        file_sha256=file_sha256,
        file_sizes=file_sizes,
    )


class TestInstallValidation:
    def test_unknown_model_raises(self, tmp_path: Path) -> None:
        installer = DefaultModelInstaller(_make_registry(tmp_path), FakeDownloadManager())
        with pytest.raises(ModelError, match="not a catalog model"):
            installer.install("no-such-model")

    def test_already_installed_raises(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path, installed={"whisper-tiny"})
        installer = DefaultModelInstaller(registry, FakeDownloadManager())
        with pytest.raises(ModelError, match="already installed"):
            installer.install("whisper-tiny")

    def test_already_downloading_raises(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        installer = DefaultModelInstaller(_make_registry(tmp_path), downloads)
        installer.install("whisper-tiny")
        with pytest.raises(ModelError, match="already downloading"):
            installer.install("whisper-tiny")

    def test_entry_without_source_raises(self, tmp_path: Path) -> None:
        entry = _make_entry()
        with patch("groundcontrol.models._installer.get_catalog_entry", return_value=entry):
            installer = DefaultModelInstaller(_make_registry(tmp_path), FakeDownloadManager())
            with pytest.raises(ModelError, match="no download source"):
                installer.install("synthetic-model")


class TestInstallFiles:
    def test_enqueues_one_job_per_pinned_file(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        downloads = FakeDownloadManager()
        installer = DefaultModelInstaller(_make_registry(model_dir), downloads)

        jobs = installer.install("whisper-tiny")

        entry = get_catalog_entry("whisper-tiny")
        assert entry is not None
        assert len(jobs) == len(entry.files) == 4
        target = model_dir / "tiny"
        for job, file in zip(jobs, entry.files, strict=True):
            assert job.url == file.url
            assert Path(job.destination) == target / file.name
            assert job.filename == f"{entry.name}: {file.name}"
            assert job.checksum_sha256 == file.sha256
            assert job.model_id == "whisper-tiny"

    def test_completion_refreshes_registry_only_when_all_files_match(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        downloads = FakeDownloadManager()
        registry = _make_registry(model_dir)
        installer = DefaultModelInstaller(registry, downloads)
        jobs = installer.install("whisper-tiny")
        entry = get_catalog_entry("whisper-tiny")
        assert entry is not None
        target = model_dir / "tiny"

        # Partial completion (files not written) must not mark the model installed.
        downloads.finish(jobs[0].id)
        registry.refresh.assert_not_called()

        _write_entry_files(entry, target)
        downloads.finish(jobs[1].id)
        registry.refresh.assert_called_once()

    def test_callback_forwards_progress_after_refresh(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        downloads = FakeDownloadManager()
        registry = _make_registry(model_dir)
        installer = DefaultModelInstaller(registry, downloads)
        events: list[DownloadJob] = []
        jobs = installer.install("whisper-base", on_progress=events.append)
        entry = get_catalog_entry("whisper-base")
        assert entry is not None
        _write_entry_files(entry, model_dir / "base")

        job = downloads.finish(jobs[-1].id)

        assert events == [job]
        registry.refresh.assert_called()

    def test_failed_job_forwards_callback_without_refresh(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")
        installer = DefaultModelInstaller(registry, downloads)
        events: list[DownloadJob] = []
        jobs = installer.install("whisper-tiny", on_progress=events.append)

        job = downloads.finish(jobs[0].id, DownloadState.FAILED)

        assert events == [job]
        assert job.state == DownloadState.FAILED
        registry.refresh.assert_not_called()

    def test_phonon_nano_enqueues_each_pinned_raw_file(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        downloads = FakeDownloadManager()
        installer = DefaultModelInstaller(_make_registry(model_dir), downloads)

        jobs = installer.install("phonon-nano")

        entry = get_catalog_entry("phonon-nano")
        assert entry is not None
        assert len(jobs) == 2
        for job, file in zip(jobs, entry.files, strict=True):
            assert job.url == file.url
            assert job.checksum_sha256 == file.sha256
            assert Path(job.destination) == model_dir / "phonon-nano" / file.name

    def test_tinyasr_pack_enqueues_four_pinned_files(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        downloads = FakeDownloadManager()
        installer = DefaultModelInstaller(_make_registry(model_dir), downloads)

        jobs = installer.install("tinyasr-en-ru-uk")

        entry = get_catalog_entry("tinyasr-en-ru-uk")
        assert entry is not None
        assert len(jobs) == len(entry.files) == 4
        for job, file in zip(jobs, entry.files, strict=True):
            assert job.url == file.url
            assert job.checksum_sha256 == file.sha256
            assert Path(job.destination) == model_dir / "tinyasr-en-ru-uk" / file.name
            assert job.model_id == "tinyasr-en-ru-uk"


class TestInstallArchive:
    def test_default_archive_dir_sits_beside_models_root(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        model_dir = tmp_path / "models"
        installer = DefaultModelInstaller(_make_registry(model_dir), downloads)

        jobs = installer.install(PHONON_MODEL_ID)

        entry = get_catalog_entry(PHONON_MODEL_ID)
        assert entry is not None
        archive = entry.archive
        assert archive is not None
        assert len(jobs) == 1
        assert jobs[0].url == archive.url
        assert jobs[0].checksum_sha256 == archive.sha256
        assert jobs[0].model_id == PHONON_MODEL_ID
        assert Path(jobs[0].destination) == tmp_path / "downloads" / archive.name
        assert (tmp_path / "downloads").is_dir()
        assert (model_dir / PHONON_MODEL_ID).parent.is_dir()

    def test_unpacks_verifies_and_refreshes_on_completion(self, tmp_path: Path) -> None:
        payload = b"model payload bytes"
        digest = hashlib.sha256(payload).hexdigest()
        archive_file = MagicMock()
        archive_file.name = "synthetic.tar.zst"
        archive_file.url = "https://example.com/synthetic.tar.zst"
        archive_file.sha256 = "a" * 64
        entry = _make_entry(
            archive=archive_file,
            required_files=("weights.bin",),
            file_sha256=(("weights.bin", digest),),
            file_sizes=(("weights.bin", len(payload)),),
        )
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")

        def fake_unpack(archive: Path, destination: Path) -> int:
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "weights.bin").write_bytes(payload)
            return 1

        with patch("groundcontrol.models._installer.get_catalog_entry", return_value=entry):
            installer = DefaultModelInstaller(registry, downloads, unpack_archive=fake_unpack)
            events: list[DownloadJob] = []
            jobs = installer.install("synthetic-model", on_progress=events.append)
            archive_path = Path(jobs[0].destination)
            archive_path.write_bytes(b"archive")
            job = downloads.finish(jobs[0].id)

        assert job.state == DownloadState.COMPLETED
        assert events == [job]
        assert (tmp_path / "models" / "synthetic" / "weights.bin").read_bytes() == payload
        assert not archive_path.exists()
        registry.refresh.assert_called_once()

    def test_custom_archive_dir_is_used(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        archive_dir = tmp_path / "custom-archives"
        installer = DefaultModelInstaller(
            _make_registry(tmp_path / "models"), downloads, archive_dir=archive_dir
        )
        jobs = installer.install(PHONON_MODEL_ID)
        assert Path(jobs[0].destination).parent == archive_dir

    def test_phonon_one_micro_uses_pinned_archive_and_profile_directory(
        self, tmp_path: Path
    ) -> None:
        downloads = FakeDownloadManager()
        model_dir = tmp_path / "models"
        installer = DefaultModelInstaller(_make_registry(model_dir), downloads)

        jobs = installer.install("phonon-1-micro")

        entry = get_catalog_entry("phonon-1-micro")
        assert entry is not None and entry.archive is not None
        assert len(jobs) == 1
        assert jobs[0].url == entry.archive.url
        assert jobs[0].checksum_sha256 == entry.archive.sha256
        assert entry.dir_name == "model_v18_mlx_hybrid4_quint5"
        assert (model_dir / entry.dir_name).parent.is_dir()

    def test_unpack_failure_marks_job_failed(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")
        events: list[DownloadJob] = []

        def bad_unpack(archive: Path, destination: Path) -> int:
            raise ModelError("corrupt archive")

        installer = DefaultModelInstaller(
            registry, downloads, unpack_archive=bad_unpack, archive_dir=tmp_path / "downloads"
        )
        jobs = installer.install(PHONON_MODEL_ID, on_progress=events.append)
        Path(jobs[0].destination).write_bytes(b"broken")
        job = downloads.finish(jobs[0].id)

        assert job.state == DownloadState.FAILED
        assert job.error_message == "corrupt archive"
        assert events == [job]
        registry.refresh.assert_not_called()

    def test_verification_failure_marks_job_failed(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")
        entry = _make_entry(
            archive=get_catalog_entry(PHONON_MODEL_ID).archive,  # type: ignore[union-attr]
            required_files=("weights.bin",),
            file_sha256=(("weights.bin", "0" * 64),),
            file_sizes=(("weights.bin", 4),),
        )

        def wrong_unpack(archive: Path, destination: Path) -> int:
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "weights.bin").write_bytes(b"data")
            return 1

        with patch("groundcontrol.models._installer.get_catalog_entry", return_value=entry):
            installer = DefaultModelInstaller(registry, downloads, unpack_archive=wrong_unpack)
            jobs = installer.install("synthetic-model")
            Path(jobs[0].destination).write_bytes(b"archive")
            job = downloads.finish(jobs[0].id)

        assert job.state == DownloadState.FAILED
        assert job.error_message is not None
        assert "checksum" in job.error_message
        registry.refresh.assert_not_called()

    def test_completion_skips_unpack_when_already_installed(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")
        unpacker = MagicMock(return_value=0)
        installer = DefaultModelInstaller(
            registry, downloads, unpack_archive=unpacker, archive_dir=tmp_path / "downloads"
        )
        jobs = installer.install(PHONON_MODEL_ID)
        entry = get_catalog_entry(PHONON_MODEL_ID)
        assert entry is not None
        target = tmp_path / "models" / PHONON_MODEL_ID
        _write_entry_files(entry, target)
        Path(jobs[0].destination).write_bytes(b"archive")

        job = downloads.finish(jobs[0].id)

        assert job.state == DownloadState.COMPLETED
        unpacker.assert_not_called()
        registry.refresh.assert_not_called()

    def test_refresh_failure_is_logged_not_raised(self, tmp_path: Path) -> None:
        downloads = FakeDownloadManager()
        registry = _make_registry(tmp_path / "models")
        registry.refresh.side_effect = RuntimeError("disk hiccup")
        installer = DefaultModelInstaller(
            registry,
            downloads,
            unpack_archive=lambda a, d: 1,
            archive_dir=tmp_path / "downloads",
        )
        jobs = installer.install(PHONON_MODEL_ID)
        Path(jobs[0].destination).write_bytes(b"archive")

        with patch("groundcontrol.models._installer._verify_unpacked"):
            job = downloads.finish(jobs[0].id)

        assert job.state == DownloadState.COMPLETED
        registry.refresh.assert_called_once()
