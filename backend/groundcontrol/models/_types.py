"""Types and Protocol interfaces for the model registry subsystem.

Exported symbols
----------------
ModelError
    Exception raised when a model operation fails.
ModelType
    Enum of supported model categories.
ENGINE_WHISPER, ENGINE_PHONON, ENGINE_VOICE
    Engine identifiers shared by the catalog and the engines.
ModelFile
    One pinned file that makes up a downloadable model.
CompatibilityLevel, ModelCompatibility
    Result of checking a model against the current PC.
ModelInfo
    Dataclass representing a registered model.
ModelRegistry
    Protocol implemented by concrete model registries.
ModelInstaller
    Protocol implemented by components that download catalog models.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    from groundcontrol.downloads._types import DownloadJob


class ModelError(GroundControlError):
    """Raised when a model registry operation fails."""


class ModelType(StrEnum):
    """Supported model categories."""

    WHISPER = "whisper"
    PHONON = "phonon"
    TINYASR = "tinyasr"
    VOICE = "voice"
    CORRECTION = "correction"
    GGUF = "gguf"
    UNKNOWN = "unknown"


ENGINE_WHISPER: Final[str] = ModelType.WHISPER.value
"""Engine identifier for faster-whisper models."""

ENGINE_PHONON: Final[str] = ModelType.PHONON.value
"""Engine identifier for Phonon-2 models."""

ENGINE_TINYASR: Final[str] = ModelType.TINYASR.value
"""Engine identifier for Telegram TinyASR INT4 packs."""

ENGINE_VOICE: Final[str] = ModelType.VOICE.value
"""Engine identifier for the Kokoro text-to-speech model."""

ENGINE_CORRECTION: Final[str] = ModelType.CORRECTION.value
"""Engine identifier for on-device transcript correction models."""


@dataclass(frozen=True)
class ModelFile:
    """One pinned file that makes up a downloadable model.

    Attributes:
        name: File name inside the model directory.
        url: Pinned remote URL the file is fetched from. Empty for files produced by
            unpacking an archive instead of fetched directly.
        sha256: Lower-case SHA-256 hex digest of the file.
        size_bytes: Exact file size in bytes.
    """

    name: str
    url: str
    sha256: str
    size_bytes: int


class CompatibilityLevel(StrEnum):
    """How well a model fits the current PC."""

    COMPATIBLE = "compatible"
    LIMITED = "limited"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class ModelCompatibility:
    """Result of checking a catalog model against the current PC.

    Attributes:
        level: ``compatible``, ``limited`` (runs, but below the recommendation) or
            ``unsupported`` (cannot run here).
        summary: One-line plain-language verdict shown in the UI.
        reasons: Specific blockers or warnings; empty for a clean match.
    """

    level: CompatibilityLevel
    summary: str
    reasons: list[str] = field(default_factory=list)


@dataclass
class ModelInfo:
    """Immutable snapshot of a registered model.

    Attributes:
        id: Unique model identifier (e.g. ``"whisper-base"``).
        name: Human-readable display name.
        model_type: Category of the model.
        path: Absolute path to the model file or directory.
        size_bytes: Size of the model file(s) in bytes.
        is_installed: True when the model file exists at *path*.
        is_active: True when the model is currently loaded.
        description: Optional human-readable description.
        tags: Arbitrary string tags for filtering/search.
        checksum_sha256: SHA-256 hex digest of the model file if known.
        download_url: Remote URL to fetch the model from, if applicable.
        engine: Identifier of the engine that runs the model (empty for non-speech models).
        provider: Human-readable model or runtime provider.
        languages: ISO 639-1 codes the model supports, or ``None`` when unrestricted/unknown.
        is_default: True for the model used when no model has been chosen yet.
    """

    id: str
    name: str
    model_type: ModelType
    path: str
    size_bytes: int = 0
    is_installed: bool = False
    is_active: bool = False
    description: str = ""
    tags: list[str] = field(default_factory=list)
    checksum_sha256: str | None = None
    download_url: str | None = None
    engine: str = ""
    provider: str = ""
    languages: list[str] | None = None
    is_default: bool = False


@runtime_checkable
class ModelRegistry(Protocol):
    """Manages the catalog of available and installed models."""

    def list_models(
        self,
        *,
        installed_only: bool = False,
        model_type: ModelType | None = None,
    ) -> list[ModelInfo]:
        """Return models, optionally filtered by install state or type.

        Args:
            installed_only: When ``True``, return only models with *is_installed=True*.
            model_type: When set, return only models of this type.

        Returns:
            Matching :class:`ModelInfo` snapshots.
        """
        ...

    def get_model(self, model_id: str) -> ModelInfo | None:
        """Return the model with *model_id*, or ``None`` if not found."""
        ...

    def import_model(
        self,
        source_path: str,
        model_id: str | None = None,
        *,
        engine: str | None = None,
        model_type: ModelType | None = None,
        name: str | None = None,
    ) -> ModelInfo:
        """Import a local model file into the managed model directory.

        Engine-aware imports validate and link *source_path* in place. The legacy
        no-engine call copies a single file into the managed model directory.

        Args:
            source_path: Absolute path to the model file to import.
            model_id: Optional ID override; derived from filename if omitted.
            engine: Runtime that will execute the model.
            model_type: Optional category override validated against *engine*.
            name: Optional human-readable display name.

        Returns:
            The registered :class:`ModelInfo`.

        Raises:
            ModelError: If the file does not exist, fails validation, or conflicts
                with an existing registered model.
        """
        ...

    def delete_model(self, model_id: str) -> None:
        """Remove a model from the registry and delete its file.

        Args:
            model_id: ID of the model to delete.

        Raises:
            ModelError: If the model is not found.
        """
        ...

    def refresh(self) -> None:
        """Re-scan the model directory to update installed status for all entries."""
        ...

    @property
    def model_dir(self) -> str:
        """Return the absolute path to the managed model directory."""
        ...

    def disk_usage(self) -> int:
        """Return the total bytes used by all installed model files."""
        ...


DownloadProgressCallback = Callable[["DownloadJob"], None]


@runtime_checkable
class ModelInstaller(Protocol):
    """Starts on-demand downloads for catalog models."""

    def install(
        self,
        model_id: str,
        *,
        on_progress: DownloadProgressCallback | None = None,
    ) -> list[DownloadJob]:
        """Start downloading only *model_id* into the managed model directory.

        Args:
            model_id: Registry id of the catalog model to install.
            on_progress: Called after each chunk and on completion/failure.

        Returns:
            The download jobs that were started.

        Raises:
            ModelError: If the model is unknown, not downloadable, already
                installed, or already downloading.
        """
        ...
