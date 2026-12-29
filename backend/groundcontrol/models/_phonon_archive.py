"""Unpack the pinned Phonon-2 ``.bps.tar.zst`` release archive.

The archive carries a ``bps_manifest.json`` followed by model members. Weight
files are stored as byte-plane splits per tensor; every member is verified
against the manifest's SHA-256 and original length before it is written, so a
corrupted archive fails at install time rather than at inference time.

The main sidecar never imports ``fermion`` or ``torch``; this module only needs
``zstandard``, ``numpy`` and the standard library.

Exported symbols
----------------
unpack_phonon_archive
    Extract *archive* into *destination*, returning the number of files written.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
from typing import TYPE_CHECKING, Any

from loguru import logger

from groundcontrol.models._types import ModelError

if TYPE_CHECKING:
    from pathlib import Path


def _join_byte_planes(data: bytes, meta: dict[str, Any]) -> bytes:
    """Reassemble a byte-plane split tensor back into its original bytes."""
    import numpy as np

    raw = np.frombuffer(data, dtype=np.uint8)
    base = int(meta["base"])
    payload_bytes = int(meta["payload_bytes"])
    original_bytes = int(meta["original_bytes"])
    out = np.empty(original_bytes, dtype=np.uint8)
    out[:base] = raw[:base]
    src = base
    cursor = 0
    for start, end, itemsize in meta["plan"]:
        start, end, itemsize = int(start), int(end), int(itemsize)
        if start > cursor:
            width = start - cursor
            out[base + cursor : base + start] = raw[src : src + width]
            src += width
        count = end - start
        per_plane = count // itemsize
        block = raw[src : src + count].reshape(itemsize, per_plane)
        out[base + start : base + end] = block.T.reshape(-1)
        src += count
        cursor = end
    remaining = payload_bytes - cursor
    if remaining:
        out[base + cursor :] = raw[src : src + remaining]
    return out.tobytes()


def unpack_phonon_archive(archive: Path, destination: Path) -> int:
    """Extract *archive* into *destination* and return the number of files written.

    Args:
        archive: Path to the downloaded ``phonon-2.bps.tar.zst`` archive.
        destination: Directory the unpacked model files are written to.

    Returns:
        The number of model files written.

    Raises:
        ModelError: If the archive cannot be decompressed, is malformed or any
            member fails its SHA-256 or length check.
    """
    try:
        import zstandard
    except ImportError as exc:
        raise ModelError(
            "The zstandard package is required to unpack Phonon-2. Reinstall the app."
        ) from exc

    staging = destination.with_name(destination.name + ".partial")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    manifest: dict[str, Any] | None = None
    index: dict[str, dict[str, Any]] = {}
    written: list[str] = []
    try:
        with (
            archive.open("rb") as fh,
            zstandard.ZstdDecompressor().stream_reader(fh) as stream,
            tarfile.open(fileobj=stream, mode="r|") as tar,
        ):
            for member in tar:
                handle = tar.extractfile(member)
                if handle is None:
                    continue
                blob = handle.read()
                if member.name == "bps_manifest.json":
                    loaded = json.loads(blob)
                    manifest = loaded
                    index = {row["path"]: row for row in loaded["files"]}
                    continue
                if manifest is None:
                    raise ModelError("Phonon-2 archive is missing its manifest")
                rel = member.name[:-4] if member.name.endswith(".bps") else member.name
                row = index.get(rel)
                if row is None:
                    raise ModelError(f"Phonon-2 archive has an unexpected member: {rel}")
                data = _join_byte_planes(blob, row["transform"]) if "transform" in row else blob
                if (
                    hashlib.sha256(data).hexdigest() != row["original_sha256"]
                    or len(data) != row["original_bytes"]
                ):
                    raise ModelError(f"Checksum mismatch unpacking {rel}; the archive is corrupt")
                target = staging / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                written.append(rel)
    except ModelError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise ModelError(f"Could not unpack the Phonon-2 archive: {exc}") from exc

    if manifest is None:
        shutil.rmtree(staging, ignore_errors=True)
        raise ModelError("Phonon-2 archive carried no manifest")
    missing = {row["path"] for row in manifest["files"]} - set(written)
    if missing:
        shutil.rmtree(staging, ignore_errors=True)
        raise ModelError(f"Phonon-2 archive is missing files: {sorted(missing)}")

    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(destination)
    logger.info("Unpacked Phonon-2 archive", destination=str(destination), files=len(written))
    return len(written)
