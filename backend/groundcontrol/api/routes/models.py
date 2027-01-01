"""Model registry API routes.

Provides endpoints to list available models with their compatibility for this
PC, import local files, query storage usage, delete installed models and start
on-demand downloads for the model the user chose.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from loguru import logger

from groundcontrol.api.models import (
    EngineInfoResponse,
    ImportModelRequest,
    ModelCompatibilityResponse,
    ModelDownloadResponse,
    ModelInfoResponse,
)
from groundcontrol.api.routes.downloads import make_progress_callback
from groundcontrol.models import (
    CompatibilityLevel,
    ModelCompatibility,
    ModelError,
    ModelInfo,
    ModelType,
    SystemProfile,
    check_compatibility,
    detect_system_profile,
    get_catalog_entry,
    get_model_installer,
    get_model_registry,
    list_engines,
)

router = APIRouter(prefix="/models", tags=["models"])


def _compat_response(compat: ModelCompatibility | None) -> ModelCompatibilityResponse | None:
    """Convert a compatibility result to its API response model."""
    if compat is None:
        return None
    return ModelCompatibilityResponse(
        level=str(compat.level),
        summary=compat.summary,
        reasons=list(compat.reasons),
    )


def _info_to_response(
    info: ModelInfo, compatibility: ModelCompatibility | None = None
) -> ModelInfoResponse:
    """Convert a :class:`ModelInfo` to its API response model."""
    return ModelInfoResponse(
        id=info.id,
        name=info.name,
        model_type=info.model_type,
        path=info.path,
        size_bytes=info.size_bytes,
        is_installed=info.is_installed,
        is_active=info.is_active,
        description=info.description,
        tags=info.tags,
        download_url=info.download_url,
        engine=info.engine,
        provider=info.provider,
        languages=info.languages,
        is_default=info.is_default,
        compatibility=_compat_response(compatibility),
    )


def _profile_for(registry: object) -> SystemProfile:
    """Probe this PC, checking free space on the registry's model volume."""
    model_dir = getattr(registry, "model_dir", None)
    path = Path(model_dir) if isinstance(model_dir, str) and model_dir else None
    return detect_system_profile(path)


def _compatibility_for(info: ModelInfo, profile: SystemProfile) -> ModelCompatibility | None:
    """Return the compatibility of *info* with *profile*, or ``None`` off-catalog."""
    entry = get_catalog_entry(info.id)
    if entry is None:
        return None
    return check_compatibility(entry, profile)


@router.get(
    "",
    response_model=list[ModelInfoResponse],
    summary="List models",
    description=(
        "Return all models in the registry with their compatibility for this PC, "
        "optionally filtered."
    ),
)
async def list_models(
    installed_only: bool = False,
    model_type: str | None = None,
) -> list[ModelInfoResponse]:
    """Return all registered models."""
    registry = get_model_registry()
    type_filter: ModelType | None = None
    if model_type is not None:
        try:
            type_filter = ModelType(model_type)
        except ValueError as exc:
            valid = ", ".join(t.value for t in ModelType)
            raise HTTPException(
                status_code=422,
                detail=f"Unknown model_type {model_type!r}. Valid values: {valid}",
            ) from exc

    models = registry.list_models(installed_only=installed_only, model_type=type_filter)
    has_catalog_model = any(get_catalog_entry(m.id) is not None for m in models)
    profile = _profile_for(registry) if has_catalog_model else None
    return [
        _info_to_response(info, None if profile is None else _compatibility_for(info, profile))
        for info in models
    ]


@router.get(
    "/disk-usage",
    summary="Disk usage",
    description="Return bytes consumed by all installed models and the model directory path.",
)
def disk_usage() -> dict[str, int | str]:
    """Return disk usage and model directory path."""
    registry = get_model_registry()
    return {"used_bytes": registry.disk_usage(), "model_dir": registry.model_dir}


@router.get(
    "/engines",
    response_model=list[EngineInfoResponse],
    summary="List model engines",
    description="Return every local inference runtime, its supported formats and availability.",
)
def list_model_engines() -> list[EngineInfoResponse]:
    """Return the runtime capabilities shown in the model import and catalog views."""
    return [
        EngineInfoResponse(
            id=engine.id,
            name=engine.name,
            provider=engine.provider,
            runtime=engine.runtime,
            accelerators=list(engine.accelerators),
            hardware=engine.hardware,
            description=engine.description,
            model_types=list(engine.model_types),
            formats=list(engine.formats),
            source_kind=engine.source_kind,
            importable=engine.importable,
            downloadable=engine.downloadable,
            requires_worker=engine.requires_worker,
            available=engine.available,
        )
        for engine in list_engines()
    ]


@router.get(
    "/{model_id}",
    response_model=ModelInfoResponse,
    summary="Get model",
    description="Return the details of a specific model, including its compatibility for this PC.",
)
async def get_model(model_id: str) -> ModelInfoResponse:
    """Return the model with *model_id*."""
    registry = get_model_registry()
    info = registry.get_model(model_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id!r} not found")
    compatibility = (
        _compatibility_for(info, _profile_for(registry))
        if get_catalog_entry(info.id) is not None
        else None
    )
    return _info_to_response(info, compatibility)


