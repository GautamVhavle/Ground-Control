"""Hotkey configuration API routes.

Provides endpoints to query and update the global hotkey bindings.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field

from groundcontrol.hotkeys import HotkeyAction, HotkeyError, KeyCombination, get_hotkey_manager

router = APIRouter(prefix="/hotkeys", tags=["hotkeys"])


class HotkeyRegistrationInfo(BaseModel):
    """Current hotkey binding for a single action."""

    action: str = Field(description="Logical action name")
    combination: str | None = Field(description="Key combination string, or null if unbound")


class HotkeyListResponse(BaseModel):
    """Response body for GET /api/hotkeys."""

    registrations: list[HotkeyRegistrationInfo] = Field(description="All current hotkey bindings")


class UpdateHotkeyRequest(BaseModel):
    """Request body for PUT /api/hotkeys/{action}."""

    combination: str = Field(description="New key combination (e.g. 'ctrl+shift+space')")


class HotkeyReloadResponse(BaseModel):
    """Response body for POST /api/hotkeys/reload."""

    reloaded: bool = Field(description="True when the global hotkey listener was restarted")


@router.get(
    "",
    response_model=HotkeyListResponse,
    summary="List hotkey bindings",
    description="Return all currently registered action → key combination mappings.",
)
async def list_hotkeys() -> HotkeyListResponse:
    """Return all registered hotkey bindings."""
    manager = get_hotkey_manager()
    current = manager.list_registrations()

    registrations = [
        HotkeyRegistrationInfo(
            action=action,
            combination=combo.to_string(),
        )
        for action, combo in current.items()
    ]

    # Ensure all known actions appear even if unbound.
    registered_actions = {r.action for r in registrations}
    for action in HotkeyAction:
        if action not in registered_actions:
            registrations.append(HotkeyRegistrationInfo(action=action, combination=None))

    return HotkeyListResponse(registrations=registrations)


@router.post(
    "/reload",
    response_model=HotkeyReloadResponse,
    summary="Restart the global hotkey listener",
    description=(
        "Stop and restart the pynput listener so it re-checks macOS Accessibility trust. "
        "pynput checks trust only when its event tap is created; after the user grants "
        "Accessibility in System Settings this lets the running backend pick it up without "
        "restarting the whole app."
    ),
)
def reload_hotkeys() -> HotkeyReloadResponse:
    """Restart the global hotkey listener (registered bindings are kept)."""
    manager = get_hotkey_manager()
    try:
        manager.reload()
    except HotkeyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    logger.info("Hotkey listener reloaded via API")
    return HotkeyReloadResponse(reloaded=True)


@router.put(
    "/{action}",
    response_model=HotkeyRegistrationInfo,
    summary="Update hotkey binding",
    description="Bind a new key combination to the given action.",
)
async def update_hotkey(
    action: str, request: UpdateHotkeyRequest, http_request: Request
) -> HotkeyRegistrationInfo:
    """Bind *request.combination* to the given *action*.

    Immediately re-wires the live hotkey manager with the real recording
    callbacks and persists the new combination to the settings database so
    it survives restarts.
    """
    try:
        hotkey_action = HotkeyAction(action)
    except ValueError as exc:
        valid = ", ".join(a.value for a in HotkeyAction)
        raise HTTPException(
            status_code=422,
            detail=f"Unknown action {action!r}. Valid actions: {valid}",
        ) from exc

    try:
        combination = KeyCombination.parse(request.combination)
    except HotkeyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    manager = get_hotkey_manager()

    # Resolve the real callbacks stored on app.state by the lifespan wiring.
    # Fall back to no-ops only if the backend started without hotkey support.
    app_state = http_request.app.state
    if hotkey_action == HotkeyAction.RECORD:
        on_press = getattr(app_state, "hotkey_on_record_press", lambda: None)
        on_release = getattr(app_state, "hotkey_on_record_release", lambda: None)
    elif hotkey_action == HotkeyAction.VOICE_AGENT:
        on_press = getattr(
            app_state,
            "hotkey_on_voice_agent_press",
            getattr(app_state, "hotkey_on_record_press", lambda: None),
        )
        on_release = getattr(app_state, "hotkey_on_record_release", lambda: None)
    else:
        on_press = getattr(app_state, "hotkey_on_cancel_press", lambda: None)

        def _noop() -> None:
            pass

        on_release = _noop

    try:
        manager.register(
            action=hotkey_action,
            combination=combination,
            on_press=on_press,
            on_release=on_release,
        )
    except HotkeyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    await _persist_binding(hotkey_action, combination.to_string())
    logger.info(
        "Hotkey binding updated via API", action=hotkey_action, combination=combination.to_string()
    )
    return HotkeyRegistrationInfo(action=hotkey_action, combination=combination.to_string())


@router.delete(
    "/{action}",
    response_model=HotkeyRegistrationInfo,
    summary="Remove hotkey binding",
    description="Unregister the hotkey bound to the given action.",
)
async def remove_hotkey(action: str) -> HotkeyRegistrationInfo:
    """Remove the binding for *action* and persist the change."""
    try:
        hotkey_action = HotkeyAction(action)
    except ValueError as exc:
        valid = ", ".join(a.value for a in HotkeyAction)
        raise HTTPException(
            status_code=422,
            detail=f"Unknown action {action!r}. Valid actions: {valid}",
        ) from exc

    get_hotkey_manager().unregister(hotkey_action)

    await _persist_binding(hotkey_action, None)
    return HotkeyRegistrationInfo(action=hotkey_action, combination=None)


async def _persist_binding(action: HotkeyAction, combination: str | None) -> None:
    """Keep the persisted binding and settings snapshot in sync, including removals."""
    from groundcontrol.config import get_settings, override_settings, save_settings_to_db
    from groundcontrol.system.paths import resolve_db_path

    current = get_settings()
    fields = {
        HotkeyAction.RECORD: "record_combination",
        HotkeyAction.VOICE_AGENT: "voice_agent_combination",
        HotkeyAction.CANCEL: "cancel_combination",
    }
    field = fields[action]
    bindings = current.hotkeys.model_copy(update={field: combination})
    updated = current.model_copy(update={"hotkeys": bindings})
    try:
        await asyncio.to_thread(save_settings_to_db, updated, resolve_db_path())
    except Exception as exc:
        logger.exception("Failed to persist hotkey binding")
        raise HTTPException(status_code=500, detail="Could not save the shortcut") from exc
    override_settings(updated)
