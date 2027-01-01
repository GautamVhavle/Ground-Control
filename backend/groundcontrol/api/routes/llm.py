"""LLM provider API routes.

Provides endpoints for querying provider status, initialising and shutting down
the LLM singleton, toggling LLM post-processing, running ad-hoc generation,
auto-detecting available providers, and managing LLM transformations.
"""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field

from groundcontrol import __version__
from groundcontrol.api.models import (
    DetectedProvidersResponse,
    LLMGenerateRequest,
    LLMGenerateResponse,
    LLMModeCreateRequest,
    LLMModeResponse,
    LLMModesListResponse,
    LLMModeUpdateRequest,
    LLMProviderStatusResponse,
    LLMSetActiveModeRequest,
    LLMToggleRequest,
)
from groundcontrol.config.settings import (
    MAX_CUSTOM_MODES,
    VOICE_AGENT_MODE_ID,
    LLMMode,
    get_settings,
    override_settings,
)
from groundcontrol.llm import detect_available_providers, get_llm_provider
from groundcontrol.llm._types import LLMError

router = APIRouter(prefix="/llm", tags=["llm"])


class ProviderModelInfo(BaseModel):
    id: str
    name: str
    description: str = ""


class ProviderModelsRequest(BaseModel):
    provider_id: str
    api_base_url: str | None = None
    api_key: str | None = Field(default=None, repr=False)


class ProviderModelsResponse(BaseModel):
    provider_id: str
    models: list[ProviderModelInfo]


def _build_status() -> LLMProviderStatusResponse:
    """Return current LLM provider metadata without raising on uninitialised state."""
    cfg = get_settings()
    try:
        provider = get_llm_provider()
        meta = provider.metadata()
    except Exception:
        return LLMProviderStatusResponse(
            provider_id=cfg.llm.provider,
            display_name=cfg.llm.provider,
            is_local=True,
            model_id=None,
            model_name=None,
            is_available=False,
            llm_enabled=cfg.llm.enabled,
        )
    return LLMProviderStatusResponse(
        provider_id=meta.provider_id,
        display_name=meta.display_name,
        is_local=meta.is_local,
        model_id=meta.model_id,
        model_name=meta.model_name,
        is_available=meta.is_available,
        llm_enabled=cfg.llm.enabled,
    )


@router.get(
    "/status",
    response_model=LLMProviderStatusResponse,
    summary="LLM provider status",
    description="Returns the current LLM provider metadata and enabled state.",
)
async def get_llm_status() -> LLMProviderStatusResponse:
    """Return the current LLM provider status."""
    return _build_status()


@router.post(
    "/initialize",
    response_model=LLMProviderStatusResponse,
    summary="Initialise LLM provider",
    description="Acquire resources for the LLM provider (load model, verify connectivity, etc.).",
)
async def initialize_llm() -> LLMProviderStatusResponse:
    """Initialise the LLM provider singleton."""
    try:
        provider = get_llm_provider()
        await asyncio.to_thread(provider.initialize)
        logger.info("LLM provider initialised via API")
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _build_status()


@router.post(
    "/shutdown",
    response_model=LLMProviderStatusResponse,
    summary="Shut down LLM provider",
    description="Release all resources held by the LLM provider.",
)
async def shutdown_llm() -> LLMProviderStatusResponse:
    """Shut down the LLM provider singleton."""
    try:
        provider = get_llm_provider()
        await asyncio.to_thread(provider.shutdown)
        logger.info("LLM provider shut down via API")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return _build_status()


@router.post(
    "/toggle",
    response_model=LLMProviderStatusResponse,
    summary="Toggle LLM post-processing",
    description=(
        "Enable or disable LLM post-processing.  "
        "Changing this setting resets the pipeline singleton so the next run picks up the new state."
    ),
)
async def toggle_llm(body: LLMToggleRequest) -> LLMProviderStatusResponse:
    """Enable or disable LLM post-processing and rebuild the pipeline."""
    from groundcontrol.pipeline import set_pipeline

    cfg = get_settings()
    # Rebuild settings with the new enabled value by creating an updated copy.
    updated_llm = cfg.llm.model_copy(update={"enabled": body.enabled})
    updated_cfg = cfg.model_copy(update={"llm": updated_llm})
    override_settings(updated_cfg)

    # Force pipeline rebuild on next get_pipeline() call.
    set_pipeline(None)

    logger.info("LLM post-processing toggled", enabled=body.enabled)
    return _build_status()


@router.get(
    "/providers",
    response_model=DetectedProvidersResponse,
    summary="Detect available providers",
    description="Probe all known LLM providers and return their availability status.",
)
async def list_providers() -> DetectedProvidersResponse:
    """Return auto-detected provider availability."""
    availability = await asyncio.to_thread(detect_available_providers)
    return DetectedProvidersResponse(providers=availability)


