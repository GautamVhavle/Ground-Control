"""Unit tests for the Voice Agent ConversationMemory."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from groundcontrol.config.settings import VoiceAgentSettings
from groundcontrol.database import AgentTurn, AgentTurnCreate, DatabaseError
from groundcontrol.llm import ImageAttachment
from groundcontrol.voice_agent import ConversationMemory

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.unit

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class FakeAgentTurnRepository:
    """In-memory :class:`~groundcontrol.database.AgentTurnRepository` with failure switches."""

    def __init__(self) -> None:
        """Start empty with every operation succeeding."""
        self.turns: list[AgentTurn] = []
        self.fail_add = False
        self.fail_recent = False
        self.fail_latest = False
        self.recent_calls: list[tuple[str, int]] = []

    def add(self, data: AgentTurnCreate) -> AgentTurn:
        """Store *data* with the next id."""
        if self.fail_add:
            raise DatabaseError("add failed")
        turn = AgentTurn(**asdict(data), id=len(self.turns) + 1)
        self.turns.append(turn)
        return turn

    def recent(self, conversation_id: str, limit: int) -> list[AgentTurn]:
        """Return the newest *limit* turns of a conversation, oldest first."""
        self.recent_calls.append((conversation_id, limit))
        if self.fail_recent:
            raise DatabaseError("recent failed")
        matching = [t for t in self.turns if t.conversation_id == conversation_id]
        return matching[-limit:]

    def latest_conversation(self) -> tuple[str, str] | None:
        """Return the conversation id and timestamp of the newest turn."""
        if self.fail_latest:
            raise DatabaseError("latest failed")
        if not self.turns:
            return None
        last = self.turns[-1]
        return last.conversation_id, last.created_at

    def delete_conversation(self, conversation_id: str) -> int:
        """Delete one conversation."""
        before = len(self.turns)
        self.turns = [t for t in self.turns if t.conversation_id != conversation_id]
        return before - len(self.turns)


class Clock:
    """Mutable fake ``now``."""

    def __init__(self, start: datetime = T0) -> None:
        """Start at *start*."""
        self.value = start

    def __call__(self) -> datetime:
        """Return the current fake time."""
        return self.value

    def advance(self, **kwargs: float) -> None:
        """Move the clock forward."""
        self.value += timedelta(**kwargs)


class SettingsBox:
    """Swappable Voice Agent settings provider."""

    def __init__(self, **overrides: object) -> None:
        """Start with defaults plus *overrides*."""
        self.value = VoiceAgentSettings().model_copy(update=overrides)

    def __call__(self) -> VoiceAgentSettings:
        """Return the current settings."""
        return self.value

    def update(self, **overrides: object) -> None:
        """Swap in settings with *overrides* applied."""
        self.value = self.value.model_copy(update=overrides)


def make_turn(
    conversation_id: str, *, created_at: datetime | str = T0, question: str = "q"
) -> AgentTurnCreate:
    """Return a turn to store."""
    stamp = created_at if isinstance(created_at, str) else created_at.isoformat()
    return AgentTurnCreate(
        conversation_id=conversation_id, created_at=stamp, question=question, answer="a"
    )


def image(source: str = "screenshot") -> ImageAttachment:
    """Return a tiny image attachment."""
    return ImageAttachment(mime="image/png", data=b"png", width=1, height=1, source=source)


@pytest.fixture
def repo() -> FakeAgentTurnRepository:
    """Return an empty fake repository."""
    return FakeAgentTurnRepository()


@pytest.fixture
def clock() -> Clock:
    """Return a fake clock at :data:`T0`."""
    return Clock()


@pytest.fixture
def settings() -> SettingsBox:
    """Return default Voice Agent settings."""
    return SettingsBox()


@pytest.fixture
def make_memory(
    repo: FakeAgentTurnRepository, clock: Clock, settings: SettingsBox
) -> Callable[[], ConversationMemory]:
    """Return a factory for memories over the shared fakes."""
    return lambda: ConversationMemory(repo, settings, now=clock)


class TestResume:
    def test_new_conversation_when_repository_empty(
        self, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        memory = make_memory()

        assert len(memory.conversation_id) == 32
        assert memory.remembered_turns() == 0

    def test_resumes_latest_conversation_within_idle_window(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        for _ in range(3):
            repo.add(make_turn("old", created_at=T0 - timedelta(minutes=10)))

        memory = make_memory()

        assert memory.conversation_id == "old"
        assert memory.remembered_turns() == 3

    def test_resume_count_capped_by_memory_turns(
        self,
        repo: FakeAgentTurnRepository,
        settings: SettingsBox,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        settings.update(memory_turns=2)
        for _ in range(4):
            repo.add(make_turn("old", created_at=T0))

        memory = make_memory()

        assert memory.conversation_id == "old"
        assert memory.remembered_turns() == 2

    def test_expired_conversation_is_not_resumed(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        repo.add(make_turn("old", created_at=T0 - timedelta(minutes=31)))

        memory = make_memory()

        assert memory.conversation_id != "old"
        assert memory.remembered_turns() == 0

    def test_idle_reset_zero_never_expires(
        self,
        repo: FakeAgentTurnRepository,
        settings: SettingsBox,
        clock: Clock,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        settings.update(idle_reset_minutes=0)
        repo.add(make_turn("old", created_at=T0 - timedelta(days=30)))

        memory = make_memory()
        clock.advance(days=5)

        assert memory.conversation_id == "old"
        assert memory.remembered_turns() == 1

    def test_naive_timestamp_is_treated_as_utc(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        naive = (T0 - timedelta(minutes=5)).replace(tzinfo=None).isoformat()
        repo.add(make_turn("old", created_at=naive))

        assert make_memory().conversation_id == "old"

    def test_unparseable_timestamp_starts_new_conversation(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        repo.add(make_turn("old", created_at="not-a-date"))

        assert make_memory().conversation_id != "old"

    def test_latest_lookup_failure_starts_new_conversation(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        repo.add(make_turn("old"))
        repo.fail_latest = True

        assert make_memory().conversation_id != "old"

    def test_recent_failure_during_resume_starts_new_conversation(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        repo.add(make_turn("old"))
        repo.fail_recent = True

        memory = make_memory()

        assert memory.conversation_id != "old"
        assert memory.remembered_turns() == 0


class TestHistory:
    def test_history_limited_by_memory_turns(
        self,
        repo: FakeAgentTurnRepository,
        settings: SettingsBox,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        memory = make_memory()
        for i in range(6):
            memory.record(make_turn(memory.conversation_id, question=f"q{i}"))

        assert [t.question for t in memory.history()] == ["q1", "q2", "q3", "q4", "q5"]

        settings.update(memory_turns=2)

        assert [t.question for t in memory.history()] == ["q4", "q5"]
        assert memory.remembered_turns() == 2
        assert repo.recent_calls[-1] == (memory.conversation_id, 2)

    def test_history_database_error_returns_empty(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        memory = make_memory()
        memory.record(make_turn(memory.conversation_id))
        repo.fail_recent = True

        assert memory.history() == []


class TestRecord:
    def test_record_increments_count_and_stores(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        memory = make_memory()

        stored = memory.record(make_turn(memory.conversation_id))

        assert stored is not None
        assert stored.id == 1
        assert repo.turns == [stored]
        assert memory.remembered_turns() == 1

    def test_record_database_error_returns_none_but_counts(
        self,
        repo: FakeAgentTurnRepository,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        memory = make_memory()
        repo.fail_add = True

        assert memory.record(make_turn(memory.conversation_id)) is None
        assert memory.remembered_turns() == 1

    def test_remembered_turns_capped(
        self, settings: SettingsBox, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        settings.update(memory_turns=3)
        memory = make_memory()
        for _ in range(7):
            memory.record(make_turn(memory.conversation_id))

        assert memory.remembered_turns() == 3


class TestIdleExpiry:
    def test_idle_expiry_resets_conversation_and_images(
        self, clock: Clock, settings: SettingsBox, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        settings.update(remember_last_image=True)
        memory = make_memory()
        first_id = memory.conversation_id
        memory.record(make_turn(first_id))
        memory.remember_images([image()])
        memory.mark_consumed(7)

        clock.advance(minutes=29)
        assert memory.conversation_id == first_id
        assert memory.remembered_images() == (image(),)

        clock.advance(minutes=2)

        assert memory.remembered_images() == ()
        assert memory.conversation_id != first_id
        assert memory.remembered_turns() == 0
        assert memory.is_fresh(7)

    def test_history_after_expiry_uses_new_conversation(
        self,
        repo: FakeAgentTurnRepository,
        clock: Clock,
        make_memory: Callable[[], ConversationMemory],
    ) -> None:
        memory = make_memory()
        memory.record(make_turn(memory.conversation_id))
        clock.advance(hours=1)

        assert memory.history() == []
        assert repo.recent_calls[-1][0] == memory.conversation_id

    def test_no_expiry_without_activity(
        self, clock: Clock, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        memory = make_memory()
        first_id = memory.conversation_id
        clock.advance(days=1)

        assert memory.conversation_id == first_id


class TestResetAndImages:
    def test_reset_starts_new_conversation(
        self, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        memory = make_memory()
        first_id = memory.conversation_id
        memory.record(make_turn(first_id))
        memory.remember_images([image()])
        memory.mark_consumed(3)

        memory.reset()

        assert memory.conversation_id != first_id
        assert memory.remembered_turns() == 0
        assert memory.remembered_images() == ()
        assert memory.is_fresh(3)

    def test_remember_images_respects_setting(
        self, settings: SettingsBox, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        settings.update(remember_last_image=False)
        memory = make_memory()

        memory.remember_images([image()])
        settings.update(remember_last_image=True)

        assert memory.remembered_images() == ()

    def test_images_not_remembered_by_default(
        self, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        assert VoiceAgentSettings().remember_last_image is False
        memory = make_memory()

        memory.remember_images([image()])

        assert memory.remembered_images() == ()

    def test_remembered_images_hidden_when_setting_turned_off(
        self, settings: SettingsBox, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        settings.update(remember_last_image=True)
        memory = make_memory()
        memory.remember_images([image("a"), image("b")])
        assert memory.remembered_images() == (image("a"), image("b"))

        settings.update(remember_last_image=False)

        assert memory.remembered_images() == ()

    def test_remember_empty_images_keeps_previous(
        self, settings: SettingsBox, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        settings.update(remember_last_image=True)
        memory = make_memory()
        memory.remember_images([image()])

        memory.remember_images([])

        assert memory.remembered_images() == (image(),)

    def test_is_fresh_and_mark_consumed(
        self, make_memory: Callable[[], ConversationMemory]
    ) -> None:
        memory = make_memory()
        assert memory.is_fresh(1)

        memory.mark_consumed(1)

        assert not memory.is_fresh(1)
        assert memory.is_fresh(2)
