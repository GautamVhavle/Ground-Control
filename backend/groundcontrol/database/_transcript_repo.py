"""SQLite implementation of :class:`TranscriptRepository`.

Full-text search is implemented with a ``LIKE`` scan over ``raw_text`` and
``corrected_text`` rather than SQLite FTS5, keeping the schema simple and
avoiding the need for the FTS5 extension.  This is adequate for the expected
data volumes (thousands, not millions of transcripts).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol.database._types import (
    TranscriptCreateData,
    TranscriptFilters,
    TranscriptPage,
    TranscriptRecord,
    TranscriptStats,
)

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Sequence

    from groundcontrol.database._connection import DatabaseManager


def _row_to_record(row: sqlite3.Row) -> TranscriptRecord:
    """Convert a ``sqlite3.Row`` to a :class:`TranscriptRecord`."""
    tags_raw: str | None = row["tags"]
    try:
        tags = json.loads(tags_raw) if tags_raw else []
    except (json.JSONDecodeError, TypeError):
        tags = []
    return TranscriptRecord(
        id=row["id"],
        created_at=row["created_at"],
        language=row["language"],
        speech_model=row["speech_model"],
        llm_model=row["llm_model"],
        raw_text=row["raw_text"],
        corrected_text=row["corrected_text"],
        latency_ms=row["latency_ms"],
        audio_duration_ms=row["audio_duration_ms"],
        device=row["device"],
        favorite=bool(row["favorite"]),
        tags=tags,
        stt_latency_ms=row["stt_latency_ms"],
    )


# Tabs/newlines become spaces and space runs are collapsed (three passes cover runs of up to
# eight) so counting spaces approximates the UI's former ``trim().split(/\s+/)`` word count.
_NORMALISED_TEXT_SQL: Final = (
    "TRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(corrected_text, raw_text),"
    " char(9), ' '), char(10), ' '), char(13), ' '), '  ', ' '), '  ', ' '), '  ', ' '))"
)

_STATS_SQL: Final = f"""
    WITH norm AS (
        SELECT audio_duration_ms, latency_ms, {_NORMALISED_TEXT_SQL} AS t FROM transcripts
    )
    SELECT
        COUNT(*),
        COALESCE(SUM(audio_duration_ms), 0),
        COALESCE(AVG(latency_ms), 0),
        COALESCE(SUM(LENGTH(t) - LENGTH(REPLACE(t, ' ', '')) + (LENGTH(t) > 0)), 0)
    FROM norm
"""  # noqa: S608


def _build_filter_clauses(
    filters: TranscriptFilters | None,
) -> tuple[list[str], list[Any]]:
    """Return (WHERE clauses, bind params) for the given filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if filters is None:
        return clauses, params

    if filters.date_from:
        clauses.append("created_at >= ?")
        params.append(filters.date_from)
    if filters.date_to:
        clauses.append("created_at <= ?")
        params.append(filters.date_to)
    if filters.language:
        clauses.append("language = ?")
        params.append(filters.language)
    if filters.speech_model:
        clauses.append("speech_model = ?")
        params.append(filters.speech_model)
    if filters.favorite_only:
        clauses.append("favorite = 1")

    return clauses, params


