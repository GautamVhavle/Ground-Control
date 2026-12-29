"""Conversation memory: the last N exchanges, persisted, with idle expiry and image recall."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.database import DatabaseError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from groundcontrol.config.settings import VoiceAgentSettings
    from groundcontrol.database import AgentTurn, AgentTurnCreate, AgentTurnRepository
    from groundcontrol.llm import ImageAttachment


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _parse(timestamp: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


class ConversationMemory:
    """Remembers the current conversation for the Voice Agent.

    Exchanges are stored in SQLite so a conversation survives a restart. A conversation
    expires after ``idle_reset_minutes`` without activity (0 = never). The last image is kept
    in RAM only, so a follow-up question can still refer to a screenshot.
    """

    def __init__(
        self,
        repository: AgentTurnRepository,
        settings: Callable[[], VoiceAgentSettings],
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        """Resume the latest conversation if it has not expired, otherwise start a new one."""
        self._repository = repository
        self._settings = settings
        self._now = now
        self._lock = threading.RLock()
        self._images: tuple[ImageAttachment, ...] = ()
        self._consumed_sequence: int | None = None
        self._conversation_id = uuid.uuid4().hex
        self._last_activity: datetime | None = None
        self._count = 0
        self._resume()

    @property
    def conversation_id(self) -> str:
        """Id of the current conversation."""
        with self._lock:
            self._expire_if_idle()
            return self._conversation_id

    def remembered_turns(self) -> int:
        """Exchanges of the current conversation that are sent as context (capped)."""
        with self._lock:
            self._expire_if_idle()
            return min(self._count, self._settings().memory_turns)

    def history(self) -> list[AgentTurn]:
        """Return the remembered exchanges, oldest first (empty on database errors)."""
        with self._lock:
            self._expire_if_idle()
            conversation_id = self._conversation_id
        try:
            return self._repository.recent(conversation_id, self._settings().memory_turns)
        except DatabaseError:
            logger.exception("Failed to load the agent conversation")
            return []

    def record(self, turn: AgentTurnCreate) -> AgentTurn | None:
        """Store one exchange of the current conversation; ``None`` on database errors."""
        with self._lock:
            self._last_activity = self._now()
            self._count += 1
        try:
            return self._repository.add(turn)
        except DatabaseError:
            logger.exception("Failed to store the agent turn")
            return None

    def reset(self) -> None:
        """Start a new conversation; forget the remembered image and context."""
        with self._lock:
            self._conversation_id = uuid.uuid4().hex
            self._last_activity = None
            self._count = 0
            self._images = ()
            self._consumed_sequence = None
        logger.info("Agent conversation reset")

    def remember_images(self, images: Sequence[ImageAttachment]) -> None:
        """Keep *images* for follow-up questions (only when enabled in the settings)."""
        if not images or not self._settings().remember_last_image:
            return
        with self._lock:
            self._images = tuple(images)

    def remembered_images(self) -> tuple[ImageAttachment, ...]:
        """Images from an earlier turn of this conversation, if remembering is enabled."""
        with self._lock:
            self._expire_if_idle()
            return self._images if self._settings().remember_last_image else ()

    def is_fresh(self, sequence: int) -> bool:
        """``True`` when clipboard content *sequence* has not been sent in this conversation."""
        with self._lock:
            return self._consumed_sequence != sequence

    def mark_consumed(self, sequence: int) -> None:
        """Record that clipboard content *sequence* was sent to the model."""
        with self._lock:
            self._consumed_sequence = sequence

    # ------------------------------------------------------------------

    def _idle_limit(self) -> timedelta | None:
        minutes = self._settings().idle_reset_minutes
        return timedelta(minutes=minutes) if minutes > 0 else None

    def _expire_if_idle(self) -> None:
        limit = self._idle_limit()
        if limit is None or self._last_activity is None:
            return
        if self._now() - self._last_activity > limit:
            logger.info("Agent conversation expired after inactivity")
            self.reset()

    def _resume(self) -> None:
        try:
            latest = self._repository.latest_conversation()
        except DatabaseError:
            logger.exception("Failed to look up the last agent conversation")
            return
        if latest is None:
            return
        conversation_id, created_at = latest
        last = _parse(created_at)
        limit = self._idle_limit()
        if last is None or (limit is not None and self._now() - last > limit):
            return
        try:
            count = len(self._repository.recent(conversation_id, self._settings().memory_turns))
        except DatabaseError:
            logger.exception("Failed to load the last agent conversation")
            return
        self._conversation_id = conversation_id
        self._last_activity = last
        self._count = count
        logger.info("Resumed agent conversation", turns=count)
