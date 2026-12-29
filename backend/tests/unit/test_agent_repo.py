"""Unit tests for SQLiteAgentTurnRepository and migration 0004 (agent_turns)."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

import pytest

from groundcontrol.database._agent_repo import (
    AgentTurn,
    AgentTurnCreate,
    SQLiteAgentTurnRepository,
)
from groundcontrol.database._connection import DatabaseManager
from groundcontrol.database._migrations import MigrationRunner

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit

_PRIOR_MIGRATIONS = ("0001_initial", "0002_drop_logs_table", "0003_transcript_stt_latency")


@pytest.fixture
def manager(tmp_path: Path) -> DatabaseManager:
    """Return a manager for a fresh, fully migrated database."""
    mgr = DatabaseManager(tmp_path / "t.db")
    MigrationRunner(mgr).run()
    return mgr


@pytest.fixture
def repo(manager: DatabaseManager) -> SQLiteAgentTurnRepository:
    """Return a repository over the migrated database."""
    return SQLiteAgentTurnRepository(manager)


def _turn(
    conversation_id: str = "conv-a",
    *,
    question: str = "q",
    answer: str = "a",
    created_at: str = "2026-01-01T00:00:00+00:00",
    interrupted: bool = False,
) -> AgentTurnCreate:
    return AgentTurnCreate(
        conversation_id=conversation_id,
        created_at=created_at,
        question=question,
        answer=answer,
        interrupted=interrupted,
    )


def _table_names(mgr: DatabaseManager) -> set[str]:
    with mgr.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {str(r[0]) for r in rows}


def _index_names(mgr: DatabaseManager) -> set[str]:
    with mgr.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    return {str(r[0]) for r in rows}


def _versions(mgr: DatabaseManager) -> list[int]:
    with mgr.connect() as conn:
        return [int(r[0]) for r in conn.execute("SELECT version FROM _migrations ORDER BY 1")]


def _seed_version_three_db(mgr: DatabaseManager) -> None:
    mgr.ensure_parent_dir()
    for name in _PRIOR_MIGRATIONS:
        module = importlib.import_module(f"groundcontrol.database.migrations.{name}")
        with mgr.connect_raw() as conn:
            module.up(conn)
            conn.execute(
                "INSERT INTO _migrations (version, applied_at, description) VALUES (?, 'now', 'x')",
                (module.VERSION,),
            )
            conn.commit()


class TestAgentTurnsMigration:
    def test_fresh_database_has_table_and_index(self, manager: DatabaseManager) -> None:
        assert "agent_turns" in _table_names(manager)
        assert "idx_agent_turns_conversation" in _index_names(manager)
        assert _versions(manager)[-1] == 4

    def test_version_three_database_is_upgraded(self, tmp_path: Path) -> None:
        mgr = DatabaseManager(tmp_path / "t.db")
        _seed_version_three_db(mgr)
        assert "agent_turns" not in _table_names(mgr)

        applied = MigrationRunner(mgr).run()

        assert applied == 1
        assert "agent_turns" in _table_names(mgr)
        assert "idx_agent_turns_conversation" in _index_names(mgr)
        assert _versions(mgr) == [1, 2, 3, 4]
        assert MigrationRunner(mgr).run() == 0

    def test_index_covers_conversation_and_id(self, manager: DatabaseManager) -> None:
        with manager.connect() as conn:
            cols = [
                str(r["name"])
                for r in conn.execute("PRAGMA index_info(idx_agent_turns_conversation)")
            ]
        assert cols == ["conversation_id", "id"]

    def test_up_is_idempotent(self, manager: DatabaseManager) -> None:
        module = importlib.import_module("groundcontrol.database.migrations.0004_agent_turns")
        with manager.connect_raw() as conn:
            module.up(conn)
            module.up(conn)
        assert "agent_turns" in _table_names(manager)


class TestSQLiteAgentTurnRepository:
    def test_add_returns_turn_with_id_and_all_fields(self, repo: SQLiteAgentTurnRepository) -> None:
        data = AgentTurnCreate(
            conversation_id="c",
            created_at="2026-01-01T00:00:00+00:00",
            question="what?",
            answer="that.",
            interrupted=True,
            context_summary="screenshot",
            llm_model="m",
            voice="af_heart",
            stt_ms=1.5,
            llm_ttft_ms=2.5,
            first_audio_ms=3.5,
            total_ms=4.5,
        )

        stored = repo.add(data)

        assert isinstance(stored, AgentTurn)
        assert stored.id > 0
        assert repo.recent("c", 5) == [stored]

    def test_interrupted_flag_round_trips(self, repo: SQLiteAgentTurnRepository) -> None:
        repo.add(_turn(interrupted=True))
        repo.add(_turn(interrupted=False))

        flags = [t.interrupted for t in repo.recent("conv-a", 5)]

        assert flags == [True, False]
        assert all(isinstance(f, bool) for f in flags)

    def test_recent_returns_newest_n_oldest_first(self, repo: SQLiteAgentTurnRepository) -> None:
        for i in range(5):
            repo.add(_turn(question=f"q{i}"))
        repo.add(_turn("conv-b", question="other"))

        turns = repo.recent("conv-a", 3)

        assert [t.question for t in turns] == ["q2", "q3", "q4"]
        assert [t.id for t in turns] == sorted(t.id for t in turns)

    def test_recent_unknown_conversation_is_empty(self, repo: SQLiteAgentTurnRepository) -> None:
        assert repo.recent("missing", 5) == []

    def test_latest_conversation_none_when_empty(self, repo: SQLiteAgentTurnRepository) -> None:
        assert repo.latest_conversation() is None

    def test_latest_conversation_is_newest_row(self, repo: SQLiteAgentTurnRepository) -> None:
        repo.add(_turn("conv-a", created_at="2026-01-02T00:00:00+00:00"))
        repo.add(_turn("conv-b", created_at="2026-01-01T00:00:00+00:00"))

        assert repo.latest_conversation() == ("conv-b", "2026-01-01T00:00:00+00:00")

    def test_delete_conversation_removes_only_that_conversation(
        self, repo: SQLiteAgentTurnRepository
    ) -> None:
        repo.add(_turn("conv-a"))
        repo.add(_turn("conv-a"))
        repo.add(_turn("conv-b"))

        deleted = repo.delete_conversation("conv-a")

        assert deleted == 2
        assert repo.recent("conv-a", 5) == []
        assert len(repo.recent("conv-b", 5)) == 1
        assert repo.delete_conversation("conv-a") == 0
