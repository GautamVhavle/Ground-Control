"""Default model registry implementation.

Maintains an in-memory catalog of the models Ground Control knows about (see
:mod:`groundcontrol.models._catalog`) and any locally imported models.  Nothing
is bundled with the installer: a catalog model counts as installed only when
its pinned files exist in the managed models directory, which happens after
the user chooses it and it is downloaded on demand.

File validation
---------------
- GGUF files are detected by magic bytes ``GGUF`` (0x47 0x47 0x55 0x46) at
  offset 0.
- Catalog models are installed when every file in the entry's ``required_files``
  exists under ``<model_dir>/<dir_name>/`` at its pinned size (a partially
  downloaded file never counts as installed).
- Unknown files are accepted but tagged as :attr:`ModelType.UNKNOWN`.

Storage
-------
Catalog models are stored in ``resolve_speech_models_dir()`` (or
``settings.downloads.custom_model_dir`` when configured), one sub-directory per entry.
Imported models are stored directly in the same managed directory.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Final

from loguru import logger

from groundcontrol.models._catalog import (
    DEFAULT_CORRECTION_MODEL_ID,
    DEFAULT_SPEECH_MODEL_ID,
    MODEL_CATALOG,
    CatalogEntry,
    get_catalog_entry,
)
from groundcontrol.models._engines import ENGINE_LLAMA_CPP, get_engine, provider_for_model
from groundcontrol.models._phonon_profiles import detect_phonon_layout
from groundcontrol.models._tinyasr_catalog import tinyasr_pack_languages
from groundcontrol.models._tinyasr_profiles import (
    detect_tinyasr_layout,
    inspect_tinyasr_layout,
)
from groundcontrol.models._types import (
    ENGINE_CORRECTION,
    ENGINE_PHONON,
    ENGINE_TINYASR,
    ENGINE_VOICE,
    ENGINE_WHISPER,
    ModelError,
    ModelInfo,
    ModelType,
)

# GGUF magic bytes at file offset 0.
_GGUF_MAGIC: bytes = b"GGUF"
_GGUF_MAGIC_LEN: int = len(_GGUF_MAGIC)
_MANIFEST_NAME: str = ".imported-models.json"
_MODEL_ID_RE: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")


def _expected_sizes(entry: CatalogEntry) -> dict[str, int]:
    """Return the pinned size of every file in *entry*, keyed by file name."""
    sizes = {f.name: f.size_bytes for f in entry.files if f.size_bytes > 0}
    sizes.update({name: size for name, size in entry.file_sizes if size > 0})
    return sizes


def is_catalog_entry_installed(entry: CatalogEntry, model_dir: Path) -> bool:
    """Return ``True`` when *entry* is fully installed in *model_dir*.

    Every file in ``entry.required_files`` must exist directly under *model_dir*
    and, when its size is pinned in the catalog, have exactly that size. Checking
    the size keeps a half-downloaded file from being reported as installed.

    Args:
        entry: Catalog entry to check.
        model_dir: Directory the entry installs into (``<models_root>/<dir_name>``).
    """
    if not entry.required_files or not model_dir.is_dir():
        return False
    sizes = _expected_sizes(entry)
    for name in entry.required_files:
        path = model_dir / name
        if not path.is_file():
            return False
        expected = sizes.get(name)
        if expected and path.stat().st_size != expected:
            return False
    return True


def _primary_download_url(entry: CatalogEntry) -> str | None:
    """Return the URL shown for *entry* in the registry, or ``None``."""
    if entry.files:
        return entry.files[0].url
    if entry.archive is not None:
        return entry.archive.url
    return None


class DefaultModelRegistry:
    """ModelRegistry backed by an in-memory catalog and the managed model directory.

    Args:
        model_dir: Managed models root; catalog models install into
            ``model_dir / <dir_name>`` and imported files into ``model_dir``.
    """

    def __init__(self, model_dir: Path) -> None:
        """Seed the catalog and scan the managed directory for installed models."""
        self._model_dir = model_dir
        self._catalog: dict[str, ModelInfo] = {}
        self._imported_ids: set[str] = set()
        self._seed_speech_catalog()
        self._load_manifest()
        self.refresh()

    # ------------------------------------------------------------------
    # ModelRegistry Protocol implementation
    # ------------------------------------------------------------------

    def list_models(
        self,
        *,
        installed_only: bool = False,
        model_type: ModelType | None = None,
    ) -> list[ModelInfo]:
        """Return all models, optionally filtered."""
        results = list(self._catalog.values())
        if installed_only:
            results = [m for m in results if m.is_installed]
        if model_type is not None:
            results = [m for m in results if m.model_type == model_type]
        return sorted(results, key=lambda m: m.name)

    @property
    def model_dir(self) -> str:
        """Return the absolute path to the managed model directory."""
        return str(self._model_dir)

    def get_model(self, model_id: str) -> ModelInfo | None:
        """Return the model with *model_id*, or ``None``."""
        return self._catalog.get(model_id)

    def import_model(
        self,
        source_path: str,
        model_id: str | None = None,
        *,
        engine: str | None = None,
        model_type: ModelType | None = None,
        name: str | None = None,
    ) -> ModelInfo:
        """Register a local model with the runtime that will execute it.

        Args:
            source_path: Absolute path to the model file to import.
            model_id: Optional ID override; derived from filename if omitted.

        Returns:
            The registered :class:`ModelInfo`.

        Raises:
            ModelError: If the file does not exist, validation fails, or the
                model ID conflicts with an existing registration.
        """
        src = Path(source_path).expanduser()
        if not src.exists():
            raise ModelError(f"Source file does not exist: {source_path!r}")
        src = src.resolve()

        if engine is None:
            return self._import_legacy(src, model_id=model_id, name=name)

        spec = get_engine(engine)
        if spec is None or not spec.importable:
            raise ModelError(f"Unknown or non-importable engine {engine!r}")
        detected_type = _validate_import_source(src, engine)
        chosen_type = model_type or detected_type
        if chosen_type.value not in spec.model_types:
            supported = ", ".join(spec.model_types)
            raise ModelError(
                f"Engine {engine!r} does not support model type {chosen_type.value!r}. "
                f"Supported: {supported}"
            )
        tinyasr_layout = inspect_tinyasr_layout(src) if engine == ENGINE_TINYASR else None
        id_source = Path(tinyasr_layout.pack_stem) if tinyasr_layout is not None else src
        derived_id = _derive_import_id(id_source, model_id)
        if engine == ENGINE_WHISPER and not derived_id.startswith("whisper-"):
            derived_id = f"whisper-{derived_id}"[:64]
        elif (
            engine == ENGINE_TINYASR and model_id is None and not derived_id.startswith("tinyasr-")
        ):
            derived_id = f"tinyasr-{derived_id}"[:64]
        if not _MODEL_ID_RE.fullmatch(derived_id):
            raise ModelError(
                "Model id must be 2-64 lowercase letters, digits, dots, underscores or hyphens"
            )
        derived_id = self._available_import_id(derived_id, explicit=model_id)

        tags = ["imported", engine] + ([] if chosen_type.value == engine else [chosen_type.value])
        info = ModelInfo(
            id=derived_id,
            name=name or _human_name(src.stem),
            model_type=chosen_type,
            path=str(src),
            size_bytes=_path_size(src),
            is_installed=True,
            description=f"Imported {spec.name} model from {src.name}",
            tags=tags,
            engine=engine,
            provider=provider_for_model(engine, tags),
            languages=_detect_import_languages(src, engine),
        )
        self._catalog[derived_id] = info
        self._imported_ids.add(derived_id)
        self._save_manifest()
        logger.info(
            "Local model linked and registered", model_id=derived_id, engine=engine, path=str(src)
        )
        return info

    def _import_legacy(self, src: Path, *, model_id: str | None, name: str | None) -> ModelInfo:
        """Preserve the original single-file copy import API."""
        if not src.is_file():
            raise ModelError(f"Source path is not a file: {str(src)!r}")

        derived_id = model_id or src.stem.replace(" ", "_").lower()
        derived_id = self._available_import_id(derived_id, explicit=model_id)

        model_type = _detect_model_type(src)
        dest = self._model_dir / src.name
        self._model_dir.mkdir(parents=True, exist_ok=True)

        if dest.resolve() != src.resolve():
            logger.info("Copying model file", source=str(src), destination=str(dest))
            shutil.copy2(str(src), str(dest))

        size_bytes = dest.stat().st_size

        info = ModelInfo(
            id=derived_id,
            name=name or src.stem,
            model_type=model_type,
            path=str(dest),
            size_bytes=size_bytes,
            is_installed=True,
            description=f"Imported from {src.name}",
            tags=["imported", model_type.value],
            provider="Imported",
        )
        self._catalog[derived_id] = info
        logger.info("Model imported and registered", model_id=derived_id, path=str(dest))
        return info

    def _available_import_id(self, derived_id: str, *, explicit: str | None) -> str:
        """Reject requested collisions and suffix implicit catalog-name collisions."""
        existing = self._catalog.get(derived_id)
        if existing is None:
            return derived_id
        catalog_collision = get_catalog_entry(derived_id) is not None
        if explicit is not None or not catalog_collision:
            state = "already installed or reserved" if catalog_collision else "already exists"
            raise ModelError(
                f"A model with ID {derived_id!r} {state}. Choose a different model ID."
            )
        base = f"{derived_id[:55].rstrip('._-')}-custom"
        candidate = base
        suffix = 2
        while candidate in self._catalog:
            candidate = f"{base}-{suffix}"[:64]
            suffix += 1
        return candidate

    def delete_model(self, model_id: str) -> None:
        """Remove *model_id* from disk and update the registry.

        Downloaded catalog models have their directory deleted and go back to
        not-installed; imported models are removed from the catalog entirely.

        Args:
            model_id: ID of the model to delete.

        Raises:
            ModelError: If the model is not found or its files cannot be removed.
        """
        info = self._catalog.get(model_id)
        if info is None:
            raise ModelError(f"Model {model_id!r} not found in registry")

        entry = get_catalog_entry(model_id)
        if entry is not None:
            target = self._model_dir / entry.dir_name
            if target.exists():
                self._remove_path(target, model_id)
            self.refresh()
            logger.info("Downloaded model deleted", model_id=model_id, path=str(target))
            return

        path = Path(info.path)
        if model_id in self._imported_ids:
            # Engine-aware imports are links to the user's original path. Keep files
            # outside the managed directory untouched and only forget the registration.
            if _is_relative_to(path, self._model_dir) and path.exists():
                self._remove_path(path, model_id)
            self._imported_ids.discard(model_id)
            del self._catalog[model_id]
            self._save_manifest()
            return
        if path.exists():
            self._remove_path(path, model_id)
        del self._catalog[model_id]

    def refresh(self) -> None:
        """Re-scan the managed models directory and update *is_installed* status."""
        self._seed_speech_catalog()

        # Catalog seeding replaces the entries in memory. Re-apply imported entries
        # after it so they remain visible across refreshes and provider restarts.
        self._load_manifest()
        for model_id in self._imported_ids:
            info = self._catalog.get(model_id)
            if info is None:
                continue
            path = Path(info.path)
            info.is_installed = path.exists()
            if info.is_installed:
                info.size_bytes = _path_size(path)

        # Also mark any imported model files still present in the model_dir.
        if self._model_dir.exists():
            for entry in self._model_dir.iterdir():
                for info in self._catalog.values():
                    if info.path and Path(info.path) == entry:
                        info.is_installed = True
                        if entry.is_file():
                            info.size_bytes = entry.stat().st_size
                        elif entry.is_dir():
                            info.size_bytes = sum(
                                f.stat().st_size for f in entry.rglob("*") if f.is_file()
                            )

        logger.debug("Model registry refreshed", model_dir=str(self._model_dir))

    def disk_usage(self) -> int:
        """Return total bytes consumed by all installed model files.

        For directory-based models (HuggingFace snapshots) the size is the
        recursive sum of all files inside the snapshot directory.  For
        single-file models the file size is used directly.
        """
        total = 0
        for info in self._catalog.values():
            if info.is_installed:
                p = Path(info.path)
                if not p.exists():
                    continue
                if p.is_dir():
                    total += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                else:
                    total += p.stat().st_size
        return total

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _seed_speech_catalog(self) -> None:
        """Populate the in-memory catalog from :data:`SPEECH_CATALOG`.

        A catalog model is installed when every required file exists in
        ``<model_dir>/<dir_name>/`` with its pinned size.
        """
        for entry in MODEL_CATALOG:
            model_dir = self._model_dir / entry.dir_name
            installed = is_catalog_entry_installed(entry, model_dir)
            self._catalog[entry.id] = ModelInfo(
                id=entry.id,
                name=entry.name,
                model_type=entry.model_type,
                path=str(model_dir) if installed else "",
                size_bytes=_installed_size(entry, model_dir) if installed else entry.size_bytes,
                is_installed=installed,
                description=entry.description,
                tags=list(entry.tags),
                download_url=_primary_download_url(entry),
                engine=entry.engine,
                provider=provider_for_model(entry.engine, entry.tags),
                languages=None if entry.languages is None else list(entry.languages),
                is_default=entry.id in (DEFAULT_SPEECH_MODEL_ID, DEFAULT_CORRECTION_MODEL_ID),
            )

    def _manifest_path(self) -> Path:
        return self._model_dir / _MANIFEST_NAME

    def _load_manifest(self) -> None:
        """Rehydrate engine-aware, by-reference imports from the managed manifest."""
        manifest_path = self._manifest_path()
        if not manifest_path.is_file():
            return
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning(
                "Could not read imported model manifest", path=str(manifest_path), error=str(exc)
            )
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
            return
        for raw in payload["models"]:
            if not isinstance(raw, dict):
                continue
            try:
                model_type = ModelType(str(raw.get("model_type", "unknown")))
                tags = [str(tag) for tag in raw.get("tags", []) if isinstance(tag, str)]
                engine = str(raw.get("engine") or "")
                info = ModelInfo(
                    id=str(raw["id"]),
                    name=str(raw.get("name") or raw["id"]),
                    model_type=model_type,
                    path=str(raw.get("path") or ""),
                    size_bytes=int(raw.get("size_bytes") or 0),
                    description=str(raw.get("description") or ""),
                    tags=tags,
                    engine=engine,
                    provider=str(raw.get("provider") or provider_for_model(engine, tags)),
                    languages=raw.get("languages")
                    if isinstance(raw.get("languages"), list)
                    else None,
                    is_installed=bool(raw.get("path")) and Path(str(raw.get("path"))).exists(),
                )
            except (KeyError, TypeError, ValueError):
                continue
            self._catalog[info.id] = info
            self._imported_ids.add(info.id)

    def _save_manifest(self) -> None:
        """Persist by-reference imports atomically next to catalog models."""
        self._model_dir.mkdir(parents=True, exist_ok=True)
        entries: list[dict[str, object]] = []
        for model_id in sorted(self._imported_ids):
            info = self._catalog.get(model_id)
            if info is None:
                continue
            entries.append(
                {
                    "id": info.id,
                    "name": info.name,
                    "model_type": info.model_type.value,
                    "path": info.path,
                    "size_bytes": info.size_bytes,
                    "description": info.description,
                    "tags": list(info.tags),
                    "engine": info.engine,
                    "provider": info.provider,
                    "languages": info.languages,
                }
            )
        target = self._manifest_path()
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps({"version": 1, "models": entries}, indent=2), encoding="utf-8"
        )
        temporary.replace(target)

    def _remove_path(self, path: Path, model_id: str) -> None:
        """Delete *path* (file or directory), wrapping OS errors in :class:`ModelError`."""
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            raise ModelError(f"Could not delete model files {path!r}: {exc}") from exc
        logger.info("Model file deleted", model_id=model_id, path=str(path))


def _installed_size(entry: CatalogEntry, model_dir: Path) -> int:
    """Return the on-disk size for *entry* when it opts in, else its catalog size."""
    if not entry.measure_size:
        return entry.size_bytes
    try:
        return sum(f.stat().st_size for f in model_dir.rglob("*") if f.is_file())
    except OSError as exc:
        logger.warning("Could not measure model size", model_id=entry.id, error=str(exc))
        return entry.size_bytes


def _detect_model_type(path: Path) -> ModelType:
    """Determine the model type from *path*'s file contents."""
    try:
        with path.open("rb") as fh:
            magic = fh.read(_GGUF_MAGIC_LEN)
        if magic == _GGUF_MAGIC:
            return ModelType.GGUF
    except OSError:
        pass
    return ModelType.UNKNOWN


