"""Runtime path resolution for Ground Control data directories.

All path logic is centralised here so no other module ever hardcodes a directory.
Callers should use :class:`PathResolver` (the high-level API) or the individual
``resolve_*`` helpers for specific paths.

Dev mode  (regular Python venv):
    Derived from the repository root - easy to find, covered by .gitignore.

Production mode (PyInstaller frozen binary):
    Windows: ``%LOCALAPPDATA%\\Ground Control`` / ``%APPDATA%\\Ground Control``.
    macOS:   ``~/Library/Caches/Ground Control`` / ``~/Library/Application Support/Ground Control``,
             logs in ``~/Library/Logs/Ground Control``.

Exported symbols
----------------
is_frozen
    True when running inside a PyInstaller bundle.
resolve_local_appdata_dir
    Root ``%LOCALAPPDATA%\\Ground Control\\`` directory (overridable via
    ``GROUNDCONTROL_LOCAL_APPDATA_DIR``).
resolve_roaming_appdata_dir
    Root ``%APPDATA%\\Ground Control\\`` directory (overridable via
    ``GROUNDCONTROL_ROAMING_APPDATA_DIR``).
resolve_log_dir
    Directory for rotating log files.
resolve_db_path
    Path to the SQLite database file.
resolve_bundled_model_roots
    Ordered directories searched for bundled models (dev adds the source tree).
resolve_speech_models_dir
    Directory for speech (Whisper) models.
resolve_llm_models_dir
    Directory for LLM (GGUF) models.
resolve_cache_dir
    Directory for temporary / cache files.
resolve_phonon_worker_command
    Command line that launches the Phonon-2 worker process, or ``None`` when missing.
resolve_voice_model_files
    Paths of the bundled Kokoro TTS model and voices pack, or ``None`` when missing.
resolve_voice_worker_command
    Command line that launches the voice (TTS) worker process, or ``None`` when missing.
resolve_config_dir
    Directory for user configuration files.
PathResolver
    Single object exposing all resolved paths, with auto-creation support.
ensure_all_dirs
    Create all standard application directories in one call.
"""

from __future__ import annotations

import os
import sys
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from loguru import logger

APP_NAME: str = "Ground Control"
_LEGACY_APP_NAME: Final = "BLIMITLESS"
_legacy_migration_checked: bool = False

LOCAL_APPDATA_OVERRIDE_ENV: Final = "GROUNDCONTROL_LOCAL_APPDATA_DIR"
ROAMING_APPDATA_OVERRIDE_ENV: Final = "GROUNDCONTROL_ROAMING_APPDATA_DIR"

PHONON_WORKER_DIR_NAME: Final = "phonon-worker"
PHONON_WORKER_BASENAME: Final = "ground-control-phonon-worker"
PHONON_DEV_VENV_NAME: Final = ".venv-phonon"
PHONON_WORKER_MODULE: Final = "groundcontrol_phonon_worker"

VOICE_MODEL_DIR_NAME: Final = "kokoro-82m"
VOICE_MODEL_FILE: Final = "model_q8f16.onnx"
VOICE_VOICES_FILE: Final = "voices-v1.0.bin"
VOICE_WORKER_DIR_NAME: Final = "voice-worker"
VOICE_WORKER_BASENAME: Final = "ground-control-voice-worker"
VOICE_WORKER_MODULE: Final = "groundcontrol_voice_worker"
TINYASR_WORKER_DIR_NAME: Final = "tinyasr-worker"
TINYASR_WORKER_BASENAME: Final = "ground-control-tinyasr-worker"
TINYASR_WORKER_MODULE: Final = "groundcontrol_tinyasr_worker"
TINYASR_NATIVE_LIBRARY_NAME: Final = "libtinyasr.dylib"
DEV_VENV_NAME: Final = ".venv"

