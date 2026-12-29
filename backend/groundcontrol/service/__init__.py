"""Service lifecycle management.

Exported symbols
----------------
ServiceManager
    Protocol defining the service lifecycle interface.
ServiceHealth
    Snapshot of service health (uptime and loaded modules).
DefaultServiceManager
    Concrete implementation of ServiceManager.
get_service_manager
    Returns the process-wide ServiceManager singleton.
set_service_manager
    Replaces the singleton (for testing).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from groundcontrol.service._impl import DefaultServiceManager, ServiceHealth

__all__ = [
    "DefaultServiceManager",
    "ServiceHealth",
    "ServiceManager",
    "get_service_manager",
    "set_service_manager",
]


@runtime_checkable
class ServiceManager(Protocol):
    """Protocol for managing the lifecycle of backend subsystems."""

    def startup(self, name: str) -> None:
        """Register that a named module has completed startup."""
        ...

    def shutdown(self, name: str) -> None:
        """Deregister a named module (it has shut down)."""
        ...

    @property
    def uptime_seconds(self) -> float:
        """Seconds elapsed since this manager was created."""
        ...

    @property
    def loaded_modules(self) -> list[str]:
        """Names of currently running modules, in startup order."""
        ...


_service_manager: ServiceManager | None = None


def get_service_manager() -> ServiceManager:
    """Return the process-wide ServiceManager singleton, creating it on first call."""
    global _service_manager
    if _service_manager is None:
        _service_manager = DefaultServiceManager()
    return _service_manager


def set_service_manager(manager: ServiceManager) -> None:
    """Replace the process-wide ServiceManager singleton.

    For test use only.
    """
    global _service_manager
    _service_manager = manager
