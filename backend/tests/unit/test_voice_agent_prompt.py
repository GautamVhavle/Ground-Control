"""Unit tests for the Voice Agent prompt builder."""

from __future__ import annotations

import pytest

from groundcontrol.config.settings import AnswerLength, VoiceAgentSettings
from groundcontrol.context import CapturedContext
from groundcontrol.database import AgentTurn
from groundcontrol.llm import ImageAttachment
from groundcontrol.voice_agent import build_agent_messages
from groundcontrol.voice_agent._prompt import (
    INTERRUPTED_NOTE,
    LENGTH_HINTS,
    LENGTH_REMINDERS,
    MAX_TOKENS,
    NO_VISION_NOTE,
    max_tokens_for,
)

pytestmark = pytest.mark.unit

IMAGE = ImageAttachment(mime="image/png", data=b"x", width=2, height=2, source="screenshot")


def _turn(question: str, answer: str, *, interrupted: bool = False) -> AgentTurn:
    return AgentTurn(
        conversation_id="c",
        created_at="2026-01-01T00:00:00+00:00",
        question=question,
        answer=answer,
        interrupted=interrupted,
        id=1,
    )


@pytest.mark.parametrize("length", ["short", "balanced", "detailed"])
def test_max_tokens_for_each_length(length: AnswerLength) -> None:
    assert length in MAX_TOKENS
    assert max_tokens_for(length) == MAX_TOKENS[length]


def test_max_tokens_grow_with_length() -> None:
    assert max_tokens_for("short") < max_tokens_for("balanced") < max_tokens_for("detailed")


@pytest.mark.parametrize("length", ["short", "balanced", "detailed"])
def test_system_prompt_has_length_hint(length: AnswerLength) -> None:
    settings = VoiceAgentSettings(system_prompt="  Be nice.  ", answer_length=length)

    messages = build_agent_messages(settings, [], "hi", None, images=[], vision=True)

    assert messages[0].role == "system"
    assert messages[0].content == f"Be nice.\n\n{LENGTH_HINTS[length]}"


def test_no_history_gives_system_and_question() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [], "What time?", None, images=[], vision=False
    )

    assert [m.role for m in messages] == ["system", "user"]
    assert messages[1].content == f"What time?\n\n{LENGTH_REMINDERS['balanced']}"
    assert messages[1].images == ()


def test_history_alternates_with_interrupted_note() -> None:
    history = [_turn("q1", "a1"), _turn("q2", "a2", interrupted=True)]

    messages = build_agent_messages(
        VoiceAgentSettings(), history, "q3", None, images=[], vision=True
    )

    assert [(m.role, m.content) for m in messages[1:]] == [
        ("user", "q1"),
        ("assistant", "a1"),
        ("user", "q2"),
        ("assistant", "a2" + INTERRUPTED_NOTE),
        ("user", f"q3\n\n{LENGTH_REMINDERS['balanced']}"),
    ]


def test_context_block_included_when_context_passed() -> None:
    context = CapturedContext(text="copied stuff", sequence=4)

    messages = build_agent_messages(
        VoiceAgentSettings(), [], "Explain", context, images=[], vision=True
    )

    content = messages[-1].content
    assert content.startswith("Explain\n\nContext the user shared:\n")
    assert "copied stuff" in content


def test_empty_context_adds_no_block() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [], "Explain", CapturedContext(), images=[], vision=True
    )

    assert messages[-1].content == f"Explain\n\n{LENGTH_REMINDERS['balanced']}"


def test_no_context_block_without_context() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [], "Explain", None, images=[], vision=True
    )

    assert "Context the user shared" not in messages[-1].content


def test_images_attached_with_vision() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [], "What is this?", None, images=[IMAGE], vision=True
    )

    assert messages[-1].images == (IMAGE,)
    assert NO_VISION_NOTE not in messages[-1].content


def test_images_without_vision_add_note_and_no_attachment() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [], "What is this?", None, images=[IMAGE], vision=False
    )

    assert messages[-1].images == ()
    assert messages[-1].content == (
        f"What is this?\n\n{NO_VISION_NOTE}\n\n{LENGTH_REMINDERS['balanced']}"
    )


def test_history_messages_never_carry_images() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(), [_turn("q", "a")], "next", None, images=[IMAGE], vision=True
    )

    assert all(m.images == () for m in messages[:-1])


@pytest.mark.parametrize("length", ["short", "balanced"])
def test_length_reminder_is_last_part_of_user_message(length: AnswerLength) -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(answer_length=length), [], "Why?", None, images=[], vision=True
    )

    assert messages[-1].content == f"Why?\n\n{LENGTH_REMINDERS[length]}"
    assert messages[-1].content.endswith(LENGTH_REMINDERS[length])


def test_length_reminders_differ_between_short_and_balanced() -> None:
    assert LENGTH_REMINDERS["short"] != LENGTH_REMINDERS["balanced"]
    assert LENGTH_REMINDERS["short"]
    assert LENGTH_REMINDERS["balanced"]


def test_detailed_length_adds_no_reminder() -> None:
    assert LENGTH_REMINDERS["detailed"] == ""

    messages = build_agent_messages(
        VoiceAgentSettings(answer_length="detailed"), [], "Why?", None, images=[], vision=True
    )

    assert messages[-1].content == "Why?"


def test_reminder_not_added_to_system_or_history_messages() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(answer_length="short"),
        [_turn("q", "a")],
        "next",
        None,
        images=[],
        vision=True,
    )

    reminder = LENGTH_REMINDERS["short"]
    assert [reminder in m.content for m in messages] == [False, False, False, True]


@pytest.mark.parametrize("length", ["short", "balanced"])
def test_reminder_comes_after_context_and_no_vision_note(length: AnswerLength) -> None:
    context = CapturedContext(text="copied stuff", sequence=4)

    messages = build_agent_messages(
        VoiceAgentSettings(answer_length=length),
        [],
        "Explain",
        context,
        images=[IMAGE],
        vision=False,
    )

    content = messages[-1].content
    reminder = LENGTH_REMINDERS[length]
    assert content.startswith("Explain\n\nContext the user shared:\n")
    assert content.endswith(f"\n\n{NO_VISION_NOTE}\n\n{reminder}")
    assert content.index("copied stuff") < content.index(NO_VISION_NOTE) < content.index(reminder)
    assert content.count(reminder) == 1


def test_reminder_comes_after_context_with_vision() -> None:
    context = CapturedContext(text="copied stuff", sequence=4)

    messages = build_agent_messages(
        VoiceAgentSettings(answer_length="short"),
        [],
        "Explain",
        context,
        images=[IMAGE],
        vision=True,
    )

    assert messages[-1].images == (IMAGE,)
    content = messages[-1].content
    assert content.endswith(LENGTH_REMINDERS["short"])
    assert content.index("copied stuff") < content.index(LENGTH_REMINDERS["short"])
    assert NO_VISION_NOTE not in messages[-1].content


def test_detailed_with_context_and_no_vision_note_ends_with_note() -> None:
    messages = build_agent_messages(
        VoiceAgentSettings(answer_length="detailed"),
        [],
        "Explain",
        CapturedContext(text="copied stuff", sequence=4),
        images=[IMAGE],
        vision=False,
    )

    assert messages[-1].content.endswith(NO_VISION_NOTE)