_EXE_SUFFIX: Final = ".exe" if sys.platform == "win32" else ""
PHONON_WORKER_EXE_NAME: Final = f"{PHONON_WORKER_BASENAME}{_EXE_SUFFIX}"
VOICE_WORKER_EXE_NAME: Final = f"{VOICE_WORKER_BASENAME}{_EXE_SUFFIX}"
TINYASR_WORKER_EXE_NAME: Final = f"{TINYASR_WORKER_BASENAME}{_EXE_SUFFIX}"


def _is_windows() -> bool:
    """Return ``True`` on Windows."""
    return sys.platform == "win32"


def _is_macos() -> bool:
    """Return ``True`` on macOS."""
    return sys.platform == "darwin"


def is_frozen() -> bool:
    """Return ``True`` when running inside a PyInstaller bundle."""
    return getattr(sys, "frozen", False)


def _venv_python(venv_dir: Path) -> Path:
    """Return the interpreter path inside *venv_dir* for the running platform."""
    if _is_windows():
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _macos_home_library_dir(name: str) -> Path:
    """Return ``~/Library/<name>`` for macOS data roots."""
    return Path.home() / "Library" / name


def _merge_moved_tree(source: Path, destination: Path) -> None:
    """Move everything in *source* into *destination* without overwriting user files."""
    if not source.is_dir():
        return
    destination.mkdir(parents=True, exist_ok=True)
    for child in list(source.iterdir()):
        target = destination / child.name
        if not target.exists():
            try:
                child.replace(target)
            except OSError as exc:
                logger.warning(
                    "Could not move legacy Ground Control data item",
                    source=str(child),
                    destination=str(target),
                    error=str(exc),
                )
            continue
        if child.is_dir() and target.is_dir():
            _merge_moved_tree(child, target)
    with suppress(OSError):
        source.rmdir()


def _migrate_legacy_macos_data() -> None:
    """Adopt BLIMITLESS data and model caches once after the Ground Control rename.

    The new bundle identifier starts with a fresh TCC identity, but users must keep
    their history, settings, and downloaded models. Directories live on the same
    APFS volume, so top-level moves are atomic and avoid duplicating multi-gigabyte
    model files.
    """
    global _legacy_migration_checked
    if _legacy_migration_checked or not is_frozen() or not _is_macos():
        return
    _legacy_migration_checked = True
    library = Path.home() / "Library"
    roots = (
        (
            library / "Application Support" / _LEGACY_APP_NAME,
            library / "Application Support" / APP_NAME,
        ),
        (library / "Caches" / _LEGACY_APP_NAME, library / "Caches" / APP_NAME),
        (library / "Logs" / _LEGACY_APP_NAME, library / "Logs" / APP_NAME),
    )
    for legacy, current in roots:
        if not legacy.exists():
            continue
        try:
            if not current.exists():
                current.parent.mkdir(parents=True, exist_ok=True)
                legacy.replace(current)
            else:
                _merge_moved_tree(legacy, current)
            logger.info("Migrated legacy app data", legacy=str(legacy), current=str(current))
        except OSError as exc:
            logger.warning(
                "Legacy app data migration failed; continuing with Ground Control paths",
                legacy=str(legacy),
                current=str(current),
                error=str(exc),
            )

    # The SQLite filename was renamed along with the product. Prefer the new name
    # while retaining the old file if both somehow exist.
    data_dir = library / "Application Support" / APP_NAME
    legacy_db = data_dir / "blimitless.db"
    current_db = data_dir / "groundcontrol.db"
    if legacy_db.is_file() and not current_db.exists():
        try:
            legacy_db.replace(current_db)
            legacy_backup = data_dir / "blimitless.db.backup"
            if legacy_backup.is_file() and not (data_dir / "groundcontrol.db.backup").exists():
                legacy_backup.replace(data_dir / "groundcontrol.db.backup")
        except OSError as exc:
            logger.warning("Could not rename legacy database", error=str(exc))


