"""Unit tests for unpacking the pinned Phonon-2 ``.bps.tar.zst`` archive."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
import zstandard

from groundcontrol.models._phonon_archive import _join_byte_planes, unpack_phonon_archive
from groundcontrol.models._types import ModelError

if TYPE_CHECKING:
    from pathlib import Path


def _manifest_row(path: str, data: bytes, *, transform: dict[str, Any] | None = None) -> dict:
    row: dict[str, Any] = {
        "path": path,
        "original_bytes": len(data),
        "original_sha256": hashlib.sha256(data).hexdigest(),
    }
    if transform is not None:
        row["transform"] = transform
    return row


def _write_archive(path: Path, members: list[tuple[str, bytes]]) -> Path:
    buffer = io.BytesIO()
    with zstandard.ZstdCompressor().stream_writer(buffer, closefd=False) as writer:
        with tarfile.open(fileobj=writer, mode="w|") as tar:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    path.write_bytes(buffer.getvalue())
    return path


def _encode_transform(
    original: bytes, base: int, plans: list[tuple[int, int, int]]
) -> tuple[bytes, dict]:
    """Encode *original* the same way the Phonon release archive does."""
    raw = bytearray(original[:base])
    cursor = 0
    for start, end, itemsize in plans:
        if start > cursor:
            raw += original[base + cursor : base + start]
        region = np.frombuffer(original[base + start : base + end], dtype=np.uint8)
        block = region.reshape(-1, itemsize).T.reshape(-1)
        raw += block.tobytes()
        cursor = end
    raw += original[base + cursor :]
    meta = {
        "base": base,
        "payload_bytes": len(original),
        "original_bytes": len(original),
        "plan": [[s, e, i] for s, e, i in plans],
    }
    return bytes(raw), meta


class TestJoinBytePlanes:
    def test_reassembles_plain_bytes(self) -> None:
        original = b"abcdefghijklmnopqrstuvwxyz0123456789ABCD"
        raw, meta = _encode_transform(original, 4, [])
        assert _join_byte_planes(raw, meta) == original

    def test_reassembles_byte_plane_split_regions(self) -> None:
        rng = np.random.default_rng(42)
        original = rng.integers(0, 256, size=64, dtype=np.uint8).tobytes()
        plans = [(3, 19, 4), (23, 35, 4)]
        raw, meta = _encode_transform(original, 4, plans)
        assert len(raw) == len(original)
        assert raw != original
        assert _join_byte_planes(raw, meta) == original


class TestUnpackPhononArchive:
    def test_unpacks_plain_and_transformed_members(self, tmp_path: Path) -> None:
        plain = b'{"model": "phonon-2"}'
        rng = np.random.default_rng(7)
        weights = rng.integers(0, 256, size=544, dtype=np.uint8).tobytes()
        plans = [(3, 259, 8), (263, 511, 8)]
        raw_weights, transform = _encode_transform(weights, 16, plans)
        manifest = {
            "files": [
                _manifest_row("config.json", plain),
                _manifest_row("model.fermion", weights, transform=transform),
            ]
        }
        archive = _write_archive(
            tmp_path / "phonon-2.bps.tar.zst",
            [
                ("bps_manifest.json", json.dumps(manifest).encode()),
                ("config.json", plain),
                ("model.fermion.bps", raw_weights),
            ],
        )
        destination = tmp_path / "phonon-2"

        count = unpack_phonon_archive(archive, destination)

        assert count == 2
        assert (destination / "config.json").read_bytes() == plain
        assert (destination / "model.fermion").read_bytes() == weights
        assert not destination.with_name(destination.name + ".partial").exists()

    def test_replaces_existing_destination(self, tmp_path: Path) -> None:
        data = b"replacement"
        manifest = {"files": [_manifest_row("model.fermion", data)]}
        archive = _write_archive(
            tmp_path / "archive.tar.zst",
            [("bps_manifest.json", json.dumps(manifest).encode()), ("model.fermion", data)],
        )
        destination = tmp_path / "model"
        destination.mkdir()
        (destination / "stale.bin").write_bytes(b"stale")

        unpack_phonon_archive(archive, destination)

        assert not (destination / "stale.bin").exists()
        assert (destination / "model.fermion").read_bytes() == data

    def test_member_before_manifest_fails(self, tmp_path: Path) -> None:
        archive = _write_archive(tmp_path / "archive.tar.zst", [("model.fermion", b"data")])
        with pytest.raises(ModelError, match="missing its manifest"):
            unpack_phonon_archive(archive, tmp_path / "out")
        assert not (tmp_path / "out").exists()
        assert not (tmp_path / "out.partial").exists()

    def test_unexpected_member_fails(self, tmp_path: Path) -> None:
        manifest = {"files": []}
        archive = _write_archive(
            tmp_path / "archive.tar.zst",
            [("bps_manifest.json", json.dumps(manifest).encode()), ("extra.bin", b"x")],
        )
        with pytest.raises(ModelError, match="unexpected member"):
            unpack_phonon_archive(archive, tmp_path / "out")

    def test_checksum_mismatch_fails(self, tmp_path: Path) -> None:
        data = b"original"
        manifest = {
            "files": [
                {
                    "path": "model.fermion",
                    "original_bytes": len(data),
                    "original_sha256": "0" * 64,
                }
            ]
        }
        archive = _write_archive(
            tmp_path / "archive.tar.zst",
            [("bps_manifest.json", json.dumps(manifest).encode()), ("model.fermion", data)],
        )
        with pytest.raises(ModelError, match="Checksum mismatch"):
            unpack_phonon_archive(archive, tmp_path / "out")
        assert not (tmp_path / "out.partial").exists()

    def test_missing_manifest_file_fails(self, tmp_path: Path) -> None:
        manifest = {"files": [_manifest_row("model.fermion", b"present")]}
        archive = _write_archive(
            tmp_path / "archive.tar.zst", [("bps_manifest.json", json.dumps(manifest).encode())]
        )
        with pytest.raises(ModelError, match="missing files"):
            unpack_phonon_archive(archive, tmp_path / "out")
        assert not (tmp_path / "out.partial").exists()

    def test_archive_without_manifest_fails(self, tmp_path: Path) -> None:
        archive = tmp_path / "archive.tar.zst"
        archive.write_bytes(zstandard.ZstdCompressor().compress(b""))
        with pytest.raises(ModelError, match="Could not unpack"):
            unpack_phonon_archive(archive, tmp_path / "out")

    def test_non_zstd_file_fails(self, tmp_path: Path) -> None:
        archive = tmp_path / "archive.tar.zst"
        archive.write_bytes(b"not a zstd archive")
        with pytest.raises(ModelError, match="Could not unpack"):
            unpack_phonon_archive(archive, tmp_path / "out")
