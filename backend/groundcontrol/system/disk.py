"""Disk space validation utilities.

Checks available disk space before model downloads and warns when storage is low.

Exported symbols
----------------
DiskSpaceInfo
    Structured result of a disk space check.
check_free_space
    Return free/total space for the drive hosting *path*.
assert_sufficient_space
    Raise :exc:`InsufficientDiskSpaceError` when free space is below the required amount.
check_startup_space
    Warn when ``%LOCALAPPDATA%`` has less than the startup warning threshold.
InsufficientDiskSpaceError
    Raised when a download would exceed available disk space.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.system.paths import resolve_local_appdata_dir

if TYPE_CHECKING:
    from pathlib import Path

# Minimum free space buffer required beyond the model size (bytes).
DOWNLOAD_BUFFER_BYTES: int = 500 * 1024 * 1024  # 500 MB

# Warn on startup when less than this amount is free on the AppData drive.
STARTUP_WARNING_THRESHOLD_BYTES: int = 1 * 1024 * 1024 * 1024  # 1 GB


class InsufficientDiskSpaceError(Exception):
    """Raised when a pending operation would require more disk space than is available."""

    def __init__(self, required_bytes: int, available_bytes: int, path: Path) -> None:
        """Initialise with human-readable formatting."""
        required_mb = required_bytes / (1024 * 1024)
        available_mb = available_bytes / (1024 * 1024)
        super().__init__(
            f"Insufficient disk space on {path.anchor}: "
            f"need {required_mb:.0f} MB, have {available_mb:.0f} MB"
        )
        self.required_bytes = required_bytes
        self.available_bytes = available_bytes
        self.path = path


@dataclass(frozen=True)
class DiskSpaceInfo:
    """Result of a disk space query."""

    path: Path
    free_bytes: int
    total_bytes: int
    used_bytes: int

    @property
    def free_mb(self) -> float:
        """Free space in megabytes."""
        return self.free_bytes / (1024 * 1024)

    @property
    def free_gb(self) -> float:
        """Free space in gigabytes."""
        return self.free_bytes / (1024 * 1024 * 1024)

    @property
    def used_percent(self) -> float:
        """Percentage of total disk space that is used."""
        if self.total_bytes == 0:
            return 0.0
        return (self.used_bytes / self.total_bytes) * 100.0


def check_free_space(path: Path) -> DiskSpaceInfo:
    """Return disk usage statistics for the drive that hosts *path*.

    The directory hierarchy is created if it does not exist so that
    ``shutil.disk_usage`` can resolve the drive correctly.

    Parameters
    ----------
    path:
        Any file or directory path on the target drive.  The path need not
        exist - the nearest existing ancestor is used.
    """
    # Walk up to the first existing ancestor so shutil.disk_usage can resolve it.
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent

    usage = shutil.disk_usage(target)
    return DiskSpaceInfo(
        path=path,
        free_bytes=usage.free,
        total_bytes=usage.total,
        used_bytes=usage.used,
    )


def assert_sufficient_space(
    target_dir: Path,
    required_bytes: int,
    buffer_bytes: int = DOWNLOAD_BUFFER_BYTES,
) -> DiskSpaceInfo:
    """Raise :exc:`InsufficientDiskSpaceError` if *target_dir* lacks enough free space.

    Parameters
    ----------
    target_dir:
        The directory where the file will be written.
    required_bytes:
        The size of the file that will be written (e.g. the model size).
    buffer_bytes:
        Additional safety margin added to *required_bytes* before comparing
        against available space.  Defaults to :data:`DOWNLOAD_BUFFER_BYTES`.

    Returns
    -------
    DiskSpaceInfo
        The current disk space state (only returned when sufficient space exists).

    Raises
    ------
    InsufficientDiskSpaceError
        When ``free_bytes < required_bytes + buffer_bytes``.
    """
    info = check_free_space(target_dir)
    needed = required_bytes + buffer_bytes
    if info.free_bytes < needed:
        raise InsufficientDiskSpaceError(
            required_bytes=needed,
            available_bytes=info.free_bytes,
            path=target_dir,
        )
    return info


def check_startup_space(
    warning_threshold_bytes: int = STARTUP_WARNING_THRESHOLD_BYTES,
) -> DiskSpaceInfo:
    """Check free space on the AppData drive at startup and log a warning if low.

    Parameters
    ----------
    warning_threshold_bytes:
        Log a warning when free space on the AppData drive falls below this value.
        Defaults to :data:`STARTUP_WARNING_THRESHOLD_BYTES` (1 GB).

    Returns
    -------
    DiskSpaceInfo
        Current disk space information for the AppData drive.
    """
    appdata_dir = resolve_local_appdata_dir()
    info = check_free_space(appdata_dir)

    if info.free_bytes < warning_threshold_bytes:
        logger.warning(
            "Low disk space on AppData drive",
            free_gb=round(info.free_gb, 2),
            threshold_gb=round(warning_threshold_bytes / (1024**3), 2),
            drive=str(appdata_dir.anchor),
        )
    else:
        logger.debug(
            "Disk space check passed",
            free_gb=round(info.free_gb, 2),
            drive=str(appdata_dir.anchor),
        )

    return info
