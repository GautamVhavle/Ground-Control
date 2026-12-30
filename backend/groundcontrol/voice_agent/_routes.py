"""REST routes for the Ground Control Voice Agent (``/api/agent``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from groundcontrol.config.settings import DEFAULT_VOICE_AGENT_PROMPT, get_settings
from groundcontrol.voice import list_voices

# FastAPI resolves dependency annotations at runtime, so these imports must not be type-only.
from groundcontrol.voice_agent._memory import ConversationMemory
from groundcontrol.voice_agent._types import AgentQuestion, VoiceAgentError, VoiceAgentService

router = APIRouter(prefix="/agent", tags=["voice-agent"])

MAX_TYPED_QUESTION_CHARS = 4000


class AgentStatusResponse(BaseModel):
    """Voice Agent status."""

    engine_state: str = Field(description="unavailable | stopped | loading | ready | error")
    engine_error: str | None = Field(description="User-safe voice engine error, if any")
    thinking: bool = Field(description="Waiting for or streaming the LLM answer")
    speaking: bool = Field(description="Audio is playing")
    conversation_id: str
    turns: int = Field(description="Exchanges remembered in the current conversation")
    max_turns: int = Field(description="Exchanges sent back to the model as context")
    last_question: str | None
    last_answer: str | None
    default_system_prompt: str = Field(description="Factory system prompt for 'Reset'")


class VoiceInfoResponse(BaseModel):
    """One selectable voice."""

    id: str
    display_name: str
    language_code: str
    language_label: str
    gender: str
    grade: str | None
    beta: bool


class VoicePreviewRequest(BaseModel):
    """Speak a sample with a voice."""

    voice: str
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    text: str | None = Field(default=None, max_length=200)


class AskRequest(BaseModel):
    """A typed question for the agent."""

    text: str = Field(min_length=1, max_length=MAX_TYPED_QUESTION_CHARS)


class TurnAcceptedResponse(BaseModel):
    """The agent accepted the question."""

    turn_id: str


class ResultResponse(BaseModel):
    """Whether the action had an effect."""

    ok: bool


class ConversationTurnResponse(BaseModel):
    """One remembered exchange."""

    id: int
    created_at: str
    question: str
    answer: str
    interrupted: bool
    context_summary: str | None


class ConversationResponse(BaseModel):
    """The current conversation."""

    conversation_id: str
    turns: list[ConversationTurnResponse]
    max_turns: int


def _agent(request: Request) -> VoiceAgentService:
    agent: VoiceAgentService | None = getattr(request.app.state, "voice_agent", None)
    if agent is None:
        raise HTTPException(status_code=503, detail="The Voice Agent is not available")
    return agent


def _memory(request: Request) -> ConversationMemory:
    memory: ConversationMemory | None = getattr(request.app.state, "agent_memory", None)
    if memory is None:
        raise HTTPException(status_code=503, detail="The Voice Agent is not available")
    return memory


AgentDep = Annotated[VoiceAgentService, Depends(_agent)]
MemoryDep = Annotated[ConversationMemory, Depends(_memory)]


@router.get(
    "/status",
    response_model=AgentStatusResponse,
    summary="Voice Agent status",
    description="Voice engine state, whether the agent is thinking or speaking, and memory usage.",
)
def get_status(agent: AgentDep) -> AgentStatusResponse:
    """Return the agent status."""
    status = agent.status()
    return AgentStatusResponse(
        engine_state=status.engine_state,
        engine_error=status.engine_error,
        thinking=status.thinking,
        speaking=status.speaking,
        conversation_id=status.conversation_id,
        turns=status.turns,
        max_turns=status.max_turns,
        last_question=status.last_question,
        last_answer=status.last_answer,
        default_system_prompt=DEFAULT_VOICE_AGENT_PROMPT,
    )


@router.get(
    "/voices",
    response_model=list[VoiceInfoResponse],
    summary="List voices",
    description="Voices available to the Voice Agent, best voices of each language first.",
)
def get_voices() -> list[VoiceInfoResponse]:
    """Return the voice catalog."""
    return [VoiceInfoResponse(**voice.__dict__) for voice in list_voices()]


@router.post(
    "/voices/preview",
    response_model=ResultResponse,
    status_code=202,
    summary="Preview a voice",
    description="Speak a short sample. Returns 409 while the voice engine is still loading.",
)
def preview_voice(body: VoicePreviewRequest, agent: AgentDep) -> ResultResponse:
    """Speak a sample sentence with the requested voice."""
    from groundcontrol.voice import is_known_voice

    if not is_known_voice(body.voice):
        raise HTTPException(status_code=422, detail=f"Unknown voice {body.voice!r}")
    try:
        agent.preview_voice(body.voice, body.speed, body.text)
    except VoiceAgentError as exc:
        status_code = 412 if exc.code == "voice_unavailable" else 409
        raise HTTPException(status_code=status_code, detail=exc.message) from exc
    return ResultResponse(ok=True)


@router.post(
    "/ask",
    response_model=TurnAcceptedResponse,
    status_code=202,
    summary="Ask a typed question",
    description="Answer a typed question out loud (no clipboard context). 409 if the LLM is off.",
)
def ask(body: AskRequest, agent: AgentDep) -> TurnAcceptedResponse:
    """Start answering a typed question."""
    if not get_settings().llm.enabled:
        raise HTTPException(status_code=409, detail="Enable the LLM to use the Voice Agent")
    turn_id = agent.ask(AgentQuestion(text=body.text.strip(), source="typed"))
    return TurnAcceptedResponse(turn_id=turn_id)


@router.post(
    "/stop",
    response_model=ResultResponse,
    summary="Stop the agent",
    description="Stop speaking and cancel the answer in progress.",
)
def stop(agent: AgentDep) -> ResultResponse:
    """Interrupt the current answer."""
    return ResultResponse(ok=agent.interrupt("api"))


@router.post(
    "/replay",
    response_model=ResultResponse,
    summary="Replay the last answer",
    description="Speak the last answer again from the cached audio.",
)
def replay(agent: AgentDep) -> ResultResponse:
    """Replay the last spoken answer."""
    return ResultResponse(ok=agent.replay_last())


@router.post(
    "/engine/start",
    response_model=ResultResponse,
    status_code=202,
    summary="Warm up the voice",
    description="Start loading the voice engine in the background.",
)
def start_engine(agent: AgentDep) -> ResultResponse:
    """Load the voice engine."""
    agent.warm_up()
    return ResultResponse(ok=True)


@router.get(
    "/conversation",
    response_model=ConversationResponse,
    summary="Current conversation",
    description="Exchanges the agent currently remembers.",
)
def get_conversation(memory: MemoryDep) -> ConversationResponse:
    """Return the remembered exchanges."""
    turns = memory.history()
    return ConversationResponse(
        conversation_id=memory.conversation_id,
        turns=[
            ConversationTurnResponse(
                id=t.id,
                created_at=t.created_at,
                question=t.question,
                answer=t.answer,
                interrupted=t.interrupted,
                context_summary=t.context_summary,
            )
            for t in turns
        ],
        max_turns=get_settings().voice_agent.memory_turns,
    )


@router.delete(
    "/conversation",
    status_code=204,
    summary="New conversation",
    description="Forget the current conversation and start a new one.",
)
def reset_conversation(agent: AgentDep) -> None:
    """Start a new conversation."""
    agent.new_conversation()