def _path_size(path: Path) -> int:
    """Return bytes occupied by a file or directory without copying anything."""
    try:
        if path.is_file():
            return path.stat().st_size
        if path.is_dir():
            return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    except OSError:
        return 0
    return 0


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _human_name(stem: str) -> str:
    words = re.sub(r"[_-]+", " ", stem).strip()
    return " ".join(word.capitalize() for word in words.split()) or stem


def _derive_import_id(source: Path, explicit: str | None) -> str:
    raw = explicit.strip().lower() if explicit else source.stem.lower()
    return re.sub(r"[^a-z0-9._-]+", "-", raw).strip("-._")[:64]


def _validate_import_source(source: Path, engine: str) -> ModelType:
    """Validate engine-specific files and return the detected model type."""
    if engine == ENGINE_LLAMA_CPP:
        if not source.is_file() or source.suffix.lower() != ".gguf":
            raise ModelError("llama.cpp requires a GGUF file (*.gguf)")
        try:
            with source.open("rb") as handle:
                magic = handle.read(_GGUF_MAGIC_LEN)
        except OSError as exc:
            raise ModelError(f"Could not read GGUF file: {exc}") from exc
        if magic != _GGUF_MAGIC:
            raise ModelError("The selected file is not a valid GGUF model")
        return ModelType.GGUF

    if not source.is_dir():
        labels = {
            ENGINE_PHONON: "Phonon",
            ENGINE_TINYASR: "TinyASR",
            ENGINE_WHISPER: "Whisper",
            ENGINE_CORRECTION: "Local Polish",
            ENGINE_VOICE: "Voice",
        }
        raise ModelError(f"{labels.get(engine, engine)} requires a model directory")

    if engine == ENGINE_PHONON:
        if detect_phonon_layout(source) is None:
            raise ModelError(
                "Phonon directory must contain a supported Phonon 2, 2.5, Nano or "
                "Phonon-1 model layout"
            )
        return ModelType.PHONON
    if engine == ENGINE_TINYASR:
        try:
            inspect_tinyasr_layout(source)
        except ValueError as exc:
            raise ModelError(str(exc)) from exc
        return ModelType.TINYASR
    if engine == ENGINE_WHISPER:
        if not (source / "config.json").is_file() or not (source / "model.bin").is_file():
            raise ModelError(
                "Whisper directory must contain a CTranslate2 model.bin and config.json"
            )
        return ModelType.WHISPER
    if engine == ENGINE_CORRECTION:
        has_weights = (source / "model.safetensors").is_file() or any(source.glob("*.safetensors"))
        if not (source / "config.json").is_file() or not has_weights:
            raise ModelError("Local Polish requires config.json and safetensors weights")
        return ModelType.CORRECTION
    if engine == ENGINE_VOICE:
        required = ("model_q8f16.onnx", "voices-v1.0.bin")
        if not all((source / name).is_file() for name in required):
            raise ModelError("Voice directory must contain model_q8f16.onnx and voices-v1.0.bin")
        return ModelType.VOICE
    raise ModelError(f"Unsupported local model engine {engine!r}")


def _detect_import_languages(source: Path, engine: str) -> list[str] | None:
    """Read declared Phonon languages from config.json without executing model code."""
    if engine == ENGINE_TINYASR:
        layout = detect_tinyasr_layout(source)
        if layout is None:
            return None
        languages = tinyasr_pack_languages(layout.pack.path.name)
        return list(languages) if languages else None
    if engine != ENGINE_PHONON:
        return None
    layout = detect_phonon_layout(source)
    if layout == "nano":
        return ["en"]
    try:
        payload = json.loads((source / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    languages = payload.get("languages") if isinstance(payload, dict) else None
    if not isinstance(languages, list) or not languages:
        return None
    cleaned = [str(language).strip().lower() for language in languages if str(language).strip()]
    return cleaned or None