@router.post(
    "/import",
    response_model=ModelInfoResponse,
    summary="Import a local model file",
    description=(
        "Copy a local model file into the managed model directory, validate it, "
        "and register it in the catalog."
    ),
    status_code=201,
)
def import_model(request: ImportModelRequest) -> ModelInfoResponse:
    """Import and register the model at *request.source_path*."""
    requested_type: ModelType | None = None
    if request.model_type:
        try:
            requested_type = ModelType(request.model_type)
        except ValueError as exc:
            valid = ", ".join(model_type.value for model_type in ModelType)
            raise HTTPException(
                status_code=422,
                detail=f"Unknown model_type {request.model_type!r}. Valid values: {valid}",
            ) from exc
    try:
        registry = get_model_registry()
        if request.engine is None and requested_type is None and request.name is None:
            info = registry.import_model(
                source_path=request.source_path,
                model_id=request.model_id,
            )
        else:
            info = registry.import_model(
                source_path=request.source_path,
                model_id=request.model_id,
                engine=request.engine,
                model_type=requested_type,
                name=request.name,
            )
    except ModelError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    logger.info("Model imported via API", model_id=info.id)
    return _info_to_response(info)


@router.delete(
    "/{model_id}",
    status_code=204,
    summary="Delete a model",
    description=(
        "Remove a downloaded or imported model from disk. Downloaded catalog models "
        "stay in the catalog and can be downloaded again later."
    ),
)
def delete_model(model_id: str, request: Request) -> None:
    """Delete the model with *model_id*."""
    registry = get_model_registry()
    info = registry.get_model(model_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id!r} not found")

    try:
        registry.delete_model(model_id)
    except ModelError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if info.model_type == ModelType.CORRECTION:
        from groundcontrol.corrections import reset_correction_runtime

        reset_correction_runtime()
    elif info.model_type == ModelType.VOICE:
        # Voice Agent cannot remain active without Kokoro. Fall back immediately
        # instead of leaving a saved mode that can only fail on the next shortcut.
        from groundcontrol.config import override_settings, save_settings_to_db
        from groundcontrol.config.settings import VOICE_AGENT_MODE_ID, get_settings
        from groundcontrol.pipeline import set_pipeline
        from groundcontrol.system.paths import resolve_db_path

        current = get_settings()
        if current.llm.active_mode_id == VOICE_AGENT_MODE_ID:
            updated_llm = current.llm.model_copy(update={"active_mode_id": "default"})
            updated = current.model_copy(update={"llm": updated_llm})
            override_settings(updated)
            save_settings_to_db(updated, resolve_db_path())
            set_pipeline(None)
        agent = getattr(request.app.state, "voice_agent", None)
        if agent is not None:
            agent.interrupt("voice_model_deleted")

    logger.info("Model deleted via API", model_id=model_id)


@router.post(
    "/{model_id}/download",
    response_model=ModelDownloadResponse,
    summary="Download a model",
    description=(
        "Start downloading only the chosen catalog model. Returns 409 if the model is "
        "already installed or not compatible with this PC, 400 if it has no download "
        "source, and 404 if the model ID is not in the registry."
    ),
    status_code=202,
)
async def download_model(model_id: str, request: Request) -> ModelDownloadResponse:
    """Start downloading the model with *model_id*."""
    registry = get_model_registry()
    info = registry.get_model(model_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id!r} not found")
    if info.is_installed:
        raise HTTPException(status_code=409, detail=f"Model {model_id!r} is already installed")

    entry = get_catalog_entry(model_id)
    if entry is None or not (entry.files or entry.archive is not None):
        raise HTTPException(status_code=400, detail=f"Model {model_id!r} has no download source")

    compatibility = check_compatibility(entry, _profile_for(registry))
    if compatibility.level == CompatibilityLevel.UNSUPPORTED:
        reasons = " ".join(compatibility.reasons)
        raise HTTPException(
            status_code=409,
            detail=f"Model {model_id!r} is not compatible with this PC. {reasons}".strip(),
        )

    on_progress = make_progress_callback(request, f"model-{model_id}")
    try:
        jobs = get_model_installer().install(model_id, on_progress=on_progress)
    except ModelError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    logger.info(
        "Model download started",
        model_id=model_id,
        jobs=len(jobs),
    )
    return ModelDownloadResponse(
        model_id=model_id,
        job_ids=[job.id for job in jobs],
        state=str(jobs[0].state) if jobs else "pending",
    )


@router.post(
    "/refresh",
    summary="Refresh model registry",
    description="Re-scan the model directory and update installed status for all entries.",
)
def refresh_models() -> dict[str, str]:
    """Trigger a registry refresh scan."""
    get_model_registry().refresh()
    return {"status": "refreshed"}