def _frozen_resource_roots() -> list[Path]:
    """Return candidate directories that can hold bundled resources in a frozen app.

    PyInstaller sets ``sys._MEIPASS`` to the extracted ``_internal`` directory. Inside a
    macOS ``.app`` bundle the sidecar lives in ``Contents/MacOS``, its Python runtime is
    copied to ``Contents/Resources/_internal`` (exposed to PyInstaller's bootloader through
    ``Contents/Frameworks``) and the workers live in ``Contents/Resources``, so all of those
    locations are searched on macOS.
    """
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    exe_dir = Path(sys.executable).parent
    roots.append(exe_dir)
    if _is_macos():
        roots.append(exe_dir / "_internal")
        roots.append(exe_dir.parent / "Resources")
        roots.append(exe_dir.parent / "Resources" / "_internal")
    else:
        roots.append(exe_dir / "_internal")
    unique: list[Path] = []
    for root in roots:
        if root not in unique:
            unique.append(root)
    return unique


def _find_frozen_worker(worker_dir_name: str, executable_name: str) -> Path | None:
    """Locate a worker executable relative to the frozen sidecar, or return ``None``."""
    for root in _frozen_resource_roots():
        candidate = root / worker_dir_name / executable_name
        if candidate.is_file():
            return candidate
    return None


def _repo_root() -> Path:
    """Return the repository root when running in development mode."""
    # This file lives at: <repo>/backend/groundcontrol/system/paths.py
    # Parents: system/ → groundcontrol/ → backend/ → <repo root>
    return Path(__file__).resolve().parents[3]


# ---------------------------------------------------------------------------
# Individual path resolvers
# ---------------------------------------------------------------------------


def _absolute_dir_from_env(variable: str) -> Path | None:
    """Return the absolute directory named by ``variable``, or ``None`` to use the default.

    An unset or blank variable is ignored silently; a relative path is ignored with a warning,
    because it would resolve against an arbitrary working directory.
    """
    value = os.environ.get(variable, "").strip()
    if not value:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        logger.warning("Ignoring data directory override: path is not absolute", variable=variable)
        return None
    return candidate


def resolve_local_appdata_dir() -> Path:
    """Return the local data root.

    ``GROUNDCONTROL_LOCAL_APPDATA_DIR`` (absolute path, used as the root itself) wins when set;
    otherwise ``%LOCALAPPDATA%\\Ground Control`` on Windows, ``~/Library/Caches/Ground Control`` on
    macOS (prod), or ``<repo>/cache`` (dev).
    """
    _migrate_legacy_macos_data()
    override = _absolute_dir_from_env(LOCAL_APPDATA_OVERRIDE_ENV)
    if override is not None:
        return override
    if is_frozen():
        if _is_macos():
            return _macos_home_library_dir("Caches") / APP_NAME
        local_appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return local_appdata / APP_NAME
    return _repo_root() / "cache"


def resolve_roaming_appdata_dir() -> Path:
    """Return the roaming data root.

    ``GROUNDCONTROL_ROAMING_APPDATA_DIR`` (absolute path, used as the root itself) wins when set;
    otherwise ``%APPDATA%\\Ground Control`` on Windows,
    ``~/Library/Application Support/Ground Control`` on macOS
    (prod), or ``<repo>/config`` (dev).
    """
    _migrate_legacy_macos_data()
    override = _absolute_dir_from_env(ROAMING_APPDATA_OVERRIDE_ENV)
    if override is not None:
        return override
    if is_frozen():
        if _is_macos():
            return _macos_home_library_dir("Application Support") / APP_NAME
        appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return appdata / APP_NAME
    return _repo_root() / "config"


def resolve_log_dir() -> Path:
    """Return the directory where log files should be written.

    Production: ``%LOCALAPPDATA%\\Ground Control\\logs\\`` on Windows,
    ``~/Library/Logs/Ground Control`` on macOS (an explicit local-data override root
    becomes ``<override>/logs``). Development: ``<repo>/logs/``.
    """
    _migrate_legacy_macos_data()
    if is_frozen():
        override = _absolute_dir_from_env(LOCAL_APPDATA_OVERRIDE_ENV)
        if override is not None:
            return override / "logs"
        if _is_macos():
            return _macos_home_library_dir("Logs") / APP_NAME
        return resolve_local_appdata_dir() / "logs"
    return _repo_root() / "logs"


