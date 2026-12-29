"""Unit tests for the service lifecycle manager."""

from __future__ import annotations

import time

import pytest

from groundcontrol.service import (
    DefaultServiceManager,
    ServiceManager,
    get_service_manager,
    set_service_manager,
)
from groundcontrol.service._impl import ServiceHealth

# ---------------------------------------------------------------------------
# DefaultServiceManager - lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_startup_registers_module() -> None:
    manager = DefaultServiceManager()
    manager.startup("api")
    assert "api" in manager.loaded_modules


@pytest.mark.unit
def test_startup_is_idempotent() -> None:
    manager = DefaultServiceManager()
    manager.startup("api")
    manager.startup("api")
    assert manager.loaded_modules.count("api") == 1


@pytest.mark.unit
def test_startup_preserves_insertion_order() -> None:
    manager = DefaultServiceManager()
    manager.startup("audio")
    manager.startup("speech")
    manager.startup("api")
    assert manager.loaded_modules == ["audio", "speech", "api"]


@pytest.mark.unit
def test_shutdown_removes_module() -> None:
    manager = DefaultServiceManager()
    manager.startup("api")
    manager.shutdown("api")
    assert "api" not in manager.loaded_modules


@pytest.mark.unit
def test_shutdown_unknown_module_is_noop() -> None:
    manager = DefaultServiceManager()
    manager.shutdown("nonexistent")  # must not raise
    assert manager.loaded_modules == []


@pytest.mark.unit
def test_loaded_modules_returns_snapshot() -> None:
    """Mutating the returned list must not affect the manager's internal state."""
    manager = DefaultServiceManager()
    manager.startup("api")
    snapshot = manager.loaded_modules
    snapshot.append("injected")
    assert "injected" not in manager.loaded_modules


@pytest.mark.unit
def test_uptime_seconds_is_positive() -> None:
    manager = DefaultServiceManager()
    assert manager.uptime_seconds >= 0.0


@pytest.mark.unit
def test_uptime_seconds_increases_over_time() -> None:
    manager = DefaultServiceManager()
    t1 = manager.uptime_seconds
    time.sleep(0.02)
    t2 = manager.uptime_seconds
    assert t2 > t1


# ---------------------------------------------------------------------------
# DefaultServiceManager - health snapshot
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_health_returns_service_health() -> None:
    manager = DefaultServiceManager()
    manager.startup("api")
    h = manager.health()
    assert isinstance(h, ServiceHealth)
    assert "api" in h.loaded_modules
    assert h.uptime_seconds >= 0.0


@pytest.mark.unit
def test_health_uptime_is_rounded_to_3dp() -> None:
    manager = DefaultServiceManager()
    h = manager.health()
    # round(x, 3) will never have more than 3 decimal places
    assert round(h.uptime_seconds, 3) == h.uptime_seconds


# ---------------------------------------------------------------------------
# Protocol compliance
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_default_manager_satisfies_protocol() -> None:
    manager = DefaultServiceManager()
    assert isinstance(manager, ServiceManager)


# ---------------------------------------------------------------------------
# Singleton management
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_get_service_manager_returns_same_instance() -> None:
    m1 = get_service_manager()
    m2 = get_service_manager()
    assert m1 is m2


@pytest.mark.unit
def test_set_service_manager_replaces_singleton() -> None:
    original = get_service_manager()
    replacement = DefaultServiceManager()
    set_service_manager(replacement)
    assert get_service_manager() is replacement
    # Restore so the autouse fixture reset still works cleanly
    set_service_manager(original)


@pytest.mark.unit
def test_get_service_manager_creates_default_on_first_call() -> None:
    import groundcontrol.service as _mod

    _mod._service_manager = None
    manager = get_service_manager()
    assert isinstance(manager, DefaultServiceManager)
