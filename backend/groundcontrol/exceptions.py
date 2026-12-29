"""Base exception hierarchy for Ground Control.

All domain-specific exceptions inherit from :class:`GroundControlError` so
callers can catch the entire family with a single ``except GroundControlError``
clause when needed.
"""

from __future__ import annotations


class GroundControlError(Exception):
    """Root exception for all Ground Control domain errors."""