def resolve_db_path() -> Path:
    """Return the path to the SQLite database file.

    Production: ``%APPDATA%\\Ground Control\\groundcontrol.db`` on Windows,
    ``~/Library/Application Support/Ground Control/groundcontrol.db`` on macOS.
    Development: ``<repo>/cache/groundcontrol.db``.
    """
    if is_frozen():
        return resolve_roaming_appdata_dir() / "groundcontrol.db"
    return resolve_local_appdata_dir() / "groundcontrol.db"


def resolve_bundled_models_dir() -> Path:
    """Return the directory containing models bundled with the installer.

    Production: ``<exe_dir>/_internal/models/speech/`` on Windows; on macOS the first
    existing ``models/speech`` directory under the frozen resource roots (so a Tauri
    bundle's ``Contents/Resources`` layout is found as well as ``_internal``).
    Development: ``<repo>/cache/models/speech/`` with fallback to
        ``<repo>/backend/_bundled_models/`` when the cache directory has no
        models yet (e.g. fresh clone).

    Bundled models are read-only and shipped inside the PyInstaller
    ``_internal`` directory.  At install time they live alongside the
    sidecar binary under ``_internal/models/speech/<model_size>/``.
    """
    if is_frozen():
        if _is_macos():
            roots = _frozen_resource_roots()
            for root in roots:
                candidate = root / "models" / "speech"
                if candidate.is_dir():
                    return candidate
            primary = roots[0] if roots else Path(sys.executable).parent / "_internal"
            return primary / "models" / "speech"
        # sys._MEIPASS points to <exe_dir>/_internal in onedir mode.
        meipass = getattr(sys, "_MEIPASS", Path(sys.executable).parent / "_internal")
        return Path(meipass) / "models" / "speech"

    cache_speech = _repo_root() / "cache" / "models" / "speech"
    # Fall back to the source tree if the cache has no model.bin files yet.
    # This avoids the need to manually populate cache/ after a fresh clone.
    if not any(cache_speech.rglob("model.bin")):
        bundled_src = _repo_root() / "backend" / "_bundled_models"
        if bundled_src.exists():
            return bundled_src
    return cache_speech


def resolve_bundled_model_roots() -> list[Path]:
    """Return every directory searched for bundled models, highest priority first.

    Production: just :func:`resolve_bundled_models_dir`.
    Development: that directory, then ``<repo>/backend/_bundled_models/``. The cache wins
    for models it already holds (e.g. Whisper), while models that only exist in the source
    tree (e.g. Phonon-2) are still found without copying them into the cache.
    """
    primary = resolve_bundled_models_dir()
    if is_frozen():
        return [primary]
    source_tree = _repo_root() / "backend" / "_bundled_models"
    return [primary] if source_tree == primary else [primary, source_tree]


def resolve_speech_models_dir(custom_dir: str | None = None) -> Path:
    """Return the directory for speech (Whisper) model files.

    Production: ``%LOCALAPPDATA%\\Ground Control\\models\\speech\\``
    Development: ``<repo>/cache/models/speech/``

    Parameters
    ----------
    custom_dir:
        When provided, this path overrides the default location.  Useful when
        the user has configured a custom model storage directory in Settings.
    """
    if custom_dir is not None:
        return Path(custom_dir) / "speech"
    return resolve_local_appdata_dir() / "models" / "speech"


def resolve_llm_models_dir(custom_dir: str | None = None) -> Path:
    """Return the directory for LLM (GGUF) model files.

    Production: ``%LOCALAPPDATA%\\Ground Control\\models\\llm\\``
    Development: ``<repo>/cache/models/llm/``

    Parameters
    ----------
    custom_dir:
        When provided, this path overrides the default location.
    """
    if custom_dir is not None:
        return Path(custom_dir) / "llm"
    return resolve_local_appdata_dir() / "models" / "llm"