@router.post(
    "/generate",
    response_model=LLMGenerateResponse,
    summary="Ad-hoc LLM generation",
    description="Run an ad-hoc generation request against the active LLM provider.",
)
async def generate(body: LLMGenerateRequest) -> LLMGenerateResponse:
    """Generate text using the active LLM provider."""
    try:
        provider = get_llm_provider()
        text = await asyncio.to_thread(
            provider.generate,
            body.prompt,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
        )
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return LLMGenerateResponse(text=text)


@router.post(
    "/provider-models",
    response_model=ProviderModelsResponse,
    summary="List models exposed by an AI provider",
)
async def list_provider_models(body: ProviderModelsRequest) -> ProviderModelsResponse:
    """Fetch the provider's live model list without changing active settings."""
    import httpx

    from groundcontrol.llm._http_providers import _openai_api_root

    cfg = get_settings().llm
    provider_id = body.provider_id
    base = (body.api_base_url or "").rstrip("/")
    api_key = (body.api_key if body.api_key is not None else (cfg.api_key or "")).strip()
    data: object = {}

    if provider_id == "opencode_go":
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail="OpenCode Go: enter your Go API key before fetching models.",
            )
        url = "https://opencode.ai/inference/go/v1/models"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": f"GroundControl/{__version__}",
        }
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                usage = await client.get(
                    "https://opencode.ai/inference/go/v1/usage", headers=headers
                )
                if usage.status_code in {401, 403}:
                    raise HTTPException(
                        status_code=401,
                        detail=(
                            "OpenCode Go rejected the API key. Use your personal or "
                            "service-account key from opencode.ai/console/go#api."
                        ),
                    )
                usage.raise_for_status()
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                data = response.json()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail=f"Could not fetch provider models: {exc}"
            ) from exc
    elif provider_id == "anthropic":
        root = base or "https://api.anthropic.com"
        url = f"{root}/v1/models?limit=1000"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    elif provider_id == "ollama":
        root = base or "http://localhost:11434"
        url = f"{root}/api/tags"
        headers = {}
    else:
        root = base or cfg.api_base_url or ""
        url = f"{_openai_api_root(root)}/models"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    if provider_id != "opencode_go":
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail=f"Could not fetch provider models: {exc}"
            ) from exc

    raw_models = data.get("data") if isinstance(data, dict) else None
    if raw_models is None and isinstance(data, dict):
        raw_models = data.get("models")
    models: list[ProviderModelInfo] = []
    for item in raw_models or []:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or item.get("name") or "")
        if not model_id or item.get("type") not in (None, "chat", "language"):
            continue
        display = str(item.get("name") or item.get("display_name") or model_id)
        description = str(item.get("description") or "")
        models.append(ProviderModelInfo(id=model_id, name=display, description=description))
    models.sort(key=lambda model: model.name.lower())
    return ProviderModelsResponse(provider_id=provider_id, models=models[:500])


# ---------------------------------------------------------------------------
# Mode helpers
# ---------------------------------------------------------------------------


def _mode_to_response(mode: LLMMode, active_mode_id: str) -> LLMModeResponse:
    """Convert an :class:`LLMMode` to its API response shape."""
    return LLMModeResponse(
        id=mode.id,
        name=mode.name,
        emoji=mode.emoji,
        prompt_template=mode.prompt_template,
        is_builtin=mode.is_builtin,
        is_favourite=mode.is_favourite,
        is_pinned=mode.is_pinned,
        sort_order=mode.sort_order,
        is_active=mode.id == active_mode_id,
    )


def _sorted_modes(modes: list[LLMMode]) -> list[LLMMode]:
    """Return modes ordered: favourites first, then by sort_order, then by name."""
    return sorted(modes, key=lambda m: (not m.is_favourite, m.sort_order, m.name))


def _save_modes(modes: list[LLMMode], active_mode_id: str | None = None) -> None:
    """Persist updated modes (and optionally active_mode_id) back to settings."""
    cfg = get_settings()
    updates: dict[str, object] = {"modes": modes}
    if active_mode_id is not None:
        updates["active_mode_id"] = active_mode_id
    updated_llm = cfg.llm.model_copy(update=updates)
    updated_cfg = cfg.model_copy(update={"llm": updated_llm})
    override_settings(updated_cfg)

    from groundcontrol.pipeline import set_pipeline

    set_pipeline(None)  # Force pipeline rebuild to pick up new active mode prompt


