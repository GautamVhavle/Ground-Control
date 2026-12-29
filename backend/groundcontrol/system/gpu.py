"""GPU capability detection and CUDA availability reporting.

Enumerates CUDA-capable devices at startup and reports their capabilities so
the speech engine can automatically select the best execution provider
(CUDA vs CPU).  Degrades gracefully when CUDA DLLs are not present.

Exported symbols
----------------
GpuDevice
    Information about a single CUDA-capable GPU.
GpuInfo
    Full GPU detection result: list of devices + whether CUDA is available.
detect_gpu
    Probe CUDA availability and enumerate devices (result is cached).
refresh_gpu_info
    Clear the cached detection result.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from functools import cache
from typing import Final

from loguru import logger

_NVIDIA_SMI_TIMEOUT_SECONDS: Final = 2
_NVIDIA_SMI_COMMAND: Final = (
    "nvidia-smi",
    "--query-gpu=name,memory.total,driver_version",
    "--format=csv,noheader,nounits",
)
_BYTES_PER_MB: Final = 1024 * 1024


@dataclass(frozen=True)
class GpuDevice:
    """Information about a single CUDA-capable GPU."""

    index: int
    name: str
    vram_bytes: int
    compute_capability: tuple[int, int]
    driver_version: str | None = None
    cuda_version: str | None = None

    @property
    def vram_mb(self) -> float:
        """VRAM in megabytes."""
        return self.vram_bytes / (1024 * 1024)

    @property
    def vram_gb(self) -> float:
        """VRAM in gigabytes."""
        return self.vram_bytes / (1024 * 1024 * 1024)

    @property
    def compute_capability_str(self) -> str:
        """Compute capability as a human-readable string (e.g. ``'8.6'``)."""
        return f"{self.compute_capability[0]}.{self.compute_capability[1]}"


@dataclass(frozen=True)
class GpuInfo:
    """Full result of a GPU detection probe."""

    cuda_available: bool
    devices: list[GpuDevice] = field(default_factory=list)
    error: str | None = None

    @property
    def has_gpu(self) -> bool:
        """True when at least one CUDA-capable GPU was found."""
        return self.cuda_available and len(self.devices) > 0

    @property
    def primary(self) -> GpuDevice | None:
        """Return the first (primary) GPU, or ``None`` when none are available."""
        return self.devices[0] if self.devices else None


def _query_nvidia_smi() -> dict[int, tuple[str, int, str]]:
    """Return ``{index: (name, vram_bytes, driver_version)}`` from ``nvidia-smi``.

    Returns an empty dict when the tool is missing, times out, or fails.
    Malformed lines are skipped; indices follow the output line order.
    """
    try:
        proc = subprocess.run(  # noqa: S603 - fixed command, no user input
            _NVIDIA_SMI_COMMAND,
            capture_output=True,
            text=True,
            timeout=_NVIDIA_SMI_TIMEOUT_SECONDS,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("nvidia-smi unavailable", error=str(exc))
        return {}

    if proc.returncode != 0:
        logger.debug("nvidia-smi returned non-zero exit code", returncode=proc.returncode)
        return {}

    details: dict[int, tuple[str, int, str]] = {}
    for index, line in enumerate(proc.stdout.splitlines()):
        parts = [p.strip() for p in line.rsplit(",", 2)]
        if len(parts) != 3 or not parts[0]:
            continue
        try:
            vram_bytes = int(float(parts[1])) * _BYTES_PER_MB
        except ValueError:
            continue
        details[index] = (parts[0], vram_bytes, parts[2])
    return details


def _detect_via_ctranslate2() -> GpuInfo | None:
    """Detect CUDA devices via ctranslate2, enriched with ``nvidia-smi`` details.

    Returns ``None`` when ctranslate2 is not importable.
    """
    try:
        import ctranslate2  # type: ignore[import-untyped]

        cuda_devices = ctranslate2.get_cuda_device_count()
    except (ImportError, AttributeError):
        return None

    if cuda_devices == 0:
        return GpuInfo(cuda_available=False)

    smi = _query_nvidia_smi()
    devices: list[GpuDevice] = []
    for i in range(cuda_devices):
        name, vram_bytes, driver_version = smi.get(i, (f"CUDA Device {i}", 0, ""))
        devices.append(
            GpuDevice(
                index=i,
                name=name,
                vram_bytes=vram_bytes,
                compute_capability=(0, 0),
                driver_version=driver_version or None,
            )
        )
    return GpuInfo(cuda_available=True, devices=devices)


def _detect_fallback() -> GpuInfo:
    """Fallback: assume no GPU when ctranslate2 is not present."""
    return GpuInfo(cuda_available=False, error="No CUDA detection library available")


@cache
def _detect_gpu_uncached() -> GpuInfo:
    """Run the detection probe once; memoised by ``functools.cache``."""
    # CUDA is unavailable on macOS. Avoid importing CTranslate2 there: its native probe takes
    # roughly 1.7 s on Apple Silicon and holds the GIL long enough to delay the first WebSocket.
    if sys.platform == "darwin":
        result = GpuInfo(cuda_available=False, error="CUDA is not available on macOS")
        logger.info("No GPU available - using CPU inference", reason=result.error)
        return result
    try:
        result = _detect_via_ctranslate2()
        source = "ctranslate2"
        if result is None:
            result = _detect_fallback()
            source = "fallback"

        if result.has_gpu:
            logger.info(
                "GPU detected",
                source=source,
                count=len(result.devices),
                primary=result.primary.name if result.primary else None,
            )
        else:
            reason = result.error or "no CUDA-capable GPU found"
            logger.info("No GPU available - using CPU inference", reason=reason)

        return result

    except Exception as exc:
        logger.opt(exception=True).warning("GPU detection failed unexpectedly", error=str(exc))
        return GpuInfo(cuda_available=False, error=str(exc))


def detect_gpu() -> GpuInfo:
    """Return the cached :class:`GpuInfo`, probing on first call.

    Detection strategy:
    1. ctranslate2 ``get_cuda_device_count`` - enumerates CUDA devices.
    2. ``nvidia-smi`` (optional) - enriches device name, VRAM and driver version.
    3. Fallback: assume CPU-only when ctranslate2 is unavailable.

    This function never raises.  Unexpected errors are logged and reported as
    ``GpuInfo(cuda_available=False, error=...)``.
    """
    return _detect_gpu_uncached()


def refresh_gpu_info() -> None:
    """Clear the cached detection result so the next :func:`detect_gpu` re-probes."""
    _detect_gpu_uncached.cache_clear()