def resolve_cache_dir() -> Path:
    """Return the directory for temporary and cache files.

    Production: ``%LOCALAPPDATA%\\Ground Control\\cache\\``
    Development: ``<repo>/cache/temp/``
    """
    return resolve_local_appdata_dir() / "cache"


def resolve_phonon_worker_command() -> list[str] | None:
    """Return the command that launches the Phonon-2 worker, or ``None`` if it is missing.

    Production: ``<exe_dir>/phonon-worker/ground-control-phonon-worker.exe`` next to the sidecar.
    Development: ``<repo>/.venv-phonon/Scripts/python.exe -m groundcontrol_phonon_worker``;
    the worker runs in its own venv because the main one must never import torch.
    """
    if is_frozen():
        worker_exe = _find_frozen_worker(PHONON_WORKER_DIR_NAME, PHONON_WORKER_EXE_NAME)
        return [str(worker_exe)] if worker_exe is not None else None

    dev_python = _venv_python(_repo_root() / PHONON_DEV_VENV_NAME)
    if not dev_python.is_file():
        return None
    return [str(dev_python), "-m", PHONON_WORKER_MODULE]


def resolve_voice_model_files() -> tuple[Path, Path] | None:
    """Return ``(model, voices)`` paths of the bundled Kokoro TTS model, or ``None`` if missing.

    Searches :func:`resolve_bundled_model_roots` for a ``kokoro-82m`` directory that holds
    both the ONNX model and the voices pack.
    """
    for root in resolve_bundled_model_roots():
        model_dir = root / VOICE_MODEL_DIR_NAME
        model = model_dir / VOICE_MODEL_FILE
        voices = model_dir / VOICE_VOICES_FILE
        if model.is_file() and voices.is_file():
            return model, voices
    return None


def resolve_voice_worker_command() -> list[str] | None:
    """Return the command that launches the voice (TTS) worker, or ``None`` if it is missing.

    Production: ``<exe_dir>/voice-worker/ground-control-voice-worker.exe`` next to the sidecar.
    Development: ``<repo>/.venv/Scripts/python.exe -m groundcontrol_voice_worker``. The worker
    is a separate process because it contains GPL components (phonemizer, espeak-ng) that the
    sidecar must never import, and because a native crash must not take the sidecar down.
    """
    if is_frozen():
        worker_exe = _find_frozen_worker(VOICE_WORKER_DIR_NAME, VOICE_WORKER_EXE_NAME)
        return [str(worker_exe)] if worker_exe is not None else None

    dev_python = _venv_python(_repo_root() / DEV_VENV_NAME)
    if not dev_python.is_file():
        return None
    return [str(dev_python), "-m", VOICE_WORKER_MODULE]


def resolve_tinyasr_native_library() -> Path | None:
    """Return the built TinyASR dynamic library, or ``None`` when it is absent."""
    if not _is_macos():
        return None
    override = os.environ.get("GROUNDCONTROL_TINYASR_LIBRARY", "").strip()
    if override:
        candidate = Path(override).expanduser()
        return candidate if candidate.is_file() else None
    if is_frozen():
        for root in _frozen_resource_roots():
            for candidate in (
                root / TINYASR_WORKER_DIR_NAME / "_internal" / TINYASR_NATIVE_LIBRARY_NAME,
                root / TINYASR_WORKER_DIR_NAME / TINYASR_NATIVE_LIBRARY_NAME,
            ):
                if candidate.is_file():
                    return candidate
        return None
    candidate = (
        _repo_root() / "native" / "tinyasr" / "target" / "release" / TINYASR_NATIVE_LIBRARY_NAME
    )
    return candidate if candidate.is_file() else None


