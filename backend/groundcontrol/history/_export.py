"""Transcript history export - JSON and CSV formats."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, TypedDict

from loguru import logger

if TYPE_CHECKING:
    from groundcontrol.database._types import (
        TranscriptFilters,
        TranscriptRecord,
        TranscriptRepository,
    )


class ExportResult(TypedDict):
    """Result dict returned by :func:`export_transcripts`."""

    format: str
    filename: str
    record_count: int
    content: str


def export_transcripts(
    repo: TranscriptRepository,
    *,
    format: str = "json",  # noqa: A002
    filters: TranscriptFilters | None = None,
) -> ExportResult:
    """Export all matching transcripts as a UTF-8 string.

    Args:
        repo: Transcript repository to fetch records from.
        format: ``'json'`` or ``'csv'``.
        filters: Optional filters to narrow the export scope.

    Returns:
        A dict with keys ``format``, ``filename``, ``record_count``, and
        ``content`` (the serialised data as a UTF-8 string).
    """
    if format not in ("json", "csv"):
        msg = f"Unsupported export format: {format!r}"
        raise ValueError(msg)

    # Collect all pages.
    records: list[TranscriptRecord] = []
    page = 1
    page_size = 200
    while True:
        result = repo.list(page=page, page_size=page_size, filters=filters)
        records.extend(result.items)
        if page >= result.total_pages or not result.items:
            break
        page += 1

    logger.info("Exporting transcripts", count=len(records), format=format)

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = f"groundcontrol_export_{timestamp}.{format}"

    content = _to_json(records) if format == "json" else _to_csv(records)

    return {
        "format": format,
        "filename": filename,
        "record_count": len(records),
        "content": content,
    }


def _record_to_dict(rec: TranscriptRecord) -> dict[str, object]:
    """Convert a TranscriptRecord to a plain dict for serialisation."""
    return {
        "id": rec.id,
        "created_at": rec.created_at,
        "language": rec.language,
        "speech_model": rec.speech_model,
        "llm_model": rec.llm_model,
        "raw_text": rec.raw_text,
        "corrected_text": rec.corrected_text,
        "latency_ms": rec.latency_ms,
        "stt_latency_ms": rec.stt_latency_ms,
        "audio_duration_ms": rec.audio_duration_ms,
        "device": rec.device,
        "favorite": rec.favorite,
        "tags": rec.tags,
    }


def _to_json(records: list[TranscriptRecord]) -> str:
    """Serialise records to a JSON string."""
    payload = {
        "version": 1,
        "exported_at": datetime.now(UTC).isoformat(),
        "records": [_record_to_dict(r) for r in records],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


_CSV_FIELDS = [
    "id",
    "created_at",
    "language",
    "speech_model",
    "llm_model",
    "raw_text",
    "corrected_text",
    "latency_ms",
    "stt_latency_ms",
    "audio_duration_ms",
    "device",
    "favorite",
    "tags",
]


def _to_csv(records: list[TranscriptRecord]) -> str:
    """Serialise records to a CSV string."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        row = _record_to_dict(rec)
        row["tags"] = json.dumps(row["tags"])
        row["favorite"] = "true" if row["favorite"] else "false"
        writer.writerow(row)
    return buf.getvalue()
