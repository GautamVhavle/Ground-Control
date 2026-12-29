"""Types and the :class:`VoiceAgentService` Protocol."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from groundcontrol.context import CapturedContext
    from groundcontrol.voice import VoiceEngineState

AgentErrorCode = Literal["llm_disabled", "llm_failed", "voice_failed", "internal"]


class VoiceAgentError(GroundControlError):
    """Raised when the Voice Agent cannot accept a request."""

    def __init__(self, code: str, message: str) -> None:
        """Create the error with a machine-readable *code* and a user-safe *message*."""
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AgentQuestion:
    """A question for the agent, spoken (from the pipeline) or typed (from the UI).

    Attributes:
        text: The question.
        context: Clipboard context captured at recording start, if any.
        source: ``"voice"`` or ``"typed"``.
        stt_ms: Speech-to-text latency for spoken questions.
        speech_model: Speech model that transcribed the question.
        language: Detected language of the question.
        audio_duration_ms: Length of the recording.
    """

    text: str = field(repr=False)
    context: CapturedContext | None = None
    source: Literal["voice", "typed"] = "voice"
    stt_ms: float | None = None
    speech_model: str | None = None
    language: str | None = None
    audio_duration_ms: float | None = None


@dataclass(frozen=True)
class AgentTurnMetrics:
    """Latency of one agent turn in milliseconds (``None`` when the stage did not happen).

    Attributes:
        stt_ms: Speech-to-text.
        llm_ttft_ms: Question received until the first LLM token.
        first_audio_ms: Question received until speech started.
        total_ms: Question received until the turn finished.
        chunks: Number of text chunks sent to the voice engine.
    """

    stt_ms: float | None
    llm_ttft_ms: float | None
    first_audio_ms: float | None
    total_ms: float
    chunks: int


@dataclass(frozen=True)
class AgentStatus:
    """Snapshot of the agent for the UI.

    Attributes:
        engine_state: Voice engine lifecycle state.
        engine_error: User-safe voice engine error, if any.
        thinking: ``True`` while waiting for or streaming the LLM answer.
        speaking: ``True`` while audio plays.
        conversation_id: Current conversation.
        turns: Exchanges remembered in the current conversation (capped at ``max_turns``).
        max_turns: Exchanges sent back to the model as context.
        last_question: Question of the last finished turn, if any.
        last_answer: Answer of the last finished turn, if any.
    """

    engine_state: VoiceEngineState
    engine_error: str | None
    thinking: bool
    speaking: bool
    conversation_id: str
    turns: int
    max_turns: int
    last_question: str | None = field(default=None, repr=False)
    last_answer: str | None = field(default=None, repr=False)


@runtime_checkable
class VoiceAgentService(Protocol):
    """Answers questions out loud, remembering the recent conversation."""

    def ask(self, question: AgentQuestion) -> str:
        """Start answering *question* (interrupting any current answer); return the turn id."""
        ...

    def interrupt(self, reason: str) -> bool:
        """Stop the current answer (thinking or speaking); ``True`` if anything was active."""
        ...

    def replay_last(self) -> bool:
        """Speak the last answer again; ``False`` if there is nothing to replay."""
        ...

    def preview_voice(self, voice: str, speed: float, text: str | None = None) -> None:
        """Speak a short sample with *voice* at *speed*.

        Raises:
            VoiceAgentError: If the voice engine is not ready.
        """
        ...

    def new_conversation(self) -> None:
        """Forget the current conversation and start a new one."""
        ...

    def warm_up(self) -> None:
        """Start loading the voice engine in the background."""
        ...

    def status(self) -> AgentStatus:
        """Return the current status."""
        ...

    def shutdown(self) -> None:
        """Stop answering and release resources."""
        ...
