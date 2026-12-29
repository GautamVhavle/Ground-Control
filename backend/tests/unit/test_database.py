"""Unit tests for SQLiteTranscriptRepository, DatabaseManager, and related types."""

from __future__ import annotations

import importlib
from dataclasses import replace
from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock

import pytest

from groundcontrol.database._connection import DatabaseManager
from groundcontrol.database._migrations import MigrationRunner, _discover_migrations
from groundcontrol.database._transcript_repo import SQLiteTranscriptRepository
from groundcontrol.database._types import (
    DatabaseError,
    TranscriptCreateData,
    TranscriptFilters,
    TranscriptPage,
    TranscriptRecord,
    TranscriptStats,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def manager(tmp_db_path: Path) -> DatabaseManager:
    """Return a DatabaseManager pointed at a fresh temp database with schema applied."""
    mgr = DatabaseManager(tmp_db_path)
    runner = MigrationRunner(mgr)
    runner.run()
    return mgr


@pytest.fixture
def repo(manager: DatabaseManager) -> SQLiteTranscriptRepository:
    """Return a repository backed by a fresh migrated database."""
    return SQLiteTranscriptRepository(manager)


def _make_data(
    *,
    created_at: str = "2024-01-01T12:00:00",
    raw_text: str = "hello world",
    speech_model: str = "base",
    language: str | None = "en",
    latency_ms: float = 500.0,
    audio_duration_ms: float = 2000.0,
    device: str = "default",
    favorite: bool = False,
    tags: list[str] | None = None,
    stt_latency_ms: float | None = None,
) -> TranscriptCreateData:
    return TranscriptCreateData(
        created_at=created_at,
        language=language,
        speech_model=speech_model,
        llm_model=None,
        raw_text=raw_text,
        corrected_text=None,
        latency_ms=latency_ms,
        audio_duration_ms=audio_duration_ms,
        device=device,
        favorite=favorite,
        tags=tags or [],
        stt_latency_ms=stt_latency_ms,
    )


# ---------------------------------------------------------------------------
# DatabaseManager
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDatabaseManager:
    def test_connect_yields_connection(self, manager: DatabaseManager) -> None:
        with manager.connect() as conn:
            row = conn.execute("SELECT 1").fetchone()
        assert row[0] == 1

    def test_connect_sets_row_factory(self, manager: DatabaseManager) -> None:
        with manager.connect() as conn:
            conn.execute(
                "INSERT INTO transcripts "
                "(created_at, speech_model, raw_text, latency_ms, audio_duration_ms, device, favorite) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("2024-01-01T00:00:00", "base", "test", 100.0, 500.0, "mic", 0),
            )
            row = conn.execute("SELECT * FROM transcripts LIMIT 1").fetchone()
        assert row["raw_text"] == "test"

    def test_connect_wraps_sqlite_error_as_database_error(self, tmp_path: Path) -> None:
        # Point at a path whose parent doesn't exist - connect_raw succeeds because
        # SQLite creates the file, but we can test via a read-only scenario:
        # Easier: use a non-existent grandparent path.
        bad_path = tmp_path / "nonexistent_dir" / "sub" / "db.sqlite"
        mgr = DatabaseManager(bad_path)
        # ensure_parent_dir not called → parent missing → sqlite3 raises OperationalError
        with pytest.raises(DatabaseError), mgr.connect():
            pass

    def test_db_path_property(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        assert mgr.db_path == tmp_db_path

    def test_ensure_parent_dir_creates_directory(self, tmp_path: Path) -> None:
        nested = tmp_path / "a" / "b" / "c" / "db.sqlite"
        mgr = DatabaseManager(nested)
        mgr.ensure_parent_dir()
        assert nested.parent.exists()


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - create
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptCreate:
    def test_create_returns_record_with_id(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data())
        assert record.id is not None
        assert record.id > 0

    def test_create_persists_fields(self, repo: SQLiteTranscriptRepository) -> None:
        data = _make_data(raw_text="hello", speech_model="medium", language="fr")
        record = repo.create(data)
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.raw_text == "hello"
        assert fetched.speech_model == "medium"
        assert fetched.language == "fr"

    def test_create_with_tags(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(tags=["important", "work"]))
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.tags == ["important", "work"]

    def test_create_with_favorite_true(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(favorite=True))
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.favorite is True

    def test_create_round_trips_stt_latency(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(stt_latency_ms=123.5))
        fetched = repo.get(record.id)
        assert record.stt_latency_ms == 123.5
        assert fetched is not None
        assert fetched.stt_latency_ms == 123.5

    def test_create_without_stt_latency_reads_back_none(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        record = repo.create(_make_data())
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.stt_latency_ms is None

    def test_create_increments_ids(self, repo: SQLiteTranscriptRepository) -> None:
        r1 = repo.create(_make_data(raw_text="first"))
        r2 = repo.create(_make_data(raw_text="second"))
        assert r2.id > r1.id


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - create_many
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptCreateMany:
    def test_empty_input_returns_zero_without_connecting(self) -> None:
        manager = MagicMock()
        assert SQLiteTranscriptRepository(manager).create_many([]) == 0
        manager.connect.assert_not_called()

    def test_inserts_all_items_and_returns_count(self, repo: SQLiteTranscriptRepository) -> None:
        items = [
            _make_data(raw_text="a", tags=["x"], favorite=True),
            _make_data(raw_text="b", created_at="2024-01-02T00:00:00"),
        ]
        assert repo.create_many(items) == 2
        page = repo.list()
        assert page.total == 2
        by_text = {r.raw_text: r for r in page.items}
        assert by_text["a"].tags == ["x"]
        assert by_text["a"].favorite is True
        assert by_text["b"].favorite is False

    def test_round_trips_stt_latency(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create_many(
            [
                _make_data(raw_text="a", stt_latency_ms=42.0),
                _make_data(raw_text="b", created_at="2024-01-02T00:00:00"),
            ]
        )
        by_text = {r.raw_text: r for r in repo.list().items}
        assert by_text["a"].stt_latency_ms == 42.0
        assert by_text["b"].stt_latency_ms is None

    def test_failure_mid_batch_rolls_back_whole_batch(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        bad = replace(_make_data(raw_text="bad"), raw_text=cast("str", None))
        with pytest.raises(DatabaseError):
            repo.create_many([_make_data(raw_text="ok-1"), _make_data(raw_text="ok-2"), bad])
        assert repo.list().total == 0


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - stats
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptStats:
    def test_empty_database_returns_zeros(self, repo: SQLiteTranscriptRepository) -> None:
        stats = repo.stats()
        assert stats == TranscriptStats(
            total_count=0,
            total_audio_duration_ms=0.0,
            average_latency_ms=0.0,
            total_word_count=0,
        )

    def test_aggregates_multiple_rows(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create_many(
            [
                _make_data(raw_text="one two three", latency_ms=100.0, audio_duration_ms=1000.0),
                _make_data(raw_text="four five", latency_ms=300.0, audio_duration_ms=2500.0),
            ]
        )
        stats = repo.stats()
        assert stats.total_count == 2
        assert stats.total_audio_duration_ms == pytest.approx(3500.0)
        assert stats.average_latency_ms == pytest.approx(200.0)
        assert stats.total_word_count == 5

    def test_corrected_text_takes_precedence(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create_many([replace(_make_data(raw_text="a b c d e"), corrected_text="only two")])
        assert repo.stats().total_word_count == 2

    def test_null_corrected_text_falls_back_to_raw_text(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        repo.create(_make_data(raw_text="alpha beta gamma"))
        assert repo.stats().total_word_count == 3

    @pytest.mark.parametrize("text", ["", "   ", "\n\t \r\n"])
    def test_blank_text_counts_zero_words(
        self, repo: SQLiteTranscriptRepository, text: str
    ) -> None:
        repo.create(_make_data(raw_text=text))
        stats = repo.stats()
        assert stats.total_count == 1
        assert stats.total_word_count == 0

    def test_whitespace_runs_and_newlines_count_like_regex_split(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        text = "  hello   brave\tnew\n\nworld  "
        repo.create(_make_data(raw_text=text))
        assert repo.stats().total_word_count == len(text.split())

    def test_stats_reflect_deletions(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(raw_text="a b"))
        repo.create(_make_data(raw_text="c"))
        repo.delete(record.id)
        stats = repo.stats()
        assert stats.total_count == 1
        assert stats.total_word_count == 1

    def test_database_failure_raises_database_error(self) -> None:
        manager = MagicMock()
        manager.connect.side_effect = DatabaseError("boom")
        with pytest.raises(DatabaseError):
            SQLiteTranscriptRepository(manager).stats()


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - get
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptGet:
    def test_get_existing(self, repo: SQLiteTranscriptRepository) -> None:
        created = repo.create(_make_data(raw_text="existing"))
        fetched = repo.get(created.id)
        assert fetched is not None
        assert fetched.raw_text == "existing"

    def test_get_nonexistent_returns_none(self, repo: SQLiteTranscriptRepository) -> None:
        result = repo.get(99999)
        assert result is None

    def test_get_returns_correct_types(self, repo: SQLiteTranscriptRepository) -> None:
        created = repo.create(_make_data(latency_ms=123.4, audio_duration_ms=999.9))
        fetched = repo.get(created.id)
        assert fetched is not None
        assert isinstance(fetched.latency_ms, float)
        assert isinstance(fetched.audio_duration_ms, float)
        assert isinstance(fetched.favorite, bool)
        assert isinstance(fetched.tags, list)


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - list
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptList:
    def test_list_returns_all(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="first", created_at="2024-01-01T00:00:00"))
        repo.create(_make_data(raw_text="second", created_at="2024-01-02T00:00:00"))
        page = repo.list()
        assert page.total == 2
        assert len(page.items) == 2

    def test_list_empty(self, repo: SQLiteTranscriptRepository) -> None:
        page = repo.list()
        assert page.total == 0
        assert page.items == []

    def test_list_ordered_newest_first(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="older", created_at="2024-01-01T00:00:00"))
        repo.create(_make_data(raw_text="newer", created_at="2024-01-02T00:00:00"))
        page = repo.list()
        assert page.items[0].raw_text == "newer"
        assert page.items[1].raw_text == "older"

    def test_list_pagination(self, repo: SQLiteTranscriptRepository) -> None:
        for i in range(5):
            repo.create(_make_data(raw_text=f"t{i}", created_at=f"2024-01-0{i + 1}T00:00:00"))
        page1 = repo.list(page=1, page_size=2)
        page2 = repo.list(page=2, page_size=2)
        assert len(page1.items) == 2
        assert len(page2.items) == 2
        assert page1.total == 5

    def test_list_page_beyond_range_returns_empty_items(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        repo.create(_make_data())
        page = repo.list(page=999, page_size=20)
        assert page.total == 1
        assert page.items == []

    def test_list_filter_by_language(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(language="en"))
        repo.create(_make_data(language="fr"))
        page = repo.list(filters=TranscriptFilters(language="en"))
        assert page.total == 1
        assert page.items[0].language == "en"

    def test_list_filter_favorite_only(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(favorite=True, raw_text="fav"))
        repo.create(_make_data(favorite=False, raw_text="not fav"))
        page = repo.list(filters=TranscriptFilters(favorite_only=True))
        assert page.total == 1
        assert page.items[0].raw_text == "fav"

    def test_list_filter_by_date_range(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(created_at="2024-01-01T00:00:00"))
        repo.create(_make_data(created_at="2024-06-15T00:00:00"))
        repo.create(_make_data(created_at="2024-12-31T00:00:00"))
        page = repo.list(
            filters=TranscriptFilters(
                date_from="2024-06-01T00:00:00",
                date_to="2024-12-01T00:00:00",
            )
        )
        assert page.total == 1
        assert "2024-06-15" in page.items[0].created_at

    def test_list_filter_by_speech_model(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(speech_model="base"))
        repo.create(_make_data(speech_model="large"))
        page = repo.list(filters=TranscriptFilters(speech_model="large"))
        assert page.total == 1
        assert page.items[0].speech_model == "large"

    def test_list_invalid_page_clamped_to_one(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data())
        page = repo.list(page=0)
        assert page.total == 1


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - search
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptSearch:
    def test_search_matches_raw_text(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="the quick brown fox"))
        repo.create(_make_data(raw_text="lazy dog"))
        page = repo.search("quick")
        assert page.total == 1
        assert "quick" in page.items[0].raw_text

    def test_search_no_match_returns_empty(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="nothing here"))
        page = repo.search("xyz_no_match")
        assert page.total == 0

    def test_search_is_case_insensitive_via_like(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="Hello World"))
        page = repo.search("hello")
        assert page.total == 1

    def test_search_with_language_filter(self, repo: SQLiteTranscriptRepository) -> None:
        repo.create(_make_data(raw_text="hello", language="en"))
        repo.create(_make_data(raw_text="hello", language="fr"))
        page = repo.search("hello", filters=TranscriptFilters(language="en"))
        assert page.total == 1
        assert page.items[0].language == "en"

    def test_search_pagination(self, repo: SQLiteTranscriptRepository) -> None:
        for i in range(4):
            repo.create(
                _make_data(raw_text=f"match item {i}", created_at=f"2024-01-0{i + 1}T00:00:00")
            )
        page = repo.search("match", page=1, page_size=2)
        assert page.total == 4
        assert len(page.items) == 2


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - update_favorite
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptUpdateFavorite:
    def test_update_favorite_true(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(favorite=False))
        result = repo.update_favorite(record.id, favorite=True)
        assert result is True
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.favorite is True

    def test_update_favorite_false(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(favorite=True))
        repo.update_favorite(record.id, favorite=False)
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.favorite is False

    def test_update_favorite_nonexistent_returns_false(
        self, repo: SQLiteTranscriptRepository
    ) -> None:
        result = repo.update_favorite(99999, favorite=True)
        assert result is False


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - update_tags
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptUpdateTags:
    def test_update_tags_replaces_existing(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(tags=["old"]))
        result = repo.update_tags(record.id, ["new1", "new2"])
        assert result is True
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.tags == ["new1", "new2"]

    def test_update_tags_empty_list(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data(tags=["a", "b"]))
        repo.update_tags(record.id, [])
        fetched = repo.get(record.id)
        assert fetched is not None
        assert fetched.tags == []

    def test_update_tags_nonexistent_returns_false(self, repo: SQLiteTranscriptRepository) -> None:
        result = repo.update_tags(99999, ["x"])
        assert result is False


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - delete
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptDelete:
    def test_delete_existing(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data())
        result = repo.delete(record.id)
        assert result is True
        assert repo.get(record.id) is None

    def test_delete_nonexistent_returns_false(self, repo: SQLiteTranscriptRepository) -> None:
        result = repo.delete(99999)
        assert result is False

    def test_delete_does_not_affect_other_records(self, repo: SQLiteTranscriptRepository) -> None:
        r1 = repo.create(_make_data(raw_text="keep"))
        r2 = repo.create(_make_data(raw_text="remove"))
        repo.delete(r2.id)
        assert repo.get(r1.id) is not None
        assert repo.get(r2.id) is None


# ---------------------------------------------------------------------------
# SQLiteTranscriptRepository - delete_many
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptDeleteMany:
    def test_delete_many_removes_specified(self, repo: SQLiteTranscriptRepository) -> None:
        r1 = repo.create(_make_data(raw_text="a"))
        r2 = repo.create(_make_data(raw_text="b"))
        r3 = repo.create(_make_data(raw_text="c"))
        count = repo.delete_many([r1.id, r2.id])
        assert count == 2
        assert repo.get(r1.id) is None
        assert repo.get(r2.id) is None
        assert repo.get(r3.id) is not None

    def test_delete_many_empty_list_returns_zero(self, repo: SQLiteTranscriptRepository) -> None:
        count = repo.delete_many([])
        assert count == 0

    def test_delete_many_with_nonexistent_ids(self, repo: SQLiteTranscriptRepository) -> None:
        record = repo.create(_make_data())
        count = repo.delete_many([record.id, 99998, 99999])
        assert count == 1


# ---------------------------------------------------------------------------
# MigrationRunner
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestMigrationRunner:
    def test_run_applies_initial_migration(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        runner = MigrationRunner(mgr)
        applied = runner.run()
        assert applied >= 1
        with mgr.connect() as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='transcripts'"
            ).fetchone()
        assert row is not None

    def test_run_is_idempotent(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        runner = MigrationRunner(mgr)
        runner.run()
        applied_second = runner.run()
        assert applied_second == 0

    def test_dry_run_does_not_write(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        mgr.ensure_parent_dir()
        runner = MigrationRunner(mgr)
        count = runner.run(dry_run=True)
        assert count >= 1
        # DB file may not have schema tables since dry_run skips writes.
        # Verify: running for real after dry_run still applies migrations.
        applied = runner.run()
        assert applied >= 1


def _table_names(mgr: DatabaseManager) -> set[str]:
    with mgr.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {row[0] for row in rows}


def _index_names(mgr: DatabaseManager) -> set[str]:
    with mgr.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    return {row[0] for row in rows}


def _seed_version_one_db(mgr: DatabaseManager) -> None:
    """Create a database at migration 1 with a populated Logs table and sink index."""
    initial = importlib.import_module("groundcontrol.database.migrations.0001_initial")
    with mgr.connect_raw() as conn:
        initial.up(conn)
        conn.execute(
            "INSERT INTO _migrations (version, applied_at, description) VALUES (1, 'now', 'x')"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON Logs (timestamp)")
        conn.execute(
            "INSERT INTO Logs (timestamp, level, module, message) VALUES ('t', 'INFO', 'm', 'hi')"
        )
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES ('k', '{}', '2024-01-01')"
        )
        conn.commit()


@pytest.mark.unit
class TestDropLogsMigration:
    def test_fresh_database_has_no_logs_table(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        MigrationRunner(mgr).run()

        tables = _table_names(mgr)
        assert "logs" not in {t.lower() for t in tables}
        assert {"transcripts", "settings", "downloads", "_migrations"} <= tables
        assert "idx_logs_timestamp" not in _index_names(mgr)

    def test_populated_logs_table_is_dropped_and_other_data_kept(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        mgr.ensure_parent_dir()
        _seed_version_one_db(mgr)

        applied = MigrationRunner(mgr).run()

        assert applied == 3
        assert "logs" not in {t.lower() for t in _table_names(mgr)}
        assert "idx_logs_timestamp" not in _index_names(mgr)
        with mgr.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'k'").fetchone()
            versions = [r[0] for r in conn.execute("SELECT version FROM _migrations ORDER BY 1")]
        assert row is not None
        assert versions == [1, 2, 3, 4]

    def test_migration_is_safe_when_logs_table_absent(self, tmp_db_path: Path) -> None:
        drop = importlib.import_module("groundcontrol.database.migrations.0002_drop_logs_table")
        mgr = DatabaseManager(tmp_db_path)
        MigrationRunner(mgr).run()

        with mgr.connect_raw() as conn:
            drop.up(conn)
            drop.up(conn)

        assert "transcripts" in _table_names(mgr)

    def test_rerun_applies_nothing(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        mgr.ensure_parent_dir()
        _seed_version_one_db(mgr)
        runner = MigrationRunner(mgr)
        runner.run()

        assert runner.run() == 0

    def test_discovered_via_known_list_when_pkgutil_finds_nothing(
        self, mocker: MockerFixture
    ) -> None:
        mocker.patch("groundcontrol.database._migrations.pkgutil.iter_modules", return_value=[])

        versions = [m.version for m in _discover_migrations()]

        assert versions == [1, 2, 3, 4]

    def test_discovered_versions_are_unique_and_sorted(self) -> None:
        versions = [m.version for m in _discover_migrations()]

        assert versions == sorted(set(versions))
        assert versions[-1] == 4


def _transcript_columns(mgr: DatabaseManager) -> dict[str, str]:
    with mgr.connect() as conn:
        rows = conn.execute("PRAGMA table_info(transcripts)").fetchall()
    return {row["name"]: row["type"] for row in rows}


def _seed_version_two_db(mgr: DatabaseManager) -> None:
    """Create a database at migration 2 holding two transcript rows."""
    for name in ("0001_initial", "0002_drop_logs_table"):
        module = importlib.import_module(f"groundcontrol.database.migrations.{name}")
        with mgr.connect_raw() as conn:
            module.up(conn)
            conn.execute(
                "INSERT INTO _migrations (version, applied_at, description) VALUES (?, 'now', 'x')",
                (module.VERSION,),
            )
            conn.commit()
    with mgr.connect_raw() as conn:
        for created_at, text in (
            ("2024-01-01T00:00:00", "first"),
            ("2024-01-02T00:00:00", "second"),
        ):
            conn.execute(
                "INSERT INTO transcripts (created_at, speech_model, raw_text, latency_ms, "
                "audio_duration_ms, device, favorite, tags) "
                "VALUES (?, 'whisper-small', ?, 120.0, 900.0, 'mic', 1, '[\"t\"]')",
                (created_at, text),
            )
        conn.commit()


@pytest.mark.unit
class TestSttLatencyMigration:
    def test_fresh_database_has_nullable_real_column(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        MigrationRunner(mgr).run()

        assert _transcript_columns(mgr)["stt_latency_ms"] == "REAL"
        with mgr.connect() as conn:
            versions = [r[0] for r in conn.execute("SELECT version FROM _migrations ORDER BY 1")]
        assert versions == [1, 2, 3, 4]

    def test_populated_v2_database_upgrades_and_keeps_rows(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        mgr.ensure_parent_dir()
        _seed_version_two_db(mgr)
        assert "stt_latency_ms" not in _transcript_columns(mgr)

        applied = MigrationRunner(mgr).run()

        assert applied == 2
        repo = SQLiteTranscriptRepository(mgr)
        records = {r.raw_text: r for r in repo.list().items}
        assert set(records) == {"first", "second"}
        for record in records.values():
            assert record.stt_latency_ms is None
            assert record.latency_ms == 120.0
            assert record.speech_model == "whisper-small"
            assert record.favorite is True
            assert record.tags == ["t"]

    def test_rerun_applies_nothing(self, tmp_db_path: Path) -> None:
        mgr = DatabaseManager(tmp_db_path)
        mgr.ensure_parent_dir()
        _seed_version_two_db(mgr)
        runner = MigrationRunner(mgr)
        runner.run()

        assert runner.run() == 0
        with mgr.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM _migrations WHERE version = 3").fetchone()[0]
        assert count == 1

    def test_up_is_safe_when_column_already_exists(self, tmp_db_path: Path) -> None:
        module = importlib.import_module(
            "groundcontrol.database.migrations.0003_transcript_stt_latency"
        )
        mgr = DatabaseManager(tmp_db_path)
        MigrationRunner(mgr).run()

        with mgr.connect_raw() as conn:
            module.up(conn)
            module.up(conn)

        assert list(_transcript_columns(mgr)).count("stt_latency_ms") == 1


# ---------------------------------------------------------------------------
# TranscriptPage.total_pages
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTranscriptPageTotalPages:
    def _page(self, total: int, page_size: int) -> TranscriptPage:
        return TranscriptPage(items=[], total=total, page=1, page_size=page_size)

    def test_total_pages_zero_records(self) -> None:
        assert self._page(0, 20).total_pages == 1

    def test_total_pages_exact_multiple(self) -> None:
        assert self._page(40, 20).total_pages == 2

    def test_total_pages_remainder(self) -> None:
        assert self._page(41, 20).total_pages == 3

    def test_total_pages_single_record(self) -> None:
        assert self._page(1, 20).total_pages == 1

    def test_total_pages_page_size_one(self) -> None:
        assert self._page(5, 1).total_pages == 5

    def test_total_pages_invalid_page_size_returns_zero(self) -> None:
        assert self._page(10, 0).total_pages == 0


# ---------------------------------------------------------------------------
# get_database_manager / set_database_manager singletons
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDatabaseSingletons:
    def test_get_database_manager_returns_instance(self, tmp_db_path: Path) -> None:
        import groundcontrol.database as _mod

        _mod._database_manager = None
        mgr = DatabaseManager(tmp_db_path)
        _mod.set_database_manager(mgr)
        result = _mod.get_database_manager()
        assert result is mgr

    def test_get_database_manager_returns_same_instance(self, tmp_db_path: Path) -> None:
        import groundcontrol.database as _mod

        mgr = DatabaseManager(tmp_db_path)
        _mod.set_database_manager(mgr)
        assert _mod.get_database_manager() is _mod.get_database_manager()

    def test_set_database_manager_replaces_singleton(self, tmp_db_path: Path) -> None:
        import groundcontrol.database as _mod

        mgr_a = DatabaseManager(tmp_db_path)
        mgr_b = DatabaseManager(tmp_db_path)
        _mod.set_database_manager(mgr_a)
        _mod.set_database_manager(mgr_b)
        assert _mod.get_database_manager() is mgr_b

    def test_set_database_manager_none_resets_singleton(self) -> None:
        import groundcontrol.database as _mod

        _mod.set_database_manager(None)
        assert _mod._database_manager is None

    def test_transcript_record_is_dataclass(self) -> None:
        rec = TranscriptRecord(
            id=1,
            created_at="2024-01-01T00:00:00",
            language="en",
            speech_model="base",
            llm_model=None,
            raw_text="hello",
            corrected_text=None,
            latency_ms=100.0,
            audio_duration_ms=500.0,
            device="default",
            favorite=False,
            tags=[],
        )
        assert rec.id == 1
        assert rec.tags == []
