"""Checks whether a catalog model can run on this PC.

The profile is probed from the operating system (platform, CPU architecture,
RAM, free disk, CUDA GPU and worker availability) and compared against the
requirements pinned in :mod:`groundcontrol.models._catalog`.

Exported symbols
----------------
SystemProfile
    Snapshot of the hardware and workers available on this PC.
detect_system_profile
    Probe the current PC and return its profile.
check_compatibility
    Compare a catalog entry with a profile.
"""

from __future__ import annotations

import platform
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import psutil
from loguru import logger

from groundcontrol.models._types import CompatibilityLevel, ModelCompatibility

if TYPE_CHECKING:
    from groundcontrol.models._catalog import CatalogEntry

_MB: Final = 1024 * 1024
_DISK_MARGIN_MB: Final = 64


@dataclass(frozen=True)
class SystemProfile:
    """Hardware and worker availability on this PC.

    Attributes:
        platform: ``sys.platform`` value (``win32``, ``darwin``, ``linux``).
        arch: Normalised CPU architecture (``x64``, ``arm64`` or the raw value).
        ram_total_mb: Total system RAM in megabytes, or ``0`` when unknown.
        disk_free_mb: Free space on the model volume in megabytes, or ``0`` when unknown.
        has_cuda_gpu: ``True`` when a CUDA-capable GPU is available.
        gpu_name: Name of the primary CUDA GPU, when known.
        phonon_worker_available: ``True`` when the Phonon-2 worker can be launched.
        tinyasr_worker_available: ``True`` when the TinyASR worker can be launched.
        voice_worker_available: ``True`` when the voice worker can be launched.
    """

    platform: str
    arch: str
    ram_total_mb: int = 0
    disk_free_mb: int = 0
    has_cuda_gpu: bool = False
    gpu_name: str | None = None
    phonon_worker_available: bool = False
    tinyasr_worker_available: bool = False
    voice_worker_available: bool = False


def _normalize_platform() -> str:
    """Return the ``sys.platform``-style name of the running OS."""
    system = platform.system().lower()
    if system == "windows":
        return "win32"
    if system == "darwin":
        return "darwin"
    return system


def _normalize_arch(machine: str) -> str:
    """Map raw ``platform.machine()`` values to ``x64`` / ``arm64``."""
    value = machine.strip().lower()
    if value in ("x86_64", "amd64", "x64"):
        return "x64"
    if value in ("arm64", "aarch64", "arm64e"):
        return "arm64"
    return value


def _existing_dir(path: Path | None) -> Path:
    """Return *path* or its nearest existing parent (or the home directory)."""
    candidate = path
    while candidate is not None and not candidate.exists():
        candidate = candidate.parent if candidate.parent != candidate else None
    return candidate or Path.home()


