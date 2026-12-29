"""Ground Control Voice Agent: answers spoken questions out loud and remembers the conversation.

Exported symbols
----------------
VoiceAgentService
    Protocol of the agent.
DefaultVoiceAgentService
    Streams the LLM answer into the voice engine with barge-in and graceful degradation.
ConversationMemory
    Last N exchanges, persisted, with idle expiry and RAM-only image recall.
AgentQuestion, AgentStatus, AgentTurnMetrics, VoiceAgentError
    Value types and the agent error.
build_agent_messages
    Chat messages for one turn.
router
    FastAPI router for ``/api/agent``.
"""

from __future__ import annotations

from groundcontrol.voice_agent._memory import ConversationMemory
from groundcontrol.voice_agent._prompt import build_agent_messages
from groundcontrol.voice_agent._routes import router
from groundcontrol.voice_agent._service import DefaultVoiceAgentService
from groundcontrol.voice_agent._types import (
    AgentQuestion,
    AgentStatus,
    AgentTurnMetrics,
    VoiceAgentError,
    VoiceAgentService,
)

__all__ = [
    "AgentQuestion",
    "AgentStatus",
    "AgentTurnMetrics",
    "ConversationMemory",
    "DefaultVoiceAgentService",
    "VoiceAgentError",
    "VoiceAgentService",
    "build_agent_messages",
    "router",
]
