"""Transcript history import - JSON format."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from loguru import logger

from groundcontrol.database._types import TranscriptCreateData

if TYPE_CHECKING:
    from groundcontrol.database._types import TranscriptRepository


def import_transcripts(
    repo: TranscriptRepository,
    *,
    payload: object,
) -> dict[str, int]:
    """Import transcript records from a previously exported JSON payload.

    Duplicate detection is performed by matching ``created_at`` and ``raw_text``
    against existing records via a search + comparison strategy.  Records that
    already exist in the database are skipped rather than duplicated.

    Args:
        repo: Transcript repository to write new records into.
        payload: Parsed JSON export payload (must have a ``records`` list).

    Returns:
        A dict with keys ``imported``, ``skipped``, and ``total``.

    Raises:
        ValueError: If the payload is missing required fields or has an
            unrecognised version.
    """
    if not isinstance(payload, dict):
        msg = "Import payload must be a JSON object"
        raise ValueError(msg)

    version = payload.get("version")
    if version != 1:
        msg = f"Unsupported export version: {version!r}. Only version 1 is supported."
        raise ValueError(msg)

    raw_records: Any = payload.get("records")
    if not isinstance(raw_records, list):
        msg = "Import payload must contain a 'records' list"
        raise ValueError(msg)

    total = len(raw_records)
    imported = 0
    skipped = 0

    # Build a set of (created_at, raw_text) keys from existing records to
    # detect duplicates without loading the entire database into memory.
    existing_keys: set[tuple[str, str]] = _load_existing_keys(repo)
    to_insert: list[TranscriptCreateData] = []

    for idx, raw in enumerate(raw_records):
        if not isinstance(raw, dict):
            logger.warning("Skipping non-dict record", index=idx)
            skipped += 1
            continue

        try:
            record = _parse_record(raw)
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Skipping malformed record", index=idx, error=str(exc))
            skipped += 1
            continue

        key = (record.created_at, record.raw_text)
        if key in existing_keys:
            skipped += 1
            continue

        to_insert.append(record)
        existing_keys.add(key)
        imported += 1

    repo.create_many(to_insert)

    logger.info("Import complete", total=total, imported=imported, skipped=skipped)
    return {"imported": imported, "skipped": skipped, "total": total}


def _load_existing_keys(repo: TranscriptRepository) -> set[tuple[str, str]]:
    """Return (created_at, raw_text) tuples for all records currently in the DB."""
    keys: set[tuple[str, str]] = set()
    page = 1
    page_size = 500
    while True:
        result = repo.list(page=page, page_size=page_size)
        for rec in result.items:
            keys.add((rec.created_at, rec.raw_text))
        if page >= result.total_pages or not result.items:
            break
        page += 1
    return keys


def _parse_record(raw: dict[str, Any]) -> TranscriptCreateData:
    """Validate and convert a raw dict to a :class:`TranscriptCreateData`."""
    created_at: object = raw["created_at"]
    raw_text: object = raw["raw_text"]
    speech_model: object = raw["speech_model"]

    if not isinstance(created_at, str) or not created_at:
        msg = "created_at must be a non-empty string"
        raise ValueError(msg)
    if not isinstance(raw_text, str):
        msg = "raw_text must be a string"
        raise ValueError(msg)
    if not isinstance(speech_model, str) or not speech_model:
        msg = "speech_model must be a non-empty string"
        raise ValueError(msg)

    tags_raw = raw.get("tags", [])
    tags: list[str] = tags_raw if isinstance(tags_raw, list) else []

    # Exports written before migration 0003 have no stt_latency_ms key.
    stt_latency_raw: Any = raw.get("stt_latency_ms")
    stt_latency_ms = None if stt_latency_raw is None else float(stt_latency_raw)

    return TranscriptCreateData(
        created_at=created_at,
        language=raw.get("language"),
        speech_model=speech_model,
        llm_model=raw.get("llm_model"),
        raw_text=raw_text,
        corrected_text=raw.get("corrected_text"),
        latency_ms=float(raw.get("latency_ms", 0.0)),
        audio_duration_ms=float(raw.get("audio_duration_ms", 0.0)),
        device=str(raw.get("device", "")),
        favorite=bool(raw.get("favorite", False)),
        tags=[str(t) for t in tags],
        stt_latency_ms=stt_latency_ms,
    )
