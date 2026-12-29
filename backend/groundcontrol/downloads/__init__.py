"""Model download and management.

Exported symbols
----------------
DownloadError
    Exception raised when a download fails.
DownloadState
    Enum of lifecycle states for a download job.
DownloadJob
    Dataclass capturing all metadata for a single download.
DownloadManager
    Protocol implemented by concrete download managers.
get_download_manager
    Return (or lazily create) the process-wide DownloadManager singleton.
set_download_manager
    Replace the singleton - used in tests and bootstrap.
"""

from __future__ import annotations

from groundcontrol.downloads._types import (
    DownloadError,
    DownloadJob,
    DownloadManager,
    DownloadState,
)

__all__ = [
    "DownloadError",
    "DownloadJob",
    "DownloadManager",
    "DownloadState",
    "get_download_manager",
    "set_download_manager",
]

_download_manager: DownloadManager | None = None


def get_download_manager() -> DownloadManager:
    """Return the singleton DownloadManager, creating one on first call."""
    global _download_manager
    if _download_manager is None:
        from groundcontrol.config.settings import get_settings
        from groundcontrol.downloads._manager import DefaultDownloadManager

        settings = get_settings()
        _download_manager = DefaultDownloadManager(
            max_concurrent=settings.downloads.max_concurrent_downloads
        )
    return _download_manager


def set_download_manager(manager: DownloadManager | None) -> None:
    """Replace the process-wide DownloadManager singleton."""
    global _download_manager
    _download_manager = manager