def _sync_polish_runtime_for_mode(mode_id: str, *, warm: bool = True) -> None:
    """Release or warm the local rewrite model based on the selected mode."""
    from groundcontrol.config.settings import get_settings

    cfg = get_settings()
    if not cfg.corrections.enabled:
        return
    from groundcontrol.corrections import get_correction_runtime

    runtime = get_correction_runtime()
    if mode_id in {"ask_ai", "voice_agent"}:
        # These modes use the general LLM instead of Local Polish.
        runtime.reset()
        return
    if not warm:
        # Hotkey-driven dictation prioritises audio capture. The pipeline warms a cold
        # model in the background after returning the first transcript immediately.
        return
    if runtime.resolve_model() is None:
        return
    import threading

    threading.Thread(
        target=runtime.warm_up,
        daemon=True,
        name=f"polish-warm-{mode_id}",
    ).start()


# ---------------------------------------------------------------------------
# Mode endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/modes",
    response_model=LLMModesListResponse,
    summary="List all LLM modes",
    description="Return all built-in and custom modes, ordered for display.",
)
async def list_modes() -> LLMModesListResponse:
    """Return all LLM modes with display ordering applied."""
    cfg = get_settings()
    ordered = _sorted_modes(cfg.llm.modes)
    return LLMModesListResponse(
        modes=[_mode_to_response(m, cfg.llm.active_mode_id) for m in ordered],
        active_mode_id=cfg.llm.active_mode_id,
    )


@router.post(
    "/modes",
    response_model=LLMModeResponse,
    summary="Create a custom LLM mode",
    description=(
        f"Create a new custom mode. Maximum {MAX_CUSTOM_MODES} custom modes allowed. "
        "The prompt_template must contain the {{text}} placeholder."
    ),
)
async def create_mode(body: LLMModeCreateRequest) -> LLMModeResponse:
    """Create a new custom LLM mode."""
    if "{text}" not in body.prompt_template:
        raise HTTPException(
            status_code=422,
            detail="prompt_template must contain the {text} placeholder",
        )

    cfg = get_settings()
    custom_count = sum(1 for m in cfg.llm.modes if not m.is_builtin)
    if custom_count >= MAX_CUSTOM_MODES:
        raise HTTPException(
            status_code=409,
            detail=f"Maximum of {MAX_CUSTOM_MODES} custom modes already reached",
        )

    new_mode = LLMMode(
        id=f"custom_{uuid.uuid4().hex[:8]}",
        name=body.name,
        emoji=body.emoji,
        prompt_template=body.prompt_template,
        is_builtin=False,
        sort_order=max((m.sort_order for m in cfg.llm.modes), default=0) + 1,
    )
    updated_modes = [*list(cfg.llm.modes), new_mode]
    _save_modes(updated_modes)

    logger.info("Custom LLM mode created", mode_id=new_mode.id, name=new_mode.name)
    return _mode_to_response(new_mode, cfg.llm.active_mode_id)


