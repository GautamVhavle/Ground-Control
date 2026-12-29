"""Build the chat messages for one Voice Agent turn."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from groundcontrol.context import render_context_block
from groundcontrol.llm import ChatMessage

if TYPE_CHECKING:
    from collections.abc import Sequence

    from groundcontrol.config.settings import AnswerLength, VoiceAgentSettings
    from groundcontrol.context import CapturedContext
    from groundcontrol.database import AgentTurn
    from groundcontrol.llm import ImageAttachment

LENGTH_HINTS: Final[dict[str, str]] = {
    "short": "Answer in at most two short sentences.",
    "balanced": "Answer in about three to five sentences.",
    "detailed": "You may answer in detail, but keep a natural spoken style.",
}
# Repeated next to the question: models follow instructions near the end of the prompt far
# better than the ones in the system prompt, especially when an image is attached.
LENGTH_REMINDERS: Final[dict[str, str]] = {
    "short": "(Answer in one or two short spoken sentences, without lists or markdown.)",
    "balanced": "(Answer in a few short spoken sentences, without lists or markdown.)",
    "detailed": "",
}
MAX_TOKENS: Final[dict[str, int]] = {"short": 160, "balanced": 350, "detailed": 800}
NO_VISION_NOTE: Final = (
    "(The user shared an image, but the current model cannot see images. Say so briefly if "
    "the question depends on it.)"
)
INTERRUPTED_NOTE: Final = " [the user interrupted this answer]"


def max_tokens_for(length: AnswerLength) -> int:
    """Return the generation budget for an answer length."""
    return MAX_TOKENS[length]


def build_agent_messages(
    settings: VoiceAgentSettings,
    history: Sequence[AgentTurn],
    question: str,
    context: CapturedContext | None,
    *,
    images: Sequence[ImageAttachment],
    vision: bool,
) -> list[ChatMessage]:
    """Return system prompt, remembered exchanges and the new question as chat messages.

    *context* is the fresh clipboard context to include as text (``None`` when it was already
    sent in an earlier turn or context is disabled); *images* are the images to attach (the
    current ones, or the remembered ones for a follow-up).
    """
    system = f"{settings.system_prompt.strip()}\n\n{LENGTH_HINTS[settings.answer_length]}"
    messages = [ChatMessage("system", system)]
    for turn in history:
        messages.append(ChatMessage("user", turn.question))
        answer = turn.answer + (INTERRUPTED_NOTE if turn.interrupted else "")
        messages.append(ChatMessage("assistant", answer))

    parts = [question]
    block = render_context_block(context)
    if block:
        parts.append(f"Context the user shared:\n{block}")
    if images and not vision:
        parts.append(NO_VISION_NOTE)
    reminder = LENGTH_REMINDERS[settings.answer_length]
    if reminder:
        parts.append(reminder)
    attached = tuple(images) if vision else ()
    messages.append(ChatMessage("user", "\n\n".join(parts), attached))
    return messages
