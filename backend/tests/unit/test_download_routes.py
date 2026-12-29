"""Unit tests for download API routes (Task 5.2)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from groundcontrol.downloads._types import DownloadJob, DownloadState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    """Build a minimal FastAPI app with only the downloads router."""
    from fastapi import FastAPI

    from groundcontrol.api.routes.downloads import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _make_job(
    job_id: str = "job-1",
    url: str = "http://example.com/model.bin",
    destination: str = "/tmp/model.bin",
    filename: str = "model.bin",
    state: DownloadState = DownloadState.PENDING,
    total_bytes: int = 0,
    downloaded_bytes: int = 0,
    error_message: str | None = None,
    model_id: str | None = None,
) -> DownloadJob:
    return DownloadJob(
        id=job_id,
        url=url,
        destination=destination,
        filename=filename,
        state=state,
        total_bytes=total_bytes,
        downloaded_bytes=downloaded_bytes,
        error_message=error_message,
        model_id=model_id,
    )


def _make_mock_manager(jobs: list[DownloadJob] | None = None) -> MagicMock:
    mgr = MagicMock()
    mgr.list_jobs.return_value = jobs or []
    mgr.get_job.return_value = None
    return mgr


# ---------------------------------------------------------------------------
# POST /api/downloads/start
# ---------------------------------------------------------------------------


class TestStartDownload:
    def test_valid_request_returns_202(self) -> None:
        job = _make_job()
        mock_mgr = _make_mock_manager()
        mock_mgr.enqueue.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post(
                "/api/downloads/start",
                json={"url": "http://example.com/model.bin", "destination": "/tmp/model.bin"},
            )

        assert response.status_code == 202

    def test_response_contains_job_id(self) -> None:
        job = _make_job(job_id="abc-123")
        mock_mgr = _make_mock_manager()
        mock_mgr.enqueue.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post(
                "/api/downloads/start",
                json={"url": "http://example.com/model.bin", "destination": "/tmp/model.bin"},
            )

        assert response.json()["id"] == "abc-123"

    def test_enqueue_called_with_correct_url(self) -> None:
        job = _make_job()
        mock_mgr = _make_mock_manager()
        mock_mgr.enqueue.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            client.post(
                "/api/downloads/start",
                json={"url": "http://example.com/model.bin", "destination": "/tmp/model.bin"},
            )

        call_kwargs = mock_mgr.enqueue.call_args.kwargs
        assert call_kwargs["url"] == "http://example.com/model.bin"

    def test_optional_fields_forwarded(self) -> None:
        job = _make_job(model_id="whisper-tiny")
        mock_mgr = _make_mock_manager()
        mock_mgr.enqueue.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            client.post(
                "/api/downloads/start",
                json={
                    "url": "http://example.com/model.bin",
                    "destination": "/tmp/model.bin",
                    "filename": "my-model.bin",
                    "checksum_sha256": "abc123",
                    "model_id": "whisper-tiny",
                },
            )

        call_kwargs = mock_mgr.enqueue.call_args.kwargs
        assert call_kwargs["filename"] == "my-model.bin"
        assert call_kwargs["checksum_sha256"] == "abc123"
        assert call_kwargs["model_id"] == "whisper-tiny"

    def test_missing_required_field_returns_422(self) -> None:
        client = _make_client()

        response = client.post("/api/downloads/start", json={"url": "http://example.com/m.bin"})

        assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/downloads
# ---------------------------------------------------------------------------


class TestListDownloads:
    def test_returns_200(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads")

        assert response.status_code == 200

    def test_empty_list_returns_empty_array(self) -> None:
        mock_mgr = _make_mock_manager(jobs=[])
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads")

        assert response.json() == []

    def test_jobs_returned_in_list(self) -> None:
        jobs = [_make_job("j1"), _make_job("j2")]
        mock_mgr = _make_mock_manager(jobs=jobs)
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads")

        ids = {j["id"] for j in response.json()}
        assert ids == {"j1", "j2"}


# ---------------------------------------------------------------------------
# GET /api/downloads/{job_id}
# ---------------------------------------------------------------------------


class TestGetDownload:
    def test_known_job_returns_200(self) -> None:
        job = _make_job("job-1")
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads/job-1")

        assert response.status_code == 200
        assert response.json()["id"] == "job-1"

    def test_unknown_job_returns_404(self) -> None:
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = None
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads/nonexistent")

        assert response.status_code == 404

    def test_response_includes_state(self) -> None:
        job = _make_job(state=DownloadState.DOWNLOADING)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.get("/api/downloads/job-1")

        assert response.json()["state"] == "downloading"


# ---------------------------------------------------------------------------
# POST /api/downloads/{job_id}/pause
# ---------------------------------------------------------------------------


class TestPauseDownload:
    def test_successful_pause_returns_200(self) -> None:
        job = _make_job(state=DownloadState.PAUSED)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post("/api/downloads/job-1/pause")

        assert response.status_code == 200

    def test_conflict_returns_409(self) -> None:
        from groundcontrol.downloads._types import DownloadError

        mock_mgr = _make_mock_manager()
        mock_mgr.pause.side_effect = DownloadError("Cannot pause")
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post("/api/downloads/job-1/pause")

        assert response.status_code == 409

    def test_pause_called_with_job_id(self) -> None:
        job = _make_job(state=DownloadState.PAUSED)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            client.post("/api/downloads/my-job/pause")

        mock_mgr.pause.assert_called_once_with("my-job")


# ---------------------------------------------------------------------------
# POST /api/downloads/{job_id}/resume
# ---------------------------------------------------------------------------


class TestResumeDownload:
    def test_successful_resume_returns_200(self) -> None:
        job = _make_job(state=DownloadState.DOWNLOADING)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post("/api/downloads/job-1/resume")

        assert response.status_code == 200

    def test_conflict_returns_409(self) -> None:
        from groundcontrol.downloads._types import DownloadError

        mock_mgr = _make_mock_manager()
        mock_mgr.resume.side_effect = DownloadError("Cannot resume")
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.post("/api/downloads/job-1/resume")

        assert response.status_code == 409

    def test_resume_called_with_job_id(self) -> None:
        job = _make_job(state=DownloadState.DOWNLOADING)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            client.post("/api/downloads/my-job/resume")

        mock_mgr.resume.assert_called_once_with("my-job")


# ---------------------------------------------------------------------------
# DELETE /api/downloads/{job_id}
# ---------------------------------------------------------------------------


class TestCancelDownload:
    def test_known_job_returns_200(self) -> None:
        job = _make_job(state=DownloadState.CANCELLED)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.delete("/api/downloads/job-1")

        assert response.status_code == 200

    def test_unknown_job_returns_404(self) -> None:
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = None
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.delete("/api/downloads/nonexistent")

        assert response.status_code == 404

    def test_cancel_conflict_returns_409(self) -> None:
        from groundcontrol.downloads._types import DownloadError

        job = _make_job(state=DownloadState.DOWNLOADING)
        mock_mgr = _make_mock_manager()
        # get_job returns the job on first call, then returns it again after cancel
        mock_mgr.get_job.return_value = job
        mock_mgr.cancel.side_effect = DownloadError("Cannot cancel")
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.delete("/api/downloads/job-1")

        assert response.status_code == 409

    def test_cancel_called_with_job_id(self) -> None:
        job = _make_job(state=DownloadState.CANCELLED)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            client.delete("/api/downloads/my-job")

        mock_mgr.cancel.assert_called_once_with("my-job")

    def test_response_contains_cancelled_state(self) -> None:
        job = _make_job(state=DownloadState.CANCELLED)
        mock_mgr = _make_mock_manager()
        mock_mgr.get_job.return_value = job
        client = _make_client()

        with patch(
            "groundcontrol.api.routes.downloads.get_download_manager", return_value=mock_mgr
        ):
            response = client.delete("/api/downloads/job-1")

        assert response.json()["state"] == "cancelled"
