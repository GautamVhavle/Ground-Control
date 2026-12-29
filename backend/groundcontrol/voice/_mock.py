"""In-memory :class:`~groundcontrol.voice.VoiceEngine` for tests."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from groundcontrol.voice._types import VoiceEngineError, VoiceEngineState, VoiceEvent

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass(frozen=True)
class SpokenChunk:
    """One recorded :meth:`MockVoiceEngine.speak` call."""

    utterance_id: str
    seq: int
    text: str
    voice: str
    speed: float
    final: bool


class MockVoiceEngine:
    """Records calls and finishes an utterance as soon as its final chunk arrives.

    Set ``auto_finish=False`` to finish utterances manually with :meth:`emit`.
    """

    def __init__(self, state: VoiceEngineState = "ready", *, auto_finish: bool = True) -> None:
        """Create the mock in *state*."""
        self._state: VoiceEngineState = state
        self.auto_finish = auto_finish
        self.last_error: str | None = None
        self.spoken: list[SpokenChunk] = []
        self.stopped: list[str | None] = []
        self.replayed: list[str] = []
        self.outputs: list[tuple[str | None, float]] = []
        self.start_calls = 0
        self.shutdown_calls = 0
        self._listeners: list[Callable[[VoiceEvent], None]] = []
        self._lock = threading.Lock()

    @property
    def state(self) -> VoiceEngineState:
        """Current scripted state."""
        return self._state

    def set_state(self, state: VoiceEngineState) -> None:
        """Change the state and notify listeners."""
        self._state = state
        self.emit(VoiceEvent(kind="state", state=state))

    def ensure_started(self) -> None:
        """Count the call; becomes ready when stopped."""
        self.start_calls += 1
        if self._state == "stopped":
            self.set_state("ready")

    def wait_until_ready(self, timeout: float) -> bool:  # noqa: ARG002 - Protocol signature
        """Return whether the scripted state is ready."""
        return self._state == "ready"

    def speak(
        self,
        utterance_id: str,
        seq: int,
        text: str,
        *,
        voice: str,
        speed: float,
        final: bool,
    ) -> None:
        """Record the chunk; emit start/finish events when auto-finishing."""
        if self._state != "ready":
            raise VoiceEngineError("not_ready")
        with self._lock:
            first = not any(c.utterance_id == utterance_id for c in self.spoken)
            self.spoken.append(SpokenChunk(utterance_id, seq, text, voice, speed, final))
        if first:
            self.emit(VoiceEvent(kind="utterance_started", utterance_id=utterance_id))
        if final and self.auto_finish:
            self.emit(
                VoiceEvent(kind="utterance_finished", utterance_id=utterance_id, played_ms=100)
            )

    def stop(self, utterance_id: str | None = None) -> None:
        """Record the stop and report the utterance as interrupted."""
        self.stopped.append(utterance_id)
        if utterance_id is not None:
            self.emit(
                VoiceEvent(kind="utterance_finished", utterance_id=utterance_id, interrupted=True)
            )

    def replay(self, utterance_id: str) -> None:
        """Record the replay."""
        if self._state != "ready":
            raise VoiceEngineError("not_ready")
        self.replayed.append(utterance_id)

    def set_output(self, device: str | None, volume: float) -> None:
        """Record the output selection."""
        self.outputs.append((device, volume))

    def subscribe(self, listener: Callable[[VoiceEvent], None]) -> Callable[[], None]:
        """Register *listener*."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener) if listener in self._listeners else None

    def emit(self, event: VoiceEvent) -> None:
        """Deliver *event* to every listener synchronously."""
        for listener in list(self._listeners):
            listener(event)

    def shutdown(self) -> None:
        """Count the call and stop."""
        self.shutdown_calls += 1
        self._state = "stopped"
