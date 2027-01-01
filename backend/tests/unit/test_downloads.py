"""Unit tests for the download manager subsystem (Task 5.2)."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.downloads._types import DownloadError, DownloadJob, DownloadState

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# DownloadJob - progress property
# ---------------------------------------------------------------------------


class TestDownloadJobProgress:
    def _make_job(self, total: int = 0, downloaded: int = 0) -> DownloadJob:
        return DownloadJob(
            id="test-id",
            url="http://example.com/model.bin",
            destination="/tmp/model.bin",
            filename="model.bin",
            total_bytes=total,
            downloaded_bytes=downloaded,
        )

    def test_progress_zero_when_total_unknown(self) -> None:
        job = self._make_job(total=0, downloaded=500)
        assert job.progress == 0.0

    def test_progress_fraction(self) -> None:
        job = self._make_job(total=1000, downloaded=500)
        assert job.progress == pytest.approx(0.5)

    def test_progress_clamped_to_one(self) -> None:
        job = self._make_job(total=100, downloaded=200)
        assert job.progress == 1.0

    def test_progress_zero_at_start(self) -> None:
        job = self._make_job(total=1000, downloaded=0)
        assert job.progress == 0.0

    def test_progress_complete(self) -> None:
        job = self._make_job(total=1000, downloaded=1000)
        assert job.progress == 1.0


# ---------------------------------------------------------------------------
# DefaultDownloadManager - enqueue
# ---------------------------------------------------------------------------


class TestDownloadManagerEnqueue:
    def test_enqueue_returns_download_job(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")

        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/model.bin", destination=dest)

        assert isinstance(job, DownloadJob)
        assert job.url == "http://example.com/model.bin"
        assert job.destination == dest

    def test_enqueue_derives_filename_from_destination(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "my_model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/model.bin", destination=dest)

        assert job.filename == "my_model.bin"

    def test_enqueue_uses_explicit_filename(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(
                url="http://example.com/model.bin",
                destination=dest,
                filename="CustomName.bin",
            )

        assert job.filename == "CustomName.bin"

    def test_enqueue_job_tracked_in_list(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/model.bin", destination=dest)

        jobs = mgr.list_jobs()
        assert any(j.id == job.id for j in jobs)

    def test_enqueue_starts_thread(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread") as mock_start:
            mgr.enqueue(url="http://example.com/model.bin", destination=dest)

        mock_start.assert_called_once()


# ---------------------------------------------------------------------------
# DefaultDownloadManager - get_job / list_jobs
# ---------------------------------------------------------------------------


class TestDownloadManagerGetListJobs:
    def test_get_job_returns_none_for_unknown_id(self) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        assert mgr.get_job("nonexistent") is None

    def test_get_job_returns_job_after_enqueue(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        retrieved = mgr.get_job(job.id)
        assert retrieved is not None
        assert retrieved.id == job.id

    def test_list_jobs_empty_initially(self) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        assert mgr.list_jobs() == []

    def test_list_jobs_returns_all_enqueued(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job1 = mgr.enqueue(url="http://example.com/a.bin", destination=str(tmp_path / "a.bin"))
            job2 = mgr.enqueue(url="http://example.com/b.bin", destination=str(tmp_path / "b.bin"))

        ids = {j.id for j in mgr.list_jobs()}
        assert job1.id in ids
        assert job2.id in ids


# ---------------------------------------------------------------------------
# DefaultDownloadManager - pause
# ---------------------------------------------------------------------------


class TestDownloadManagerPause:
    def test_pause_sets_state_to_paused(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        # Manually move the job to DOWNLOADING state
        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.DOWNLOADING

        mgr.pause(job.id)

        assert mgr.get_job(job.id).state == DownloadState.PAUSED  # type: ignore[union-attr]

    def test_pause_raises_for_unknown_job(self) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        with pytest.raises(DownloadError, match="Unknown download job"):
            mgr.pause("nonexistent")

    def test_pause_raises_when_not_downloading(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        # Job starts in PENDING state - pause should fail
        with pytest.raises(DownloadError, match="Cannot pause"):
            mgr.pause(job.id)


# ---------------------------------------------------------------------------
# DefaultDownloadManager - resume
# ---------------------------------------------------------------------------


class TestDownloadManagerResume:
    def test_resume_raises_for_unknown_job(self) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        with pytest.raises(DownloadError, match="Unknown download job"):
            mgr.resume("nonexistent")

    def test_resume_raises_when_not_paused(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        with pytest.raises(DownloadError, match="Cannot resume"):
            mgr.resume(job.id)

    def test_resume_changes_state_to_downloading(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.PAUSED

        with patch.object(mgr, "_start_thread"):
            mgr.resume(job.id)

        assert mgr.get_job(job.id).state == DownloadState.DOWNLOADING  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# DefaultDownloadManager - cancel
# ---------------------------------------------------------------------------


class TestDownloadManagerCancel:
    def test_cancel_raises_for_unknown_job(self) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        mgr = DefaultDownloadManager()
        with pytest.raises(DownloadError, match="Unknown download job"):
            mgr.cancel("nonexistent")

    def test_cancel_sets_state_to_cancelled(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.DOWNLOADING

        mgr.cancel(job.id)

        assert mgr.get_job(job.id).state == DownloadState.CANCELLED  # type: ignore[union-attr]

    def test_cancel_deletes_partial_file(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = tmp_path / "model.bin"
        dest.write_bytes(b"partial data")

        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=str(dest))

        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.DOWNLOADING

        mgr.cancel(job.id)

        assert not dest.exists()

    def test_cancel_noop_when_already_cancelled(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.CANCELLED

        mgr.cancel(job.id)  # second cancel - must not raise or change state
        assert mgr.get_job(job.id).state == DownloadState.CANCELLED  # type: ignore[union-attr]

    def test_cancel_noop_when_completed(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        dest = str(tmp_path / "model.bin")
        mgr = DefaultDownloadManager()
        with patch.object(mgr, "_start_thread"):
            job = mgr.enqueue(url="http://example.com/m.bin", destination=dest)

        ctx = mgr._jobs[job.id]
        ctx.job.state = DownloadState.COMPLETED

        mgr.cancel(job.id)  # should be a no-op
        assert mgr.get_job(job.id).state == DownloadState.COMPLETED  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# DefaultDownloadManager - _verify_checksum
# ---------------------------------------------------------------------------


class TestDownloadManagerVerifyChecksum:
    def test_correct_checksum_returns_true(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        content = b"hello world"
        expected = hashlib.sha256(content).hexdigest()
        f = tmp_path / "file.bin"
        f.write_bytes(content)

        assert DefaultDownloadManager._verify_checksum(f, expected) is True

    def test_wrong_checksum_returns_false(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        content = b"hello world"
        f = tmp_path / "file.bin"
        f.write_bytes(content)

        assert DefaultDownloadManager._verify_checksum(f, "deadbeef" * 8) is False

    def test_case_insensitive_comparison(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        content = b"data"
        expected = hashlib.sha256(content).hexdigest().upper()
        f = tmp_path / "file.bin"
        f.write_bytes(content)

        assert DefaultDownloadManager._verify_checksum(f, expected) is True

    def test_missing_file_returns_false(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager

        missing = tmp_path / "nonexistent.bin"
        assert DefaultDownloadManager._verify_checksum(missing, "abc123") is False


# ---------------------------------------------------------------------------
# DefaultDownloadManager - _do_download integration (mocked httpx)
# ---------------------------------------------------------------------------


class TestDownloadManagerDoDownload:
    def _make_mock_response(
        self,
        chunks: list[bytes],
        status_code: int = 200,
        content_length: str | None = None,
    ) -> MagicMock:
        response = MagicMock()
        response.status_code = status_code
        response.headers = {}
        if content_length is not None:
            response.headers["content-length"] = content_length
        response.iter_bytes.return_value = iter(chunks)
        response.__enter__ = lambda s: s  # type: ignore[misc]
        response.__exit__ = MagicMock(return_value=False)
        return response

    def test_successful_download_sets_completed(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-1",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
        )
        ctx = _JobContext(job, None)
        ctx.job.state = DownloadState.PENDING

        chunks = [b"hello ", b"world"]
        mock_response = self._make_mock_response(chunks)

        with patch("httpx.stream", return_value=mock_response):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert ctx.job.state == DownloadState.COMPLETED
        assert dest.read_bytes() == b"hello world"

    def test_failed_http_status_sets_failed(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-2",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
        )
        ctx = _JobContext(job, None)

        mock_response = self._make_mock_response([], status_code=404)

        with patch("httpx.stream", return_value=mock_response):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert ctx.job.state == DownloadState.FAILED
        assert "404" in (ctx.job.error_message or "")

    def test_progress_callback_invoked_per_chunk(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-3",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
        )
        cb = MagicMock()
        ctx = _JobContext(job, cb)

        chunks = [b"a" * 100, b"b" * 100]
        mock_response = self._make_mock_response(chunks, content_length="200")

        with patch("httpx.stream", return_value=mock_response):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert cb.call_count >= 2

    def test_checksum_mismatch_sets_failed_and_deletes_file(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-4",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
            checksum_sha256="badhash" * 9,
        )
        ctx = _JobContext(job, None)

        chunks = [b"data"]
        mock_response = self._make_mock_response(chunks)

        with patch("httpx.stream", return_value=mock_response):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert ctx.job.state == DownloadState.FAILED
        assert not dest.exists()

    def test_size_mismatch_sets_failed_and_deletes_file(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-size",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
            total_bytes=10,
        )
        ctx = _JobContext(job, None)
        mock_response = self._make_mock_response([b"data"], content_length="4")

        with patch("httpx.stream", return_value=mock_response):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert ctx.job.state == DownloadState.FAILED
        assert "size mismatch" in (ctx.job.error_message or "")
        assert not dest.exists()

    def test_cancelled_before_start_skips_download(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-5",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
        )
        ctx = _JobContext(job, None)
        ctx.cancelled = True

        mock_stream = MagicMock()
        with patch("httpx.stream", return_value=mock_stream):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        mock_stream.__enter__.assert_not_called()

    def test_missing_httpx_sets_failed(self, tmp_path: Path) -> None:
        from groundcontrol.downloads._manager import DefaultDownloadManager, _JobContext

        dest = tmp_path / "model.bin"
        job = DownloadJob(
            id="job-6",
            url="http://example.com/model.bin",
            destination=str(dest),
            filename="model.bin",
        )
        ctx = _JobContext(job, None)

        with patch.dict("sys.modules", {"httpx": None}):
            mgr = DefaultDownloadManager()
            mgr._do_download(ctx)

        assert ctx.job.state == DownloadState.FAILED


# ---------------------------------------------------------------------------
# Singleton accessors
# ---------------------------------------------------------------------------


class TestDownloadSingleton:
    def test_get_download_manager_returns_instance(self) -> None:
        import groundcontrol.downloads as _mod
        from groundcontrol.downloads import get_download_manager
        from groundcontrol.downloads._manager import DefaultDownloadManager

        _mod._download_manager = None
        mgr = get_download_manager()
        assert isinstance(mgr, DefaultDownloadManager)

    def test_get_download_manager_returns_same_instance(self) -> None:
        import groundcontrol.downloads as _mod
        from groundcontrol.downloads import get_download_manager

        _mod._download_manager = None
        a = get_download_manager()
        b = get_download_manager()
        assert a is b

    def test_set_download_manager_replaces_singleton(self) -> None:
        import groundcontrol.downloads as _mod
        from groundcontrol.downloads import get_download_manager, set_download_manager

        mock_mgr = MagicMock()
        set_download_manager(mock_mgr)
        assert get_download_manager() is mock_mgr
        _mod._download_manager = None
