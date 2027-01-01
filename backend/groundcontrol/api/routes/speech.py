"""Speech engine API routes.

Provides endpoints for querying engine status, loading and unloading models,
and retrieving the list of supported languages.

Model loading is performed in a background thread to avoid blocking the async
event loop during the multi-second model initialisation. WebSocket events are
broadcast at each stage so the frontend can show real-time progress:

- ``speech_model_loading``  - emitted immediately when load begins
- ``speech_model_loaded``   - emitted on success with updated status
- ``speech_model_error``    - emitted on failure with the error message
- ``speech_model_unloaded`` - emitted when unload completes
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, HTTPException, Request
from loguru import logger

from groundcontrol.api.models import LoadModelRequest, SpeechEngineStatus
from groundcontrol.config.settings import get_settings
from groundcontrol.models import ENGINE_WHISPER, get_model_registry, normalize_speech_model_id
from groundcontrol.speech import (
    ModelCoordinator,
    ModelLoadBusyError,
    ModelLoadState,
    get_speech_engine,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from groundcontrol.speech import SpeechEngine

router = APIRouter(prefix="/speech", tags=["speech"])

_BUSY_DETAIL = "A model load or unload operation is already in progress"
_AUTO_LANGUAGE: Final = "auto"


def _base_language(code: str) -> str:
    """Return the lower-case primary subtag of a language code (``en-US`` becomes ``en``)."""
    return code.strip().lower().replace("_", "-").split("-")[0]


def language_supported(languages: Sequence[str] | None, language: str) -> bool:
    """Return whether a model that lists *languages* can decode the selected *language*.

    ``auto`` (or an empty language) and a model that lists no languages are always supported;
    otherwise the primary subtags are compared case-insensitively.
    """
    base = _base_language(language)
    if not languages or not base or base == _AUTO_LANGUAGE:
        return True
    return base in {_base_language(code) for code in languages}


class LanguageSupportTracker:
    """Logs one warning each time the active model and selected language stop matching."""

    def __init__(
        self, get_engine: Callable[[], SpeechEngine], get_language: Callable[[], str]
    ) -> None:
        """Create a tracker reading the engine and the selected language through getters."""
        self._get_engine = get_engine
        self._get_language = get_language
        self._lock = threading.Lock()
        self._warned: tuple[str, str] | None = None

    def observe(self, model_id: str, languages: Sequence[str] | None, language: str) -> bool:
        """Return :func:`language_supported`, warning once per unsupported (model, language)."""
        supported = language_supported(languages, language)
        key = (model_id, _base_language(language))
        with self._lock:
            if supported:
                self._warned = None
                return True
            if self._warned == key:
                return False
            self._warned = key
        logger.warning(
            "Selected language is not supported by the active speech model | "
            "model={model_id} language={language} supported=[{supported}]",
            model_id=model_id,
            language=language,
            supported=",".join(languages or ()),
        )
        return False

    def refresh(self) -> None:
        """Re-evaluate the loaded model against the current language setting.

        Called after a model load and after a language change; never raises.
        """
        try:
            engine = self._get_engine()
            if not engine.is_loaded():
                with self._lock:
                    self._warned = None
                return
            meta = engine.metadata()
            self.observe(meta.model_id, meta.supported_languages, self._get_language())
        except Exception as exc:
            logger.opt(exception=True).warning(
                "Could not check the speech language against the active model", error=str(exc)
            )


def _get_coordinator(request: Request) -> ModelCoordinator | None:
    """Return the model coordinator wired by the app lifespan, if any."""
    return getattr(request.app.state, "model_coordinator", None)


def _is_busy(request: Request) -> bool:
    """Return ``True`` while the engine or the coordinator has a load in flight."""
    coordinator = _get_coordinator(request)
    return get_speech_engine().is_loading or (
        coordinator is not None and coordinator.state is ModelLoadState.LOADING
    )


def _build_status(
    coordinator: ModelCoordinator | None = None,
    loading: bool = False,
    tracker: LanguageSupportTracker | None = None,
) -> SpeechEngineStatus:
    """Return the current engine status without raising on unloaded state.

    ``language_supported`` is ``True`` while nothing is loaded. When *tracker* is given, an
    unsupported language is also logged (once per model and language).
    """
    engine = get_speech_engine()
    if not engine.is_loaded():
        return SpeechEngineStatus(is_loaded=False, is_loading=engine.is_loading or loading)

    meta = engine.metadata()
    language = get_settings().speech.language
    supported = (
        language_supported(meta.supported_languages, language)
        if tracker is None
        else tracker.observe(meta.model_id, meta.supported_languages, language)
    )
    return SpeechEngineStatus(
        is_loaded=True,
        is_loading=False,
        model_size=meta.model_size if meta.engine == ENGINE_WHISPER else None,
        device=meta.device,
        compute_type=meta.compute_type,
        model_id=meta.model_id or None,
        engine=meta.engine or None,
        display_name=meta.display_name or None,
        languages=list(meta.supported_languages),
        selected_language=language,
        fallback_from=None if coordinator is None else coordinator.fallback_from,
        language_supported=supported,
    )


def _get_tracker(request: Request) -> LanguageSupportTracker | None:
    """Return the language tracker wired by the app lifespan, if any."""
    return getattr(request.app.state, "speech_language_tracker", None)


def _persist_active_model(model_id: str | None) -> None:
    """Persist the active speech model ID to settings so it survives restarts.

    Also marks onboarding as completed if it hasn't been already - this handles
    the edge case where the user closed the app while the model was loading during
    onboarding (the frontend never gets to call PATCH /settings to set
    onboarding_completed=true, so we do it here when the load succeeds).
    """
    try:
        from groundcontrol.config import override_settings, save_settings_to_db
        from groundcontrol.config.settings import get_settings
        from groundcontrol.system.paths import resolve_db_path

        cfg = get_settings()
        updated_speech = cfg.speech.model_copy(update={"active_model_id": model_id})

        # If a model loaded successfully and onboarding hasn't been completed yet,
        # mark it done so the app doesn't re-enter onboarding on next launch.
        updates: dict[str, object] = {"speech": updated_speech}
        if model_id is not None and not cfg.general.onboarding_completed:
            updated_general = cfg.general.model_copy(update={"onboarding_completed": True})
            updates["general"] = updated_general
            logger.info("Marking onboarding complete after first successful model load")

        updated_cfg = cfg.model_copy(update=updates)
        override_settings(updated_cfg)
        save_settings_to_db(updated_cfg, resolve_db_path())
    except Exception as exc:
        logger.warning("Could not persist active_model_id to settings", error=str(exc))


@router.get(
    "/status",
    response_model=SpeechEngineStatus,
    summary="Speech engine status",
    description="Returns whether a model is loaded and, if so, its configuration.",
)
async def get_speech_status(request: Request) -> SpeechEngineStatus:
    """Return the current speech engine status."""
    return _build_status(
        _get_coordinator(request), loading=_is_busy(request), tracker=_get_tracker(request)
    )


@router.get(
    "/languages",
    response_model=list[str],
    summary="Supported languages",
    description="Returns all ISO 639-1 language codes supported by the speech engine.",
)
async def list_languages() -> list[str]:
    """Return all supported language codes."""
    return get_speech_engine().languages()


@router.post(
    "/load",
    response_model=SpeechEngineStatus,
    summary="Load speech model",
    description=(
        "Load a speech model by registry id into memory. Replaces any currently loaded model. "
        "Returns 404 for an unknown id and 409 when the model is not installed. "
        "Loading is performed in a background thread; WebSocket events "
        "``speech_model_loading``, ``speech_model_loaded``, and ``speech_model_error`` "
        "are broadcast during the operation."
    ),
)
async def load_model(request: LoadModelRequest, http_request: Request) -> SpeechEngineStatus:
    """Load the requested speech model without blocking the event loop."""
    coordinator = _get_coordinator(http_request)
    if coordinator is None:
        raise HTTPException(status_code=503, detail="Speech engine is not initialised")
    if _is_busy(http_request):
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL)

    # Validate before loading: the coordinator unloads the current model first.
    # Imported models may use any safe registry id, so check the exact id before
    # applying the legacy bare-Whisper-size normalisation.
    registry = get_model_registry()
    model_id = request.model_id
    info = registry.get_model(model_id)
    if info is None:
        model_id = normalize_speech_model_id(request.model_id)
        info = registry.get_model(model_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id!r} not found")
    if not info.is_installed:
        raise HTTPException(status_code=409, detail=f"Model {model_id!r} is not installed")

    # Run the blocking load in a thread pool so the event loop stays responsive.
    try:
        await asyncio.to_thread(
            coordinator.load_model,
            model_id,
            request.device,
            on_loaded=lambda: _persist_active_model(model_id),
        )
    except ModelLoadBusyError as exc:
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL) from exc

    status = _build_status(coordinator, tracker=_get_tracker(http_request))
    if not status.is_loaded:
        raise HTTPException(status_code=503, detail=f"Failed to load model '{model_id}'")
    return status


@router.post(
    "/unload",
    response_model=SpeechEngineStatus,
    summary="Unload speech model",
    description="Release the currently loaded model and free memory.",
)
async def unload_model(http_request: Request) -> SpeechEngineStatus:
    """Unload the current speech model."""
    coordinator = _get_coordinator(http_request)
    if coordinator is None:
        raise HTTPException(status_code=503, detail="Speech engine is not initialised")

    try:
        await asyncio.to_thread(
            coordinator.unload_model, on_unloaded=lambda: _persist_active_model(None)
        )
    except ModelLoadBusyError as exc:
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL) from exc
    return SpeechEngineStatus(is_loaded=False)
