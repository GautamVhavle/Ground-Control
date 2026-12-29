"""Performance logging context manager."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Generator


@contextmanager
def log_performance(
    operation: str,
    **context: Any,
) -> Generator[None, None, None]:
    """Context manager that logs elapsed time for an operation at DEBUG level.

    Usage::

        with log_performance("whisper.transcribe", model="base.en", audio_seconds=3.4):
            result = model.transcribe(audio)

    The log entry is emitted on exit, even if an exception is raised.

    Parameters
    ----------
    operation:
        Human-readable name for the operation (e.g. ``"whisper.transcribe"``).
    **context:
        Additional key=value pairs included in the log record.
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        logger.debug(
            "perf | {operation} completed in {elapsed_ms:.2f}ms",
            operation=operation,
            elapsed_ms=round(elapsed_ms, 2),
            **context,
        )
