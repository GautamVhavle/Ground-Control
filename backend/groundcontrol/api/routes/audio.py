"""Audio device API routes.

Provides endpoints for listing available audio input devices, querying
the current system default, and running a microphone test.
"""

from __future__ import annotations

import base64
import io
import threading

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field

from groundcontrol.api.models import (
    AudioDeviceInfo,
    AudioDeviceListResponse,
    AudioOutputDeviceInfo,
    AudioOutputDeviceListResponse,
)
from groundcontrol.audio import (
    AudioError,
    get_device_manager,
    list_output_devices,
    resolve_sample_rate,
)
from groundcontrol.config.settings import get_settings
from groundcontrol.vad import effective_vad_threshold

router = APIRouter(prefix="/audio", tags=["audio"])

# ---------------------------------------------------------------------------
# Mic test state - ephemeral, not persisted
# ---------------------------------------------------------------------------

_mic_test_lock = threading.Lock()
_mic_test_active = False
_mic_test_chunks: list[np.ndarray] = []
_mic_test_sample_rate: int = 16000


@router.get(
    "/devices",
    response_model=AudioDeviceListResponse,
    summary="List audio input devices",
    description="Returns all available audio input devices and the current system default.",
)
def list_audio_devices() -> AudioDeviceListResponse:
    """Return all available audio input devices."""
    try:
        manager = get_device_manager()
        devices = manager.list_devices()
    except AudioError as exc:
        logger.error("Failed to enumerate audio devices: {}", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return AudioDeviceListResponse(
        devices=[
            AudioDeviceInfo(
                id=d.id,
                name=d.name,
                host_api=d.host_api,
                is_default=d.is_default,
                max_input_channels=d.max_input_channels,
                default_sample_rate=d.default_sample_rate,
            )
            for d in devices
        ],
        default_device_id=next((d.id for d in devices if d.is_default), None),
    )


@router.get(
    "/output-devices",
    response_model=AudioOutputDeviceListResponse,
    summary="List audio output devices",
    description="Returns all available audio output devices and the current system default.",
)
def list_audio_output_devices() -> AudioOutputDeviceListResponse:
    """Return all available audio output devices."""
    try:
        devices = list_output_devices()
    except AudioError as exc:
        logger.error("Failed to enumerate audio output devices: {}", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    default_id = next((d.id for d in devices if d.is_default), devices[0].id if devices else None)
    return AudioOutputDeviceListResponse(
        devices=[
            AudioOutputDeviceInfo(
                id=d.id,
                name=d.name,
                host_api=d.host_api,
                is_default=d.is_default,
                max_output_channels=d.max_output_channels,
                default_sample_rate=d.default_sample_rate,
            )
            for d in devices
        ],
        default_device_id=default_id,
    )


# ---------------------------------------------------------------------------
# Mic test endpoints
# ---------------------------------------------------------------------------


class MicTestStatusResponse(BaseModel):
    """Current mic test state."""

    is_active: bool = Field(description="Whether the mic test is currently running")


class MicTestAudioResponse(BaseModel):
    """Recorded mic test audio as base64-encoded WAV."""

    audio_base64: str = Field(description="Base64-encoded WAV audio data")
    duration_seconds: float = Field(description="Duration of the recorded audio in seconds")
    sample_rate: int = Field(description="Sample rate of the audio in Hz")


def _mic_test_chunk_callback(chunk: np.ndarray, sample_rate: int) -> None:
    """Accumulate audio chunks during a mic test."""
    global _mic_test_sample_rate
    with _mic_test_lock:
        if _mic_test_active:
            _mic_test_chunks.append(chunk.copy())
            _mic_test_sample_rate = sample_rate


@router.post(
    "/mic-test/start",
    response_model=MicTestStatusResponse,
    summary="Start microphone test",
    description="Begin capturing audio for mic test. Audio is temporary and not stored.",
)
def start_mic_test(request: Request) -> MicTestStatusResponse:
    """Start a temporary mic test capture."""
    global _mic_test_active

    capture = getattr(request.app.state, "capture_engine", None)
    if capture is None:
        raise HTTPException(
            status_code=503,
            detail="Audio capture not available - audio dependencies may not be installed",
        )

    if capture.is_recording():
        raise HTTPException(
            status_code=409,
            detail="Cannot start mic test while recording is active",
        )

    with _mic_test_lock:
        if _mic_test_active:
            return MicTestStatusResponse(is_active=True)
        _mic_test_chunks.clear()
        _mic_test_active = True

    cfg = get_settings()

    # Apply whisper mode gain boost during mic test too.
    effective_gain = cfg.audio.gain
    if cfg.audio.whisper_mode:
        effective_gain = min(cfg.audio.gain * 3.0, 10.0)

    # Use the device's native sample rate if it doesn't support the configured
    # one (e.g. Bluetooth headsets via WASAPI only accept 48000 Hz).
    effective_rate = resolve_sample_rate(cfg.audio.device_id, cfg.audio.sample_rate)

    try:
        capture.start(
            device_id=cfg.audio.device_id,
            sample_rate=effective_rate,
            gain=effective_gain,
        )
    except Exception as exc:
        with _mic_test_lock:
            _mic_test_active = False
        logger.error("Failed to start mic test", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    capture.register_chunk_callback(_mic_test_chunk_callback)

    # Also start VAD monitor for live activity feedback.
    vad_monitor = getattr(request.app.state, "vad_monitor", None)
    if vad_monitor is not None:
        vad_monitor.set_threshold(effective_vad_threshold(cfg))
        vad_monitor.start()

    logger.info("Mic test started")
    return MicTestStatusResponse(is_active=True)


@router.post(
    "/mic-test/stop",
    response_model=MicTestStatusResponse,
    summary="Stop microphone test",
    description="Stop the mic test capture. Audio remains in memory until retrieved or discarded.",
)
def stop_mic_test(request: Request) -> MicTestStatusResponse:
    """Stop the mic test and keep recorded audio in memory."""
    global _mic_test_active

    capture = getattr(request.app.state, "capture_engine", None)
    if capture is None:
        return MicTestStatusResponse(is_active=False)

    capture.unregister_chunk_callback(_mic_test_chunk_callback)

    vad_monitor = getattr(request.app.state, "vad_monitor", None)
    if vad_monitor is not None:
        vad_monitor.stop()

    with _mic_test_lock:
        _mic_test_active = False

    if capture.is_recording():
        capture.stop()
        capture.drain()  # Discard pipeline-facing buffer.

    logger.info("Mic test stopped")
    return MicTestStatusResponse(is_active=False)


@router.get(
    "/mic-test/audio",
    response_model=MicTestAudioResponse,
    summary="Get mic test audio",
    description="Return the most recent mic test recording as a base64-encoded WAV file.",
)
async def get_mic_test_audio() -> MicTestAudioResponse:
    """Return the recorded mic test audio as base64 WAV."""
    with _mic_test_lock:
        if not _mic_test_chunks:
            raise HTTPException(status_code=404, detail="No mic test audio available")
        audio_data = np.concatenate(_mic_test_chunks, axis=0)
        sr = _mic_test_sample_rate

    duration = len(audio_data) / sr if sr > 0 else 0.0

    # Encode as WAV.
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sr)
        # Convert float32 [-1, 1] to int16.
        int_data = (audio_data * 32767).clip(-32768, 32767).astype(np.int16)
        wf.writeframes(int_data.tobytes())

    audio_base64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return MicTestAudioResponse(
        audio_base64=audio_base64,
        duration_seconds=round(duration, 2),
        sample_rate=sr,
    )


@router.delete(
    "/mic-test/audio",
    summary="Discard mic test audio",
    description="Clear the temporary mic test recording from memory.",
)
async def discard_mic_test_audio() -> MicTestStatusResponse:
    """Discard the temporary mic test recording."""
    with _mic_test_lock:
        _mic_test_chunks.clear()
    logger.info("Mic test audio discarded")
    return MicTestStatusResponse(is_active=_mic_test_active)
