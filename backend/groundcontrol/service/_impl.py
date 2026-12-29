"""Default ServiceManager implementation."""

from __future__ import annotations

import time
from dataclasses import dataclass

from loguru import logger


@dataclass(frozen=True)
class ServiceHealth:
    """Snapshot of service health at a point in time."""

    uptime_seconds: float
    loaded_modules: list[str]


class DefaultServiceManager:
    """ServiceManager that tracks module startup/shutdown order and uptime.

    Startup and shutdown are called from the FastAPI lifespan context which runs
    in a single async task, so no additional locking is required.
    """

    def __init__(self) -> None:
        self._start_time: float = time.monotonic()
        self._modules: list[str] = []

    def startup(self, name: str) -> None:
        """Register a module as started."""
        if name not in self._modules:
            self._modules.append(name)
        logger.info("Service module started: {}", name)

    def shutdown(self, name: str) -> None:
        """Deregister a module as stopped."""
        if name in self._modules:
            self._modules.remove(name)
        logger.info("Service module stopped: {}", name)

    @property
    def uptime_seconds(self) -> float:
        """Seconds since this manager was created."""
        return time.monotonic() - self._start_time

    @property
    def loaded_modules(self) -> list[str]:
        """Snapshot of currently registered modules."""
        return list(self._modules)

    def health(self) -> ServiceHealth:
        """Return a health snapshot."""
        return ServiceHealth(
            uptime_seconds=round(self.uptime_seconds, 3),
            loaded_modules=self.loaded_modules,
        )
