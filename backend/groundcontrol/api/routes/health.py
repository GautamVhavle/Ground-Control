"""Health check endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from groundcontrol.api.models import HealthResponse, HealthStatus
from groundcontrol.config import SettingsDep  # noqa: TC001
from groundcontrol.service import ServiceManager, get_service_manager
from groundcontrol.speech import ModelLoadState, get_speech_engine

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health(
    request: Request,
    settings: SettingsDep,
    service_manager: Annotated[ServiceManager, Depends(get_service_manager)],
) -> HealthResponse:
    """Return service health status, version, uptime, and loaded modules.

    ``status`` stays ``ok`` while the speech model loads in the background;
    ``speech_model`` reports that separately; without a coordinator (warm-up
    setup failed) it falls back to the engine's own loaded state.
    """
    coordinator = getattr(request.app.state, "model_coordinator", None)
    if coordinator is not None:
        speech_model = coordinator.state
    elif get_speech_engine().is_loaded():
        speech_model = ModelLoadState.READY
    else:
        speech_model = ModelLoadState.IDLE
    return HealthResponse(
        status=HealthStatus.OK,
        version=settings.version,
        uptime_seconds=round(service_manager.uptime_seconds, 3),
        modules=service_manager.loaded_modules,
        speech_model=speech_model,
    )
