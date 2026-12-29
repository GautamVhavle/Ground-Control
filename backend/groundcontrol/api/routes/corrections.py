"""Local Polish (on-device correction model) status and test endpoints."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from groundcontrol.config.settings import get_settings
from groundcontrol.corrections import GENERAL_LLM_MODE_IDS, get_correction_runtime

router = APIRouter(prefix="/corrections", tags=["corrections"])


class CorrectionStatusResponse(BaseModel):
    """Current Local Polish state for the dashboard and Transformations page."""

    enabled: bool
    model_id: str | None = None
    model_name: str | None = None
    installed: bool = False
    ready: bool = False
    size_bytes: int = 0


class CorrectionProcessRequest(BaseModel):
    """Ad-hoc text run through the on-device correction model."""

    text: str = Field(min_length=1, max_length=20_000)
    mode_id: str = "default"


class CorrectionProcessResponse(BaseModel):
    """Result of a local correction run."""

    text: str
    mode_id: str
    latency_ms: float


def _response_model() -> CorrectionStatusResponse:
    cfg = get_settings().corrections
    runtime = get_correction_runtime()
    info = runtime.resolve_model()
    return CorrectionStatusResponse(
        enabled=cfg.enabled,
        model_id=info.id if info is not None else cfg.model_id,
        model_name=info.name if info is not None else None,
        installed=info is not None,
        ready=runtime.is_ready(),
        size_bytes=info.size_bytes if info is not None else 0,
    )


@router.get(
    "/status",
    response_model=CorrectionStatusResponse,
    summary="Local Polish status",
)
async def correction_status() -> CorrectionStatusResponse:
    """Return whether Local Polish is enabled and which model is installed/loaded."""
    return _response_model()


@router.post(
    "/process",
    response_model=CorrectionProcessResponse,
    summary="Run a local correction",
)
async def process_text(body: CorrectionProcessRequest) -> CorrectionProcessResponse:
    """Run text through the on-device correction model for a selected mode."""
    cfg = get_settings()
    if not cfg.corrections.enabled:
        raise HTTPException(status_code=409, detail="Smart Corrections is turned off")
    if body.mode_id in GENERAL_LLM_MODE_IDS:
        raise HTTPException(
            status_code=422,
            detail="Ask AI and Voice Agent use the general LLM, not Local Polish",
        )
    runtime = get_correction_runtime()
    if runtime.resolve_model() is None:
        raise HTTPException(
            status_code=409,
            detail="No Local Polish model is downloaded. Download one on the Models page.",
        )
    mode = next((m for m in cfg.llm.modes if m.id == body.mode_id), None)
    if mode is None:
        raise HTTPException(status_code=404, detail=f"Mode {body.mode_id!r} not found")

    started = time.perf_counter()
    result = await asyncio.to_thread(
        runtime.correct,
        body.text,
        mode_id=mode.id,
        mode_prompt=mode.prompt_template,
        allow_load=True,
    )
    if result is None:
        raise HTTPException(
            status_code=503,
            detail="Local correction is unavailable right now. Try again or check the model.",
        )
    return CorrectionProcessResponse(
        text=result,
        mode_id=mode.id,
        latency_ms=round((time.perf_counter() - started) * 1000, 1),
    )
