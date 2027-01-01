"""Model registry - catalog, download, compatibility and lifecycle for AI models.

Exported symbols
----------------
ModelError
    Exception raised when a model registry operation fails.
ModelType
    Enum of supported model categories (whisper, phonon, voice, gguf, unknown).
ENGINE_WHISPER, ENGINE_PHONON, ENGINE_VOICE
    Engine identifiers shared by the catalog and the engines.
ModelFile
    One pinned file that makes up a downloadable model.
CompatibilityLevel, ModelCompatibility
    Result of checking a model against the current PC.
SystemProfile, detect_system_profile, check_compatibility
    Hardware probe and compatibility check.
ModelInfo
    Dataclass representing a registered model.
ModelRegistry
    Protocol implemented by concrete model registries.
ModelInstaller
    Protocol implemented by components that download catalog models.
DEFAULT_SPEECH_MODEL_ID, FALLBACK_SPEECH_MODEL_ID
    Speech model used when none is configured, and the multilingual fallback.
PHONON_MODEL_ID, KOKORO_MODEL_ID, PHONON_DISPLAY_NAME, WHISPER_ID_PREFIX
    Model id and name constants.
get_catalog_entry
    Look up a catalog entry by registry id.
normalize_speech_model_id
    Map a legacy bare Whisper size to its registry id.
get_model_registry
    Return (or lazily create) the process-wide ModelRegistry singleton.
set_model_registry
    Replace the singleton - used in tests and bootstrap.
get_model_installer
    Return (or lazily create) the process-wide ModelInstaller singleton.
set_model_installer
    Replace the installer singleton - used in tests.
"""

from __future__ import annotations

from groundcontrol.models._catalog import (
    DEFAULT_SPEECH_MODEL_ID,
    FALLBACK_SPEECH_MODEL_ID,
    KOKORO_MODEL_ID,
    PHONON_DISPLAY_NAME,
    PHONON_MODEL_ID,
    WHISPER_ID_PREFIX,
    CatalogEntry,
    get_catalog_entry,
    normalize_speech_model_id,
)
from groundcontrol.models._compatibility import (
    SystemProfile,
    check_compatibility,
    detect_system_profile,
)
from groundcontrol.models._engines import (
    ENGINE_LLAMA_CPP,
    EngineInfo,
    get_engine,
    list_engines,
)
from groundcontrol.models._types import (
    ENGINE_PHONON,
    ENGINE_TINYASR,
    ENGINE_VOICE,
    ENGINE_WHISPER,
    CompatibilityLevel,
    ModelCompatibility,
    ModelError,
    ModelFile,
    ModelInfo,
    ModelInstaller,
    ModelRegistry,
    ModelType,
)

__all__ = [
    "DEFAULT_SPEECH_MODEL_ID",
    "ENGINE_LLAMA_CPP",
    "ENGINE_PHONON",
    "ENGINE_TINYASR",
    "ENGINE_VOICE",
    "ENGINE_WHISPER",
    "FALLBACK_SPEECH_MODEL_ID",
    "KOKORO_MODEL_ID",
    "PHONON_DISPLAY_NAME",
    "PHONON_MODEL_ID",
    "WHISPER_ID_PREFIX",
    "CatalogEntry",
    "CompatibilityLevel",
    "EngineInfo",
    "ModelCompatibility",
    "ModelError",
    "ModelFile",
    "ModelInfo",
    "ModelInstaller",
    "ModelRegistry",
    "ModelType",
    "SystemProfile",
    "check_compatibility",
    "detect_system_profile",
    "get_catalog_entry",
    "get_engine",
    "get_model_installer",
    "get_model_registry",
    "list_engines",
    "normalize_speech_model_id",
    "set_model_installer",
    "set_model_registry",
]

_model_registry: ModelRegistry | None = None
_model_installer: ModelInstaller | None = None


def get_model_registry() -> ModelRegistry:
    """Return the singleton ModelRegistry, creating one on first call."""
    global _model_registry
    if _model_registry is None:
        from groundcontrol.config.settings import get_settings
        from groundcontrol.models._registry import DefaultModelRegistry
        from groundcontrol.system.paths import resolve_speech_models_dir

        settings = get_settings()
        model_dir = resolve_speech_models_dir(settings.downloads.custom_model_dir)
        _model_registry = DefaultModelRegistry(model_dir=model_dir)
    return _model_registry


def set_model_registry(registry: ModelRegistry | None) -> None:
    """Replace the process-wide ModelRegistry singleton."""
    global _model_registry
    _model_registry = registry


def get_model_installer() -> ModelInstaller:
    """Return the singleton ModelInstaller, creating one on first call."""
    global _model_installer
    if _model_installer is None:
        from groundcontrol.downloads import get_download_manager
        from groundcontrol.models._installer import DefaultModelInstaller

        _model_installer = DefaultModelInstaller(
            registry=get_model_registry(),
            download_manager=get_download_manager(),
        )
    return _model_installer


def set_model_installer(installer: ModelInstaller | None) -> None:
    """Replace the process-wide ModelInstaller singleton."""
    global _model_installer
    _model_installer = installer
