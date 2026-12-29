"""Types and the :class:`VoiceEngine` Protocol for text-to-speech in the sidecar."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from collections.abc import Callable

VoiceEngineState = Literal["unavailable", "stopped", "loading", "ready", "error"]
"""Lifecycle of the voice engine.

``unavailable``: the worker or the model files are missing. ``stopped``: not running (never
started or unloaded after idling). ``loading``: the worker is starting and warming up.
``ready``: speech requests are accepted. ``error``: the worker failed and could not be restarted.
"""

VoiceEventKind = Literal[
    "state",
    "chunk_synthesized",
    "utterance_started",
    "chunk_started",
    "level",
    "utterance_finished",
    "error",
]


class VoiceEngineError(GroundControlError):
    """Raised when the voice engine cannot accept a request (e.g. it is not ready)."""


@dataclass(frozen=True)
class VoiceEvent:
    """Something the voice engine reports to its subscribers.

    Attributes:
        kind: Event type.
        utterance_id: Utterance the event belongs to, when applicable.
        seq: Chunk index for chunk events.
        level: Output level 0-1 for ``level`` events.
        interrupted: For ``utterance_finished``: ``True`` when the utterance was stopped early.
        played_ms: For ``utterance_finished``: milliseconds of audio actually played.
        synth_ms: For ``chunk_synthesized``: synthesis time of the chunk.
        audio_ms: For ``chunk_synthesized``: duration of the synthesised audio.
        state: For ``state`` events: the new engine state.
        code: For ``error`` events: machine-readable error code.
        message: For ``error`` and ``state`` events: human-readable detail.
    """

    kind: VoiceEventKind
    utterance_id: str | None = None
    seq: int | None = None
    level: float | None = None
    interrupted: bool = False
    played_ms: int | None = None
    synth_ms: int | None = None
    audio_ms: int | None = None
    state: VoiceEngineState | None = None
    code: str | None = None
    message: str | None = None


@runtime_checkable
class VoiceEngine(Protocol):
    """Streams text chunks to a speaker with low latency; owned by the composition root."""

    @property
    def state(self) -> VoiceEngineState:
        """Current lifecycle state."""
        ...

    @property
    def last_error(self) -> str | None:
        """User-safe description of the last failure, or ``None``."""
        ...

    def ensure_started(self) -> None:
        """Start and warm up the engine in the background if it is not running. Never blocks."""
        ...

    def wait_until_ready(self, timeout: float) -> bool:
        """Block up to *timeout* seconds until the engine is ready; return whether it is."""
        ...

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
        """Queue one chunk of an utterance; *final* marks its last chunk.

        Raises:
            VoiceEngineError: If the engine is not ready.
        """
        ...

    def stop(self, utterance_id: str | None = None) -> None:
        """Stop one utterance, or all speech when *utterance_id* is ``None``."""
        ...

    def replay(self, utterance_id: str) -> None:
        """Replay the last finished utterance if it is still cached."""
        ...

    def set_output(self, device: str | None, volume: float) -> None:
        """Select the output device (``None`` = system default) and volume (0-1)."""
        ...

    def subscribe(self, listener: Callable[[VoiceEvent], None]) -> Callable[[], None]:
        """Register *listener* for every event; return a function that unsubscribes it."""
        ...

    def shutdown(self) -> None:
        """Stop the engine and release its process."""
        ...
