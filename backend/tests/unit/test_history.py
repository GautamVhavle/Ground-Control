"""Unit tests for transcript history export/import and API routes."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from groundcontrol.database._transcript_repo import SQLiteTranscriptRepository
from groundcontrol.database._types import (
    TranscriptCreateData,
    TranscriptFilters,
    TranscriptPage,
    TranscriptRecord,
    TranscriptStats,
)
from groundcontrol.history._export import export_transcripts
from groundcontrol.history._import import import_transcripts

if TYPE_CHECKING:
    from collections.abc import Generator

    from groundcontrol.database._connection import DatabaseManager

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _CountingManager:
    """In-memory stand-in for DatabaseManager that counts commit-scoped sessions."""

    def __init__(self) -> None:
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            "CREATE TABLE transcripts (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT,"
            " language TEXT, speech_model TEXT, llm_model TEXT, raw_text TEXT,"
            " corrected_text TEXT, latency_ms REAL, audio_duration_ms REAL, device TEXT,"
            " favorite INTEGER, tags TEXT, stt_latency_ms REAL)"
        )
        self.sessions = 0
        self.write_sessions = 0

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        self.sessions += 1
        before = self._conn.total_changes
        yield self._conn
        self._conn.commit()
        if self._conn.total_changes != before:
            self.write_sessions += 1

    def count_rows(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0])


def _make_record(
    id: int = 1,
    created_at: str = "2024-01-01T00:00:00",
    speech_model: str = "base",
    raw_text: str = "hello world",
    language: str | None = "en",
    llm_model: str | None = None,
    corrected_text: str | None = None,
    latency_ms: float = 500.0,
    audio_duration_ms: float = 2000.0,
    device: str = "default",
    favorite: bool = False,
    tags: list[str] | None = None,
    stt_latency_ms: float | None = None,
) -> TranscriptRecord:
    return TranscriptRecord(
        id=id,
        created_at=created_at,
        language=language,
        speech_model=speech_model,
        llm_model=llm_model,
        raw_text=raw_text,
        corrected_text=corrected_text,
        latency_ms=latency_ms,
        audio_duration_ms=audio_duration_ms,
        device=device,
        favorite=favorite,
        tags=tags or [],
        stt_latency_ms=stt_latency_ms,
    )


def _make_page(
    records: list[TranscriptRecord],
    page: int = 1,
    page_size: int = 200,
    total: int | None = None,
) -> TranscriptPage:
    return TranscriptPage(
        items=records,
        total=total if total is not None else len(records),
        page=page,
        page_size=page_size,
    )


def _make_repo(records: list[TranscriptRecord] | None = None) -> MagicMock:
    repo = MagicMock()
    recs = records or []
    page = _make_page(recs)
    repo.list.return_value = page
    repo.search.return_value = page
    repo.get.return_value = recs[0] if recs else None
    repo.create.side_effect = lambda data: _make_record(
        id=99,
        created_at=data.created_at,
        speech_model=data.speech_model,
        raw_text=data.raw_text,
    )
    repo.update_favorite.return_value = True
    repo.update_tags.return_value = True
    repo.delete.return_value = True
    repo.delete_many.return_value = len(recs)
    return repo


# ---------------------------------------------------------------------------
# export_transcripts
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestExportTranscripts:
    def test_json_format_structure(self) -> None:
        records = [_make_record(id=1, raw_text="hello")]
        repo = _make_repo(records)
        result = export_transcripts(repo, format="json")
        assert result["format"] == "json"
        assert result["record_count"] == 1
        assert result["filename"].endswith(".json")
        content = json.loads(str(result["content"]))
        assert content["version"] == 1
        assert len(content["records"]) == 1
        assert content["records"][0]["raw_text"] == "hello"

    def test_csv_format_structure(self) -> None:
        records = [_make_record(id=1, raw_text="hello")]
        repo = _make_repo(records)
        result = export_transcripts(repo, format="csv")
        assert result["format"] == "csv"
        assert result["filename"].endswith(".csv")
        content = str(result["content"])
        assert "raw_text" in content
        assert "hello" in content

    def test_csv_tags_serialised_as_json(self) -> None:
        records = [_make_record(id=1, tags=["a", "b"])]
        repo = _make_repo(records)
        result = export_transcripts(repo, format="csv")
        content = str(result["content"])
        # CSV writer wraps fields containing quotes in double-quotes and doubles
        # the inner quotes, so '["a", "b"]' becomes '"[""a"", ""b""]"'.
        assert '"[""a"", ""b""]"' in content

    def test_invalid_format_raises(self) -> None:
        repo = _make_repo()
        with pytest.raises(ValueError, match="Unsupported export format"):
            export_transcripts(repo, format="xml")

    def test_empty_export_returns_zero_count(self) -> None:
        repo = _make_repo([])
        result = export_transcripts(repo, format="json")
        assert result["record_count"] == 0

    def test_multi_page_export_collects_all(self) -> None:
        page1 = TranscriptPage(
            items=[_make_record(id=1)],
            total=2,
            page=1,
            page_size=1,
        )
        page2 = TranscriptPage(
            items=[_make_record(id=2)],
            total=2,
            page=2,
            page_size=1,
        )
        repo = MagicMock()
        repo.list.side_effect = [page1, page2]
        result = export_transcripts(repo, format="json")
        assert result["record_count"] == 2

    def test_favorite_serialised_in_json(self) -> None:
        records = [_make_record(id=1, favorite=True)]
        repo = _make_repo(records)
        result = export_transcripts(repo, format="json")
        content = json.loads(str(result["content"]))
        assert content["records"][0]["favorite"] is True

    def test_stt_latency_in_json_export(self) -> None:
        repo = _make_repo([_make_record(id=1, stt_latency_ms=118.5), _make_record(id=2)])
        content = json.loads(str(export_transcripts(repo, format="json")["content"]))
        assert content["records"][0]["stt_latency_ms"] == 118.5
        assert content["records"][1]["stt_latency_ms"] is None

    def test_stt_latency_in_csv_export(self) -> None:
        repo = _make_repo([_make_record(id=1, stt_latency_ms=118.5)])
        rows = list(
            csv.DictReader(io.StringIO(str(export_transcripts(repo, format="csv")["content"])))
        )
        assert rows[0]["stt_latency_ms"] == "118.5"

    def test_favorite_serialised_as_string_in_csv(self) -> None:
        records = [_make_record(id=1, favorite=True)]
        repo = _make_repo(records)
        result = export_transcripts(repo, format="csv")
        content = str(result["content"])
        assert "true" in content

    def test_filters_passed_to_repo(self) -> None:
        repo = _make_repo([])
        filters = TranscriptFilters(language="en")
        export_transcripts(repo, format="json", filters=filters)
        repo.list.assert_called()
        _, kwargs = repo.list.call_args
        assert kwargs.get("filters") is filters


# ---------------------------------------------------------------------------
# import_transcripts
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestImportTranscripts:
    def _valid_payload(self, records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return {
            "version": 1,
            "exported_at": "2024-01-01T00:00:00+00:00",
            "records": records or [],
        }

    def _valid_record(self, **overrides: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "created_at": "2024-01-01T00:00:00",
            "raw_text": "hello",
            "speech_model": "base",
            "language": "en",
            "latency_ms": 100.0,
            "audio_duration_ms": 500.0,
            "device": "default",
            "favorite": False,
            "tags": [],
        }
        base.update(overrides)
        return base

    def test_empty_payload_imports_zero(self) -> None:
        repo = _make_repo([])
        result = import_transcripts(repo, payload=self._valid_payload([]))
        assert result == {"imported": 0, "skipped": 0, "total": 0}

    def test_valid_record_imported(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload([self._valid_record()])
        result = import_transcripts(repo, payload=payload)
        assert result["imported"] == 1
        assert result["skipped"] == 0
        assert result["total"] == 1

    def test_duplicate_skipped(self) -> None:
        existing = _make_record(created_at="2024-01-01T00:00:00", raw_text="hello")
        repo = _make_repo([existing])
        payload = self._valid_payload([self._valid_record()])
        result = import_transcripts(repo, payload=payload)
        assert result["imported"] == 0
        assert result["skipped"] == 1

    def test_non_dict_payload_raises(self) -> None:
        repo = _make_repo([])
        with pytest.raises(ValueError, match="JSON object"):
            import_transcripts(repo, payload=[])  # type: ignore[arg-type]

    def test_wrong_version_raises(self) -> None:
        repo = _make_repo([])
        with pytest.raises(ValueError, match="Unsupported export version"):
            import_transcripts(repo, payload={"version": 2, "records": []})

    def test_missing_version_raises(self) -> None:
        repo = _make_repo([])
        with pytest.raises(ValueError, match="Unsupported export version"):
            import_transcripts(repo, payload={"records": []})

    def test_non_list_records_raises(self) -> None:
        repo = _make_repo([])
        with pytest.raises(ValueError, match="'records' list"):
            import_transcripts(repo, payload={"version": 1, "records": "bad"})

    def test_non_dict_record_skipped(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload(["not a dict"])  # type: ignore[list-item]
        result = import_transcripts(repo, payload=payload)
        assert result["skipped"] == 1
        assert result["imported"] == 0

    def test_malformed_record_skipped(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload([{"raw_text": "x"}])  # missing required fields
        result = import_transcripts(repo, payload=payload)
        assert result["skipped"] == 1

    def test_tags_defaulted_to_empty_list(self) -> None:
        repo = _make_repo([])
        raw = self._valid_record()
        del raw["tags"]
        payload = self._valid_payload([raw])
        import_transcripts(repo, payload=payload)
        create_call = repo.create_many.call_args
        assert create_call is not None
        data: TranscriptCreateData = create_call[0][0][0]
        assert data.tags == []

    def test_stt_latency_imported(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload([self._valid_record(stt_latency_ms=77.25)])
        import_transcripts(repo, payload=payload)
        data: TranscriptCreateData = repo.create_many.call_args[0][0][0]
        assert data.stt_latency_ms == 77.25

    def test_older_export_without_stt_latency_imports_as_none(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload([self._valid_record()])
        result = import_transcripts(repo, payload=payload)
        data: TranscriptCreateData = repo.create_many.call_args[0][0][0]
        assert result["imported"] == 1
        assert data.stt_latency_ms is None

    def test_non_numeric_stt_latency_skips_record(self) -> None:
        repo = _make_repo([])
        payload = self._valid_payload([self._valid_record(stt_latency_ms="fast")])
        result = import_transcripts(repo, payload=payload)
        assert result["skipped"] == 1

    def test_export_then_import_round_trips_stt_latency(self) -> None:
        source = SQLiteTranscriptRepository(cast("DatabaseManager", _CountingManager()))
        source.create(
            TranscriptCreateData(
                created_at="2024-01-01T00:00:00",
                language="en",
                speech_model="phonon-2",
                llm_model=None,
                raw_text="hi",
                corrected_text=None,
                latency_ms=200.0,
                audio_duration_ms=900.0,
                device="mic",
                stt_latency_ms=111.0,
            )
        )
        exported = json.loads(str(export_transcripts(source, format="json")["content"]))
        target = SQLiteTranscriptRepository(cast("DatabaseManager", _CountingManager()))

        assert import_transcripts(target, payload=exported)["imported"] == 1
        assert target.list().items[0].stt_latency_ms == 111.0

    def test_multiple_records_imported(self) -> None:
        repo = _make_repo([])
        records = [
            self._valid_record(created_at="2024-01-01T00:00:00", raw_text="first"),
            self._valid_record(created_at="2024-01-02T00:00:00", raw_text="second"),
        ]
        payload = self._valid_payload(records)
        result = import_transcripts(repo, payload=payload)
        assert result["imported"] == 2
        repo.create_many.assert_called_once()
        assert len(repo.create_many.call_args[0][0]) == 2
        repo.create.assert_not_called()

    def test_deduplication_within_payload(self) -> None:
        repo = _make_repo([])
        record = self._valid_record()
        payload = self._valid_payload([record, record])  # same record twice
        result = import_transcripts(repo, payload=payload)
        assert result["imported"] == 1
        assert result["skipped"] == 1

    def test_500_records_use_single_transaction(self) -> None:
        manager = _CountingManager()
        repo = SQLiteTranscriptRepository(cast("DatabaseManager", manager))
        records = [
            self._valid_record(created_at=f"2024-01-01T00:00:{i:05d}", raw_text=f"t{i}")
            for i in range(500)
        ]
        result = import_transcripts(repo, payload=self._valid_payload(records))
        assert result == {"imported": 500, "skipped": 0, "total": 500}
        assert manager.write_sessions == 1
        assert manager.count_rows() == 500


# ---------------------------------------------------------------------------
# History API routes
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHistoryListRoute:
    def test_list_returns_page(self) -> None:
        records = [_make_record(id=1, raw_text="test")]
        repo = _make_repo(records)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["raw_text"] == "test"

    def test_list_includes_stt_latency(self) -> None:
        records = [_make_record(id=1, stt_latency_ms=95.0), _make_record(id=2)]
        repo = _make_repo(records)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            items = client.get("/api/history").json()["items"]
        assert items[0]["stt_latency_ms"] == 95.0
        assert items[1]["stt_latency_ms"] is None

    def test_list_with_filters(self) -> None:
        repo = _make_repo([])
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            client.get("/api/history?language=en&favorite_only=true")
        repo.list.assert_called_once()
        _, kwargs = repo.list.call_args
        filters: TranscriptFilters = kwargs["filters"]
        assert filters.language == "en"
        assert filters.favorite_only is True

    def test_list_500_on_database_error(self) -> None:
        from groundcontrol.database._types import DatabaseError

        repo = _make_repo([])
        repo.list.side_effect = DatabaseError("db failure")
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history")
        assert resp.status_code == 500


@pytest.mark.unit
class TestHistoryStatsRoute:
    def test_stats_returns_response_model(self) -> None:
        repo = _make_repo([])
        repo.stats.return_value = TranscriptStats(
            total_count=3,
            total_audio_duration_ms=9000.0,
            average_latency_ms=250.5,
            total_word_count=42,
        )
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/stats")
        assert resp.status_code == 200
        assert resp.json() == {
            "total_count": 3,
            "total_audio_duration_ms": 9000.0,
            "average_latency_ms": 250.5,
            "total_word_count": 42,
        }

    def test_stats_not_shadowed_by_transcript_id_route(self) -> None:
        repo = _make_repo([])
        repo.stats.return_value = TranscriptStats(0, 0.0, 0.0, 0)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            client.get("/api/history/stats")
        repo.get.assert_not_called()

    def test_stats_empty_database_returns_zeros(self) -> None:
        manager = _CountingManager()
        repo = SQLiteTranscriptRepository(cast("DatabaseManager", manager))
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/stats")
        assert resp.status_code == 200
        assert resp.json() == {
            "total_count": 0,
            "total_audio_duration_ms": 0.0,
            "average_latency_ms": 0.0,
            "total_word_count": 0,
        }

    def test_stats_500_on_database_error(self) -> None:
        from groundcontrol.database._types import DatabaseError

        repo = _make_repo([])
        repo.stats.side_effect = DatabaseError("db failure")
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/stats")
        assert resp.status_code == 500


@pytest.mark.unit
class TestHistorySearchRoute:
    def test_search_returns_results(self) -> None:
        records = [_make_record(id=1, raw_text="hello world")]
        repo = _make_repo(records)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/search?q=hello")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1


@pytest.mark.unit
class TestHistoryGetRoute:
    def test_get_existing(self) -> None:
        record = _make_record(id=42, raw_text="existing")
        repo = _make_repo([record])
        repo.get.return_value = record
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/42")
        assert resp.status_code == 200
        assert resp.json()["raw_text"] == "existing"

    def test_get_not_found(self) -> None:
        repo = _make_repo([])
        repo.get.return_value = None
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/999")
        assert resp.status_code == 404


@pytest.mark.unit
class TestHistoryFavoriteRoute:
    def test_update_favorite(self) -> None:
        record = _make_record(id=1, favorite=True)
        repo = _make_repo([record])
        repo.get.return_value = record
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.patch("/api/history/1/favorite", json={"favorite": True})
        assert resp.status_code == 200
        repo.update_favorite.assert_called_once_with(1, favorite=True)

    def test_update_favorite_not_found(self) -> None:
        repo = _make_repo([])
        repo.update_favorite.return_value = False
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.patch("/api/history/999/favorite", json={"favorite": True})
        assert resp.status_code == 404


@pytest.mark.unit
class TestHistoryTagsRoute:
    def test_update_tags(self) -> None:
        record = _make_record(id=1, tags=["new"])
        repo = _make_repo([record])
        repo.get.return_value = record
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.patch("/api/history/1/tags", json={"tags": ["new"]})
        assert resp.status_code == 200
        repo.update_tags.assert_called_once_with(1, ["new"])

    def test_update_tags_not_found(self) -> None:
        repo = _make_repo([])
        repo.update_tags.return_value = False
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.patch("/api/history/999/tags", json={"tags": []})
        assert resp.status_code == 404


@pytest.mark.unit
class TestHistoryDeleteRoute:
    def test_delete_existing(self) -> None:
        repo = _make_repo([_make_record()])
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.delete("/api/history/1")
        assert resp.status_code == 204
        repo.delete.assert_called_once_with(1)

    def test_delete_not_found(self) -> None:
        repo = _make_repo([])
        repo.delete.return_value = False
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.delete("/api/history/999")
        assert resp.status_code == 404


@pytest.mark.unit
class TestHistoryDeleteManyRoute:
    def test_delete_many(self) -> None:
        repo = _make_repo([])
        repo.delete_many.return_value = 3
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.post("/api/history/delete-many", json={"ids": [1, 2, 3]})
        assert resp.status_code == 200
        assert resp.json()["deleted"] == 3


@pytest.mark.unit
class TestHistoryExportRoute:
    def test_export_json(self) -> None:
        records = [_make_record(id=1)]
        repo = _make_repo(records)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/export?format=json")
        assert resp.status_code == 200
        data = resp.json()
        assert data["format"] == "json"
        assert data["record_count"] == 1

    def test_export_csv(self) -> None:
        records = [_make_record(id=1)]
        repo = _make_repo(records)
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/export?format=csv")
        assert resp.status_code == 200
        assert resp.json()["format"] == "csv"

    def test_export_invalid_format_400(self) -> None:
        repo = _make_repo([])
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.get("/api/history/export?format=xml")
        assert resp.status_code == 400


@pytest.mark.unit
class TestHistoryImportRoute:
    def test_import_valid_payload(self) -> None:
        repo = _make_repo([])
        payload = {
            "version": 1,
            "exported_at": "2024-01-01T00:00:00+00:00",
            "records": [
                {
                    "created_at": "2024-01-01T00:00:00",
                    "raw_text": "hello",
                    "speech_model": "base",
                    "language": "en",
                    "latency_ms": 100.0,
                    "audio_duration_ms": 500.0,
                    "device": "default",
                    "favorite": False,
                    "tags": [],
                }
            ],
        }
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.post("/api/history/import", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["imported"] == 1
        assert data["total"] == 1

    def test_import_invalid_payload_400(self) -> None:
        repo = _make_repo([])
        with patch("groundcontrol.api.routes.history._get_repo", return_value=repo):
            client = TestClient(_history_app())
            resp = client.post("/api/history/import", json={"version": 99, "records": []})
        assert resp.status_code == 400


def _history_app() -> FastAPI:
    from groundcontrol.api.routes.history import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return app
