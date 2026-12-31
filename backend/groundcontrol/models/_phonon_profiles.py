"""Recognize and normalize the local layouts supported by Fermion Phonon models."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from typing import Final, Literal

PhononLayout = Literal["five-value", "nano", "micro", "audio6", "parity"]

_FIVE_VALUE_FILES: Final = ("config.json", "model.fermion", "packed_manifest.json")
_NANO_FILES: Final = ("phonon_nano.fmn", "tokenizer.model")

# Phonon-1 directories are identified by the profile-specific packed manifest size and
# shard total in fermion-research 0.3.36. Fermion also uses the directory basename to
# select the profile, so arbitrary custom import paths receive a temporary alias below.
_PHONON1_PROFILES: Final[dict[PhononLayout, tuple[str, int, int]]] = {
    "micro": ("model_v18_mlx_hybrid4_quint5", 48_883, 326_620_439),
    "audio6": ("model_v18_mlx_head8audio6_quint5", 48_841, 449_914_173),
    "parity": ("model_v18_mlx_quint5", 24_278, 817_571_748),
}


def detect_phonon_layout(path: Path) -> PhononLayout | None:
    """Return the supported Phonon layout in *path*, or ``None`` when unrecognized."""
    if not path.is_dir():
        return None
    if all((path / name).is_file() for name in _FIVE_VALUE_FILES):
        return "five-value"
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
    """Return Fermion's required directory basename for a Phonon-1 layout."""
    profile = _PHONON1_PROFILES.get(layout)
    return profile[0] if profile is not None else None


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
            f"Could not prepare the Phonon-1 profile alias for {resolved.name}: {exc}"
        ) from exc
    return link
