"""Tests for idle-resume speech and polish warm-up scheduling."""

from __future__ import annotations

import threading
from typing import Any
from unittest.mock import MagicMock, patch

from groundcontrol.config.settings import Settings, get_settings, override_settings
from groundcontrol.runtime_warmup import IdleWarmupScheduler, RuntimeWarmupCoordinator


def test_warmup_is_idempotent_and_throttled() -> None:
    entered = threading.Event()
    release = threading.Event()

    class Blocking(RuntimeWarmupCoordinator):
        def _run(self) -> None:
            entered.set()
            release.wait(2)
            super()._run()

    now = [100.0]
    coordinator = Blocking(min_interval_s=30, clock=lambda: now[0])
    with patch.object(coordinator, "_warm_speech"), patch.object(coordinator, "_warm_polish"):
        assert coordinator.request() is True
        assert entered.wait(1)
        assert coordinator.request() is False
        release.set()
        for _ in range(100):
            if not coordinator.is_warming:
                break
            threading.Event().wait(0.01)
        assert coordinator.request(force=False) is False
        now[0] += 31
        assert coordinator.request() is True
        for _ in range(100):
            if not coordinator.is_warming:
                break
            threading.Event().wait(0.01)


def test_resume_warmup_touches_loaded_speech_and_polish() -> None:
    engine = MagicMock()
    engine.is_loaded.return_value = True
    runtime = MagicMock()
    coordinator = RuntimeWarmupCoordinator(min_interval_s=0)
    with (
        patch("groundcontrol.speech.get_speech_engine", return_value=engine),
        patch("groundcontrol.corrections.get_correction_runtime", return_value=runtime),
    ):
        coordinator._warm_speech()
        coordinator._warm_polish()
    engine.warm_up.assert_called_once_with()
    runtime.warm_loaded.assert_called_once_with()


def test_voice_mode_does_not_warm_local_polish() -> None:
    previous = get_settings()
    settings = Settings()
    settings.llm.active_mode_id = "voice_agent"
    override_settings(settings)
    runtime: Any = MagicMock()
    try:
        with patch("groundcontrol.corrections.get_correction_runtime", return_value=runtime):
            RuntimeWarmupCoordinator._warm_polish()
    finally:
        override_settings(previous)
    runtime.warm_loaded.assert_not_called()


def test_idle_scheduler_forces_warmup_and_skips_active_recording() -> None:
    coordinator = MagicMock()
    coordinator.request.return_value = True
    active = [False]
    scheduler = IdleWarmupScheduler(coordinator, interval_s=60, should_skip=lambda: active[0])
    assert scheduler.tick() is True
    coordinator.request.assert_called_once_with(force=True)
    coordinator.request.reset_mock()
    active[0] = True
    assert scheduler.tick() is False
    coordinator.request.assert_not_called()


def test_idle_scheduler_default_interval_keeps_models_hot_every_three_minutes() -> None:
    scheduler = IdleWarmupScheduler(MagicMock())
    assert scheduler.interval_s == 180.0


def test_speech_warmup_never_loads_an_unloaded_model() -> None:
    engine = MagicMock()
    engine.is_loaded.return_value = False
    coordinator = RuntimeWarmupCoordinator(min_interval_s=0)
    with patch("groundcontrol.speech.get_speech_engine", return_value=engine):
        coordinator._warm_speech()
    engine.warm_up.assert_not_called()


def test_idle_scheduler_stops_cleanly() -> None:
    coordinator = MagicMock()
    scheduler = IdleWarmupScheduler(coordinator, interval_s=0.01)
    scheduler.start()
    threading.Event().wait(0.04)
    scheduler.stop()
    assert coordinator.request.called
