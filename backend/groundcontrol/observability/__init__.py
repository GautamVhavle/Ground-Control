"""Observability utilities - performance logging.

Exported symbols
----------------
log_performance
    Context manager that measures and logs elapsed time for a named operation.
"""

from __future__ import annotations

from groundcontrol.observability._performance import log_performance

__all__ = ["log_performance"]
