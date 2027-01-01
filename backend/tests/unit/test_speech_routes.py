"""Unit tests for speech API routes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from fastapi.testclient import TestClient

from groundcontrol.models import ModelInfo, ModelType
from groundcontrol.speech import ModelLoadBusyError, ModelWarmupCoordinator
from groundcontrol.speech._types import ModelMetadata, SpeechError

if TYPE_CHECKING:
    from collections.abc import Iterator

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _RouteEngine:
    """Forwards to whichever engine the test patched into the speech routes module."""

    def __getattr__(self, name: str) -> Any:
        from groundcontrol.api.routes import speech as speech_route

        return getattr(speech_route.get_speech_engine(), name)


def _registry_with(*infos: ModelInfo) -> MagicMock:
    """Return a registry double that resolves only the given models."""
    by_id = {info.id: info for info in infos}
    registry = MagicMock()
    registry.get_model.side_effect = by_id.get
    return registry


def _installed(model_id: str, *, installed: bool = True) -> ModelInfo:
    return ModelInfo(
        id=model_id,
        name=model_id,
        model_type=ModelType.WHISPER,
        path="/tmp/m",
        is_installed=installed,
    )


@pytest.fixture(autouse=True)
def _fake_registry() -> Iterator[None]:
    """Resolve the standard speech ids as installed so route tests never touch the disk."""
    registry = _registry_with(
        *(_installed(f"whisper-{size}") for size in ("tiny", "base", "small")),
        _installed("phonon-2"),
    )
    with patch("groundcontrol.api.routes.speech.get_model_registry", return_value=registry):
        yield


def _make_client(
    coordinator: ModelWarmupCoordinator | None = None, with_coordinator: bool = True
) -> TestClient:
    """Build a minimal FastAPI app with only the speech router."""
    from fastapi import FastAPI

    from groundcontrol.api.routes.speech import router

    app = FastAPI()
    # Attach a no-op broadcast so route code doesn't crash when it tries to send WS events.
    app.state.broadcast_ws_message = lambda _msg: None
    if with_coordinator:
        app.state.model_coordinator = coordinator or ModelWarmupCoordinator(
            engine=_RouteEngine(),  # type: ignore[arg-type]
            publish=lambda _type, _payload: None,
        )
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _make_engine(
    is_loaded: bool = False,
    is_loading: bool = False,
    model_size: str = "base",
    device: str = "cpu",
    compute_type: str = "int8",
    languages: list[str] | None = None,
    engine_name: str = "whisper",
) -> MagicMock:
    engine = MagicMock()
    engine.is_loaded.return_value = is_loaded
    type(engine).is_loading = PropertyMock(return_value=is_loading)
    if is_loaded:
        engine.metadata.return_value = ModelMetadata(
            model_size=model_size,
            device=device,
            compute_type=compute_type,
            supported_languages=languages or ["en", "de"],
            model_id=f"whisper-{model_size}" if engine_name == "whisper" else model_size,
            engine=engine_name,
            display_name=f"Display {model_size}",
        )
    engine.languages.return_value = languages or ["en", "de", "fr"]
    return engine


# ---------------------------------------------------------------------------
# GET /api/speech/status
# ---------------------------------------------------------------------------


class TestGetSpeechStatus:
    def test_returns_200_when_not_loaded(self) -> None:
        engine = _make_engine(is_loaded=False)
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.get("/api/speech/status")

        assert response.status_code == 200
        body = response.json()
        assert body["is_loaded"] is False

    def test_returns_200_when_loaded(self) -> None:
        engine = _make_engine(is_loaded=True, model_size="small", device="cpu", compute_type="int8")
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.get("/api/speech/status")

        assert response.status_code == 200
        body = response.json()
        assert body["is_loaded"] is True
        assert body["model_size"] == "small"
        assert body["device"] == "cpu"
        assert body["compute_type"] == "int8"
        assert body["selected_language"] == "en"

    def test_reports_model_identity_fields(self) -> None:
        engine = _make_engine(is_loaded=True, model_size="small", languages=["en", "de"])
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            body = client.get("/api/speech/status").json()

        assert body["model_id"] == "whisper-small"
        assert body["engine"] == "whisper"
        assert body["display_name"] == "Display small"
        assert body["languages"] == ["en", "de"]
        assert body["fallback_from"] is None

    def test_model_size_is_null_for_non_whisper_engine(self) -> None:
        engine = _make_engine(
            is_loaded=True, model_size="phonon-2", engine_name="phonon", languages=["en"]
        )
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            body = client.get("/api/speech/status").json()

        assert body["model_size"] is None
        assert body["model_id"] == "phonon-2"
        assert body["engine"] == "phonon"

    def test_reports_fallback_from_after_fallback_load(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _load(*, model_id: str, device: str) -> None:
            if model_id == "phonon-2":
                raise SpeechError("worker missing")
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="small",
                device=device,
                compute_type="int8",
                model_id="whisper-small",
                engine="whisper",
            )

        engine.load.side_effect = _load
        coordinator = ModelWarmupCoordinator(engine=engine, publish=lambda _t, _p: None)
        coordinator.start("phonon-2", "cpu", fallback_id="whisper-small")
        assert coordinator.wait_until_ready(timeout=5)
        client = _make_client(coordinator)

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            assert client.get("/api/speech/status").json()["fallback_from"] == "phonon-2"
            client.post("/api/speech/load", json={"model_id": "whisper-small", "device": "cpu"})
            assert client.get("/api/speech/status").json()["fallback_from"] is None

    def test_model_fields_absent_when_not_loaded(self) -> None:
        engine = _make_engine(is_loaded=False)
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.get("/api/speech/status")

        body = response.json()
        assert body.get("model_size") is None
        assert body.get("device") is None
        assert body.get("compute_type") is None


# ---------------------------------------------------------------------------
# GET /api/speech/languages
# ---------------------------------------------------------------------------


class TestListLanguages:
    def test_returns_200_with_language_list(self) -> None:
        engine = _make_engine(languages=["en", "fr", "de"])
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.get("/api/speech/languages")

        assert response.status_code == 200
        langs = response.json()
        assert isinstance(langs, list)
        assert "en" in langs
        assert "fr" in langs

    def test_returns_all_languages(self) -> None:
        all_langs = ["en", "de", "fr", "es", "ja", "zh"]
        engine = _make_engine(languages=all_langs)
        client = _make_client()
        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.get("/api/speech/languages")

        assert response.json() == all_langs


# ---------------------------------------------------------------------------
# POST /api/speech/load
# ---------------------------------------------------------------------------


class TestLoadModel:
    def test_load_returns_200_on_success(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="base",
                device="cpu",
                compute_type="int8",
                supported_languages=["en"],
                engine="whisper",
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            response = client.post("/api/speech/load", json={"model_size": "base", "device": "cpu"})

        assert response.status_code == 200
        body = response.json()
        assert body["is_loaded"] is True
        assert body["model_size"] == "base"

    def test_load_unloads_existing_model_first(self) -> None:
        engine = _make_engine(is_loaded=True, model_size="tiny")

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="base",
                device="cpu",
                compute_type="int8",
                supported_languages=["en"],
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/load", json={"model_size": "base", "device": "cpu"})

        engine.unload.assert_called_once()

    def test_load_returns_503_on_speech_error(self) -> None:
        engine = _make_engine(is_loaded=False)
        engine.load.side_effect = SpeechError("faster-whisper not installed")
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            response = client.post("/api/speech/load", json={"model_size": "base"})

        assert response.status_code == 503

    def test_load_without_model_id_or_size_returns_422(self) -> None:
        engine = _make_engine(is_loaded=False)
        client = _make_client()

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.post("/api/speech/load", json={})

        assert response.status_code == 422
        engine.load.assert_not_called()

    def test_load_by_model_id(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="phonon-2",
                device="cpu",
                compute_type="int6-packed",
                supported_languages=["en"],
                model_id="phonon-2",
                engine="phonon",
                display_name="Phonon-2",
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            response = client.post("/api/speech/load", json={"model_id": "phonon-2"})

        assert response.status_code == 200
        body = response.json()
        assert body["model_id"] == "phonon-2"
        assert body["model_size"] is None
        engine.load.assert_called_once_with(model_id="phonon-2", device="auto")
        mock_persist.assert_called_once_with("phonon-2")

    def test_model_id_wins_over_legacy_model_size(self) -> None:
        engine = _make_engine(is_loaded=False)
        engine.load.side_effect = SpeechError("stop here")
        client = _make_client()

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            client.post(
                "/api/speech/load", json={"model_id": "whisper-tiny", "model_size": "small"}
            )

        engine.load.assert_called_once_with(model_id="whisper-tiny", device="auto")

    def test_load_imported_custom_model_id_without_rewriting(self) -> None:
        registry = _registry_with(_installed("my-phonon-one"))
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="my-phonon-one",
                device="cpu",
                compute_type="int6-packed",
                supported_languages=["en"],
                model_id="my-phonon-one",
                engine="phonon",
                display_name="My Phonon One",
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_model_registry", return_value=registry),
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            response = client.post("/api/speech/load", json={"model_id": "my-phonon-one"})

        assert response.status_code == 200
        engine.load.assert_called_once_with(model_id="my-phonon-one", device="auto")
        mock_persist.assert_called_once_with("my-phonon-one")

    def test_legacy_model_size_maps_to_whisper_id_and_persists_full_id(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="small", device="cpu", compute_type="int8", engine="whisper"
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            response = client.post("/api/speech/load", json={"model_size": "small"})

        assert response.status_code == 200
        engine.load.assert_called_once_with(model_id="whisper-small", device="auto")
        mock_persist.assert_called_once_with("whisper-small")

    def test_load_unknown_model_returns_404_without_unloading(self) -> None:
        engine = _make_engine(is_loaded=True, model_size="tiny")
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            response = client.post("/api/speech/load", json={"model_id": "nope"})

        assert response.status_code == 404
        assert "whisper-nope" in response.json()["detail"]
        engine.unload.assert_not_called()
        engine.load.assert_not_called()
        mock_persist.assert_not_called()

    def test_load_not_installed_model_returns_409_without_unloading(self) -> None:
        engine = _make_engine(is_loaded=True, model_size="tiny")
        client = _make_client()
        registry = _registry_with(_installed("whisper-large-v3", installed=False))

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech.get_model_registry", return_value=registry),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            response = client.post("/api/speech/load", json={"model_id": "whisper-large-v3"})

        assert response.status_code == 409
        assert "not installed" in response.json()["detail"]
        engine.unload.assert_not_called()
        engine.load.assert_not_called()
        mock_persist.assert_not_called()

    def test_load_passes_device_to_engine(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="base",
                device="cuda",
                compute_type="float16",
                supported_languages=["en"],
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/load", json={"model_size": "base", "device": "cuda"})

        engine.load.assert_called_once_with(model_id="whisper-base", device="cuda")

    def test_load_passes_registry_id_through_unchanged(self) -> None:
        """'whisper-tiny' passed as model_size should call engine.load(model_id='whisper-tiny')."""
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="tiny", device="cpu", compute_type="int8", supported_languages=["en"]
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/load", json={"model_size": "whisper-tiny"})

        engine.load.assert_called_once_with(model_id="whisper-tiny", device="auto")

    def test_load_passes_non_whisper_catalog_id_through(self) -> None:
        """'phonon-2' must not be rewritten into a Whisper id."""
        engine = _make_engine(is_loaded=False)
        engine.load.side_effect = SpeechError("not wired yet")
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/load", json={"model_id": "phonon-2"})

        engine.load.assert_called_once_with(model_id="phonon-2", device="auto")

    def test_load_returns_409_when_already_loading(self) -> None:
        """Returns 409 when a model load is already in progress."""
        engine = _make_engine(is_loaded=False, is_loading=True)
        client = _make_client()

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.post("/api/speech/load", json={"model_size": "base"})

        assert response.status_code == 409

    def test_load_persists_active_model_on_success(self) -> None:
        """active_model_id is saved to settings after a successful load."""
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="small", device="cpu", compute_type="int8", supported_languages=["en"]
            )

        engine.load.side_effect = _after_load
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            client.post("/api/speech/load", json={"model_size": "small"})

        mock_persist.assert_called_once_with("whisper-small")

    def test_load_does_not_persist_on_failure(self) -> None:
        """active_model_id is not saved when the load fails."""
        engine = _make_engine(is_loaded=False)
        engine.load.side_effect = SpeechError("model not found")
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            client.post("/api/speech/load", json={"model_size": "small"})

        mock_persist.assert_not_called()

    def test_load_publishes_loading_then_loaded_events(self) -> None:
        engine = _make_engine(is_loaded=False)

        def _after_load(**_kwargs: object) -> None:
            engine.is_loaded.return_value = True
            engine.metadata.return_value = ModelMetadata(
                model_size="tiny",
                device="cpu",
                compute_type="int8",
                supported_languages=["en"],
                model_id="whisper-tiny",
                engine="whisper",
                display_name="Whisper Tiny",
            )

        engine.load.side_effect = _after_load
        events: list[tuple[str, dict[str, Any]]] = []
        coordinator = ModelWarmupCoordinator(
            engine=engine, publish=lambda t, p: events.append((t, p))
        )
        client = _make_client(coordinator)

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/load", json={"model_size": "tiny"})

        assert [event_type for event_type, _ in events] == [
            "speech_model_loading",
            "speech_model_loaded",
        ]
        assert events[0][1] == {"model_id": "whisper-tiny"}
        loaded = dict(events[1][1])
        assert isinstance(loaded.pop("load_ms"), int)
        assert loaded == {
            "model_id": "whisper-tiny",
            "engine": "whisper",
            "display_name": "Whisper Tiny",
            "device": "cpu",
            "compute_type": "int8",
            "fallback_from": None,
        }

    def test_load_publishes_error_event_on_failure(self) -> None:
        engine = _make_engine(is_loaded=False)
        engine.load.side_effect = SpeechError("model not found")
        events: list[tuple[str, dict[str, Any]]] = []
        coordinator = ModelWarmupCoordinator(
            engine=engine, publish=lambda t, p: events.append((t, p))
        )
        client = _make_client(coordinator)

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            client.post("/api/speech/load", json={"model_size": "tiny"})

        assert events[-1] == (
            "speech_model_error",
            {"model_id": "whisper-tiny", "error": "model not found"},
        )

    def test_load_returns_503_when_coordinator_missing(self) -> None:
        engine = _make_engine(is_loaded=False)
        client = _make_client(with_coordinator=False)

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.post("/api/speech/load", json={"model_size": "base"})

        assert response.status_code == 503
        engine.load.assert_not_called()

    def test_load_returns_409_when_coordinator_is_loading(self) -> None:
        """A startup load in flight (engine flag not yet set) still blocks /speech/load."""
        from groundcontrol.speech import ModelLoadState

        engine = _make_engine(is_loaded=False)
        coordinator = MagicMock()
        coordinator.state = ModelLoadState.LOADING
        client = _make_client(coordinator)

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.post("/api/speech/load", json={"model_size": "base"})

        assert response.status_code == 409
        coordinator.load_model.assert_not_called()

    def test_status_reports_loading_while_coordinator_is_loading(self) -> None:
        from groundcontrol.speech import ModelLoadState

        engine = _make_engine(is_loaded=False, is_loading=False)
        coordinator = MagicMock()
        coordinator.state = ModelLoadState.LOADING
        client = _make_client(coordinator)

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            body = client.get("/api/speech/status").json()

        assert body["is_loaded"] is False
        assert body["is_loading"] is True


# ---------------------------------------------------------------------------
# POST /api/speech/unload
# ---------------------------------------------------------------------------


class TestUnloadModel:
    def test_unload_returns_200(self) -> None:
        engine = _make_engine(is_loaded=True)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            response = client.post("/api/speech/unload")

        assert response.status_code == 200

    def test_unload_returns_is_loaded_false(self) -> None:
        engine = _make_engine(is_loaded=True)

        def _do_unload() -> None:
            engine.is_loaded.return_value = False

        engine.unload.side_effect = _do_unload
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            response = client.post("/api/speech/unload")

        body = response.json()
        assert body["is_loaded"] is False

    def test_unload_calls_engine_unload(self) -> None:
        engine = _make_engine(is_loaded=True)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/unload")

        engine.unload.assert_called_once()

    def test_unload_when_not_loaded_is_noop(self) -> None:
        engine = _make_engine(is_loaded=False)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            response = client.post("/api/speech/unload")

        assert response.status_code == 200
        engine.unload.assert_not_called()

    def test_unload_returns_409_when_already_loading(self) -> None:
        """Returns 409 when a model load is already in progress."""
        engine = _make_engine(is_loaded=True, is_loading=True)
        client = _make_client()

        with patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine):
            response = client.post("/api/speech/unload")

        assert response.status_code == 409

    def test_unload_persists_none_on_success(self) -> None:
        """active_model_id is cleared in settings after unload."""
        engine = _make_engine(is_loaded=True)
        client = _make_client()

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model") as mock_persist,
        ):
            client.post("/api/speech/unload")

        mock_persist.assert_called_once_with(None)

    def test_unload_publishes_unloaded_event(self) -> None:
        engine = _make_engine(is_loaded=True)

        def _do_unload() -> None:
            engine.is_loaded.return_value = False

        engine.unload.side_effect = _do_unload
        events: list[tuple[str, dict[str, Any]]] = []
        coordinator = ModelWarmupCoordinator(
            engine=_RouteEngine(),  # type: ignore[arg-type]
            publish=lambda event_type, payload: events.append((event_type, payload)),
        )
        client = _make_client(coordinator)

        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch("groundcontrol.api.routes.speech._persist_active_model"),
        ):
            client.post("/api/speech/unload")

        assert events == [("speech_model_unloaded", {})]

    def test_unload_returns_409_when_coordinator_is_busy(self) -> None:
        """A load that claims the coordinator slot first makes unload answer 409."""
        coordinator = MagicMock()
        coordinator.unload_model.side_effect = ModelLoadBusyError("busy")
        client = _make_client(coordinator)

        response = client.post("/api/speech/unload")

        assert response.status_code == 409

    def test_unload_returns_503_without_coordinator(self) -> None:
        client = _make_client(with_coordinator=False)

        response = client.post("/api/speech/unload")

        assert response.status_code == 503


# ---------------------------------------------------------------------------
# language_supported
# ---------------------------------------------------------------------------

_WARNING = "Selected language is not supported by the active speech model"


@pytest.fixture
def warnings_logged() -> Iterator[list[str]]:
    """Collect formatted loguru WARNING messages for the duration of a test."""
    from loguru import logger

    records: list[str] = []
    handler_id = logger.add(
        lambda m: records.append(str(m.record["message"])), level="WARNING", format="{message}"
    )
    try:
        yield records
    finally:
        logger.remove(handler_id)


def _settings_with_language(language: str) -> MagicMock:
    settings = MagicMock()
    settings.speech.language = language
    return settings


@pytest.mark.parametrize(
    ("languages", "language", "expected"),
    [
        (["en"], "en", True),
        (["en"], "de", False),
        (["en"], "EN", True),
        (["en"], "en-US", True),
        (["EN"], "en_gb", True),
        (["en"], " de ", False),
        (["en"], "auto", True),
        (["en"], "AUTO", True),
        (["en"], "", True),
        (None, "de", True),
        ([], "de", True),
        (["en", "de"], "de", True),
        (["en-US"], "en", True),
    ],
)
def test_language_supported_matrix(
    languages: list[str] | None, language: str, expected: bool
) -> None:
    from groundcontrol.api.routes.speech import language_supported

    assert language_supported(languages, language) is expected


class TestStatusLanguageSupported:
    @staticmethod
    def _status(engine: MagicMock, language: str) -> dict[str, Any]:
        client = _make_client()
        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch(
                "groundcontrol.api.routes.speech.get_settings",
                return_value=_settings_with_language(language),
            ),
        ):
            return client.get("/api/speech/status").json()

    def test_true_when_nothing_is_loaded(self) -> None:
        body = self._status(_make_engine(is_loaded=False), "de")

        assert body["language_supported"] is True

    def test_false_when_the_model_does_not_list_the_language(self) -> None:
        engine = _make_engine(
            is_loaded=True, model_size="phonon-2", engine_name="phonon", languages=["en"]
        )

        assert self._status(engine, "de")["language_supported"] is False
        assert self._status(engine, "en")["language_supported"] is True
        assert self._status(engine, "en-US")["language_supported"] is True
        assert self._status(engine, "auto")["language_supported"] is True


class TestLanguageSupportTracker:
    @staticmethod
    def _tracker() -> Any:
        from groundcontrol.api.routes.speech import LanguageSupportTracker

        return LanguageSupportTracker(MagicMock, lambda: "en")

    def test_warns_once_per_model_and_language(self, warnings_logged: list[str]) -> None:
        tracker = self._tracker()

        assert tracker.observe("phonon-2", ["en"], "de") is False
        assert tracker.observe("phonon-2", ["en"], "de") is False
        assert tracker.observe("phonon-2", ["en"], "de-DE") is False

        assert warnings_logged == [
            f"{_WARNING} | model=phonon-2 language=de supported=[en]",
        ]

    def test_warns_again_when_the_language_or_model_changes(
        self, warnings_logged: list[str]
    ) -> None:
        tracker = self._tracker()

        tracker.observe("phonon-2", ["en"], "de")
        tracker.observe("phonon-2", ["en"], "fr")
        tracker.observe("other", ["en"], "fr")

        assert len(warnings_logged) == 3

    def test_warns_again_after_the_language_became_supported_in_between(
        self, warnings_logged: list[str]
    ) -> None:
        tracker = self._tracker()

        tracker.observe("phonon-2", ["en"], "de")
        assert tracker.observe("phonon-2", ["en"], "en") is True
        tracker.observe("phonon-2", ["en"], "de")

        assert len(warnings_logged) == 2

    def test_supported_language_never_warns(self, warnings_logged: list[str]) -> None:
        tracker = self._tracker()

        assert tracker.observe("whisper-small", None, "de") is True
        assert tracker.observe("phonon-2", ["en"], "auto") is True

        assert warnings_logged == []

    def test_refresh_warns_for_the_loaded_model(self, warnings_logged: list[str]) -> None:
        from groundcontrol.api.routes.speech import LanguageSupportTracker

        engine = _make_engine(
            is_loaded=True, model_size="phonon-2", engine_name="phonon", languages=["en"]
        )
        tracker = LanguageSupportTracker(lambda: engine, lambda: "de")

        tracker.refresh()
        tracker.refresh()

        assert len(warnings_logged) == 1
        assert "model=phonon-2 language=de" in warnings_logged[0]

    def test_refresh_without_a_loaded_model_rearms_the_warning(
        self, warnings_logged: list[str]
    ) -> None:
        from groundcontrol.api.routes.speech import LanguageSupportTracker

        loaded = _make_engine(
            is_loaded=True, model_size="phonon-2", engine_name="phonon", languages=["en"]
        )
        current = [loaded]
        tracker = LanguageSupportTracker(lambda: current[0], lambda: "de")

        tracker.refresh()
        current[0] = _make_engine(is_loaded=False)
        tracker.refresh()
        current[0] = loaded
        tracker.refresh()

        assert len(warnings_logged) == 2

    def test_refresh_never_raises(self, warnings_logged: list[str]) -> None:
        from groundcontrol.api.routes.speech import LanguageSupportTracker

        def broken() -> Any:
            raise RuntimeError("engine gone")

        LanguageSupportTracker(broken, lambda: "de").refresh()

        assert any("Could not check the speech language" in m for m in warnings_logged)

    def test_status_route_warns_through_the_app_tracker(self, warnings_logged: list[str]) -> None:
        from groundcontrol.api.routes.speech import LanguageSupportTracker

        engine = _make_engine(
            is_loaded=True, model_size="phonon-2", engine_name="phonon", languages=["en"]
        )
        client = _make_client()
        client.app.state.speech_language_tracker = LanguageSupportTracker(  # type: ignore[attr-defined]
            lambda: engine, lambda: "de"
        )
        with (
            patch("groundcontrol.api.routes.speech.get_speech_engine", return_value=engine),
            patch(
                "groundcontrol.api.routes.speech.get_settings",
                return_value=_settings_with_language("de"),
            ),
        ):
            first = client.get("/api/speech/status").json()
            client.get("/api/speech/status")

        assert first["language_supported"] is False
        assert len(warnings_logged) == 1