def resolve_tinyasr_worker_command() -> list[str] | None:
    """Return the command for the isolated TinyASR worker, or ``None`` when unavailable.

    Production uses the bundled ``tinyasr-worker`` folder. Development uses the main
    ``.venv`` Python module and requires the locally built ``libtinyasr.dylib``.
    """
    if is_frozen():
        worker_exe = _find_frozen_worker(TINYASR_WORKER_DIR_NAME, TINYASR_WORKER_EXE_NAME)
        return [str(worker_exe)] if worker_exe is not None else None
    if not _is_macos():
        return None
    dev_python = _venv_python(_repo_root() / DEV_VENV_NAME)
    if not dev_python.is_file() or resolve_tinyasr_native_library() is None:
        return None
    return [str(dev_python), "-m", TINYASR_WORKER_MODULE]


def resolve_config_dir() -> Path:
    """Return the directory for user configuration files.

    Production: ``%APPDATA%\\Ground Control\\config\\``
    Development: ``<repo>/config/``
    """
    if is_frozen():
        return resolve_roaming_appdata_dir() / "config"
    return _repo_root() / "config"


def resolve_crashes_dir() -> Path:
    """Return the directory for crash report JSON files.

    Production: ``%LOCALAPPDATA%\\Ground Control\\logs\\crashes\\``
    Development: ``<repo>/logs/crashes/``
    """
    return resolve_log_dir() / "crashes"


# ---------------------------------------------------------------------------
# PathResolver - unified high-level API
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PathResolver:
    """Expose all resolved Ground Control paths as attributes.

    Instantiate once at startup via :func:`PathResolver.create` (which also
    auto-creates every directory) or use the properties directly if creation is
    not desired.

    Parameters
    ----------
    custom_model_dir:
        When set, ``speech_models`` and ``llm_models`` are placed under this
        root directory instead of the default AppData location.  Mirrors the
        ``downloads.custom_model_dir`` setting.
    """

    _custom_model_dir: str | None = field(default=None, repr=False)

    @classmethod
    def create(cls, custom_model_dir: str | None = None) -> PathResolver:
        """Construct a resolver and create all application directories.

        Calling this at startup guarantees that every path the application
        needs will exist before any module tries to write to it.
        """
        resolver = cls(_custom_model_dir=custom_model_dir)
        resolver.ensure_all_dirs()
        return resolver

    # ------------------------------------------------------------------
    # Directory properties
    # ------------------------------------------------------------------

    @property
    def local_appdata(self) -> Path:
        """Root ``%LOCALAPPDATA%\\Ground Control\\`` directory."""
        return resolve_local_appdata_dir()

    @property
    def roaming_appdata(self) -> Path:
        """Root ``%APPDATA%\\Ground Control\\`` directory."""
        return resolve_roaming_appdata_dir()

    @property
    def logs(self) -> Path:
        """Directory for rotating log files."""
        return resolve_log_dir()

    @property
    def crashes(self) -> Path:
        """Directory for local crash report JSON files."""
        return resolve_crashes_dir()

    @property
    def db(self) -> Path:
        """Path to the SQLite database file."""
        return resolve_db_path()

    @property
    def speech_models(self) -> Path:
        """Directory for Whisper speech model files."""
        return resolve_speech_models_dir(self._custom_model_dir)

    @property
    def llm_models(self) -> Path:
        """Directory for GGUF LLM model files."""
        return resolve_llm_models_dir(self._custom_model_dir)

    @property
    def cache(self) -> Path:
        """Directory for temporary and cached files."""
        return resolve_cache_dir()

    @property
    def config(self) -> Path:
        """Directory for user configuration files."""
        return resolve_config_dir()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def ensure_all_dirs(self) -> None:
        """Create all application directories if they do not already exist."""
        dirs: list[Path] = [
            self.local_appdata,
            self.roaming_appdata,
            self.logs,
            self.crashes,
            self.speech_models,
            self.llm_models,
            self.cache,
            self.config,
        ]
        # db parent directory
        dirs.append(self.db.parent)
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


def ensure_all_dirs(custom_model_dir: str | None = None) -> None:
    """Create all standard application directories.

    Convenience wrapper around :meth:`PathResolver.ensure_all_dirs`.
    """
    PathResolver.create(custom_model_dir=custom_model_dir)
