"""Domain types and Protocols for the database layer.

Defines data classes for database entities and the generic :class:`Repository`
Protocol that all concrete repositories must satisfy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from collections.abc import Sequence

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class DatabaseError(GroundControlError):
    """Raised when a database operation fails."""


class MigrationError(DatabaseError):
    """Raised when a migration cannot be applied."""


# ---------------------------------------------------------------------------
# Data classes - domain entities
# ---------------------------------------------------------------------------


@dataclass
class TranscriptCreateData:
    """Data required to create a new transcript record."""

    created_at: str
    language: str | None
    speech_model: str
    llm_model: str | None
    raw_text: str
    corrected_text: str | None
    latency_ms: float
    audio_duration_ms: float
    device: str
    favorite: bool = False
    tags: list[str] = field(default_factory=list)
    stt_latency_ms: float | None = None


@dataclass
class TranscriptRecord:
    """A persisted transcript record read from the database."""

    id: int
    created_at: str
    language: str | None
    speech_model: str
    llm_model: str | None
    raw_text: str
    corrected_text: str | None
    latency_ms: float
    audio_duration_ms: float
    device: str
    favorite: bool
    tags: list[str]
    stt_latency_ms: float | None = None


@dataclass
class TranscriptFilters:
    """Optional filter parameters for transcript listing and search."""

    date_from: str | None = None
    date_to: str | None = None
    language: str | None = None
    speech_model: str | None = None
    favorite_only: bool = False


@dataclass
class TranscriptPage:
    """A paginated slice of transcript records."""

    items: list[TranscriptRecord]
    total: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        """Total number of pages given current page size."""
        if self.page_size <= 0:
            return 0
        return max(1, (self.total + self.page_size - 1) // self.page_size)


@dataclass
class TranscriptStats:
    """Aggregate metrics over all stored transcripts (all zero when there are none)."""

    total_count: int
    total_audio_duration_ms: float
    average_latency_ms: float
    total_word_count: int


# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------


@runtime_checkable
class TranscriptRepository(Protocol):
    """Repository Protocol for transcript records.

    All concrete implementations must satisfy this interface.
    Tests use the mock implementation; production uses the SQLite implementation.
    """

    def create(self, data: TranscriptCreateData) -> TranscriptRecord:
        """Persist a new transcript and return the created record (with id populated)."""
        ...

    def create_many(self, items: Sequence[TranscriptCreateData]) -> int:
        """Persist all *items* in a single transaction and return the number inserted."""
        ...

    def get(self, transcript_id: int) -> TranscriptRecord | None:
        """Return the transcript with the given *transcript_id*, or ``None``."""
        ...

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: TranscriptFilters | None = None,
    ) -> TranscriptPage:
        """Return a paginated list of transcripts, optionally filtered."""
        ...

    def search(
        self,
        query: str,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: TranscriptFilters | None = None,
    ) -> TranscriptPage:
        """Full-text search across raw_text and corrected_text."""
        ...

    def stats(self) -> TranscriptStats:
        """Return aggregate count, audio duration, latency and word totals."""
        ...

    def update_favorite(self, transcript_id: int, *, favorite: bool) -> bool:
        """Set the favorite flag. Returns ``True`` if the record was found and updated."""
        ...

    def update_tags(self, transcript_id: int, tags: list[str]) -> bool:
        """Replace the tags list. Returns ``True`` if the record was found and updated."""
        ...

    def delete(self, transcript_id: int) -> bool:
        """Delete a single transcript. Returns ``True`` if the record was deleted."""
        ...

    def delete_many(self, transcript_ids: list[int]) -> int:
        """Delete multiple transcripts by id. Returns the count of deleted records."""
        ...
