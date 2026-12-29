"""Unit tests for model registry API routes (including compatibility and downloads)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from groundcontrol.downloads._types import DownloadJob, DownloadState
from groundcontrol.models._types import ModelError, ModelInfo, ModelType

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    """Build a minimal FastAPI app with only the models router."""
    from fastapi import FastAPI

    from groundcontrol.api.routes.models import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _make_model_info(
    id_: str = "test-model",
    name: str = "Test Model",
    model_type: ModelType = ModelType.GGUF,
    path: str = "/tmp/test.gguf",
    size_bytes: int = 1000,
    is_installed: bool = True,
) -> ModelInfo:
    return ModelInfo(
        id=id_,
        name=name,
        model_type=model_type,
        path=path,
        size_bytes=size_bytes,
        is_installed=is_installed,
    )


def _make_mock_registry(models: list[ModelInfo] | None = None) -> MagicMock:
    reg = MagicMock()
    reg.list_models.return_value = models or []
    reg.get_model.return_value = None
    reg.disk_usage.return_value = 0
    reg.model_dir = "/tmp/models"
    return reg


def _compatible_profile() -> Any:
    from groundcontrol.models._compatibility import SystemProfile

    return SystemProfile(
        platform="darwin",
        arch="arm64",
        ram_total_mb=16_384,
        disk_free_mb=50_000,
        phonon_worker_available=True,
        voice_worker_available=True,
    )


def _make_download_job(
    model_id: str = "whisper-tiny",
    url: str = "https://example.com/model.bin",
) -> DownloadJob:
    return DownloadJob(
        id="test-job-id",
        url=url,
        destination="/tmp/models/tiny/model.bin",
        filename=f"{model_id}.bin",
        model_id=model_id,
        state=DownloadState.PENDING,
    )


def _make_mock_installer(jobs: list[DownloadJob] | None = None) -> MagicMock:
    installer = MagicMock()
    installer.install.return_value = jobs if jobs is not None else [_make_download_job()]
    return installer


# ---------------------------------------------------------------------------
# GET /api/models
# ---------------------------------------------------------------------------


class TestListModels:
    def test_returns_200(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models")

        assert response.status_code == 200

    def test_empty_registry_returns_empty_list(self) -> None:
        mock_reg = _make_mock_registry(models=[])
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models")

        assert response.json() == []

    def test_models_returned_in_response(self) -> None:
        models = [_make_model_info("m1"), _make_model_info("m2")]
        mock_reg = _make_mock_registry(models=models)
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models")

        ids = {m["id"] for m in response.json()}
        assert ids == {"m1", "m2"}

    def test_speech_fields_included(self) -> None:
        info = _make_model_info("phonon-2", model_type=ModelType.PHONON)
        info.engine = "phonon"
        info.languages = ["en"]
        info.is_default = True
        mock_reg = _make_mock_registry(models=[info, _make_model_info("m2")])
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
        ):
            body = {m["id"]: m for m in client.get("/api/models").json()}

        assert (body["phonon-2"]["engine"], body["phonon-2"]["languages"]) == ("phonon", ["en"])
        assert body["phonon-2"]["is_default"] is True
        assert (body["m2"]["engine"], body["m2"]["languages"], body["m2"]["is_default"]) == (
            "",
            None,
            False,
        )

    def test_catalog_models_include_compatibility(self) -> None:
        models = [_make_model_info("whisper-tiny", is_installed=False), _make_model_info("m2")]
        mock_reg = _make_mock_registry(models=models)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
        ):
            body = {m["id"]: m for m in client.get("/api/models").json()}

        assert body["whisper-tiny"]["compatibility"] == {
            "level": "compatible",
            "summary": "Compatible - runs on this PC",
            "reasons": [],
        }
        assert body["m2"]["compatibility"] is None

    def test_unsupported_compatibility_reasons_reported(self) -> None:
        info = _make_model_info("phonon-2", model_type=ModelType.PHONON, is_installed=False)
        mock_reg = _make_mock_registry(models=[info])
        client = _make_client()

        profile = _compatible_profile()
        profile = type(profile)(
            platform="linux",
            arch="x64",
            ram_total_mb=16_384,
            disk_free_mb=50_000,
            phonon_worker_available=False,
            voice_worker_available=False,
        )
        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch("groundcontrol.api.routes.models.detect_system_profile", return_value=profile),
        ):
            compat = client.get("/api/models").json()[0]["compatibility"]

        assert compat["level"] == "unsupported"
        assert compat["summary"] == "Not compatible with this PC"
        assert any("operating system" in reason for reason in compat["reasons"])

    def test_installed_only_filter_forwarded(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            client.get("/api/models?installed_only=true")

        mock_reg.list_models.assert_called_once_with(installed_only=True, model_type=None)

    def test_model_type_filter_forwarded(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            client.get("/api/models?model_type=whisper")

        mock_reg.list_models.assert_called_once_with(
            installed_only=False, model_type=ModelType.WHISPER
        )

    def test_invalid_model_type_returns_422(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models?model_type=invalid")

        assert response.status_code == 422

    def test_probe_skipped_when_no_catalog_models(self) -> None:
        mock_reg = _make_mock_registry(models=[_make_model_info("m1")])
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch("groundcontrol.api.routes.models.detect_system_profile") as probe,
        ):
            client.get("/api/models")

        probe.assert_not_called()


# ---------------------------------------------------------------------------
# GET /api/models/disk-usage
# ---------------------------------------------------------------------------


class TestDiskUsage:
    def test_returns_200_with_used_bytes(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.disk_usage.return_value = 1024
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models/disk-usage")

        assert response.status_code == 200
        assert response.json()["used_bytes"] == 1024
        assert response.json()["model_dir"] == "/tmp/models"

    def test_zero_when_no_models_installed(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.disk_usage.return_value = 0
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models/disk-usage")

        assert response.json()["used_bytes"] == 0


# ---------------------------------------------------------------------------
# GET /api/models/{model_id}
# ---------------------------------------------------------------------------


class TestGetModel:
    def test_known_model_returns_200(self) -> None:
        info = _make_model_info("whisper-base")
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
        ):
            response = client.get("/api/models/whisper-base")

        assert response.status_code == 200
        assert response.json()["id"] == "whisper-base"
        assert response.json()["compatibility"]["level"] == "compatible"

    def test_unknown_model_returns_404(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = None
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models/nonexistent")

        assert response.status_code == 404

    def test_response_includes_is_installed(self) -> None:
        info = _make_model_info(is_installed=True)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.get("/api/models/test-model")

        assert response.json()["is_installed"] is True
        assert response.json()["compatibility"] is None


# ---------------------------------------------------------------------------
# POST /api/models/{model_id}/download
# ---------------------------------------------------------------------------


class TestDownloadModel:
    def test_returns_202_with_job_ids(self) -> None:
        info = _make_model_info("whisper-tiny", is_installed=False)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        jobs = [_make_download_job(), _make_download_job()]
        jobs[1].id = "second-job"
        installer = _make_mock_installer(jobs)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
            patch("groundcontrol.api.routes.models.get_model_installer", return_value=installer),
        ):
            response = client.post("/api/models/whisper-tiny/download")

        assert response.status_code == 202
        assert response.json() == {
            "model_id": "whisper-tiny",
            "job_ids": ["test-job-id", "second-job"],
            "state": "pending",
        }

    def test_installer_called_with_progress_callback(self) -> None:
        info = _make_model_info("whisper-base", is_installed=False)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        installer = _make_mock_installer()
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
            patch("groundcontrol.api.routes.models.get_model_installer", return_value=installer),
        ):
            client.post("/api/models/whisper-base/download")

        installer.install.assert_called_once()
        args, kwargs = installer.install.call_args
        assert args == ("whisper-base",)
        assert callable(kwargs["on_progress"])

    def test_unknown_model_returns_404(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = None
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post("/api/models/nonexistent/download")

        assert response.status_code == 404

    def test_already_installed_returns_409(self) -> None:
        info = _make_model_info("whisper-tiny", is_installed=True)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post("/api/models/whisper-tiny/download")

        assert response.status_code == 409
        assert "already installed" in response.json()["detail"]

    def test_non_catalog_model_returns_400(self) -> None:
        info = _make_model_info("test-model", is_installed=False)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post("/api/models/test-model/download")

        assert response.status_code == 400

    def test_incompatible_model_returns_409_with_reasons(self) -> None:
        info = _make_model_info("phonon-2", model_type=ModelType.PHONON, is_installed=False)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        profile = _compatible_profile()
        profile = type(profile)(
            platform="darwin",
            arch="arm64",
            ram_total_mb=16_384,
            disk_free_mb=50_000,
            phonon_worker_available=False,
            voice_worker_available=True,
        )
        installer = _make_mock_installer()
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch("groundcontrol.api.routes.models.detect_system_profile", return_value=profile),
            patch("groundcontrol.api.routes.models.get_model_installer", return_value=installer),
        ):
            response = client.post("/api/models/phonon-2/download")

        assert response.status_code == 409
        assert "not compatible" in response.json()["detail"]
        assert "worker" in response.json()["detail"]
        installer.install.assert_not_called()

    def test_installer_error_returns_409(self) -> None:
        info = _make_model_info("whisper-tiny", is_installed=False)
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        installer = _make_mock_installer()
        installer.install.side_effect = ModelError("already downloading")
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg),
            patch(
                "groundcontrol.api.routes.models.detect_system_profile",
                return_value=_compatible_profile(),
            ),
            patch("groundcontrol.api.routes.models.get_model_installer", return_value=installer),
        ):
            response = client.post("/api/models/whisper-tiny/download")

        assert response.status_code == 409
        assert response.json()["detail"] == "already downloading"


# ---------------------------------------------------------------------------
# POST /api/models/import
# ---------------------------------------------------------------------------


class TestImportModel:
    def test_successful_import_returns_201(self) -> None:
        info = _make_model_info("imported-model")
        mock_reg = _make_mock_registry()
        mock_reg.import_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post(
                "/api/models/import",
                json={"source_path": "/tmp/model.gguf"},
            )

        assert response.status_code == 201

    def test_response_contains_model_id(self) -> None:
        info = _make_model_info("my-model")
        mock_reg = _make_mock_registry()
        mock_reg.import_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post(
                "/api/models/import",
                json={"source_path": "/tmp/model.gguf"},
            )

        assert response.json()["id"] == "my-model"

    def test_model_error_returns_422(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.import_model.side_effect = ModelError("does not exist")
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post(
                "/api/models/import",
                json={"source_path": "/tmp/nonexistent.gguf"},
            )

        assert response.status_code == 422

    def test_optional_model_id_forwarded(self) -> None:
        info = _make_model_info("custom-id")
        mock_reg = _make_mock_registry()
        mock_reg.import_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            client.post(
                "/api/models/import",
                json={"source_path": "/tmp/model.gguf", "model_id": "custom-id"},
            )

        mock_reg.import_model.assert_called_once_with(
            source_path="/tmp/model.gguf", model_id="custom-id"
        )

    def test_missing_source_path_returns_422(self) -> None:
        client = _make_client()

        response = client.post("/api/models/import", json={})

        assert response.status_code == 422


# ---------------------------------------------------------------------------
# DELETE /api/models/{model_id}
# ---------------------------------------------------------------------------


class TestDeleteModel:
    def test_successful_delete_returns_204(self) -> None:
        info = _make_model_info("to-delete")
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.delete("/api/models/to-delete")

        assert response.status_code == 204

    def test_unknown_model_returns_404(self) -> None:
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = None
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.delete("/api/models/nonexistent")

        assert response.status_code == 404

    def test_model_error_returns_500(self) -> None:
        info = _make_model_info("bad-model")
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        mock_reg.delete_model.side_effect = ModelError("internal failure")
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.delete("/api/models/bad-model")

        assert response.status_code == 500

    def test_delete_called_with_model_id(self) -> None:
        info = _make_model_info("my-model")
        mock_reg = _make_mock_registry()
        mock_reg.get_model.return_value = info
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            client.delete("/api/models/my-model")

        mock_reg.delete_model.assert_called_once_with("my-model")


# ---------------------------------------------------------------------------
# POST /api/models/refresh
# ---------------------------------------------------------------------------


class TestRefreshModels:
    def test_returns_200_with_status(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            response = client.post("/api/models/refresh")

        assert response.status_code == 200
        assert response.json()["status"] == "refreshed"

    def test_refresh_called_on_registry(self) -> None:
        mock_reg = _make_mock_registry()
        client = _make_client()

        with patch("groundcontrol.api.routes.models.get_model_registry", return_value=mock_reg):
            client.post("/api/models/refresh")

        mock_reg.refresh.assert_called_once()
