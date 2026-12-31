"""Idle-resume warm-up for speech and on-device polish models."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Callable

_DEFAULT_MIN_INTERVAL_S = 30.0
_DEFAULT_IDLE_INTERVAL_S = 180.0


class RuntimeWarmupCoordinator:
    """Run one idempotent model page-in pass without blocking recording or requests."""

    def __init__(
        self,
        *,
        min_interval_s: float = _DEFAULT_MIN_INTERVAL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._min_interval_s = min_interval_s
        self._clock = clock
        self._lock = threading.Lock()
        self._warming = False
        self._last_requested = 0.0

    @property
    def is_warming(self) -> bool:
        with self._lock:
            return self._warming

    def request(self, *, force: bool = False) -> bool:
        """Schedule a warm-up unless one is active or the cooldown has not elapsed."""
        now = self._clock()
        with self._lock:
            if self._warming:
                return False
            if not force and now - self._last_requested < self._min_interval_s:
                return False
            self._warming = True
            self._last_requested = now
        threading.Thread(
            target=self._run,
            name="runtime-model-warmup",
            daemon=True,
        ).start()
        return True

    def _run(self) -> None:
        try:
            self._warm_speech()
            self._warm_polish()
        finally:
            with self._lock:
                self._warming = False

    @staticmethod
    def _warm_speech() -> None:
        from groundcontrol.speech import get_speech_engine

        engine = get_speech_engine()
        if not engine.is_loaded():
            return
        warm = getattr(engine, "warm_up", None)
        if callable(warm):
            try:
                warm()
            except Exception as exc:
                logger.warning("Speech model resume warm-up failed", error=str(exc))

    @staticmethod
    def _warm_polish() -> None:
        from groundcontrol.config.settings import ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID, get_settings
        from groundcontrol.corrections import get_correction_runtime

        cfg = get_settings()
        if not cfg.corrections.enabled or cfg.llm.active_mode_id in {
            ASK_AI_MODE_ID,
            VOICE_AGENT_MODE_ID,
        }:
            return
        try:
            # Only page in a model that was already loaded. A mode change or cold
            # startup must never load a large polish model while dictation begins.
            get_correction_runtime().warm_loaded()
        except Exception as exc:
            logger.warning("Local Polish resume warm-up failed", error=str(exc))


class IdleWarmupScheduler:
    """Keep already-loaded model pages warm during long active-computer idle periods."""

    def __init__(
        self,
        coordinator: RuntimeWarmupCoordinator,
        *,
        interval_s: float = _DEFAULT_IDLE_INTERVAL_S,
        should_skip: Callable[[], bool] | None = None,
    ) -> None:
        self._coordinator = coordinator
        self._interval_s = max(0.001, interval_s)
        self._should_skip = should_skip or (lambda: False)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def interval_s(self) -> float:
        """Seconds between idle keepalive ticks."""
        return self._interval_s

    def start(self) -> None:
        """Start one daemon scheduler thread; repeated starts are no-ops."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="idle-model-warmup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the scheduler without waiting for work owned by the coordinator."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._thread = None

    def tick(self) -> bool:
        """Run one keepalive decision; return whether warm-up was scheduled."""
        if self._should_skip():
            return False
        return self._coordinator.request(force=True)

    def _run(self) -> None:
        while not self._stop.wait(self._interval_s):
            self.tick()


_runtime_warmup = RuntimeWarmupCoordinator()


def get_runtime_warmup() -> RuntimeWarmupCoordinator:
    """Return the process-wide resume warm-up coordinator."""
    return _runtime_warmup


def set_runtime_warmup(coordinator: RuntimeWarmupCoordinator) -> None:
    """Replace the warm-up coordinator in tests."""
    global _runtime_warmup
    _runtime_warmup = coordinator
