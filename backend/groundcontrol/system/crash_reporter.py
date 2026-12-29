"""Local crash reporting for unhandled exceptions.

Captures unhandled Python exceptions and writes structured JSON crash reports to
``%LOCALAPPDATA%\\Ground Control\\logs\\crashes\\``.  Reports are kept until the
:data:`MAX_CRASH_REPORTS` limit is reached, at which point the oldest files are
automatically pruned.

No data is uploaded - all reports stay on the local machine.  Users can attach
the crash report directory when filing a bug report.

Exported symbols
----------------
install_global_handler
    Install ``sys.excepthook`` so all unhandled exceptions are captured.
write_crash_report
    Write a single crash report for the given exception.
list_crash_reports
    Return a sorted list of crash report paths (newest first).
"""

from __future__ import annotations

import json
import platform
import sys
import traceback
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.system.paths import resolve_crashes_dir

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

# Maximum number of crash report files to retain.
MAX_CRASH_REPORTS: int = 20


def _collect_system_info() -> dict[str, str]:
    """Return a minimal dict of system information safe to log."""
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "is_frozen": str(getattr(sys, "frozen", False)),
    }


def _collect_loaded_modules() -> list[str]:
    """Return a sorted list of top-level groundcontrol submodule names currently in sys.modules."""
    return sorted(name for name in sys.modules if name.startswith("groundcontrol"))


def write_crash_report(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_tb: TracebackType | None,
    app_version: str = "unknown",
) -> Path:
    """Write a structured JSON crash report for *exc_value* and return its path.

    Parameters
    ----------
    exc_type:
        The exception class (first argument to ``sys.excepthook``).
    exc_value:
        The exception instance.
    exc_tb:
        The traceback object.
    app_version:
        The current application version string, embedded in the report.

    Returns
    -------
    Path
        The path of the written crash report file.
    """
    crashes_dir = resolve_crashes_dir()
    crashes_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = crashes_dir / f"crash_{timestamp}.json"

    tb_lines = traceback.format_exception(exc_type, exc_value, exc_tb)
    report: dict[str, object] = {
        "timestamp": timestamp,
        "app_version": app_version,
        "exception_type": exc_type.__name__,
        "exception_message": str(exc_value),
        "traceback": "".join(tb_lines),
        "system": _collect_system_info(),
        "loaded_groundcontrol_modules": _collect_loaded_modules(),
    }

    try:
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info("Crash report written", path=str(report_path))
    except Exception as write_err:
        # Last-resort: if we can't write the report, at least log the failure.
        logger.error("Failed to write crash report", error=str(write_err))
        return report_path

    _prune_old_reports(crashes_dir)
    return report_path


def list_crash_reports() -> list[Path]:
    """Return crash report paths sorted newest-first.

    Returns an empty list if the crash directory does not exist.
    """
    crashes_dir = resolve_crashes_dir()
    if not crashes_dir.exists():
        return []
    return sorted(
        crashes_dir.glob("crash_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def _prune_old_reports(crashes_dir: Path) -> None:
    """Delete crash reports beyond :data:`MAX_CRASH_REPORTS`, oldest first."""
    reports = sorted(
        crashes_dir.glob("crash_*.json"),
        key=lambda p: p.stat().st_mtime,
    )
    excess = len(reports) - MAX_CRASH_REPORTS
    if excess <= 0:
        return
    for old_report in reports[:excess]:
        try:
            old_report.unlink(missing_ok=True)
            logger.debug("Pruned old crash report", path=str(old_report))
        except Exception:  # noqa: S110
            pass


def install_global_handler(app_version: str = "unknown") -> None:
    """Install a ``sys.excepthook`` that writes a crash report for every unhandled exception.

    This is a one-time call made at application startup.  Re-installing is safe
    but unnecessary - the hook is idempotent.

    Parameters
    ----------
    app_version:
        The application version string embedded in all subsequent crash reports.
    """

    def _excepthook(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ) -> None:
        # KeyboardInterrupt should propagate normally.
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return

        logger.critical(
            "Unhandled exception - writing crash report",
            exc_type=exc_type.__name__,
            exc_value=str(exc_value),
        )
        write_crash_report(exc_type, exc_value, exc_tb, app_version=app_version)
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook
    logger.debug("Global crash reporter installed", app_version=app_version)
