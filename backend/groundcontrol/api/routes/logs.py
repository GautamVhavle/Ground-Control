"""Log file viewer API routes.

Exposes recent log entries from the rotating log files so the Developer page
can display a live tail without requiring file-system access from the frontend.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from fastapi import APIRouter, Query

if TYPE_CHECKING:
    from pathlib import Path
from loguru import logger
from pydantic import BaseModel

router = APIRouter(tags=["system"])


class LogEntriesResponse(BaseModel):
    """Response model for the log viewer endpoint."""

    lines: list[str]
    """Log lines in chronological order (oldest first)."""

    log_file: str
    """Absolute path of the log file that was read."""

    total_lines: int
    """Total number of lines in the file (before tail limit)."""


@router.get(
    "/logs",
    response_model=LogEntriesResponse,
    summary="Tail recent backend log entries",
    description=(
        "Returns the last *n* lines from today's rotating log file. "
        "Falls back to the previous day's file if today's does not exist yet."
    ),
)
def get_logs(
    lines: int = Query(default=500, ge=1, le=5000, description="Number of tail lines to return"),
) -> LogEntriesResponse:
    """Return the last ``lines`` entries from the current log file."""
    from groundcontrol.system.paths import resolve_log_dir

    log_dir = resolve_log_dir()
    log_file = _find_current_log(log_dir)

    if log_file is None:
        logger.warning("No log file found in {}", log_dir)
        return LogEntriesResponse(lines=[], log_file=str(log_dir), total_lines=0)

    try:
        all_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        logger.error("Failed to read log file {}: {}", log_file, exc)
        return LogEntriesResponse(lines=[], log_file=str(log_file), total_lines=0)

    total = len(all_lines)
    tail = all_lines[-lines:] if total > lines else all_lines
    return LogEntriesResponse(lines=tail, log_file=str(log_file), total_lines=total)


def _find_current_log(log_dir: Path) -> Path | None:
    """Return today's log file path, or yesterday's if today's doesn't exist yet."""
    today = datetime.datetime.now(tz=datetime.UTC).date()
    candidates = [
        log_dir / f"groundcontrol_{today.strftime('%Y-%m-%d')}.log",
        log_dir / f"groundcontrol_{(today - datetime.timedelta(days=1)).strftime('%Y-%m-%d')}.log",
    ]
    for path in candidates:
        if path.exists():
            return path
    # Fall back to newest .log file in directory
    log_files = sorted(log_dir.glob("groundcontrol_*.log"), reverse=True)
    return log_files[0] if log_files else None
