"""Recent rotating log viewer API."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from fastapi import APIRouter, Query
from loguru import logger
from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from pathlib import Path

router = APIRouter(tags=["system"])

_LOG_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})")


class LogEntriesResponse(BaseModel):
    """Response model for the log viewer endpoint."""

    lines: list[str]
    """Log lines in chronological order, oldest first."""

    log_file: str
    """Newest log file represented in the response."""

    total_lines: int
    """Number of matching lines before applying the tail limit."""

    files: list[str] = Field(default_factory=list)
    """All log files included in the selected time window."""

    hours: int = 24
    """Time window represented by the response."""

    truncated: bool = False
    """Whether older matching lines were omitted by the tail limit."""


@router.get(
    "/logs",
    response_model=LogEntriesResponse,
    summary="Recent backend log entries",
    description="Returns chronological log lines across daily files from the selected recent window.",
)
def get_logs(
    lines: int = Query(default=500, ge=1, le=5000, description="Tail lines to return"),
    hours: int = Query(default=24, ge=1, le=168, description="Recent hours to include"),
) -> LogEntriesResponse:
    """Return recent log lines merged across daily rotated files."""
    from groundcontrol.system.paths import resolve_log_dir

    log_dir = resolve_log_dir()
    candidates = sorted(log_dir.glob("groundcontrol_*.log"), key=lambda path: path.name)
    if not candidates:
        logger.warning("No log file found in {}", log_dir)
        return LogEntriesResponse(lines=[], log_file=str(log_dir), total_lines=0, hours=hours)

    cutoff = datetime.now().astimezone() - timedelta(hours=hours)
    matching: list[str] = []
    used_files: list[str] = []
    for log_file in candidates:
        try:
            file_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            logger.warning("Could not read log file {}: {}", log_file, exc)
            continue
        before = len(matching)
        include_continuation = True
        for raw_line in file_lines:
            match = _LOG_PREFIX_RE.match(raw_line)
            if match is not None:
                timestamp = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S.%f").astimezone()
                include_continuation = timestamp >= cutoff
            if include_continuation:
                matching.append(raw_line)
        if len(matching) > before:
            used_files.append(str(log_file))

    total = len(matching)
    tail = matching[-lines:] if total > lines else matching
    newest = used_files[-1] if used_files else str(candidates[-1])
    return LogEntriesResponse(
        lines=tail,
        log_file=newest,
        total_lines=total,
        files=used_files,
        hours=hours,
        truncated=total > lines,
    )


def _find_current_log(log_dir: Path) -> Path | None:
    """Return the newest daily log file, retained for compatibility."""
    log_files = sorted(log_dir.glob("groundcontrol_*.log"), reverse=True)
    return log_files[0] if log_files else None