@router.patch(
    "/modes/{mode_id}",
    response_model=LLMModeResponse,
    summary="Update an LLM mode",
    description=(
        "Update name, emoji, prompt, favourite, or pin state of a mode. "
        "Built-in modes can have their prompts edited but cannot be deleted."
    ),
)
async def update_mode(mode_id: str, body: LLMModeUpdateRequest) -> LLMModeResponse:
    """Update properties of an existing mode."""
    cfg = get_settings()
    modes = list(cfg.llm.modes)
    idx = next((i for i, m in enumerate(modes) if m.id == mode_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail=f"Mode '{mode_id}' not found")

    mode = modes[idx]
    patch: dict[str, object] = {}

    if body.name is not None:
        patch["name"] = body.name
    if body.emoji is not None:
        patch["emoji"] = body.emoji
    if body.prompt_template is not None:
        if mode_id == VOICE_AGENT_MODE_ID:
            raise HTTPException(
                status_code=422,
                detail="Edit the Voice Agent system prompt in its settings",
            )
        if "{text}" not in body.prompt_template:
            raise HTTPException(
                status_code=422,
                detail="prompt_template must contain the {text} placeholder",
            )
        patch["prompt_template"] = body.prompt_template
    if body.is_favourite is not None:
        patch["is_favourite"] = body.is_favourite
    if body.is_pinned is not None:
        patch["is_pinned"] = body.is_pinned
    if body.sort_order is not None:
        patch["sort_order"] = body.sort_order

    modes[idx] = mode.model_copy(update=patch)
    _save_modes(modes)

    logger.info("LLM mode updated", mode_id=mode_id, patch=list(patch.keys()))
    return _mode_to_response(modes[idx], cfg.llm.active_mode_id)


@router.delete(
    "/modes/{mode_id}",
    status_code=204,
    summary="Delete a custom LLM mode",
    description="Delete a custom mode. Built-in modes cannot be deleted.",
)
async def delete_mode(mode_id: str) -> None:
    """Delete a custom mode by ID."""
    cfg = get_settings()
    mode = next((m for m in cfg.llm.modes if m.id == mode_id), None)
    if mode is None:
        raise HTTPException(status_code=404, detail=f"Mode '{mode_id}' not found")
    if mode.is_builtin:
        raise HTTPException(status_code=403, detail="Built-in modes cannot be deleted")

    updated_modes = [m for m in cfg.llm.modes if m.id != mode_id]

    # If the deleted mode was active, fall back to 'default'.
    new_active = cfg.llm.active_mode_id
    if new_active == mode_id:
        new_active = "default"

    _save_modes(updated_modes, active_mode_id=new_active)
    if new_active != cfg.llm.active_mode_id:
        _sync_polish_runtime_for_mode(new_active)
    logger.info("Custom LLM mode deleted", mode_id=mode_id)


@router.post(
    "/modes/active",
    response_model=LLMModesListResponse,
    summary="Set the active LLM mode",
    description="Set which mode is used for every transcription pipeline run.",
)
async def set_active_mode(
    body: LLMSetActiveModeRequest, request: Request, warm: bool = True
) -> LLMModesListResponse:
    """Activate the specified mode for all future pipeline runs."""
    cfg = get_settings()
    was_voice_agent = cfg.llm.active_mode_id == VOICE_AGENT_MODE_ID
    if not any(m.id == body.mode_id for m in cfg.llm.modes):
        raise HTTPException(status_code=404, detail=f"Mode '{body.mode_id}' not found")
    if body.mode_id == VOICE_AGENT_MODE_ID:
        if not cfg.llm.enabled:
            raise HTTPException(
                status_code=409,
                detail="Enable an LLM in AI Provider before activating Voice Agent",
            )
        from groundcontrol.voice import kokoro_model_available

        if not kokoro_model_available():
            raise HTTPException(
                status_code=409,
                detail="Download the Kokoro-82M voice model in Models before activating Voice Agent",
            )

    _save_modes(list(cfg.llm.modes), active_mode_id=body.mode_id)
    _sync_polish_runtime_for_mode(body.mode_id, warm=warm)
    logger.info("Active LLM mode changed", mode_id=body.mode_id)
    if body.mode_id == VOICE_AGENT_MODE_ID:
        agent = getattr(request.app.state, "voice_agent", None)
        if agent is not None:
            # Load the voice now so the first answer does not wait for it.
            agent.warm_up()
    elif was_voice_agent:
        agent = getattr(request.app.state, "voice_agent", None)
        if agent is not None:
            # Leaving Voice Agent must stop any answer already in progress.
            agent.interrupt("mode_changed")

    updated_cfg = get_settings()
    ordered = _sorted_modes(updated_cfg.llm.modes)
    return LLMModesListResponse(
        modes=[_mode_to_response(m, updated_cfg.llm.active_mode_id) for m in ordered],
        active_mode_id=updated_cfg.llm.active_mode_id,
    )


@router.post(
    "/modes/{mode_id}/favourite",
    response_model=LLMModeResponse,
    summary="Toggle favourite on a mode",
    description="Toggle the favourite flag. Favourite modes appear at the top of the LLM page.",
)
async def toggle_favourite(mode_id: str) -> LLMModeResponse:
    """Toggle the is_favourite flag for the specified mode."""
    cfg = get_settings()
    modes = list(cfg.llm.modes)
    idx = next((i for i, m in enumerate(modes) if m.id == mode_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail=f"Mode '{mode_id}' not found")

    modes[idx] = modes[idx].model_copy(update={"is_favourite": not modes[idx].is_favourite})
    _save_modes(modes)

    logger.info("LLM mode favourite toggled", mode_id=mode_id, is_favourite=modes[idx].is_favourite)
    return _mode_to_response(modes[idx], cfg.llm.active_mode_id)


@router.post(
    "/modes/{mode_id}/pin",
    response_model=LLMModeResponse,
    summary="Toggle dashboard pin on a mode",
    description="Toggle the is_pinned flag. Pinned modes appear as quick-action cards on the Dashboard.",
)
async def toggle_pin(mode_id: str) -> LLMModeResponse:
    """Toggle the is_pinned flag for the specified mode."""
    cfg = get_settings()
    modes = list(cfg.llm.modes)
    idx = next((i for i, m in enumerate(modes) if m.id == mode_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail=f"Mode '{mode_id}' not found")

    modes[idx] = modes[idx].model_copy(update={"is_pinned": not modes[idx].is_pinned})
    _save_modes(modes)

    logger.info("LLM mode pin toggled", mode_id=mode_id, is_pinned=modes[idx].is_pinned)
    return _mode_to_response(modes[idx], cfg.llm.active_mode_id)