def detect_system_profile(model_dir: Path | None = None) -> SystemProfile:
    """Probe the current PC and return its capability profile.

    Args:
        model_dir: Directory model files are stored in; its volume is checked
            for free space.

    Returns:
        The detected :class:`SystemProfile`. Individual probes that fail are
        reported as ``0`` / ``False`` rather than raising.
    """
    ram_total_mb = 0
    try:
        ram_total_mb = int(psutil.virtual_memory().total // _MB)
    except Exception as exc:  # pragma: no cover - psutil failures are environmental
        logger.debug("Could not read total RAM", error=str(exc))

    disk_free_mb = 0
    try:
        disk_free_mb = int(shutil.disk_usage(_existing_dir(model_dir)).free // _MB)
    except OSError as exc:
        logger.debug("Could not read free disk space", error=str(exc))

    has_cuda_gpu = False
    gpu_name: str | None = None
    try:
        from groundcontrol.system.gpu import detect_gpu

        gpu = detect_gpu()
        has_cuda_gpu = bool(gpu.has_gpu)
        primary = gpu.primary
        gpu_name = primary.name if has_cuda_gpu and primary is not None else None
    except Exception as exc:  # pragma: no cover - GPU probing is best effort
        logger.debug("Could not probe GPU", error=str(exc))

    phonon_worker_available = False
    tinyasr_worker_available = False
    voice_worker_available = False
    try:
        from groundcontrol.system.paths import (
            resolve_phonon_worker_command,
            resolve_tinyasr_worker_command,
            resolve_voice_worker_command,
        )

        phonon_worker_available = resolve_phonon_worker_command() is not None
        tinyasr_worker_available = resolve_tinyasr_worker_command() is not None
        voice_worker_available = resolve_voice_worker_command() is not None
    except Exception as exc:  # pragma: no cover - resolution failures are environmental
        logger.debug("Could not resolve worker commands", error=str(exc))

    return SystemProfile(
        platform=_normalize_platform(),
        arch=_normalize_arch(platform.machine()),
        ram_total_mb=ram_total_mb,
        disk_free_mb=disk_free_mb,
        has_cuda_gpu=has_cuda_gpu,
        gpu_name=gpu_name,
        phonon_worker_available=phonon_worker_available,
        tinyasr_worker_available=tinyasr_worker_available,
        voice_worker_available=voice_worker_available,
    )


def _disk_requirement_mb(entry: CatalogEntry) -> int:
    """Return the free disk space *entry* needs before it can be downloaded."""
    if entry.min_free_disk_mb > 0:
        return entry.min_free_disk_mb
    download_bytes = sum(f.size_bytes for f in entry.files)
    if entry.archive is not None:
        download_bytes += entry.archive.size_bytes
    return max(entry.size_bytes, download_bytes) // _MB + _DISK_MARGIN_MB


def check_compatibility(entry: CatalogEntry, profile: SystemProfile) -> ModelCompatibility:
    """Return whether *entry* can run on the PC described by *profile*.

    Args:
        entry: Catalog entry to check.
        profile: Hardware and worker availability snapshot.

    Returns:
        A :class:`ModelCompatibility` with ``compatible``, ``limited`` or
        ``unsupported`` level and plain-language reasons.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    if profile.platform not in entry.platforms:
        blockers.append("Not available for this operating system.")
    elif profile.platform == "darwin" and profile.arch != "arm64":
        blockers.append("Requires an Apple Silicon Mac (arm64).")
    elif profile.platform == "win32" and profile.arch != "x64":
        blockers.append("Requires a 64-bit Intel or AMD Windows PC.")

    if entry.requires_worker == "phonon" and not profile.phonon_worker_available:
        blockers.append("The Phonon-2 worker is not installed on this PC.")
    if entry.requires_worker == "tinyasr" and not profile.tinyasr_worker_available:
        blockers.append("The TinyASR worker is not installed on this PC.")
    if entry.requires_worker == "voice" and not profile.voice_worker_available:
        blockers.append("The voice worker is not installed on this PC.")

    needed_mb = _disk_requirement_mb(entry)
    if profile.disk_free_mb > 0 and profile.disk_free_mb < needed_mb:
        blockers.append(
            f"Needs about {needed_mb} MB free disk space; {profile.disk_free_mb} MB available."
        )

    if entry.min_ram_mb > 0 and 0 < profile.ram_total_mb < entry.min_ram_mb:
        warnings.append(
            f"Recommends {entry.min_ram_mb // 1024} GB RAM; this PC has less, "
            "so transcription may be slower."
        )

    if blockers:
        return ModelCompatibility(
            level=CompatibilityLevel.UNSUPPORTED,
            summary="Not compatible with this PC",
            reasons=blockers + warnings,
        )
    if warnings:
        return ModelCompatibility(
            level=CompatibilityLevel.LIMITED,
            summary="Compatible, with limits",
            reasons=warnings,
        )
    if entry.gpu_optional and profile.has_cuda_gpu:
        summary = "Compatible - runs on this PC with GPU acceleration"
    else:
        summary = "Compatible - runs on this PC"
    return ModelCompatibility(level=CompatibilityLevel.COMPATIBLE, summary=summary)
