"""Recognize and normalize the local layouts supported by Fermion Phonon models."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Final, Literal

PhononLayout = Literal[
    "five-value",
    "five-value-25-en",
    "five-value-25",
    "nano",
    "micro",
    "audio6",
    "parity",
]

_FIVE_VALUE_FILES: Final = ("config.json", "model.fermion", "packed_manifest.json")
_NANO_FILES: Final = ("phonon_nano.fmn", "tokenizer.model")

# Fermion selects a published profile from the model directory basename. Catalog installs
# do not always use those names, and user-imported directories can have any name, so every
# supported profile receives an alias with the exact directory name Fermion expects.
_PROFILE_DIRNAMES: Final[dict[PhononLayout, str]] = {
    "five-value": "model_phonon2_c4c_int6",
    "five-value-25-en": "model_phonon25_en_pen2u1125_int6",
    "five-value-25": "model_phonon25_f25x1_48k_int6",
    "micro": "model_v18_mlx_hybrid4_quint5",
    "audio6": "model_v18_mlx_head8audio6_quint5",
    "parity": "model_v18_mlx_quint5",
}

# Phonon-1 directories are identified by the profile-specific packed manifest size and
# shard total in fermion-research 0.3.36.
_PHONON1_PROFILES: Final[dict[PhononLayout, tuple[str, int, int]]] = {
    "micro": ("model_v18_mlx_hybrid4_quint5", 48_883, 326_620_439),
    "audio6": ("model_v18_mlx_head8audio6_quint5", 48_841, 449_914_173),
    "parity": ("model_v18_mlx_quint5", 24_278, 817_571_748),
}


def _read_json_mapping(path: Path) -> dict[str, object] | None:
    """Read a small JSON object without allowing malformed model files to abort detection."""
    try:
        if path.stat().st_size > 1_048_576:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _detect_five_value_layout(path: Path) -> PhononLayout:
    """Distinguish Phonon-2, Phonon-2.5 English and Phonon-2.5 multilingual.

    All three use the same five-value container. Fermion's profile key controls
    multilingual-only behavior such as the leading audio pad and final Greek sigma,
    so an arbitrary custom directory must be mapped to the exact profile.
    """
    manifest = _read_json_mapping(path / "packed_manifest.json")
    training = manifest.get("training") if manifest is not None else None
    if isinstance(training, str):
        normalized = training.strip().lower()
        if "phonon-2.5 english" in normalized:
            return "five-value-25-en"
        if "25-language" in normalized or "multilingual" in normalized:
            return "five-value-25"
        if normalized.startswith("phonon-2.5:"):
            return "five-value-25"

    config = _read_json_mapping(path / "config.json")
    fermion = config.get("fermion") if config is not None else None
    model_name = fermion.get("model") if isinstance(fermion, dict) else None
    if isinstance(model_name, str):
        normalized = model_name.strip().lower()
        if "2.5 english" in normalized or "2.5-english" in normalized:
            return "five-value-25-en"
        if normalized == "phonon-2.5" or "multilingual" in normalized:
            return "five-value-25"
    return "five-value"


def detect_phonon_layout(path: Path) -> PhononLayout | None:
    """Return the supported Phonon layout in *path*, or ``None`` when unrecognized."""
    if not path.is_dir():
        return None
    if all((path / name).is_file() for name in _FIVE_VALUE_FILES):
        return _detect_five_value_layout(path)
    if all((path / name).is_file() for name in _NANO_FILES):
        return "nano"

    config = path / "config.json"
    manifest = path / "packed_manifest.json"
    index = path / "model.safetensors.index.json"
    shards = tuple(path.glob("*.safetensors"))
    if not (config.is_file() and manifest.is_file() and index.is_file() and shards):
        return None
    try:
        manifest_size = manifest.stat().st_size
        shard_bytes = sum(shard.stat().st_size for shard in shards)
    except OSError:
        return None
    for layout, (_dirname, expected_manifest, expected_shards) in _PHONON1_PROFILES.items():
        if manifest_size == expected_manifest and shard_bytes == expected_shards:
            return layout
    return None


def profile_dirname(layout: PhononLayout) -> str | None:
    """Return Fermion's required directory basename for a Phonon layout."""
    return _PROFILE_DIRNAMES.get(layout)


def prepare_phonon_model_dir(path: Path) -> Path:
    """Return a Fermion-loadable path for a Phonon directory under any custom name."""
    layout = detect_phonon_layout(path)
    expected = profile_dirname(layout) if layout is not None else None
    if expected is None or path.name == expected:
        return path

    resolved = path.resolve()
    digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:20]
    link_root = Path(tempfile.gettempdir()) / "groundcontrol-phonon-profiles" / digest
    link = link_root / expected
    try:
        link_root.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            if link.resolve() == resolved:
                return link
            link.unlink()
        elif link.exists():
            return link if link.resolve() == resolved else path
        link.symlink_to(resolved, target_is_directory=True)
    except OSError as exc:
        raise RuntimeError(
            f"Could not prepare the Phonon profile alias for {resolved.name}: {exc}"
        ) from exc
    return link
