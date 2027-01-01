"""Shared local layout detection for Telegram TinyASR packs.

Kept at the package top level so the isolated TinyASR worker can use it without
importing the heavier model registry package.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from pathlib import Path

_PACK_SUFFIXES: Final = (".tzf.gz", ".tzf")


@dataclass(frozen=True)
class TinyAsrFile:
    """One TinyASR input file and whether it is gzip-compressed on disk."""

    path: Path
    compressed: bool


@dataclass(frozen=True)
class TinyAsrLayout:
    """Validated files for one TinyASR speech pack."""

    pack: TinyAsrFile
    vad: TinyAsrFile
    tinylid: TinyAsrFile | None
    tinypar: TinyAsrFile | None

    @property
    def pack_stem(self) -> str:
        name = self.pack.path.name
        for suffix in _PACK_SUFFIXES:
            if name.endswith(suffix):
                return name[: -len(suffix)]
        return name


def _select(path: Path, base: str) -> TinyAsrFile | None:
    uncompressed = path / base
    if uncompressed.is_file():
        return TinyAsrFile(uncompressed, False)
    compressed = path / f"{base}.gz"
    if compressed.is_file():
        return TinyAsrFile(compressed, True)
    return None


def inspect_tinyasr_layout(path: Path) -> TinyAsrLayout:
    """Return the validated TinyASR layout or raise ``ValueError`` with a clear reason."""
    if not path.is_dir():
        raise ValueError("TinyASR requires a model directory")
    pack_files = sorted(
        entry for entry in path.iterdir() if entry.is_file() and entry.name.endswith(_PACK_SUFFIXES)
    )
    if not pack_files:
        raise ValueError("TinyASR directory must contain one .tzf or .tzf.gz speech pack")
    packs: dict[str, Path] = {}
    for entry in pack_files:
        stem = entry.name
        for suffix in _PACK_SUFFIXES:
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        existing = packs.get(stem)
        if existing is None or (existing.name.endswith(".gz") and not entry.name.endswith(".gz")):
            packs[stem] = entry
    if len(packs) > 1:
        raise ValueError(
            f"TinyASR directory contains {len(packs)} speech packs; import one pack folder at a time"
        )
    pack = next(iter(packs.values()))
    vad = _select(path, "silero_vad.onnx")
    if vad is None:
        raise ValueError("TinyASR directory must contain silero_vad.onnx or silero_vad.onnx.gz")
    return TinyAsrLayout(
        pack=TinyAsrFile(pack, pack.name.endswith(".gz")),
        vad=vad,
        tinylid=_select(path, "tinylid.bin"),
        tinypar=_select(path, "tinypar.tpar"),
    )


def detect_tinyasr_layout(path: Path) -> TinyAsrLayout | None:
    """Return the TinyASR layout in *path*, or ``None`` when unrecognized."""
    try:
        return inspect_tinyasr_layout(path)
    except (OSError, ValueError):
        return None