class SQLiteTranscriptRepository:
    """SQLite-backed :class:`TranscriptRepository` implementation.

    Args:
        manager: The :class:`DatabaseManager` that provides database connections.
    """

    def __init__(self, manager: DatabaseManager) -> None:
        self._manager = manager

    def create(self, data: TranscriptCreateData) -> TranscriptRecord:
        """Persist a new transcript and return the record with ``id`` populated."""
        tags_json = json.dumps(data.tags)
        with self._manager.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO transcripts
                    (created_at, language, speech_model, llm_model, raw_text,
                     corrected_text, latency_ms, audio_duration_ms, device,
                     favorite, tags, stt_latency_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.created_at,
                    data.language,
                    data.speech_model,
                    data.llm_model,
                    data.raw_text,
                    data.corrected_text,
                    data.latency_ms,
                    data.audio_duration_ms,
                    data.device,
                    1 if data.favorite else 0,
                    tags_json,
                    data.stt_latency_ms,
                ),
            )
            new_id = cursor.lastrowid
        logger.debug("Transcript created", id=new_id)
        return TranscriptRecord(
            id=new_id,  # type: ignore[arg-type]
            created_at=data.created_at,
            language=data.language,
            speech_model=data.speech_model,
            llm_model=data.llm_model,
            raw_text=data.raw_text,
            corrected_text=data.corrected_text,
            latency_ms=data.latency_ms,
            audio_duration_ms=data.audio_duration_ms,
            device=data.device,
            favorite=data.favorite,
            tags=data.tags,
            stt_latency_ms=data.stt_latency_ms,
        )

    def create_many(self, items: Sequence[TranscriptCreateData]) -> int:
        """Insert all *items* on one connection in one transaction; return the count."""
        if not items:
            return 0
        rows = [
            (
                d.created_at,
                d.language,
                d.speech_model,
                d.llm_model,
                d.raw_text,
                d.corrected_text,
                d.latency_ms,
                d.audio_duration_ms,
                d.device,
                1 if d.favorite else 0,
                json.dumps(d.tags),
                d.stt_latency_ms,
            )
            for d in items
        ]
        with self._manager.connect() as conn:
            conn.executemany(
                """
                INSERT INTO transcripts
                    (created_at, language, speech_model, llm_model, raw_text,
                     corrected_text, latency_ms, audio_duration_ms, device,
                     favorite, tags, stt_latency_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        logger.debug("Transcripts created in bulk", count=len(rows))
        return len(rows)

    def get(self, transcript_id: int) -> TranscriptRecord | None:
        """Return the transcript with the given id, or ``None`` if not found."""
        with self._manager.connect() as conn:
            row = conn.execute(
                "SELECT * FROM transcripts WHERE id = ?", (transcript_id,)
            ).fetchone()
        return _row_to_record(row) if row else None

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: TranscriptFilters | None = None,
    ) -> TranscriptPage:
        """Return a paginated list of transcripts, newest first."""
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20

        filter_clauses, params = _build_filter_clauses(filters)
        where = ("WHERE " + " AND ".join(filter_clauses)) if filter_clauses else ""

        with self._manager.connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) FROM transcripts {where}",  # noqa: S608
                params,
            ).fetchone()
            total: int = total_row[0] if total_row else 0

            offset = (page - 1) * page_size
            rows = conn.execute(
                f"SELECT * FROM transcripts {where} "  # noqa: S608
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()

        return TranscriptPage(
            items=[_row_to_record(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def search(
        self,
        query: str,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: TranscriptFilters | None = None,
    ) -> TranscriptPage:
        """Full-text search across raw_text and corrected_text using LIKE."""
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20

        like_param = f"%{query}%"
        search_clause = "(raw_text LIKE ? OR corrected_text LIKE ?)"
        search_params: list[Any] = [like_param, like_param]

        filter_clauses, filter_params = _build_filter_clauses(filters)
        all_clauses = [search_clause, *filter_clauses]
        where = "WHERE " + " AND ".join(all_clauses)
        all_params = search_params + filter_params

        with self._manager.connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) FROM transcripts {where}",  # noqa: S608
                all_params,
            ).fetchone()
            total: int = total_row[0] if total_row else 0

            offset = (page - 1) * page_size
            rows = conn.execute(
                f"SELECT * FROM transcripts {where} "  # noqa: S608
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*all_params, page_size, offset],
            ).fetchall()

        return TranscriptPage(
            items=[_row_to_record(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def stats(self) -> TranscriptStats:
        """Return aggregate count, audio duration, latency and word totals computed in SQL."""
        with self._manager.connect() as conn:
            row = conn.execute(_STATS_SQL).fetchone()
        return TranscriptStats(
            total_count=int(row[0]),
            total_audio_duration_ms=float(row[1]),
            average_latency_ms=float(row[2]),
            total_word_count=int(row[3]),
        )

    def update_favorite(self, transcript_id: int, *, favorite: bool) -> bool:
        """Set the favorite flag. Returns ``True`` if the record existed."""
        with self._manager.connect() as conn:
            cursor = conn.execute(
                "UPDATE transcripts SET favorite = ? WHERE id = ?",
                (1 if favorite else 0, transcript_id),
            )
        updated = cursor.rowcount > 0
        if updated:
            logger.debug("Transcript favorite updated", id=transcript_id, favorite=favorite)
        return updated

    def update_tags(self, transcript_id: int, tags: list[str]) -> bool:
        """Replace the tags list. Returns ``True`` if the record existed."""
        tags_json = json.dumps(tags)
        with self._manager.connect() as conn:
            cursor = conn.execute(
                "UPDATE transcripts SET tags = ? WHERE id = ?",
                (tags_json, transcript_id),
            )
        updated = cursor.rowcount > 0
        if updated:
            logger.debug("Transcript tags updated", id=transcript_id, tags=tags)
        return updated

    def delete(self, transcript_id: int) -> bool:
        """Delete a single transcript. Returns ``True`` if the record was deleted."""
        with self._manager.connect() as conn:
            cursor = conn.execute("DELETE FROM transcripts WHERE id = ?", (transcript_id,))
        deleted = cursor.rowcount > 0
        if deleted:
            logger.debug("Transcript deleted", id=transcript_id)
        return deleted

    def delete_many(self, transcript_ids: list[int]) -> int:
        """Delete transcripts with the given ids. Returns the count deleted."""
        if not transcript_ids:
            return 0
        placeholders = ",".join("?" * len(transcript_ids))
        with self._manager.connect() as conn:
            cursor = conn.execute(
                f"DELETE FROM transcripts WHERE id IN ({placeholders})",  # noqa: S608
                transcript_ids,
            )
        count = cursor.rowcount
        logger.debug("Transcripts bulk-deleted", count=count)
        return count
