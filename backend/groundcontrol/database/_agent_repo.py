"""SQLite repository for Voice Agent conversation turns."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import sqlite3

    from groundcontrol.database._connection import DatabaseManager


@dataclass(frozen=True)
class AgentTurnCreate:
    """Fields required to store one Voice Agent exchange.

    Attributes:
        conversation_id: Conversation the exchange belongs to.
        created_at: ISO-8601 UTC timestamp.
        question: Transcribed (or typed) question.
        answer: The answer text (possibly partial when interrupted).
        interrupted: ``True`` when the answer was cut short.
        context_summary: Label of the context that was attached, if any.
        llm_model: Model that produced the answer, if known.
        voice: Voice used to speak the answer.
        stt_ms: Speech-to-text latency.
        llm_ttft_ms: Time until the first LLM token.
        first_audio_ms: Time from the question until speech started.
        total_ms: Time from the question until the turn finished.
    """

    conversation_id: str
    created_at: str
    question: str
    answer: str
    interrupted: bool = False
    context_summary: str | None = None
    llm_model: str | None = None
    voice: str | None = None
    stt_ms: float | None = None
    llm_ttft_ms: float | None = None
    first_audio_ms: float | None = None
    total_ms: float | None = None


@dataclass(frozen=True)
class AgentTurn(AgentTurnCreate):
    """A persisted Voice Agent exchange.

    Attributes:
        id: Row id.
    """

    id: int = 0


class AgentTurnRepository(Protocol):
    """Persistence for Voice Agent conversation memory."""

    def add(self, data: AgentTurnCreate) -> AgentTurn:
        """Store one exchange and return it with its id."""
        ...

    def recent(self, conversation_id: str, limit: int) -> list[AgentTurn]:
        """Return the newest *limit* exchanges of a conversation, oldest first."""
        ...

    def latest_conversation(self) -> tuple[str, str] | None:
        """Return ``(conversation_id, created_at)`` of the newest exchange, if any."""
        ...

    def delete_conversation(self, conversation_id: str) -> int:
        """Delete every exchange of a conversation; return the number deleted."""
        ...


_COLUMNS = (
    "id, conversation_id, created_at, question, answer, interrupted, context_summary, "
    "llm_model, voice, stt_ms, llm_ttft_ms, first_audio_ms, total_ms"
)


def _row_to_turn(row: sqlite3.Row) -> AgentTurn:
    return AgentTurn(
        id=int(row["id"]),
        conversation_id=str(row["conversation_id"]),
        created_at=str(row["created_at"]),
        question=str(row["question"]),
        answer=str(row["answer"]),
        interrupted=bool(row["interrupted"]),
        context_summary=row["context_summary"],
        llm_model=row["llm_model"],
        voice=row["voice"],
        stt_ms=row["stt_ms"],
        llm_ttft_ms=row["llm_ttft_ms"],
        first_audio_ms=row["first_audio_ms"],
        total_ms=row["total_ms"],
    )


class SQLiteAgentTurnRepository:
    """:class:`AgentTurnRepository` backed by the ``agent_turns`` table."""

    def __init__(self, manager: DatabaseManager) -> None:
        """Use *manager* for every connection."""
        self._manager = manager

    def add(self, data: AgentTurnCreate) -> AgentTurn:
        """Insert one exchange."""
        with self._manager.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO agent_turns (
                    conversation_id, created_at, question, answer, interrupted,
                    context_summary, llm_model, voice, stt_ms, llm_ttft_ms,
                    first_audio_ms, total_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.conversation_id,
                    data.created_at,
                    data.question,
                    data.answer,
                    int(data.interrupted),
                    data.context_summary,
                    data.llm_model,
                    data.voice,
                    data.stt_ms,
                    data.llm_ttft_ms,
                    data.first_audio_ms,
                    data.total_ms,
                ),
            )
            row_id = int(cursor.lastrowid or 0)
        return AgentTurn(**asdict(data), id=row_id)

    def recent(self, conversation_id: str, limit: int) -> list[AgentTurn]:
        """Return the newest *limit* exchanges, oldest first."""
        with self._manager.connect() as conn:
            rows = conn.execute(
                f"SELECT {_COLUMNS} FROM agent_turns WHERE conversation_id = ? "  # noqa: S608
                "ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [_row_to_turn(row) for row in reversed(rows)]

    def latest_conversation(self) -> tuple[str, str] | None:
        """Return the conversation id and timestamp of the newest exchange."""
        with self._manager.connect() as conn:
            row = conn.execute(
                "SELECT conversation_id, created_at FROM agent_turns ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return None if row is None else (str(row[0]), str(row[1]))

    def delete_conversation(self, conversation_id: str) -> int:
        """Delete one conversation."""
        with self._manager.connect() as conn:
            cursor = conn.execute(
                "DELETE FROM agent_turns WHERE conversation_id = ?", (conversation_id,)
            )
            return cursor.rowcount
