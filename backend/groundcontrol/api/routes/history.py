"""Transcript history API routes.

Provides endpoints for listing, searching, updating, deleting, exporting,
and importing transcript records.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from groundcontrol.api.models import (
    ExportResponse,
    HistoryStatsResponse,
    ImportResponse,
    TranscriptDeleteManyRequest,
    TranscriptDeleteManyResponse,
    TranscriptPageResponse,
    TranscriptRecordResponse,
    TranscriptUpdateFavoriteRequest,
    TranscriptUpdateTagsRequest,
)
from groundcontrol.database import (
    SQLiteTranscriptRepository,
    TranscriptFilters,
    TranscriptRecord,
    get_database_manager,
)
from groundcontrol.database._types import DatabaseError
from groundcontrol.history import export_transcripts, import_transcripts

router = APIRouter(prefix="/history", tags=["history"])


def _get_repo() -> SQLiteTranscriptRepository:
    """Return a transcript repository wired to the global database manager."""
    return SQLiteTranscriptRepository(get_database_manager())


def _map_record(rec: TranscriptRecord) -> TranscriptRecordResponse:
    """Convert a :class:`TranscriptRecord` to the API response model."""
    return TranscriptRecordResponse(
        id=rec.id,
        created_at=rec.created_at,
        language=rec.language,
        speech_model=rec.speech_model,
        llm_model=rec.llm_model,
        raw_text=rec.raw_text,
        corrected_text=rec.corrected_text,
        latency_ms=rec.latency_ms,
        stt_latency_ms=rec.stt_latency_ms,
        audio_duration_ms=rec.audio_duration_ms,
        device=rec.device,
        favorite=rec.favorite,
        tags=rec.tags,
    )


@router.get(
    "",
    response_model=TranscriptPageResponse,
    summary="List transcripts",
    description=(
        "Return a paginated list of transcripts, newest first.  "
        "Optionally filter by date, language, model, or favourite status."
    ),
)
def list_transcripts(
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=200, description="Records per page"),
    date_from: str | None = Query(default=None, description="ISO 8601 lower bound for created_at"),
    date_to: str | None = Query(default=None, description="ISO 8601 upper bound for created_at"),
    language: str | None = Query(default=None, description="Filter by language code"),
    speech_model: str | None = Query(default=None, description="Filter by speech model ID"),
    favorite_only: bool = Query(default=False, description="Return only favourited transcripts"),
) -> TranscriptPageResponse:
    """Return a paginated list of transcripts."""
    repo = _get_repo()
    filters = TranscriptFilters(
        date_from=date_from,
        date_to=date_to,
        language=language,
        speech_model=speech_model,
        favorite_only=favorite_only,
    )
    try:
        page_result = repo.list(page=page, page_size=page_size, filters=filters)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return TranscriptPageResponse(
        items=[_map_record(r) for r in page_result.items],
        total=page_result.total,
        page=page_result.page,
        page_size=page_result.page_size,
        total_pages=page_result.total_pages,
    )


@router.get(
    "/search",
    response_model=TranscriptPageResponse,
    summary="Search transcripts",
    description="Full-text search across raw_text and corrected_text.",
)
def search_transcripts(
    q: str = Query(description="Search query string"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    language: str | None = Query(default=None),
    speech_model: str | None = Query(default=None),
    favorite_only: bool = Query(default=False),
) -> TranscriptPageResponse:
    """Search transcript text content."""
    repo = _get_repo()
    filters = TranscriptFilters(
        date_from=date_from,
        date_to=date_to,
        language=language,
        speech_model=speech_model,
        favorite_only=favorite_only,
    )
    try:
        page_result = repo.search(q, page=page, page_size=page_size, filters=filters)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return TranscriptPageResponse(
        items=[_map_record(r) for r in page_result.items],
        total=page_result.total,
        page=page_result.page,
        page_size=page_result.page_size,
        total_pages=page_result.total_pages,
    )


@router.get(
    "/stats",
    response_model=HistoryStatsResponse,
    summary="Transcript statistics",
    description=(
        "Return aggregate transcript count, audio duration, average latency and word count "
        "across all stored transcripts."
    ),
)
def get_history_stats() -> HistoryStatsResponse:
    """Return aggregate metrics computed in the database."""
    repo = _get_repo()
    try:
        stats = repo.stats()
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return HistoryStatsResponse(
        total_count=stats.total_count,
        total_audio_duration_ms=stats.total_audio_duration_ms,
        average_latency_ms=stats.average_latency_ms,
        total_word_count=stats.total_word_count,
    )


# /export, /import and /stats must be registered before /{transcript_id} so that FastAPI
# does not attempt to coerce the literal strings "export"/"import"/"stats" to int first.
@router.get(
    "/export",
    response_model=ExportResponse,
    summary="Export transcripts",
    description="Export all (or filtered) transcripts to JSON or CSV.",
)
def export_history(
    format: str = Query(default="json", description="Export format: 'json' or 'csv'"),  # noqa: A002
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    language: str | None = Query(default=None),
    speech_model: str | None = Query(default=None),
    favorite_only: bool = Query(default=False),
) -> ExportResponse:
    """Export transcript history as JSON or CSV."""
    if format not in ("json", "csv"):
        raise HTTPException(status_code=400, detail="format must be 'json' or 'csv'")
    repo = _get_repo()
    filters = TranscriptFilters(
        date_from=date_from,
        date_to=date_to,
        language=language,
        speech_model=speech_model,
        favorite_only=favorite_only,
    )
    try:
        result = export_transcripts(repo, format=format, filters=filters)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return ExportResponse(
        format=result["format"],
        filename=result["filename"],
        record_count=result["record_count"],
        content=result["content"],
    )


@router.post(
    "/import",
    response_model=ImportResponse,
    summary="Import transcripts",
    description="Import transcript records from a previously exported JSON payload.",
)
def import_history(body: dict[str, Any]) -> ImportResponse:
    """Import transcripts from a JSON export payload."""
    repo = _get_repo()
    try:
        result = import_transcripts(repo, payload=body)
    except (ValueError, DatabaseError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ImportResponse(
        imported=result["imported"],
        skipped=result["skipped"],
        total=result["total"],
    )


@router.get(
    "/{transcript_id}",
    response_model=TranscriptRecordResponse,
    summary="Get transcript",
    description="Return a single transcript by ID.",
)
def get_transcript(transcript_id: int) -> TranscriptRecordResponse:
    """Return a single transcript record."""
    repo = _get_repo()
    try:
        record = repo.get(transcript_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if record is None:
        raise HTTPException(status_code=404, detail=f"Transcript {transcript_id} not found")
    return _map_record(record)


@router.patch(
    "/{transcript_id}/favorite",
    response_model=TranscriptRecordResponse,
    summary="Update favourite",
    description="Set or clear the favourite flag on a transcript.",
)
def update_favorite(
    transcript_id: int, body: TranscriptUpdateFavoriteRequest
) -> TranscriptRecordResponse:
    """Toggle the favourite flag."""
    repo = _get_repo()
    try:
        updated = repo.update_favorite(transcript_id, favorite=body.favorite)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail=f"Transcript {transcript_id} not found")
    record = repo.get(transcript_id)
    if record is None:
        raise HTTPException(
            status_code=500, detail=f"Transcript {transcript_id} missing after update"
        )
    return _map_record(record)


@router.patch(
    "/{transcript_id}/tags",
    response_model=TranscriptRecordResponse,
    summary="Update tags",
    description="Replace the tag list on a transcript.",
)
def update_tags(transcript_id: int, body: TranscriptUpdateTagsRequest) -> TranscriptRecordResponse:
    """Replace the tags for a transcript."""
    repo = _get_repo()
    try:
        updated = repo.update_tags(transcript_id, body.tags)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail=f"Transcript {transcript_id} not found")
    record = repo.get(transcript_id)
    if record is None:
        raise HTTPException(
            status_code=500, detail=f"Transcript {transcript_id} missing after update"
        )
    return _map_record(record)


@router.delete(
    "/{transcript_id}",
    status_code=204,
    summary="Delete transcript",
    description="Delete a single transcript by ID.",
)
def delete_transcript(transcript_id: int) -> None:
    """Delete a transcript record."""
    repo = _get_repo()
    try:
        deleted = repo.delete(transcript_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Transcript {transcript_id} not found")


@router.post(
    "/delete-many",
    response_model=TranscriptDeleteManyResponse,
    summary="Bulk delete",
    description="Delete multiple transcripts by ID.",
)
def delete_many(body: TranscriptDeleteManyRequest) -> TranscriptDeleteManyResponse:
    """Delete multiple transcript records."""
    repo = _get_repo()
    try:
        count = repo.delete_many(body.ids)
    except DatabaseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return TranscriptDeleteManyResponse(deleted=count)
