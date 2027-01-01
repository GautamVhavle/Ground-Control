"""System information API routes.

Exposes hardware and platform information to the frontend so the dashboard can
display GPU status, available disk space, and the current application version.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field

from groundcontrol.api.models import SystemCapabilitiesResponse

router = APIRouter(tags=["system"])


class GpuDeviceResponse(BaseModel):
    """Information about a single detected CUDA GPU."""

    index: int
    name: str
    vram_mb: float
    compute_capability: str
    driver_version: str | None
    cuda_version: str | None


class GpuInfoResponse(BaseModel):
    """GPU detection result returned by ``/api/system/info``."""

    cuda_available: bool
    has_gpu: bool
    devices: list[GpuDeviceResponse]
    error: str | None


class DiskInfoResponse(BaseModel):
    """Disk space information for the application data drive."""

    path: str
    free_mb: float
    free_gb: float
    total_gb: float
    used_percent: float


class ProcessStatsResponse(BaseModel):
    """Resource usage for the backend process."""

    pid: int
    memory_mb: float
    cpu_percent: float


class PlatformInfoResponse(BaseModel):
    """Host platform details."""

    os_name: str
    os_version: str
    os_build: str
    architecture: str
    processor: str
    cpu_count: int
    total_ram_gb: float
    hostname: str
    python_version: str


class PermissionsResponse(BaseModel):
    """Privacy permission status for macOS (all fields ``None`` off macOS)."""

    platform: str
    accessibility: bool | None
    input_monitoring: bool | None = None
    hotkey_listener_active: bool | None = None
    native_hotkeys: bool = False
    post_events: bool | None = None
    screen_recording: bool | None
    microphone: bool | None


class SystemInfoResponse(BaseModel):
    """Full system information response."""

    app_version: str
    gpu: GpuInfoResponse
    disk: DiskInfoResponse
    process: ProcessStatsResponse
    platform: PlatformInfoResponse


class SimulationRequest(BaseModel):
    """Offline end-to-end dictation test request."""

    text: str = Field(min_length=1, max_length=500)
    paste: bool = False
    polish: bool = True
    mode_id: str = "default"
    publish: bool = False


class ClipboardRestoreResponse(BaseModel):
    """Result of acknowledging a deferred native paste."""

    restored: bool


def _get_process_stats() -> ProcessStatsResponse:
    """Collect memory and CPU usage for the current backend process.

    Windows uses the ``GetProcessMemoryInfo`` API via ctypes; macOS and other
    platforms use psutil (already a backend dependency).
    """
    pid = os.getpid()
    memory_mb = 0.0
    cpu_percent = 0.0

    if sys.platform != "win32":
        try:
            import psutil

            process = psutil.Process(pid)
            memory_mb = process.memory_info().rss / (1024 * 1024)
            cpu_percent = process.cpu_percent(interval=None)
        except Exception as exc:
            logger.debug("Could not read process stats via psutil", error=str(exc))
        return ProcessStatsResponse(
            pid=pid,
            memory_mb=round(memory_mb, 1),
            cpu_percent=round(cpu_percent, 1),
        )

    try:
        import ctypes
        import ctypes.wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):  # noqa: N801
            """Win32 PROCESS_MEMORY_COUNTERS structure."""

            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        psapi = ctypes.windll.psapi  # type: ignore[union-attr]
        kernel32 = ctypes.windll.kernel32  # type: ignore[union-attr]

        handle = kernel32.GetCurrentProcess()
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            memory_mb = counters.WorkingSetSize / (1024 * 1024)
    except Exception as exc:
        logger.debug("Could not read process memory stats", error=str(exc))

    return ProcessStatsResponse(
        pid=pid,
        memory_mb=round(memory_mb, 1),
        cpu_percent=round(cpu_percent, 1),
    )


def _total_ram_gb() -> float:
    """Return total physical RAM in GB (Win32 API on Windows, psutil elsewhere)."""
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[union-attr]
            mem_status = ctypes.c_ulonglong(0)
            kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(mem_status))
            return mem_status.value / (1024 * 1024)  # KB → GB
        except Exception as exc:
            logger.debug("Could not read total RAM via Win32", error=str(exc))
    try:
        import psutil

        return psutil.virtual_memory().total / (1024**3)
    except Exception as exc:
        logger.debug("Could not read total RAM via psutil", error=str(exc))
        return 0.0


def _processor_name() -> str:
    """Return a human-readable CPU name (Apple Silicon brand string on macOS)."""
    if sys.platform == "darwin":
        try:
            result = subprocess.run(  # fixed system tool, no user input
                ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Could not read macOS CPU brand string", error=str(exc))
    return platform.processor()


def _get_platform_info() -> PlatformInfoResponse:
    """Collect host platform details using stdlib modules and psutil."""
    system = platform.system()
    os_version = platform.version()
    os_build = ""
    if system == "Windows":
        os_build = platform.win32_ver()[1]
    elif system == "Darwin":
        os_version = platform.mac_ver()[0] or platform.release()
        os_build = platform.release()
        system = "macOS"

    return PlatformInfoResponse(
        os_name=system,
        os_version=os_version,
        os_build=os_build,
        architecture=platform.machine(),
        processor=_processor_name(),
        cpu_count=os.cpu_count() or 1,
        total_ram_gb=round(_total_ram_gb(), 1),
        hostname=platform.node(),
        python_version=platform.python_version(),
    )


@router.get(
    "/system/permissions",
    response_model=PermissionsResponse,
    summary="macOS privacy permission status",
)
def get_system_permissions() -> PermissionsResponse:
    """Report sidecar grants and listener health. The native app checks the microphone."""
    if sys.platform != "darwin":
        platform_name = "windows" if sys.platform == "win32" else sys.platform
        return PermissionsResponse(
            platform=platform_name,
            accessibility=None,
            screen_recording=None,
            microphone=None,
        )
    from groundcontrol.hotkeys import get_hotkey_manager
    from groundcontrol.system._permissions_macos import (
        accessibility_trusted,
        input_monitoring_allowed,
        post_events_allowed,
        screen_recording_allowed,
    )

    return PermissionsResponse(
        platform="macos",
        accessibility=accessibility_trusted(),
        input_monitoring=input_monitoring_allowed(),
        post_events=post_events_allowed(),
        native_hotkeys=os.environ.get("GROUNDCONTROL_NATIVE_HOTKEYS") == "1",
        hotkey_listener_active=get_hotkey_manager().listener_active,
        screen_recording=screen_recording_allowed(),
        microphone=None,
    )


@router.post(
    "/clipboard/restore",
    response_model=ClipboardRestoreResponse,
    summary="Restore the clipboard after a deferred native paste",
)
async def restore_clipboard_after_paste() -> ClipboardRestoreResponse:
    """Restore the pending snapshot after the Tauri shell posts Command+V."""
    import asyncio

    from groundcontrol.system.clipboard import restore_deferred_clipboard

    restored = await asyncio.to_thread(restore_deferred_clipboard)
    return ClipboardRestoreResponse(restored=restored)


@router.get(
    "/system/info",
    response_model=SystemInfoResponse,
    summary="System hardware and application information",
)
def get_system_info() -> SystemInfoResponse:
    """Return GPU capabilities, disk space, process stats, and platform info.

    GPU detection is cached for the process lifetime; disk and process stats
    are read on every call.
    """
    from groundcontrol.config.settings import get_settings
    from groundcontrol.system.disk import check_free_space
    from groundcontrol.system.gpu import detect_gpu
    from groundcontrol.system.paths import resolve_local_appdata_dir

    settings = get_settings()
    gpu_info = detect_gpu()
    disk_info = check_free_space(resolve_local_appdata_dir())

    gpu_devices = [
        GpuDeviceResponse(
            index=d.index,
            name=d.name,
            vram_mb=round(d.vram_mb, 1),
            compute_capability=d.compute_capability_str,
            driver_version=d.driver_version,
            cuda_version=d.cuda_version,
        )
        for d in gpu_info.devices
    ]

    return SystemInfoResponse(
        app_version=settings.version,
        gpu=GpuInfoResponse(
            cuda_available=gpu_info.cuda_available,
            has_gpu=gpu_info.has_gpu,
            devices=gpu_devices,
            error=gpu_info.error,
        ),
        disk=DiskInfoResponse(
            path=str(Path(disk_info.path).anchor),
            free_mb=round(disk_info.free_mb, 1),
            free_gb=round(disk_info.free_gb, 2),
            total_gb=round(disk_info.total_bytes / (1024**3), 2),
            used_percent=round(disk_info.used_percent, 1),
        ),
        process=_get_process_stats(),
        platform=_get_platform_info(),
    )


@router.get(
    "/system/capabilities",
    response_model=SystemCapabilitiesResponse,
    summary="Model compatibility capabilities",
    description=(
        "Return the operating system, architecture, RAM, free disk space, GPU and "
        "worker availability used to judge which models this PC can run."
    ),
)
def get_system_capabilities() -> SystemCapabilitiesResponse:
    """Return hardware and worker capabilities used for model compatibility checks."""
    from groundcontrol.models import detect_system_profile, get_model_registry

    model_dir = get_model_registry().model_dir
    profile = detect_system_profile(Path(model_dir) if model_dir else None)
    return SystemCapabilitiesResponse(
        platform=profile.platform,
        arch=profile.arch,
        ram_total_mb=profile.ram_total_mb,
        disk_free_mb=profile.disk_free_mb,
        has_cuda_gpu=profile.has_cuda_gpu,
        gpu_name=profile.gpu_name,
        phonon_worker_available=profile.phonon_worker_available,
        tinyasr_worker_available=profile.tinyasr_worker_available,
        voice_worker_available=profile.voice_worker_available,
    )


@router.post(
    "/system/warm",
    summary="Warm loaded models after wake",
    description="Page speech and Local Polish weights back in after system sleep or a long idle period.",
)
def warm_runtime(request: Request, force: bool = True) -> dict[str, bool]:
    """Schedule an idempotent model page-in without blocking the caller."""
    from groundcontrol.config.settings import VOICE_AGENT_MODE_ID, get_settings
    from groundcontrol.runtime_warmup import get_runtime_warmup

    scheduled = get_runtime_warmup().request(force=force)
    if get_settings().llm.active_mode_id == VOICE_AGENT_MODE_ID:
        agent = getattr(request.app.state, "voice_agent", None)
        if agent is not None:
            agent.warm_up()
    return {"ok": True, "scheduled": scheduled}


@router.post("/system/simulate", summary="Run an offline dictation simulation")
async def simulate_dictation(body: SimulationRequest) -> dict[str, object]:
    """Exercise this backend's real STT, polish and paste path without microphone audio.

    This local diagnostic is disabled unless ``GROUNDCONTROL_ENABLE_SIMULATION=1`` is set. It is
    used for deterministic end-to-end verification without playing sound through speakers.
    """
    if os.environ.get("GROUNDCONTROL_ENABLE_SIMULATION") != "1":
        raise HTTPException(status_code=404, detail="Not found")
    import asyncio
    from dataclasses import asdict

    from groundcontrol.simulate import SimulationReport, _synthesize_wav, read_wav, run_simulation

    def _run() -> SimulationReport:
        with tempfile.TemporaryDirectory(prefix="ground-control-sim-") as temp_dir:
            wav = _synthesize_wav(body.text, Path(temp_dir), None)
            audio = read_wav(wav)
        return run_simulation(
            audio,
            expected_text=body.text,
            paste=body.paste,
            polish=body.polish,
            mode_id=body.mode_id,
            unload_after=False,
            reuse_loaded=True,
        )

    report = await asyncio.to_thread(_run)
    if body.publish:
        from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
        from groundcontrol.api.routes.websocket import get_connection_manager

        deferred = (
            body.paste
            and sys.platform == "darwin"
            and os.environ.get("GROUNDCONTROL_NATIVE_PASTE") == "1"
        )
        await get_connection_manager().broadcast(
            WebSocketMessage(
                type=WebSocketMessageType.TRANSCRIPTION_RESULT,
                payload={
                    "text": report.text,
                    "raw_text": report.raw_text,
                    "corrected_text": report.text if body.polish else None,
                    "language": "en",
                    "audio_duration_seconds": report.audio_seconds,
                    "speech_ratio": report.speech_ratio,
                    "model_id": report.model_id,
                    "model_name": report.model_id,
                    "engine": "phonon",
                    "stt_latency_seconds": report.stt_ms / 1000,
                    "total_latency_seconds": report.total_ms / 1000,
                    "copied_to_clipboard": report.copied,
                    "pasted": report.pasted,
                    "paste_deferred": deferred,
                    "context_summary": None,
                    "mode_id": None,
                },
            )
        )
    return asdict(report)
